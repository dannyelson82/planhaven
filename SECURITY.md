# PlanHaven — Security

> **Status:** Draft v0.1 · **Last updated:** 2026-09-26
> Companion to [`ARCHITECTURE.md`](ARCHITECTURE.md). Section references like "A§12" point there.

PlanHaven is designed to be exposed to the internet. This document is both the project's
security policy (how to report issues) and its security design: what we protect, from whom,
and how. Every release must meet the acceptance criteria in §11.

---

## 1. Reporting a vulnerability

**Please do not open public issues for security problems.**

Use GitHub's **private vulnerability reporting** on this repository
(Security tab → "Report a vulnerability"). Include affected version, steps to reproduce, and
impact. You'll get an acknowledgement as soon as possible; this is a personal project, so
response is best-effort, but security reports take priority over all other work.

| Version | Supported |
|---|---|
| Latest minor release | ✓ security fixes |
| `edge` (main) | best-effort |
| Older releases | ✗ — please upgrade |

Fixed issues are disclosed through GitHub Security Advisories with credit to the reporter
unless they prefer otherwise.

---

## 2. Scope and deployment assumptions

In scope: the PlanHaven container image, its web UI, API, MCP endpoint, OAuth server, ICS feeds,
sync endpoints, bundled plugins, the published Apple Shortcut, and the CI/release pipeline.

Assumed deployment:

- Runs on a trusted host (e.g. Unraid) that the operator controls.
- Internet traffic arrives through a reverse proxy that terminates TLS
  (Nginx Proxy Manager, SWAG, Traefik, or similar).
- Users are known people invited by the admin (household, family, friends). They are trusted
  not to attack the host, **but not trusted to see each other's unshared data.**

Out of scope: compromise of the Unraid host or Docker daemon itself, the operator's reverse
proxy software, users' own devices, and third-party AI providers' handling of data a user
chooses to send them.

---

## 3. Assets we protect

| Asset | Why it matters | Sensitivity |
|---|---|---|
| Account credentials, passkeys, TOTP secrets | Account takeover | Critical |
| Session cookies, API/sync/feed tokens, OAuth tokens | Impersonation | Critical |
| Master key, session signing key, VAPID private key | Decrypt secrets, forge sessions/push | Critical |
| AI provider API keys | Financial abuse, data exposure | High |
| Project content: notes, attachments, photos | House layout, security systems (camera/Frigate project), contracts, addresses, codes | High |
| Sharing relationships and membership | Cross-user data exposure | High |
| Audit log | Detection and accountability | Medium |
| Availability of the service | Daily use, reminders | Medium |

---

## 4. Threat actors

| Actor | Capability | Likely goals |
|---|---|---|
| Internet scanners / bots | Automated scanning, known-CVE exploitation, default-credential attempts | Foothold, crypto-mining, botnet |
| Credential stuffers | Large lists of leaked passwords | Account takeover |
| Targeted attacker | Manual testing of the app | Access a specific household's data |
| Malicious or compromised content | A document, web page, or AI response containing hostile instructions | Prompt injection: make an AI read or change data |
| Curious or careless user of the same instance | Valid account, can edit URLs and requests | See another user's unshared projects |
| Compromised dependency / supply chain | Malicious package or build step | Code execution in every installation |
| Stolen or lost phone | Holds sync token, PWA session, ICS URL | Read or alter lists and tasks |

---

## 5. Trust boundaries

```mermaid
flowchart LR
    subgraph U[Untrusted]
        B[Browsers / PWA]
        S[iPhone Shortcut / Calendar]
        M[Commercial AI via MCP]
        F[Uploaded files]
    end
    subgraph E[Semi-trusted edge]
        RP[Reverse proxy]
    end
    subgraph A[PlanHaven container]
        APP[App server]
        W[Worker]
        X[Extractor subprocess<br/>lowest privilege]
        PL[Plugins<br/>trusted in v1]
        DB[(PostgreSQL + RLS)]
    end
    subgraph O[Outbound]
        LLM[Local / commercial models]
        PUSH[Push services]
    end
    B --> RP --> APP
    S --> RP
    M --> RP
    F -.via upload.-> APP
    APP --> DB
    W --> DB
    W --> X
    APP --- PL
    W --- PL
    W --> LLM
    W --> PUSH
```

Boundaries that must be enforced in code:

1. **Internet → app:** authentication, input validation, rate limiting, headers.
2. **User → user:** authorization in the service layer **and** RLS in the database.
3. **Content → AI:** content is data, never instructions; AI writes are scoped and audited.
4. **Uploaded file → parser:** parsing happens in a separate low-privilege subprocess.
5. **Plugin → core:** `PluginContext` only (advisory in v1; see §10).
6. **App → outbound network:** only admin-configured AI endpoints and allowlisted push hosts.

---

## 6. Threats and mitigations (summary)

Organized by STRIDE category. Details for each control are in §7.

