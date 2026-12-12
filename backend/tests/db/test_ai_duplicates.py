"""AI apps are told when what they create already exists (maintainer, 2026-11-25): the result
lists visible projects, tasks and notes with the same title (projects: or one that starts with
the other), never hidden ones, so the app can ask the person what to do with the originals."""

from typing import Any

import pytest

from app.db.mcp import normalized
from tests.db import team as setup
from tests.db.team import U
from tests.db.test_ai import _connect
from tests.db.test_ai_edits import _ok

pytestmark = pytest.mark.db

team = setup.team  # owner, viewer, stranger, project, note

type Team = tuple[U, U, U, str, str]


def _req(u: U, method: str, path: str, **kw: Any) -> Any:
    u._cookie()
    return u.client.request(method, path, headers={**u.h, **kw.pop("headers", {})}, **kw)


def _dups(result: dict[str, Any]) -> list[tuple[str, str, str]]:
    return sorted((d["kind"], d["title"], d["project"]) for d in result["possible_duplicates"])


def test_titles_compare_without_case_or_punctuation() -> None:
    assert normalized("  Get my own NFS-SE CD image! ") == "get my own nfs se cd image"
    assert normalized("Skilar's Art") == "skilar s art"
    assert normalized("—") == ""


def test_creating_what_exists_lists_the_originals(team: Team) -> None:
    owner, _, stranger, pid, _ = team  # project "Deck" with the note "Wiring plan"
    t = _connect(owner, mode="apply")["access_token"]
    _ok(owner, t, "planhaven_add_tasks", project_id=pid, tasks=[{"title": "Get my NFS-SE CD"}])
    corolla = _ok(owner, t, "planhaven_create_project", title="Corolla winter service")
    assert "possible_duplicates" not in corolla, "nothing like it yet"

    # A look-alike project: the original is listed with its stage; the new one isn't.
    plan = _ok(owner, t, "planhaven_create_project", title="Corolla winter service (Claude's plan)")
    assert _dups(plan) == [("project", "Corolla winter service", "Corolla winter service")]
    assert plan["possible_duplicates"][0]["stage"] == "idea"
    assert plan["possible_duplicates"][0]["id"] == corolla["project_id"]
    assert "ask whether" in plan["duplicates_hint"]
    # Short titles don't match longer ones by their start.
    short = _ok(owner, t, "planhaven_create_project", title="Deck rebuild")
    assert "possible_duplicates" not in short

    # The same tasks and notes in another project.
    added = _ok(
        owner,
        t,
        "planhaven_add_tasks",
        project_id=plan["project_id"],
        tasks=[{"title": "get my nfs se cd"}, {"title": "Something new"}],
    )
    assert _dups(added) == [("task", "Get my NFS-SE CD", "Deck")]
    assert added["possible_duplicates"][0]["state"] == "open"
    note = _ok(
        owner, t, "planhaven_add_note", project_id=plan["project_id"], title="Wiring Plan", text="x"
    )
    assert _dups(note) == [("note", "Wiring plan", "Deck")]

    # Hidden things are never listed: another person's project, or one marked Local AI only.
    st = _connect(stranger, mode="apply")["access_token"]
    _ok(stranger, st, "planhaven_create_project", title="Boat")
    assert "possible_duplicates" not in _ok(owner, t, "planhaven_create_project", title="Boat")
    version = _req(owner, "GET", f"/api/v1/projects/{pid}").json()["version"]
    r = _req(
        owner,
        "PATCH",
        f"/api/v1/projects/{pid}",
        headers={"if-match": f'"{version}"'},
        json={"local_ai_only": True},
    )
    assert r.status_code == 200, r.text
    again = _ok(
        owner,
        t,
        "planhaven_add_tasks",
        project_id=plan["project_id"],
        tasks=[{"title": "Get my NFS-SE CD"}],
    )
    assert _dups(again) == [("task", "get my nfs se cd", "Corolla winter service (Claude's plan)")]


def test_suggestions_say_so_too(team: Team) -> None:
    owner, _, _, pid, _ = team
    t = _connect(owner, mode="approve")["access_token"]
    r = _ok(owner, t, "planhaven_add_note", project_id=pid, title="wiring plan", text="x")
    assert r["status"] == "waiting_for_approval"
    assert _dups(r) == [("note", "Wiring plan", "Deck")]
