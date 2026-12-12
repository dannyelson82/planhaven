"""The AI connector's rate limit (maintainer, 2026-12-11): bulk tools do up to 50 deletes or
completions in one change, and the per-connection "No rate limit" developer switch raises the
limits to a ceiling for 1 or 24 hours. Only the connection's owner sets it, turning it on needs
a fresh second factor, and it's audited."""

import asyncio
import json
from typing import Any

import pytest
from sqlalchemy import text

from app.db.database import Database
from tests.db import team as setup
from tests.db.conftest import _settings
from tests.db.team import U
from tests.db.test_ai import _connect, _rpc
from tests.db.test_ai_edits import _err, _ok, _project, _undo
from tests.db.test_app_signin import _sql

pytestmark = pytest.mark.db

team = setup.team  # owner, viewer, stranger, project, note

type Team = tuple[U, U, U, str, str]


def _req(u: U, method: str, path: str, **kw: Any) -> Any:
    u._cookie()
    return u.client.request(method, path, headers={**u.h, **kw.pop("headers", {})}, **kw)


def _grant(u: U) -> dict[str, Any]:
    grants: list[dict[str, Any]] = _req(u, "GET", "/api/v1/ai/connections").json()
    return grants[-1]


def _audit_actions() -> list[str]:
    async def run() -> list[str]:
        db = Database(_settings())
        async with db.system_transaction() as conn:
            rows = await conn.execute(
                text("SELECT action FROM audit_events WHERE action LIKE 'oauth.unlimited%'")
            )
            found = [r[0] for r in rows]
        await db.dispose()
        return found

    return asyncio.run(run())


def _info(u: U, token: str) -> dict[str, Any]:
    return _ok(u, token, "planhaven_connection_info")


def test_bulk_delete_and_complete_are_one_change_each(team: Team) -> None:
    owner, _, _, pid, nid = team
    t = _connect(owner, mode="apply")["access_token"]
    tasks = _ok(
        owner,
        t,
        "planhaven_add_tasks",
        project_id=pid,
        tasks=[{"title": f"T{i}"} for i in range(5)],
    )["task_ids"]
    _ok(owner, t, "planhaven_complete_task", task_id=tasks[0])

    done = _ok(owner, t, "planhaven_complete_tasks", task_ids=tasks[:3])
    assert done["summary"].startswith("Mark 3 tasks done")
    state = {x["title"]: x["done"] for x in _project(owner, t, pid)["tasks"]}
    assert state == {"T0": True, "T1": True, "T2": True, "T3": False, "T4": False}
    assert _undo(owner, done["change_id"]) == 204
    state = {x["title"]: x["done"] for x in _project(owner, t, pid)["tasks"]}
    assert state["T0"], "it was done before; undo reopens only what this call finished"
    assert not state["T1"]
    assert not state["T2"]

    gone = _ok(
        owner,
        t,
        "planhaven_delete_many",
        items=[{"kind": "task", "id": x} for x in tasks[3:]] + [{"kind": "note", "id": nid}],
    )
    assert gone["summary"].startswith("Delete 3 things (to the Trash)")
    assert len(gone["deleted"]) == 3
    left = _project(owner, t, pid)
    assert sorted(x["title"] for x in left["tasks"]) == ["T0", "T1", "T2"]
    assert left["notes"] == []
    recent = _ok(owner, t, "planhaven_recent_changes", limit=1)["changes"][0]
    assert recent["kind"] == "deleted_many"
    assert len(recent["ids"]["items"]) == 3
    assert _undo(owner, gone["change_id"]) == 204
    back = _project(owner, t, pid)
    assert len(back["tasks"]) == 5
    assert [n["id"] for n in back["notes"]] == [nid]

    # Limits and checks still apply to each one.
    assert _err(owner, t, "planhaven_complete_tasks", task_ids=[])["field"] == "task_ids"
    # (Tiny ids: the tests' request limit is 1 KB; the count is checked first.)
    assert _err(owner, t, "planhaven_complete_tasks", task_ids=["x"] * 51)["field"] == "task_ids"
    assert _err(owner, t, "planhaven_delete_many", items=[{}] * 51)["field"] == "items"
    stranger = team[2]
    st = _connect(stranger, mode="apply")["access_token"]
    assert (
        _err(stranger, st, "planhaven_delete_many", items=[{"kind": "task", "id": tasks[0]}])[
            "code"
        ]
        == "not_found"
    )


def test_no_rate_limit_switch(team: Team) -> None:
    owner, viewer, _, _, _ = team
    t = _connect(owner, mode="apply")["access_token"]
    grant = _grant(owner)
    assert grant["unlimited_until"] is None
    assert "raised_until" not in _info(owner, t)["rate_limits"]
    path = f"/api/v1/ai/connections/{grant['id']}/rate-limit"

    # Only its owner; only 0, 1 or 24 hours.
    assert _req(viewer, "PUT", path, json={"hours": 1}).status_code == 404
    assert _req(owner, "PUT", path, json={"hours": 5}).status_code == 422

    # Turning it on needs a fresh second factor; turning it off doesn't.
    _sql("UPDATE sessions SET reauth_at = now() - interval '6 minutes'")
    assert _req(owner, "PUT", path, json={"hours": 1}).status_code == 403
    assert _req(owner, "PUT", path, json={"hours": 0}).status_code == 200
    _sql("UPDATE sessions SET reauth_at = now()")

    r = _req(owner, "PUT", path, json={"hours": 24})
    assert r.status_code == 200, r.text
    until = r.json()["unlimited_until"]
    assert until
    assert _grant(owner)["unlimited_until"] == until
    limits = _info(owner, t)["rate_limits"]
    assert limits["raised_until"]
    assert limits["changes"].startswith("300 at once")

    # More changes than the normal limit (30 at once) go through.
    pid = _ok(owner, t, "planhaven_create_project", title="Busy")["project_id"]
    for i in range(35):
        _ok(owner, t, "planhaven_add_tasks", project_id=pid, tasks=[{"title": f"x{i}"}])

    # It turns itself off by passing; then the normal limit is back.
    _sql("UPDATE oauth_grants SET unlimited_until = now() - interval '1 second'")
    assert _grant(owner)["unlimited_until"] is None
    assert "raised_until" not in _info(owner, t)["rate_limits"]
    codes = set()
    for i in range(32):
        r = _rpc(
            owner,
            t,
            "tools/call",
            {
                "name": "planhaven_add_tasks",
                "arguments": {"project_id": pid, "tasks": [{"title": f"y{i}"}]},
            },
        )
        body = r.json()["result"]
        if body.get("isError"):
            codes.add(json.loads(body["content"][0]["text"])["code"])
    assert codes == {"rate_limited"}

    # Both changes are in the audit log.
    assert set(_audit_actions()) == {"oauth.unlimited_on", "oauth.unlimited_off"}