| Threat | Category | Mitigations |
|---|---|---|
| Password guessing / credential stuffing | Spoofing | Mandatory 2FA, passkeys, Argon2id, breached/common password rejection, per-account and per-IP rate limits, progressive lockout, edge banning via fail2ban/CrowdSec (§7.1, §7.11) |
| Leaked password reset or invite link | Spoofing | Single use, short expiry (24 h / 72 h), token only in the URL fragment, hashed at rest, rate limited; a reset link still needs the account's second factor (§7.1) |
| Default or leftover admin credentials | Spoofing | No default credentials; one-time setup token printed to log at first boot (§7.1) |
| Session hijacking / fixation | Spoofing | HttpOnly+Secure+SameSite cookies, rotation on login and privilege change, server-side revocation (§7.2) |
| CSRF | Tampering | SameSite cookies + CSRF token on state-changing requests, `Origin` check (§7.2) |
| XSS | Tampering / Info disclosure | React escaping, sanitized Markdown, strict CSP with no inline script, uploaded HTML/SVG never rendered inline; the in-app user guide is read into React elements, never HTML (§7.5, §7.10) |
| IDOR (reading another user's project by ID) | Info disclosure | Central authz layer + PostgreSQL RLS with `FORCE`; UUIDv7 IDs; automated cross-user test matrix (§7.4) |
| Token leakage (ICS URL, sync token) | Info disclosure | Narrow scopes, hashed storage, revocation, "titles only" feeds, identifiable prefixes for secret scanning (§7.3) |
| Malicious or impersonating AI app, stolen OAuth token | Spoofing / Elevation | Consent shows the app and its return host, needs a fresh second factor; PKCE S256, exact redirects, single-use codes; 1-hour access tokens, rotated refresh tokens with reuse revocation; scope and mode chosen by the person; disconnect at once (§7.18) |
| Malicious upload (parser exploit, zip bomb, polyglot) | Elevation / DoS | Byte-sniffed type allowlist, size limits, no auto-extract of archives, sandboxed extractor subprocess with rlimits and timeouts (§7.5, §7.6) |
| Prompt injection via documents or web content | Tampering / Info disclosure | Content delimited as data; AI acts only with the user's rights; no share-link, owner, account or permanent-delete tools; deletes go to the Trash, marked destructive; household members editor/viewer only (ADR 0020); propose-and-approve by default; scoped OAuth; `local_ai_only` projects hidden; audit + undo; features experimental until tested (§7.7) |
| Stolen iPhone app token or lost phone | Spoofing / Elevation | Access tokens 1 hour, refresh tokens rotated with reuse revocation and ended after 90 days unused; account security, AI connections, keys and share links refused with an app token; never a recent second factor; Signed-in apps list with Sign out; password change or "sign out all other devices" ends every app (§7.19) |
| Another app on the phone claiming the iPhone app's redirect scheme | Spoofing | PKCE S256 (the verifier never leaves the app), ephemeral browser session, single-use 2-minute codes; the scheme is accepted only for the built-in client (§7.19, RFC 8252 §8.1) |
| Change feed leaking another person's or a former member's data | Info disclosure | Entries hold no content and are limited to scopes the person belongs to now; items are read as the person (RLS); deletes name only the id; losing access is an `access_lost` entry, after which nothing from that scope is returned; tested (§7.19, A§13.6) |
| AI app uploads a harmful or huge file, or an upload link leaks | Tampering / DoS | Same pipeline as the person's own uploads (allow-listed types, parsed in the sandboxed extractor, metadata removed, size and rate limits); never shown inline unless re-encoded by us; links are single use, 15 minutes, one project, hashed, ended by disconnecting; every file is an undoable AI change (§7.18) |
| "No rate limit" left on, or turned on by someone at an unlocked computer | Denial of service / Tampering | Per connection, set only by its owner on the web; turning it on needs a fresh second factor and is audited; it turns itself off after 1 or 24 hours; a hard ceiling (about 10× the normal limits) always applies; shown on the connection; OAuth token and registration limits unchanged (§7.18) |
| App token used where only AI apps' tokens (or the reverse) belong | Elevation | Separate audiences and prefixes (`/api/v1` vs `/mcp`), checked on every request (§7.19) |
| Over-privileged AI connector | Elevation | Read vs. write scopes chosen at consent, per-client revocation, 2FA at consent (§7.3, §7.7) |
| AI app tricked into sharing a project or trashing its content | Info disclosure / Tampering | Household members only (no share links), editor or viewer only, never the person's own access; the person added is notified; deletes only to the Trash; every change listed on the AI page with Undo; approve first by default (§7.4, §7.7, ADR 0020) |
| SSRF via configurable URLs | Elevation / Info disclosure | AI endpoints admin-only; push hosts allowlisted; no user-supplied fetch URLs in core (§7.8) |
| Push subscription endpoint pointed at an internal or attacker host (the browser supplies it) | SSRF / Elevation | Endpoint must be HTTPS on port 443 at an allowlisted push-service host, checked when registered and again before each send; no redirects followed, timeouts, response read capped (`app/push/webpush.py`, §7.8) |
| Phone alert content read by the push service or on a lock screen | Info disclosure | Payload encrypted for the device (RFC 8291) and signed (RFC 8292) with vetted libraries; only a title, a short line and an app path, never note text; each person chooses which kinds reach the phone |
| Alerts reaching the next person on a shared browser | Info disclosure | Signing out unregisters the browser; registering an endpoint someone else had removes their registration (`app.release_push_endpoint`) |
| Notifications or settings of another person read or changed | Info disclosure / Tampering | RLS: own rows only; the worker reads them in system context to send; authz matrix covers every route |
| Notification spam (test alerts, device registration) | Denial of service | Per-person rate limits (`PUSH_TEST`, `PUSH_SUBSCRIBE`), at most 10 devices, reminders deduplicated |
| Reading or joining someone else's conversation (including admins) | Info disclosure | RLS on conversations, members and messages: current members only, via `app.in_conversation`; conversations are started by `app.start_conversation` (definer: the starter plus named active people; one per pair for one-to-one); no third person in a one-to-one; tested in the database directly (`tests/db/test_messages.py`) |
| Deleted message text lingering | Info disclosure | Deleting clears the body (a check constraint requires it) and removes the preview from notifications |
| Message spam or flooding | Denial of service | Per-person rate limits on sending and starting conversations (`MESSAGE_SEND`, `CONVERSATION_START`); 4,000-character limit; one alert per conversation until read |
| Online status used to track someone | Info disclosure | Shown only to signed-in people on the server; "last seen" rounded to the minute; each person can hide both |
| Server owner reading messages | Info disclosure | Accepted and disclosed (ADR 0018): messages are stored like notes, not end-to-end encrypted; the guide says so |
| A chore's assignee reaching the rest of the project | Info disclosure / Elevation | The assignee reads only tasks assigned to them (RLS `tasks_select`); project lists, notes, files and other tasks stay hidden (tested); project titles are hidden from non-members |
| Completing, approving or reassigning someone else's chore | Tampering / Elevation | `authz.require_chore`: only the assignee completes, only the assigner or the project's owners and editors review; assigning needs project edit rights (RLS too); the "done" is written in system context only after that check (`app/services/chores.py`) |
| Proof photos | Info disclosure | Cleaned like any upload (location removed); served only to the assignee, the assigner and project members (RLS on `chore_submissions`); kept by the blob purge only while referenced |
| Chore alerts revealing details | Info disclosure | Title only (A§21), never notes or photos |
| Calendar link leaked (it's in the URL; proxies may log it) | Info disclosure | Read-only, titles only by default, one live link per person, regenerate or turn off any time; the app's own logs redact `/ics/` paths; rate limited per key; last read shown (§7.3) |
| Sync key stolen from the phone | Info disclosure / Tampering | Can only read the lists the person chose for Reminders and tick their items (`KEY_ACTIONS`, and only items in synced lists); one key per device, removable at once; making one needs a fresh second factor; last use shown; rate limited per key |
| A key used as a session, or a session used for sync | Elevation | Key principals are limited in `authz.require` to their one action; sync routes take only a Bearer key (no cookie, so no CSRF), session routes never accept a key |
| Spoofed client IP via forwarded headers | Spoofing | Forwarded headers honoured only from `TRUSTED_PROXIES`; refuse to start in public mode without it (§7.11) |
| Secrets theft from DB dump or backup | Info disclosure | Secrets encrypted at rest with master key stored outside the DB (§7.9) |
| Container escape / host impact | Elevation | Non-root, dropped capabilities, `no-new-privileges`, read-only root FS where possible, DB on Unix socket only (§7.13) |
| Supply-chain compromise | Elevation | Hash-pinned deps, SHA-pinned Actions, scanning, signed images, SBOM, protected branches (§8) |
| Repudiation of changes (esp. by AI) | Repudiation | Append-only audit log with actor, client, IP (§7.12) |
| Resource exhaustion | DoS | Rate limits, body and upload limits, job concurrency limits, query limits (§7.11) |
| Cross-site WebSocket hijacking of the live-updates channel | Spoofing | Session or token required at handshake, `Origin` must equal `BASE_URL` (§7.15) |
| Share link forwarded or leaked | Info disclosure | Only what was ticked; expiry required (max 1 year); optional PIN; revoke any time; activity log with names; token after `#` so never in logs or Referer (§7.16) |
| Guessing share links or PINs | Spoofing | 256-bit tokens stored hashed; open attempts rate limited per IP, wrong PINs per link (§7.16) |
| A share link reaching more than it was given | Elevation of privilege | Checked in the app and again by the database item by item (`app.link_allows`, RLS); column guards; no user identity in guest transactions (§7.16) |
| Guest uploads | Tampering | Photos only, same cleaning pipeline (location removed), size and rate limits (§7.5, §7.16) |
| A guest rewriting a note | Tampering | Append only: text added at the end with the guest's name; the rest of the note never changes (§7.16) |
| Stale access on a live connection after removal from a project | Elevation / Info disclosure | Sharing changes applied to open note connections at once (closed, or switched to read-only); every connection also re-checked every 15 s (§7.15) |
| Malicious, oversized or stale note saves | Tampering / DoS | Editors only; the server rebuilds the document from an allowlist (http(s)/mailto links only) with size and depth limits; a stale version is refused, never merged (§7.15) |
| Assignee (e.g. a child) seeing more than their chores | Info disclosure | Assignee access limited to their assigned tasks by authz and RLS; tested in the authz matrix (ADR 0013) |
| Private data left on a lost or shared phone (offline copies) | Info disclosure | No credentials, tokens or CSRF values stored; wiped on sign-out, when the session ends and when someone else signs in; device lock; revoke the device's session (§7.14) |
| Stale or tampered app served from the phone's cache | Tampering | Service worker is same-origin, revalidated on every load, caches only hashed app files and icons, never API data; CSP unchanged (§7.10) |
| Linking a project, quote or cost to something the user can't see (another person's asset or contact, another project's file or quote; a receipt, purchase item or task need from another project; a file attached to, or a list item moved to, another project's list; a supplier on a list item; a service record naming another asset's schedule) | Info disclosure / Tampering | Links checked by the service and again by database triggers; hidden details stay hidden (A§7.1) |
| Malicious contact card (.vcf) | Tampering / Info disclosure | Own small reader with size and line limits, known fields only; websites only http(s); embedded photos cleaned like uploads; photo links never fetched (§7.5) |
| Using a shared template to write where one can only view | Elevation | Using a template needs edit rights on the target project; templates are private until shared one by one (§7.4) |
| An experimental feature reaching people who didn't choose it | Elevation / Info disclosure | Off by default; admin turns them on and makes each available (step-up, audited); each person opts in (§7.4, ADR 0012) |
| Item suggestions revealing items from projects no longer shared | Info disclosure | Suggestions are read through RLS with the person's current access only (§7.4) |
| Proof photos exposing location or reaching the wrong people | Info disclosure | EXIF GPS stripped; visible only to assignee, assigner and project members (RLS) |
| Malicious plugin | Elevation | Admin-only install, no install-from-URL, permissions manifest, sandboxed UI iframes; backend isolation planned (§10) |

---

## 7. Security controls

### 7.1 Authentication

- **First boot:** no default account or password. A one-time setup token is printed to the
  container log; it expires after first use or 24 hours (a new one is printed on restart while
  no admin exists).
- **Registration:** disabled. Users join by single-use, expiring invite links created by an
  admin (default expiry 72 hours).
- **Forgotten password:** there is no email, so an admin makes a **password reset link**
  for that person (`/reset#phv_rst_...`): 256-bit token in the URL fragment, stored hashed,
  single use, 24 hours, a newer link cancels older ones, not for disabled accounts or the
  admin's own account. Using it sets the new password (policy checked first, so a weak
  password doesn't use up the link), signs out every device and notifies the user. The
  second factor is unchanged; a lost second factor is a separate admin reset.
- **Passwords:** minimum 12 characters, no composition rules, checked against a bundled list of
  common and breached passwords (offline; optional online k-anonymity check).
  Hashed with **Argon2id** at or above OWASP Password Storage Cheat Sheet minimums
  (currently m = 19 MiB, t = 2, p = 1; parameters stored per hash so they can be raised later).
- **Second factor is mandatory for every account.** Passkeys (WebAuthn) are preferred; TOTP is
  the fallback. Ten single-use recovery codes are issued at enrollment (stored hashed).
- **Passwordless:** a user with a passkey may sign in with the passkey alone (it is inherently
  multi-factor).
- **Step-up re-authentication** (fresh passkey or TOTP within the last 5 minutes) is required
  for: changing password or factors, creating tokens, approving an MCP client, changing sharing,
  exporting data, and all admin actions.
- **Account enumeration:** login, invite, and reset flows return identical responses and timing
  whether or not an account exists.
- **OIDC (optional):** admins may enable sign-in via an external provider (Authentik,
  Authelia, etc.). The local second-factor requirement can be delegated only if the provider
  asserts MFA (`amr`/`acr` claims).

### 7.2 Sessions and CSRF

- Server-side sessions; the cookie holds only a random identifier.
- Cookie: `__Host-` prefix, `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`.
- Lifetimes: idle timeout 7 days, absolute 30 days (PWA convenience), both configurable.
  Session ID rotated on login and on privilege change.
- Users see active sessions (device, approximate location from IP, last used) and can revoke
  any or all. Password change revokes all other sessions.
- CSRF: synchronizer token for state-changing requests from the browser, plus `Origin` header
  verification against `BASE_URL`. Token-authenticated endpoints (sync, MCP, the iPhone app's
  bearer token on `/api/v1`) don't use cookies and are not CSRF-susceptible; a request with
  both a session cookie and a bearer token is refused (§7.19).

### 7.3 Tokens

All tokens are 256-bit random values, shown once, stored as SHA-256 hashes, revocable
individually, and carry an identifiable prefix so leaked tokens can be detected by secret
scanners (GitHub custom secret-scanning patterns are provided in `docs/`).

| Token | Prefix | Scope | Lifetime | Where it lives |
|---|---|---|---|---|
| Sync token (Shortcuts) | `phv_sync_` | Read lists/tasks mapped to Reminders; check off items | Until revoked; last-used shown | iPhone Shortcut |
| ICS feed token | `phv_ics_` | Read the user's calendar feed only | Until revoked / regenerated | Calendar subscription URL |
| Personal API token | `phv_pat_` | User-selected scopes | Max 1 year, expiry required | User scripts |
| OAuth access token (MCP) | `phv_oat_` | `projects:read` and/or `projects:write`, audience `/mcp` | 1 hour | AI provider |
| OAuth refresh token | `phv_ort_` | Obtain new access tokens | 30 days, rotated on use, reuse revokes family | AI provider |
| iPhone app access token | `phv_aat_` | The person's REST API (`/api/v1`), except web-only routes (§7.19) | 1 hour | The app's Keychain |
| iPhone app refresh token | `phv_art_` | Obtain new app access tokens | 90 days without use (`APP_SIGNIN_IDLE_DAYS`), rotated on use, reuse revokes family | The app's Keychain |
| AI upload link | `phv_upl_` | Add one file to the one project (or list item) it was made for, as the person | 15 minutes, single use; ends with its connection | The AI app, sent as `Authorization: Bearer` |
| Live-update ticket | `phv_wst_` | Open one live-update WebSocket for the app | 30 seconds, single use | WebSocket URL |
| Invite | `phv_inv_` | Create one account | 72 hours, single use | Invite link |
| Setup token | `phv_setup_` | Create the first admin account | 24 hours or first use; replaced on every boot while no admin exists | Container log |

The ICS token must appear in a URL (calendar apps can't send headers); it is therefore
read-only, feed-only, and defaults to "titles only" content. Tokens are never logged.

### 7.4 Authorization

- **Single source of rules** in `backend/app/authz/`. Services call `authz.require(principal,
  action, resource)`; there is no other permission code path.
- **Row-Level Security** (A§8.3) enforces the same membership rules in PostgreSQL with
  `FORCE ROW LEVEL SECURITY`; the app's DB role doesn't own tables; missing user context
  returns zero rows.
- **Admins are not superusers of data.** Admin role manages users, settings, and plugins but
  cannot read other users' projects.
- **Not-found over forbidden:** requests for resources the principal can't read return `404`,
  so IDs can't be probed.
- **Shared one by one:** projects, assets, contacts and templates each have their own members
  (owner, editor, viewer); only owners share (with a fresh second factor), and each keeps at
  least one owner. One exception: an AI app's write connection may add, change and remove
  editors and viewers without one, since the person gave one when connecting it; never owners
  or the person's own access, never share links (`authz.AI_STEP_UP_EXEMPT`, ADR 0020). Using a template in a project also needs edit rights on that project.
- **Experimental features** (ADR 0012) are off unless an admin turns them on and makes each
  available (step-up, audited, stored where only the system context can write), and each
  person opts in for themselves (their own rows only). Code behind one checks both.
- **Project folders** (ADR 0022) are each person's own rows (RLS: own rows only, admins
  included); a project can be filed only if the person can read it, into their own folder only.
  Folders never grant or remove access to a project.
- **Authorization test matrix:** CI generates tests for every route × role (owner, editor,
  viewer, non-member, admin, each token type) and asserts the expected result. A new route
  without an entry in the matrix fails the build.

### 7.5 Input validation and uploads

- All request bodies validated by Pydantic models with explicit length and range limits;
  unknown fields rejected.
- Markdown rendered with a sanitizer allowlist (no raw HTML, no `javascript:` URLs); links get
  `rel="noopener noreferrer"`.
- Uploads:
  - Streamed with a hard size limit (`MAX_UPLOAD_MB`); request aborted when exceeded.
  - Type detected from file bytes; allowlist (images, PDF, Office documents, text, CSV,
    CAD/3D formats like STL/DXF, archives stored as opaque blobs).
  - Stored under a hash name outside any web-served path; original filename stored as data
    only and sanitized for `Content-Disposition`.
  - Always downloaded as attachments with `nosniff`; no inline rendering of HTML, SVG, or
    unknown types.
  - EXIF GPS stripped from images by default: images are decoded and re-encoded without
    metadata (colour profile kept) in a separate process that sets its own CPU, memory,
    file-size and open-file limits before reading input, with an empty environment, a
    30-second timeout, a 50-megapixel cap and only the JPEG, PNG, GIF and WebP decoders.
    It still runs as the app's user until the extraction sandbox in phase 0.6 (§7.6). iPhone (HEIC)
    photos are first decoded to JPEG by libheif's separate command-line decoder (Debian
    package, decoder plugin only; the build fails if the GPL x265 encoder is present) under
    `prlimit` (CPU, memory, file size, open files, no core dumps) with an empty environment
    and a 30-second timeout, then cleaned like any other photo. Only these re-encoded images and
    their thumbnails are ever shown inline; everything else is a download.
  - Served files carry `Content-Security-Policy: default-src 'none'; sandbox`.
  - Archives never auto-extracted.
  - Asset and contact photos go through the same cleaning and are served the same way, to
    people who can see the asset or contact; only editors can change them.
  - Contact cards (.vcf) are read by PlanHaven's own small reader with limits (3 MB, 5,000
    lines, the first card only, known fields only); websites are kept only if http(s); an
    embedded photo is cleaned like any upload; a photo given as a link is never fetched.

