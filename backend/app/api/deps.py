"""Request dependencies shared by routers: settings, database, client address, the current
session, and CSRF protection (SECURITY.md §7.2).

The iPhone app (ADR 0021) sends `Authorization: Bearer phv_aat_...` instead of a cookie. It
counts as a verified session (no CSRF or Origin checks: nothing ambient), is refused (403) on
routes that need a password-only session or an admin, and can't also send a session cookie."""

from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request

from app import authz
from app.core.config import Settings
from app.services import auth as auth_service
from app.services.auth import CurrentSession

CSRF_HEADER = "x-csrf-token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def settings(request: Request) -> Settings:
    value: Settings = request.app.state.settings
    return value


def database(request: Request) -> Any:
    return request.app.state.db


def blobs(request: Request) -> Any:
    return request.app.state.blobs


UPLOAD_REFUSED = (
    "This upload link doesn't work: it was used, it expired, or the app was disconnected."
)


async def require_upload_token(request: Request) -> str:
    """An AI app's one-time upload link token (`Authorization: Bearer phv_upl_...`), and nothing
    else: no cookies, so no CSRF. The service spends it (once) and checks it fully."""
    from app.services import ai_files as files

    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token.startswith(files.LINK_PREFIX) or len(token) > 120:
        raise HTTPException(401, UPLOAD_REFUSED, headers={"WWW-Authenticate": "Bearer"})
    return token


def ai_files(request: Request) -> Any:
    """What AI tools that add files need for this request: the file store, the upload limit and
    where upload links point (a context manager)."""
    from app.services import ai_files as files

    s = settings(request)
    return files.using(blobs(request), s.max_upload_mb * 1024 * 1024, str(s.base_url))


def client_ip(request: Request) -> str | None:
    # Already resolved from trusted proxies by ProxyHeadersMiddleware; "testclient" etc. are
    # not addresses and are dropped.
    host = request.client.host if request.client else None
    if host is None:
        return None
    return host if any(c in host for c in ".:") else None


def user_agent(request: Request) -> str | None:
    value = request.headers.get("user-agent")
    return value[:200] if value else None


def session_cookie_name(s: Settings) -> str:
    # __Host- requires Secure, which only works over https (private http mode drops it).
    return "__Host-planhaven_session" if s.base_scheme == "https" else "planhaven_session"


def require_same_origin(request: Request) -> None:
    """Unsafe requests must come from our own pages: the browser-set Origin header must equal
    BASE_URL. Stops login CSRF and cross-site form posts even before a session exists."""
    if request.method not in UNSAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin != settings(request).base_origin:
        raise HTTPException(403, "Cross-origin request refused.")


def bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    return token if scheme.lower() == "bearer" and token else None


def _no_cookie_with_bearer(request: Request) -> None:
    if session_cookie_name(settings(request)) in request.cookies:
        raise HTTPException(400, "Send a session cookie or an app token, not both.")


async def optional_session(request: Request) -> CurrentSession | None:
    token = request.cookies.get(session_cookie_name(settings(request)), "")
    return await auth_service.authenticate(database(request), token)


async def require_session(
    request: Request, session: Annotated[CurrentSession | None, Depends(optional_session)]
) -> CurrentSession:
    """A signed-in session. Unsafe methods also need the session's CSRF token. The iPhone app's
    token isn't one: routes for password-only sessions and admins are web only."""
    if bearer_token(request) is not None:
        _no_cookie_with_bearer(request)
        raise HTTPException(403, authz.WEB_ONLY)
    if session is None:
        raise HTTPException(401, "Sign in to continue.")
    if request.method in UNSAFE_METHODS:
        require_same_origin(request)
        presented = request.headers.get(CSRF_HEADER, "")
        if not request.app.state.session_key.csrf_valid(session.token, presented):
            raise HTTPException(403, "Missing or invalid CSRF token.")
    return session


async def require_verified_session(
    request: Request, cookie: Annotated[CurrentSession | None, Depends(optional_session)]
) -> CurrentSession:
    """A session that has completed the second factor. Everything except sign-in, the second
    factor itself and sign-out requires this (SECURITY.md §7.1). The iPhone app's access token
    counts as one (ADR 0021); what it may not do is refused in `authz.require`."""
    token = bearer_token(request)
    if token is not None:
        from app.services import oauth

        _no_cookie_with_bearer(request)
        app_session = await oauth.authenticate_app(database(request), token, client_ip(request))
        if app_session is None:
            raise HTTPException(
                401,
                "This sign-in has ended.",
                headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
            )
        session = app_session
    else:
        session = await require_session(request, cookie)
    authz.require(session.principal, authz.Action.USE_APP)
    return session


