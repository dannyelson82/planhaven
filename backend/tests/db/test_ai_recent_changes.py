"""AI apps can see what earlier conversations made (maintainer, 2026-11-25): recent AI changes
with the ids they made, suggestions still waiting, never anything about hidden projects; and
search puts whole-title matches first."""

from typing import Any

import pytest

from tests.db import team as setup
from tests.db.team import U
from tests.db.test_ai import _connect
from tests.db.test_ai_edits import _err, _ok, _undo

pytestmark = pytest.mark.db

team = setup.team  # owner, viewer, stranger, project, note

type Team = tuple[U, U, U, str, str]


def _req(u: U, method: str, path: str, **kw: Any) -> Any:
    u._cookie()
    return u.client.request(method, path, headers={**u.h, **kw.pop("headers", {})}, **kw)


def test_recent_changes_show_what_earlier_conversations_made(team: Team) -> None:
    owner, _, stranger, pid, _ = team
    t = _connect(owner, mode="apply")["access_token"]
    made = _ok(owner, t, "planhaven_create_project", title="ReelHaven")
    tasks = _ok(
        owner, t, "planhaven_add_tasks", project_id=pid, tasks=[{"title": "A"}, {"title": "B"}]
    )
    note = _ok(owner, t, "planhaven_add_note", project_id=pid, title="Plan", text="x")
    assert _undo(owner, note["change_id"]) == 204
    # Someone else's AI changes are theirs alone.
    st = _connect(stranger, mode="apply")["access_token"]
    _ok(stranger, st, "planhaven_create_project", title="Stranger's")

    # A new conversation (a new connection) sees them, newest first.
    later = _connect(owner, scope="read")["access_token"]
    r = _ok(owner, later, "planhaven_recent_changes")
    changes = r["changes"]
    assert [c["kind"] for c in changes] == ["note_added", "tasks_added", "project_created"]
    assert changes[0]["undone"]
    assert "undone" not in changes[1]
    assert changes[1]["ids"] == {"task_ids": tasks["task_ids"]}
    assert changes[1]["project"] == "Deck"
    assert changes[2]["ids"] == {"project_id": made["project_id"]}
    assert changes[2]["project"] == "ReelHaven"
    assert all(c["app"] for c in changes)
    assert r["waiting_for_approval"] == []
    assert len(_ok(owner, later, "planhaven_recent_changes", limit=1)["changes"]) == 1
    assert _ok(owner, later, "planhaven_recent_changes", since="2999-01-01")["changes"] == []
    assert _ok(owner, later, "planhaven_recent_changes", app="Nobody")["changes"] == []
    assert _err(owner, later, "planhaven_recent_changes", since="soon")["field"] == "since"
    assert _err(owner, later, "planhaven_recent_changes", limit=0)["field"] == "limit"

    # Suggestions still waiting are listed too.
    ask = _connect(owner, mode="approve")["access_token"]
    _ok(owner, ask, "planhaven_add_tasks", project_id=pid, tasks=[{"title": "C"}])
    waiting = _ok(owner, later, "planhaven_recent_changes")["waiting_for_approval"]
    assert [w["summary"] for w in waiting] == ["Add 1 task to “Deck”: C"]

    # Marking projects Local AI only hides everything about them, a new project's change too.
    for p in (pid, made["project_id"]):
        version = _req(owner, "GET", f"/api/v1/projects/{p}").json()["version"]
        r = _req(
            owner,
            "PATCH",
            f"/api/v1/projects/{p}",
            headers={"if-match": f'"{version}"'},
            json={"local_ai_only": True},
        )
        assert r.status_code == 200, r.text
    hidden = _ok(owner, later, "planhaven_recent_changes")
    assert hidden["changes"] == []
    assert hidden["waiting_for_approval"] == []


def test_search_puts_whole_titles_first(team: Team) -> None:
    owner, _, _, pid, _ = team
    t = _connect(owner, mode="apply")["access_token"]
    _ok(owner, t, "planhaven_add_note", project_id=pid, title="Notes", text="about ReelHaven")
    _ok(owner, t, "planhaven_create_project", title="ReelHaven roadmap")
    _ok(owner, t, "planhaven_create_project", title="ReelHaven")
    hits = _ok(owner, t, "planhaven_search", query="reelhaven")["results"]
    assert [h["title"] for h in hits] == ["ReelHaven", "ReelHaven roadmap", "Notes"]