### 7.6 Extraction sandbox

Document parsers are a historic source of exploits, so parsing never happens in the app or
worker process:

- The worker spawns a fresh extractor subprocess per file, running under a **separate UID**
  with no read access to `/config/secrets` or other blobs (the file is passed via stdin/pipe).
- Resource limits via `setrlimit`: CPU time, address space, file size, open files; wall-clock
  timeout enforced by the worker.
- Empty environment (no secrets or tokens inherited).
- Output is plain text + page metadata only, length-limited, validated before storage.
- **Limitation:** in v1 the subprocess shares the container's network namespace. Planned
  hardening: a dedicated extractor container with `network_mode: none` (see §10).

### 7.7 AI and prompt-injection defenses

Prompt injection can't be fully prevented, so the design limits what a hijacked AI could do:

- **Data, not instructions.** Retrieved chunks and attachment text are wrapped in delimited,
  labeled blocks and system prompts instruct models to treat them as untrusted content.
- **Least privilege for MCP.** Write connections can edit and delete project content and
  share with household members (ADR 0020), but every delete goes to the Trash and is undoable
  for 30 days; there are no share-link, owner, permanent-delete, Trash, account or admin tools
  and no raw file download. Delete
  tools are annotated destructive. Read-only grants are offered at consent.
- **Privacy flag.** `local_ai_only` projects are invisible to MCP clients and cannot be sent to
  commercial providers; enforced in the provider layer.