def keyring(request: Request) -> Any:
    return request.app.state.keyring


# Password only (partial) sessions: use solely for the second-factor and sign-out routes.
PartialSessionDep = Annotated[CurrentSession, Depends(require_session)]
SessionDep = Annotated[CurrentSession, Depends(require_verified_session)]
SameOrigin = Depends(require_same_origin)


def require_admin_network(request: Request) -> None:
    """With ADMIN_ALLOWED_CIDRS set, admin routes answer 404 from anywhere else, so the admin
    area isn't even discoverable from the internet (SECURITY.md §7.11)."""
    import ipaddress

    allowed = settings(request).admin_allowed_cidrs
    if not allowed:
        return
    ip = client_ip(request)
    try:
        address = ipaddress.ip_address(ip) if ip else None
    except ValueError:
        address = None
    if address is None or not any(address in net for net in allowed):
        raise HTTPException(404)


async def require_admin(
    session: Annotated[CurrentSession, Depends(require_session)],
) -> CurrentSession:
    """Admin with a recent second factor. Runs before request bodies are validated, so a
    non-admin gets the same 404 for every admin route."""
    authz.require(session.principal, authz.Action.ADMIN)
    return session


async def websocket_session(websocket: Any) -> CurrentSession | None:
    """Authenticate a WebSocket handshake (SECURITY.md §7.15): the browser-set Origin must be
    ours (no cross-site WebSocket hijacking), and the session cookie must belong to a session
    that has completed its second factor. The iPhone app instead passes a single-use ticket
    (`?ticket=phv_wst_...`, ADR 0021); it sends no Origin, and a foreign one is refused."""
    settings_: Settings = websocket.app.state.settings
    origin = websocket.headers.get("origin")
    ticket = websocket.query_params.get("ticket")
    if ticket is not None:
        from app.services import oauth

        if origin is not None and origin != settings_.base_origin:
            return None
        return await oauth.use_live_ticket(websocket.app.state.db, ticket)
    if origin != settings_.base_origin:
        return None
    token = websocket.cookies.get(session_cookie_name(settings_), "")
    session = await auth_service.authenticate(websocket.app.state.db, token)
    if session is None or not authz.allowed(session.principal, authz.Action.USE_APP):
        return None
    return session


async def session_still_valid(websocket: Any, session: CurrentSession) -> bool:
    if session.app_grant is not None:
        from app.services import oauth

        return await oauth.app_still_signed_in(websocket.app.state.db, session)
    return await auth_service.still_active(websocket.app.state.db, session)


# ------------------------------------------------------------------ share-link guests (ADR 0015)


def share_cookie_name(s: Settings) -> str:
    return "__Host-planhaven_share" if s.base_scheme == "https" else "planhaven_share"


async def require_share_session(request: Request) -> Any:
    """A guest using a share link: their link session cookie, and nothing else (a signed-in
    account doesn't count). Unsafe methods must come from our own pages."""
    from app.services import share_links

    require_same_origin(request)
    token = request.cookies.get(share_cookie_name(settings(request)), "")
    guest = await share_links.guest_from_session(database(request), token)
    if guest is None:
        raise HTTPException(401, "Open the share link again.")
    return guest


# ------------------------------------------------------------------ sync keys (A§13.1)


async def require_sync_key(request: Request) -> Any:
    """An iPhone Shortcut with a sync key (`Authorization: Bearer phv_sync_...`), and nothing
    else: no cookies, so no CSRF; a signed-in browser session doesn't count."""
    from app.services import feeds

    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "A sync key is required.", headers={"WWW-Authenticate": "Bearer"})
    holder = await feeds.authenticate(database(request), "sync", token.strip(), client_ip(request))
    if holder is None:
        raise HTTPException(
            401, "This sync key doesn't work.", headers={"WWW-Authenticate": "Bearer"}
        )
    return holder


# ------------------------------------------------------------------ AI apps (A§12)


async def require_mcp_token(request: Request) -> Any:
    """An AI app's access token (`Authorization: Bearer phv_oat_...`), audience /mcp. Without
    one, 401 tells the app where to sign in (RFC 9728)."""
    from app.services import oauth

    base = str(settings(request).base_url).rstrip("/")
    challenge = f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource"'
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            401, "Sign in from your AI app.", headers={"WWW-Authenticate": challenge}
        )
    connection = await oauth.authenticate(database(request), token.strip())
    if connection is None:
        raise HTTPException(
            401,
            "This sign-in has ended.",
            headers={"WWW-Authenticate": challenge + ', error="invalid_token"'},
        )
    return connection
