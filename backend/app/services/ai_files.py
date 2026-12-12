"""AI apps adding files (maintainer, 2026-12-11): small files (up to 1 MB) sent in the tool call
itself, bigger ones through a one-time upload link (15 minutes, works once). Either way the file
goes through the normal upload pipeline (type checks, cleaning, the person's upload limit) as
the person, and is recorded as an AI change they can undo.

The tools need the file store, which only the web layer has: it's handed in for the request
with `using()`."""

import base64
import binascii
import contextlib
import uuid
from collections.abc import AsyncIterator, Iterator
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.auth import tokens
from app.db import oauth as store
from app.db.database import Database
from app.services import attachments as attachment_service
from app.services.ai_base import ToolError
from app.services.auth import CurrentSession

INLINE_MAX_BYTES = 1024 * 1024
LINK_PREFIX = "phv_upl_"
LINK_MINUTES = 15


@dataclass(frozen=True, slots=True)
class FileStore:
    blobs: Any
    max_bytes: int  # the server's upload limit (MAX_UPLOAD_MB)
    base_url: str  # where upload links point


_STORE: ContextVar[FileStore | None] = ContextVar("ai_file_store", default=None)


@contextlib.contextmanager
def using(blobs: Any, max_bytes: int, base_url: str) -> Iterator[None]:
    token = _STORE.set(FileStore(blobs, max_bytes, base_url.rstrip("/")))
    try:
        yield
    finally:
        _STORE.reset(token)


def _store() -> FileStore:
    found = _STORE.get()
    if found is None:
        raise ToolError("Files can't be added from here.", code="not_allowed")
    return found


def base_url() -> str:
    return _store().base_url


def decode(data: Any) -> bytes:
    """The base64 content of an inline file, at most INLINE_MAX_BYTES."""
    if not isinstance(data, str) or not data:
        raise ToolError("'content_base64' is the file's bytes in base64.", field="content_base64")
    if len(data) > (INLINE_MAX_BYTES * 4) // 3 + 8:
        raise ToolError("Files over 1 MB go through planhaven_upload_link.", field="content_base64")
    try:
        raw = base64.b64decode(data, validate=True)
    except binascii.Error, ValueError:
        raise ToolError("'content_base64' isn't valid base64.", field="content_base64") from None
    if not raw:
        raise ToolError("The file is empty.", field="content_base64")
    if len(raw) > INLINE_MAX_BYTES:
        raise ToolError("Files over 1 MB go through planhaven_upload_link.", field="content_base64")
    return raw


async def _once(data: bytes) -> AsyncIterator[bytes]:
    yield data


async def add(
    db: Database,
    session: CurrentSession,
    project_id: uuid.UUID,
    *,
    filename: str,
    chunks: AsyncIterator[bytes],
    max_bytes: int | None = None,
    list_item_id: uuid.UUID | None = None,
) -> Any:
    """Add a file as the person (attachments.upload checks their rights and the file)."""
    files = _store()
    try:
        return await attachment_service.upload(
            db,
            files.blobs,
            session,
            project_id,
            filename=filename,
            keep_metadata=False,
            chunks=chunks,
            max_bytes=min(max_bytes or files.max_bytes, files.max_bytes),
            ip=None,
            list_item_id=list_item_id,
        )
    except attachment_service.UploadTooLargeError:
        raise ToolError("The file is larger than the upload limit.", code="too_large") from None
    except attachment_service.UnsupportedFileError as exc:
        raise ToolError(str(exc), code="unsupported_file") from None


async def add_inline(
    db: Database,
    session: CurrentSession,
    project_id: uuid.UUID,
    *,
    filename: str,
    data: bytes,
    list_item_id: uuid.UUID | None,
) -> Any:
    return await add(
        db,
        session,
        project_id,
        filename=filename,
        chunks=_once(data),
        max_bytes=INLINE_MAX_BYTES,
        list_item_id=list_item_id,
    )


async def new_link(
    db: Database,
    session: CurrentSession,
    grant_id: uuid.UUID,
    project_id: uuid.UUID,
    *,
    filename: str,
    list_item_id: uuid.UUID | None,
) -> tuple[str, datetime]:
    """A one-time link's token and when it expires. The caller has checked the person may add
    files to the project (and that the item is in it)."""
    token = tokens.new_token(LINK_PREFIX)
    expires = datetime.now(UTC) + timedelta(minutes=LINK_MINUTES)
    async with db.system_transaction() as conn:
        await store.add_upload_link(
            conn,
            token_hash=tokens.token_hash(token),
            user_id=session.user.id,
            grant_id=grant_id,
            project_id=project_id,
            list_item_id=list_item_id,
            filename=filename,
            expires_at=expires,
        )
    return token, expires


async def use_link(db: Database, token: str) -> store.UploadLinkRow | None:
    """Spend a link (once). None for an unknown, used or expired one, or a connection that has
    been disconnected or made read-only."""
    if not token.startswith(LINK_PREFIX) or len(token) > 120:
        return None
    async with db.system_transaction() as conn:
        return await store.use_upload_link(conn, tokens.token_hash(token))