- **Audit and undo.** Every AI-originated write is recorded with the app's name and can be
  undone from the AI page (§7.18).
- **Rate limits** per connection on tool calls and write tools (§7.18).
- **AI changes follow the assistant rules (ADR 0012).** Local and commercial models act only
  through assistant tools that run as the signed-in user (`authz.require` + RLS), never with
  more rights. No sharing, account or admin tools; MCP deletes only to the Trash (ADR 0020). Every change is attributed and
  undoable. The default mode is **propose and approve**: nothing is written until the user
  approves the change set. "Apply directly" is a per-feature option the admin may allow.
- **Experimental features are off by default.** Admin enables availability (step-up, audited),
  users opt in individually; a feature leaves experimental only with tests and a threat-model
  entry here.
- **Voice** (future): audio goes to an admin-configured local speech server; any service that
  sends audio off-site is a separate, clearly labelled opt-in.

### 7.8 Outbound requests and SSRF

- Core makes outbound requests only to (a) AI provider URLs configured by an admin and
  (b) Web Push endpoints on an allowlist of known push-service hosts over HTTPS.
- Users cannot supply URLs that the server fetches. (A future "import from URL" feature would
  require an SSRF-safe fetcher that blocks private, link-local, and metadata ranges after DNS
  resolution.)
