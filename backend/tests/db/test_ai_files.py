"""AI apps adding files (maintainer, 2026-12-11): up to 1 MB in the tool call, bigger through a
one-time upload link (15 minutes, works once). Files go through the normal pipeline as the
person, show on the AI page and can be undone."""

import base64
from typing import Any

import pytest

from app.services import ai_files
from tests.db import team as setup
from tests.db.team import U
from tests.db.test_ai import _connect
from tests.db.test_ai_edits import _err, _ok, _project, _undo
from tests.test_files import jpeg_with_gps

pytestmark = pytest.mark.db

team = setup.team  # owner, viewer, stranger, project, note

type Team = tuple[U, U, U, str, str]


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _files(u: U, token: str, pid: str) -> list[tuple[str, str]]:
    return [(f["name"], f["kind"]) for f in _project(u, token, pid)["files"]]


def _put(u: U, upload: dict[str, Any], data: bytes, **headers: str) -> Any:
    u.client.cookies.clear()
    path = upload["url"].split("://", 1)[1].split("/", 1)[1]
    return u.client.put(
        "/" + path,
        content=data,
        headers={**upload["headers"], "content-type": "application/octet-stream", **headers},
    )


def test_add_a_small_file_and_undo(team: Team) -> None:
    owner, _, stranger, pid, _ = team
    t = _connect(owner, mode="apply")["access_token"]
    r = _ok(
        owner, t, "planhaven_add_file", project_id=pid, filename="deck.png",
        content_base64=_b64(jpeg_with_gps()),
    )  # fmt: skip
    assert r["status"] == "done"
    assert r["kind"] == "image"
    assert r["filename"] == "deck.jpg", "renamed to what it really is"
    assert _files(owner, t, pid) == [("deck.jpg", "image")]
    assert _undo(owner, r["change_id"]) == 204
    assert _files(owner, t, pid) == []

    # Onto a list item; checks as for any upload.
    lst = _ok(owner, t, "planhaven_add_list", project_id=pid, title="Parts", kind="parts")
    item = _ok(
        owner, t, "planhaven_add_list_items", list_id=lst["list_id"], items=[{"text": "Bolt"}]
    )["item_ids"][0]
    r = _ok(
        owner, t, "planhaven_add_file", project_id=pid, filename="spec.txt",
        content_base64=_b64(b"M8 x 40\n"), list_item_id=item,
    )  # fmt: skip
    assert r["kind"] == "text"
    assert (
        _err(owner, t, "planhaven_add_file", project_id=pid, filename="a.txt", content_base64="!")[
            "field"
        ]
        == "content_base64"
    )
    assert (
        _err(owner, t, "planhaven_add_file", project_id=pid, filename="../a.txt",
             content_base64=_b64(b"x"))["field"]
        == "filename"
    )  # fmt: skip
    assert (
        _err(owner, t, "planhaven_add_file", project_id=pid, filename="e.txt",
             content_base64=_b64(b""))["field"]
        == "content_base64"
    )  # fmt: skip
    big = _b64(b"x" * (1024 * 1024 + 1))
    err = _err(owner, t, "planhaven_add_file", project_id=pid, filename="b.txt", content_base64=big)
    assert "planhaven_upload_link" in err["error"]
    st = _connect(stranger, mode="apply")["access_token"]
    assert (
        _err(stranger, st, "planhaven_add_file", project_id=pid, filename="a.txt",
             content_base64=_b64(b"x"))["code"]
        == "not_found"
    )  # fmt: skip


def test_small_files_wait_for_approval_too(team: Team) -> None:
    owner, _, _, pid, _ = team
    t = _connect(owner, mode="approve")["access_token"]
    r = _ok(
        owner, t, "planhaven_add_file", project_id=pid, filename="note.txt",
        content_base64=_b64(b"hello\n"),
    )  # fmt: skip
    assert r["status"] == "waiting_for_approval"
    assert "note.txt" in r["summary"]
    assert _files(owner, t, pid) == []
    owner._cookie()
    approved = owner.client.post(
        f"/api/v1/ai/suggestions/{r['suggestion_id']}/approve", headers=owner.h
    )
    assert approved.json()["status"] == "approved", approved.text
    assert _files(owner, t, pid) == [("note.txt", "text")]
    # Upload links need a connection that makes changes at once.
    assert (
        _err(owner, t, "planhaven_upload_link", project_id=pid, filename="big.txt")["code"]
        == "not_allowed"
    )


def test_upload_link_works_once(team: Team, monkeypatch: pytest.MonkeyPatch) -> None:
    owner, viewer, _, pid, _ = team
    t = _connect(owner, mode="apply")["access_token"]
    link = _ok(owner, t, "planhaven_upload_link", project_id=pid, filename="manual.txt")
    upload = link["upload"]
    assert upload["method"] == "PUT"
    assert upload["headers"]["Authorization"].startswith("Bearer phv_upl_")
    assert "phv_upl_" in upload["example"]

    # No token, a wrong one, or a session cookie: refused.
    viewer._cookie()
    r = viewer.client.put("/api/v1/ai/upload", content=b"x", headers=viewer.h)
    assert r.status_code == 401
    wrong = {**upload, "headers": {"Authorization": "Bearer phv_upl_nope"}}
    assert _put(owner, wrong, b"x").status_code == 401

    r = _put(owner, upload, b"A long manual\n" * 200)
    assert r.status_code == 201, r.text
    added = r.json()
    assert added["filename"] == "manual.txt"
    assert _files(owner, t, pid) == [("manual.txt", "text")]
    assert _put(owner, upload, b"again").status_code == 401, "it works once"

    # It's an AI change like any other: listed and undoable.
    recent = _ok(owner, t, "planhaven_recent_changes", limit=1)["changes"][0]
    assert recent["kind"] == "file_added"
    assert recent["change_id"] == added["change_id"]
    assert _undo(owner, added["change_id"]) == 204
    assert _files(owner, t, pid) == []

    # Expired, or the app disconnected: refused.
    # (The app may only mark a link used, so the test makes one that's already expired.)
    monkeypatch.setattr(ai_files, "LINK_MINUTES", -1)
    late = _ok(owner, t, "planhaven_upload_link", project_id=pid, filename="late.txt")["upload"]
    monkeypatch.undo()
    assert _put(owner, late, b"x").status_code == 401
    gone = _ok(owner, t, "planhaven_upload_link", project_id=pid, filename="gone.txt")["upload"]
    grant = _connections(owner)[-1]["id"]
    owner._cookie()
    assert (
        owner.client.delete(f"/api/v1/ai/connections/{grant}", headers=owner.h).status_code == 204
    )
    assert _put(owner, gone, b"x").status_code == 401
    assert _audit_free_of_tokens()


def _connections(u: U) -> list[dict[str, Any]]:
    u._cookie()
    found: list[dict[str, Any]] = u.client.get("/api/v1/ai/connections").json()
    return found


def _audit_free_of_tokens() -> bool:
    """Only token hashes are stored."""
    import asyncio

    from sqlalchemy import text

    from app.db.database import Database
    from tests.db.conftest import _settings

    async def run() -> bool:
        db = Database(_settings())
        async with db.system_transaction() as conn:
            hashes = [
                r[0] for r in await conn.execute(text("SELECT token_hash FROM ai_upload_links"))
            ]
        await db.dispose()
        return all(isinstance(h, bytes) and len(h) == 32 for h in hashes) and len(hashes) == 3

    return asyncio.run(run())