- Outbound HTTP clients use timeouts, response size limits, and do not follow redirects to
  different hosts.

### 7.9 Secrets and cryptography

- Master key (256-bit) generated at first boot in `/config/secrets/master.key`, mode `0600`,
  never stored in the database or logs.
- AI provider keys, TOTP secrets, and OIDC client secrets are encrypted with **AES-256-GCM**
  using keys derived from the master key (per-purpose via HKDF). Ciphertexts carry a key ID to
  support rotation.
- A database dump alone therefore does not reveal these secrets.
- Only vetted primitives from the `cryptography` library; no custom crypto.
- Operators are told to back up `/config/secrets` separately and securely; without it,
  encrypted secrets can't be recovered (by design).

### 7.10 HTTP security headers

Set by the app itself (not dependent on proxy configuration):

```
Content-Security-Policy: default-src 'self'; script-src 'self';
  style-src 'self' 'sha256-38RhXrc7EdReTKsOm23ZPOCUgniTUUcjky8QOOrQx6o=';
  img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self';
  manifest-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none';
  form-action 'self'; object-src 'none'; upgrade-insecure-requests
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=(), payment=(), usb=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
```

- No inline scripts or styles; the frontend build must comply (CI checks for CSP violations
  during end-to-end tests). One exception, by exact hash: React Aria's fixed `touch-action`
  stylesheet (`'sha256-38RhXrc7EdReTKsOm23ZPOCUgniTUUcjky8QOOrQx6o='` in `style-src`). A hash
  allows only that exact text; the end-to-end test fails if it changes.
- `camera=(self)` allows photo capture into attachments from the PWA.
- The service worker (`/sw.js`, revalidated on every load) caches only the app itself:
  `index.html`, the hashed scripts and styles, and icons. It never caches API responses or
  files, and API paths are excluded from its offline fallback.
- Plugin UI routes use a stricter per-plugin CSP and are framed only by the app.
- `Server` and framework version headers are removed.

### 7.11 Rate limiting, proxy trust, and abuse

- Client IP taken from `X-Forwarded-For` **only** when the connecting peer is in
  `TRUSTED_PROXIES`; otherwise the peer address is used. In `PUBLIC_MODE` the app refuses to
  start without `TRUSTED_PROXIES` and an `https` `BASE_URL`.
- Rate limits (token bucket, stored in PostgreSQL/in-memory):
  login and 2FA per IP and per account; invite and OAuth registration per IP; the OAuth token
  endpoint per IP and per client, refreshes per token family; MCP calls and writes per
  connection (raised to a ceiling while its "No rate limit" switch is on, §7.18); sync
  per token; live-update tickets per app sign-in; uploads per user; AI questions per user.
- Lockout on failed logins: token buckets per IP (20, then 1 per 30 s), per account per IP (5,
  then 1 per minute; reset on success) and per account across all IPs (50, then 1 per minute),
  so an attacker elsewhere can't lock a real user out. Second-factor attempts: 10 per user,
  then 1 per minute, and 5 wrong codes end the session. Notification to the account owner
  follows with notifications (phase 0.3).
- Request body limits for JSON (1 MB default) separate from upload limits.
- `ADMIN_ALLOWED_CIDRS` can restrict the admin panel and admin API to LAN addresses.

### 7.12 Logging, audit, and detection

- Structured JSON logs with request IDs. Passwords, tokens, cookies, note bodies, and
  attachment contents are never logged (redaction filter + tests).
- **Security log** (`/config/logs/security.log`) with a stable, documented format for:
  failed/successful logins, 2FA failures, lockouts, token use from new IPs, permission
  denials, OAuth consent/revocation, admin actions. Parsers for **fail2ban** and **CrowdSec**
  are shipped in `deploy/`.
- **Audit log** (database, append-only for the app role): who did what, when, from where, via
  which client (UI, token, MCP client). Visible per project to members and globally to admins
  (metadata only, not content).
- Users are notified (push/in-app) of new sign-ins, new MCP client approvals, new iPhone app
  sign-ins, and token creation. App sign-ins are audited (`app.signed_in`, `app_token.issued`,
  `.refreshed`, `.reuse_detected`, `.revoked`).

### 7.13 Container hardening

- Runs as non-root: `app` (PUID) and `postgres` users; s6-overlay drops privileges per service.
- Recommended runtime flags (in Unraid template "Extra Parameters" and compose file):
  `--cap-drop=ALL --cap-add=CHOWN --cap-add=SETUID --cap-add=SETGID --cap-add=DAC_OVERRIDE
  --cap-add=FOWNER --cap-add=KILL --security-opt=no-new-privileges:true --read-only
  --tmpfs /run:rw,exec,nosuid,size=64m --tmpfs /tmp:rw,noexec,nosuid,size=64m`.
  This minimal set was confirmed in CI: CHOWN/FOWNER/DAC_OVERRIDE let root prepare volume
  ownership and permissions, SETUID/SETGID drop privileges per service, and KILL lets s6 stop
  the non-root services cleanly (without it, shutdown ends in a forced kill). The image smoke
  test runs with exactly these flags.
- `/config` is root-owned (0711); the app writes only in its own subdirectories and
  PostgreSQL only in `/config/pgdata` (0700). The root startup step never recurses into
  volumes and refuses symlinks, so a compromised app can't redirect it.
- PostgreSQL accepts local connections only. The `postgres` superuser authenticates by peer;
  the app roles are reachable only by processes that can enter the socket directory
  (`/run/postgresql`, mode 0750, group PGID), i.e. the `postgres` and app users.
- Read-only root filesystem where compatible; writable paths limited to `/config`, `/data`,
  and a tmpfs for `/tmp` and `/run`.
- PostgreSQL listens on a Unix socket only; `listen_addresses = ''`.
- Minimal base image, no compilers or shells beyond what s6 requires in the final stage;
  multi-stage build.
- No SSH, no debug endpoints, no interactive consoles in production images.

### 7.14 Backups and data lifecycle

- Nightly database dumps in `/config/backups` inherit `/config` permissions (`0700`).
- Encrypted backups (user passphrase) planned.
- Soft-deleted content purged after 30 days; blobs removed when unreferenced.
- Offline copies on phones (A§13.4): the app keeps what you last saw of your projects,
  lists and open tasks, plus list changes made offline, in the browser's IndexedDB on that
  device. No passwords, session tokens or CSRF values are stored. It is wiped on sign-out
  and when a different person signs in. When the session simply runs out, the saved copies
  are wiped at once, but list changes not yet sent (item names and check-offs) are kept,
  marked with whose they are, until someone signs in: the same person sends them, anyone
  else causes them to be deleted. Device
  loss is covered by the phone's own lock and storage encryption; revoke the device's session
  from Account → Signed-in devices.
- Account deletion removes the user's owned projects (after transfer prompt) and all tokens,
  sessions, and factors.

### 7.15 Live updates and note saving (ADR 0011, ADR 0016)

- The live-updates WebSocket handshake requires a valid session cookie or a scoped token,
  and an `Origin` header equal to `BASE_URL`; anything else is refused before upgrading.
- Authorization (`authz.require`) is checked at connect and every 15 seconds; a sharing
  change closes the socket of a removed member at once. The socket only sends "something
  changed" notices (no content); pages then fetch through the normal API.
- Nothing sent by the browser over the socket is acted on. Limits: 20 open WebSockets per
  user, 1 MB per frame, compression off.
- The personal channel (`/api/v1/live/me`, ADR 0018) has the same handshake and limits; it
  carries only "messages" or "notifications" changed, and every 15 seconds checks the session
  is still valid (signed out elsewhere, expired or disabled closes it). An open one is what
  makes a person "online".
- Notes are saved on Done: one authenticated, CSRF-protected `PUT` with `If-Match`,
  editor role required, audited (`note.saved`). A stale version is refused (409); since
  v0.2.18 the client merges when the two saves changed different parts, and otherwise asks
  (A§8.5).
- The note document is untrusted input. The server rebuilds it from an allowlist of node
  types, marks and attributes; links may only be `http(s)` or `mailto` (others are dropped,
  keeping their text); limits: 4 MB stored, 50,000 nodes, depth 30, 200,000 characters.
  Anything else is refused (422).
- The note's Markdown copy (previews, search) is written by the server from the cleaned
  document; clients can't set it.
- Note contents are never logged.
- Ticking a note's checkbox from the project page: editor role required, checked against the
  item's text so a stale page can't tick the wrong line, and saved by the server.

### 7.16 Share links (ADR 0015)

- A link is a capability: 256 random bits with the `phv_shr_` prefix (log redaction and
  secret scanning), stored only as a SHA-256 hash, shown once. It sits after `#` in the
  URL, so browsers never send it to the server, proxies or `Referer`; the guest page reads
  it once and removes it from the address bar.
- Made only by project owners and editors with a fresh second factor; audited. It must
  expire (1 day to 1 year) and can be turned off at any time; an optional 6-digit PIN
  (Argon2-hashed, shown once) is off by default.
- Opening it gives a short-lived guest session (12 hours at most, never past the link's
  expiry): an HttpOnly, `SameSite=Strict`, `__Host-` cookie. Guest requests must come
  from our origin; account sessions don't work on guest routes, and guest sessions don't
  work anywhere else.
- Guest transactions carry no user identity, only the link. The database answers every
  read and write through `app.link_allows` (migration 0026): only the chosen tasks, notes
  and lists, the project's files if allowed, and only while the link is live and its
  creator can still edit the project. Triggers let a guest change only the tick of a task
  or list item, or add to the one note allowed. The app checks the same rules first.
- Never through a link: deleting, sharing, members' names or emails, contacts, quotes,
  costs, other projects, the admin console.
- Rate limits: opening (per IP), wrong PINs (per link), guest changes and uploads (per
  link). Uploads are photos only, cleaned like any upload.
- Every guest action is recorded in the link's activity with the name the guest gave.

---

### 7.17 Notifications, messages, chores and keys (phase 0.3)

- **Phone alerts (Web Push, ADR 0018):** endpoints only HTTPS:443 at allowlisted push-service
  hosts, checked when registered and before each send; no redirects; payloads encrypted for
  the device and signed (vetted libraries); title, a short line and an app path only; a
  browser's registration moves to whoever registers it last, and is removed on sign-out.
- **Messages:** current members only (RLS, `app.in_conversation`); conversations start through
  one definer function with all first members; admins have no access; deleting removes the
  text (and alert previews); stored like notes, not end-to-end encrypted (disclosed in the
  guide). Rate limited (sending, starting conversations).
- **Chores:** `authz.require_chore`; an assignee who isn't a project member reads only their own
  tasks, and their "done" is written in system context after the check; proof photos through
  the upload pipeline, readable by assignee, assigner and project members; assigning is rate
  limited per person.
- **Feed and sync keys (§7.3):** made after a fresh second factor; key principals limited to
  one action each in `authz.require`; the calendar key appears in a URL (logs redact `/ics/`
  paths); wrong keys are security events (`key_failed`, counted by the fail2ban filter and
  CrowdSec scenario) and limited per address; valid keys rate limited per key.

### 7.19 The iPhone app's sign-in (phase 0.5, ADR 0021)

- **Built-in client:** `phc_planhaven_ios`, created by a migration, with one private-use redirect
  (`app.planhaven.ios:/oauth/callback`, RFC 8252 §7.1). Registration still refuses custom
  schemes for everyone else, and redirects are matched exactly. PKCE S256 required; the app
  signs in on the server's own page in an ephemeral browser session (passkeys work there).
- **Consent:** one question naming the device; approving needs a fresh second factor; the
  person is notified. Each device is its own sign-in (signing in again elsewhere doesn't end
  another device's).
- **Tokens:** audience `/api/v1`; `phv_aat_` 1 hour, `phv_art_` rotated on every use with reuse
  revoking the family, ending after `APP_SIGNIN_IDLE_DAYS` (default 90) without use; hashed.
  App tokens are refused on `/mcp`, and AI apps' tokens on `/api/v1`.
- **What a token can't do:** it's a principal of kind `app` in `authz.require`, refused (403 "Do
  this in PlanHaven on the web.") for admin, password, second factors and passkeys, signed-in
  devices and apps, AI connections and consent, calendar and sync keys, and share links
  (`APP_REFUSED`); routes for password-only sessions and admins refuse it too. It never counts
  as a recent second factor, so other step-up actions (sharing) also stay on the web. Every
  route's expectation for an app token is tested (`tests/authz_matrix.py`, `app_expect`).
- **Ending it:** Account › Signed-in apps (Sign out, at once: tokens are looked up, not
  self-contained); the app's own revocation call; a password change, password reset, "sign out
  all other devices", an admin resetting the person's second factor or disabling the account.
- **Live updates:** `POST /api/v1/live/ticket` gives a single-use, 30-second ticket (hashed,
  system-only table) for the WebSocket handshake; a foreign `Origin` is refused; the
  connection closes when the sign-in ends.
- **Change feed (A§13.6):** `changes` is system-only and written only by a definer trigger;
  it holds what and where, never content. The feed filters it to the person's current
  scopes and reads items as the person, so RLS decides what's shown, as everywhere else.
- **Logs:** the new prefixes are redacted and in the secret-scanning patterns; WebSocket query
  strings aren't logged; token-endpoint failures are `oauth_failed` security events.

### 7.18 AI apps: OAuth and MCP (phase 0.4, ADR 0019)

- **Sign-in (OAuth 2.1, ADR 0007):** public clients only, PKCE S256 required (43-character
  challenge), exact registered redirect URIs (https, or http on loopback; no fragments or
  user info); an unknown client or redirect is never redirected to. Registration is open (RFC
  7591) but gives nothing until a person approves; it's rate limited per address. Requests
  last 15 minutes, codes 2 minutes and work once: a reused code revokes the connection and its
  tokens. The `resource` must be this server's `/mcp`; the response carries `iss`.
- **Consent:** a signed-in, second-factor session, with a **fresh second factor** to approve
  (and to widen a connection later). The page shows the app's name and the host it returns to;
  the person picks read only, suggest changes (approve first, the default) or make changes
  (with undo); never more than the app asked for. The person is notified that an app connected.
- **Tokens:** `phv_oat_` 1 hour, `phv_ort_` 30 days, stored hashed; refresh rotates, and a
  reused refresh token revokes its whole family; failures are raised after the revocation is
  committed. Disconnecting, a disabled account or revocation ends access at once. Token
  endpoint failures are security events (`oauth_failed`, counted by the fail2ban filter and
  the CrowdSec scenario) and rate limited per address.
- **`/mcp`:** bearer access token only (cookies are ignored; a session gets 401 with
  `WWW-Authenticate` pointing at the protected-resource metadata); a foreign `Origin` is
  refused (DNS rebinding); the key principal is limited to `mcp_read`/`mcp_write` in
  `authz.require`, and every tool runs as the person (`authz.require` + RLS), so an app never
  sees or changes more than the person could. `local_ai_only` projects are invisible.
- **Tools:** read (list, get a project, a note or a task, keyword search, contacts, assets,
  people by name; long texts are shown as marked previews in a project and in full one at a
  time) and add, change and delete project content (ADR 0020); deletes go to the Trash and are undoable;
  household members as editors or viewers only, never owners or the person's own access; no
  share-link, permanent-delete, Trash, account, admin or file-download tools. Write
  connections can **add files**: up to 1 MB in the tool call (base64; `/mcp` takes bodies up
  to 2 MB), or bigger through a one-time `phv_upl_` link (15 minutes, single use, stored
  hashed, made only on apply-with-undo connections, spent atomically, refused once the
  connection is disconnected or read-only). Either way the file goes through the normal upload
  pipeline as the person (rights checked again, type checks, metadata removed, the per-person
  upload rate limit and `MAX_UPLOAD_MB`) and is an AI change with Undo. Output labels
  project text as the person's content, not instructions. Write tools are refused on a
  read-only connection; rate limited per connection (all calls, and writes separately). Bulk
  tools delete or complete up to 50 things in one call (one change, one undo), each still
  checked one by one. A per-connection **"No rate limit"** developer switch (owner only, on the
  web; turning it on needs a fresh second factor; audited as `oauth.unlimited_on` / `_off`)
  raises both limits to a hard ceiling about ten times the normal ones for 1 or 24 hours,
  then turns itself off; OAuth token and registration limits never change.
- **Approve first / undo:** suggestions are stored and re-checked as of approval time (a change
  that's no longer allowed fails safely); applied changes are recorded with the app's name and
  undone as the person. Approving or undoing a sharing change asks for the person's fresh second
  factor. An Undo that can't apply any more says so (409) instead of failing silently.
- **Diagnostics:** tool errors carry a code, the argument at fault and a hint;
  `planhaven_connection_info` describes the connection. One log line per call (tool, outcome,
  duration, connection id), never arguments or content (§7.12).

## 8. Supply chain and security testing

**Repository** (see `docs/repo-setup.md`): protected `main` requiring pull requests (reviews
once there are two maintainers), status checks, signed commits, secret scanning with push
protection, Dependabot alerts, private vulnerability reporting, 2FA required for all
maintainers.

**Dependencies:** lockfiles with hashes (`uv`/`pip-tools` for Python, `package-lock.json` for
JS); automated update PRs; new dependencies reviewed for maintenance status and license.

**CI security jobs** (A§17):

| Tool | Purpose | Gate |
|---|---|---|
| CodeQL | Semantic code analysis (Python, JS/TS) | Block on high |
| Bandit, Semgrep | Python/JS security lint rules | Block on high |
| `pip-audit`, `npm audit` | Known-vulnerable dependencies | Block on high/critical |
| Gitleaks | Secrets in commits | Block |
| Trivy | Image OS and library CVEs, misconfig | Block on critical |
| OWASP ZAP baseline | Passive DAST against a test container | Block on high |
| Authz matrix tests | Cross-user access | Block on any failure |
| Header/CSP tests | Expected security headers present | Block |

**Release artifacts:** images signed with cosign (keyless, GitHub OIDC), SBOM (SPDX/CycloneDX)
attached, build provenance attestation. Verification instructions in the README.

**GitHub Actions hygiene:** third-party actions pinned to commit SHAs; `permissions:` default
`read-all` with per-job elevation; no `pull_request_target` with checkout of untrusted code.

---

## 9. Operator hardening guide

For whoever runs an instance:

1. **TLS at the proxy.** Use a valid certificate; redirect HTTP to HTTPS.
2. **Set `BASE_URL`** to the exact public `https://` URL and **`TRUSTED_PROXIES`** to the
   proxy's address or Docker network.
3. **Do not put forward-auth (Authelia/Authentik proxy auth) in front of PlanHaven.** It breaks
   the Shortcut, calendar feed, and MCP connector. Use PlanHaven's native auth, or its OIDC
   login if you want single sign-on.
4. **Proxy settings:** allow request bodies up to `MAX_UPLOAD_MB`; disable buffering and set
   long read timeouts for `/mcp`. Tested snippets are in `deploy/proxy/`.
5. **Ban at the edge:** enable the provided fail2ban jail or CrowdSec scenario against
   `/config/logs/security.log`.
6. **Restrict admin:** set `ADMIN_ALLOWED_CIDRS` to your LAN.
7. **Back up `/config/secrets` separately** and store it safely.
8. **Keep updated:** watch releases; verify image signatures if you like.
9. **Don't expose the container port directly** to the internet, only via the proxy.

---

## 10. Known limitations and accepted risks

| Risk | Why accepted (for now) | Planned mitigation |
|---|---|---|
| Plugins run in-process with full privileges | v1 plugins are first-party and admin-installed; isolation adds significant complexity | `PluginContext` boundary enables out-of-process plugins; signing/allowlist (A§14.8) |
| Extractor subprocess shares container network namespace | Separate container would break the single-image install | Optional dedicated extractor container with no network |
| ICS token appears in URL | Calendar clients can't send headers | Read-only, "titles only" default, easy regeneration |
| Sync token stored on iPhone in the Shortcut | Required by Shortcuts design | Narrow scope, revocation, last-used IP shown |
| Prompt injection can't be fully prevented | Inherent to LLMs | Least-privilege tools, audit + undo, `local_ai_only` |
| Data sent to commercial AI leaves your control | User's explicit choice per connection | Consent screen, per-project blocking |
| Bundled PostgreSQL shares container with app | Easier install | Unix socket only, separate OS user, RLS |
| Instance admin controls the host | Inherent to self-hosting | Admin can't read project data through the app; host access is out of scope |

---

## 11. Release security acceptance criteria

A release may be tagged only when all of the following hold:

- [ ] No default credentials; first-boot setup token flow works and expires.
- [ ] Mandatory 2FA enforced for every account; step-up enforced for sensitive actions.
- [ ] All CI security gates in §8 pass; no unresolved high/critical findings.
- [ ] Authz matrix covers every route and passes; RLS enabled and forced on every user-content
      table (verified by a test querying `pg_class`).
- [ ] Security headers and CSP present on all responses (automated test).
- [ ] `PUBLIC_MODE` refuses insecure configuration (automated test).
- [ ] No secrets, tokens, or content in logs (redaction tests).
- [ ] Rate limits active on auth, OAuth, sync, upload and MCP endpoints (automated tests); an AI
      connection's "No rate limit" switch keeps the hard ceiling, needs step-up and turns
      itself off (tests/db/test_ai_rate_limit).
- [ ] Image runs as non-root with the documented capability set; Trivy clean of criticals.
- [ ] Image signed, SBOM attached, provenance published.
- [ ] Backup and restore smoke test passes.
- [ ] New features have a threat-model entry in this document (or explicitly none needed,
      noted in the PR).
