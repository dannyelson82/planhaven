"""AI apps moving tasks and notes between projects (ADR 0023): both projects must be editable,
the row keeps its id, required items come along as copies, chores stay, undo puts it all back,
and the change feed names the move in both projects."""

from typing import Any

import pytest

from tests.db import team as setup
from tests.db.team import U
from tests.db.test_ai import _connect
from tests.db.test_ai_edits import _err, _ok, _project, _undo
from tests.db.test_changes import _changes, _start

pytestmark = pytest.mark.db

team = setup.team  # owner, viewer, stranger, project, note

type Team = tuple[U, U, U, str, str]


def _req(u: U, method: str, path: str, **kw: Any) -> Any:
    u._cookie()
    return u.client.request(method, path, headers={**u.h, **kw.pop("headers", {})}, **kw)


def _tasks(project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {t["title"]: t for t in project["tasks"]}


def test_move_a_task_with_its_required_items_and_undo(team: Team) -> None:
    owner, viewer, _, pid, _ = team
    t = _connect(owner, mode="apply")["access_token"]
    other = _ok(owner, t, "planhaven_create_project", title="Garage")["project_id"]

    parts = _ok(owner, t, "planhaven_add_list", project_id=pid, title="Parts", kind="parts")
    items = _ok(
        owner,
        t,
        "planhaven_add_list_items",
        list_id=parts["list_id"],
        items=[{"text": "Bolts", "quantity": 8}, {"text": "Bracket"}],
    )["item_ids"]
    _ok(owner, t, "planhaven_update_list_item", item_id=items[1], done=True)
    task = _ok(owner, t, "planhaven_add_tasks", project_id=pid, tasks=[{"title": "Fit the shelf"}])[
        "task_ids"
    ][0]
    _ok(owner, t, "planhaven_update_task", task_id=task, notes="Left wall", due_date="2027-01-05")
    r = _req(owner, "PUT", f"/api/v1/tasks/{task}/needs", json={"item_ids": items})
    assert r.status_code == 204, r.text
    feed, viewer_feed = _start(owner), _start(viewer)

    moved = _ok(owner, t, "planhaven_move_task", task_id=task, project_id=other)
    assert moved["status"] == "done"
    assert moved["moved_from"] == pid
    assert moved["required_items_copied"] == 2
    assert "Fit the shelf" not in _tasks(_project(owner, t, pid))
    there = _project(owner, t, other)
    kept = _tasks(there)["Fit the shelf"]
    assert kept["id"] == task
    assert kept["notes"] == "Left wall"
    assert kept["due"].startswith("2027-01-05")
    # The needed items came along, into a Parts list of the new project, ticked state and all.
    copied = {lst["title"]: lst for lst in there["lists"]}["Parts"]["items"]
    assert [(i["text"], i["done"]) for i in copied] == [("Bolts", False), ("Bracket", True)]
    needs = _req(owner, "GET", f"/api/v1/projects/{other}/task-needs").json()
    assert {n["list_item_id"] for n in needs} == {i["id"] for i in copied}
    assert _req(owner, "GET", f"/api/v1/projects/{pid}/task-needs").json() == []
    # The originals stay on the old project's list.
    old = {lst["title"]: lst for lst in _project(owner, t, pid)["lists"]}["Parts"]
    assert len(old["items"]) == 2

    # The change feed: someone in both projects gets the task with its new project; someone
    # who only sees the old one (the viewer) is told it's gone.
    seen, feed = _changes(owner, feed)
    ops = [(c["op"], c["project_id"]) for c in seen if c["kind"] == "tasks" and c["id"] == task]
    assert ops == [("upsert", other)]
    seen, viewer_feed = _changes(viewer, viewer_feed)
    ops = [(c["op"], c["project_id"]) for c in seen if c["kind"] == "tasks" and c["id"] == task]
    assert ops == [("delete", pid)]

    # Undo: back with its old links; the copies (and the list made for them) are removed.
    assert _undo(owner, moved["change_id"]) == 204
    assert _tasks(_project(owner, t, pid))["Fit the shelf"]["id"] == task
    back = _project(owner, t, other)
    assert "Fit the shelf" not in _tasks(back)
    assert back["lists"] == []
    needs = _req(owner, "GET", f"/api/v1/projects/{pid}/task-needs").json()
    assert {n["list_item_id"] for n in needs} == set(items)
    seen, _ = _changes(viewer, viewer_feed)
    ops = [(c["op"], c["project_id"]) for c in seen if c["kind"] == "tasks" and c["id"] == task]
    assert ops == [("upsert", pid)], "back in the viewer's project"


def test_move_into_an_existing_list_and_move_a_note(team: Team) -> None:
    owner, _, _, pid, nid = team
    t = _connect(owner, mode="apply")["access_token"]
    other = _ok(owner, t, "planhaven_create_project", title="Garage")["project_id"]
    src = _ok(owner, t, "planhaven_add_list", project_id=pid, title="Shop", kind="shopping")
    dst = _ok(owner, t, "planhaven_add_list", project_id=other, title="shop", kind="shopping")
    item = _ok(
        owner, t, "planhaven_add_list_items", list_id=src["list_id"], items=[{"text": "Glue"}]
    )
    task = _ok(owner, t, "planhaven_add_tasks", project_id=pid, tasks=[{"title": "Glue it"}])
    tid = task["task_ids"][0]
    _req(owner, "PUT", f"/api/v1/tasks/{tid}/needs", json={"item_ids": item["item_ids"]})
    _ok(owner, t, "planhaven_move_task", task_id=tid, project_id=other)
    lists = _project(owner, t, other)["lists"]
    assert [(lst["id"], [i["text"] for i in lst["items"]]) for lst in lists] == [
        (dst["list_id"], ["Glue"])
    ], "same title and kind: the existing list is used"

    moved = _ok(owner, t, "planhaven_move_note", note_id=nid, project_id=other)
    assert moved["moved_from"] == pid
    assert [n["id"] for n in _project(owner, t, other)["notes"]] == [nid]
    assert _project(owner, t, pid)["notes"] == []
    assert _undo(owner, moved["change_id"]) == 204
    assert [n["id"] for n in _project(owner, t, pid)["notes"]] == [nid]


def test_moves_need_edit_access_to_both_projects_and_chores_stay(team: Team) -> None:
    owner, viewer, stranger, pid, nid = team
    t = _connect(owner, mode="apply")["access_token"]
    tid = _ok(owner, t, "planhaven_add_tasks", project_id=pid, tasks=[{"title": "Sand"}])[
        "task_ids"
    ][0]
    # A project the owner can only view, and one they can't see at all.
    vt = _connect(viewer, mode="apply")["access_token"]
    theirs = _ok(viewer, vt, "planhaven_create_project", title="Viewer's")["project_id"]
    _req(
        viewer,
        "POST",
        f"/api/v1/projects/{theirs}/members",
        json={"user_id": owner.id, "role": "viewer"},
    )
    st = _connect(stranger, mode="apply")["access_token"]
    hidden = _ok(stranger, st, "planhaven_create_project", title="Hidden")["project_id"]

    assert (
        _err(owner, t, "planhaven_move_task", task_id=tid, project_id=theirs)["code"] == "forbidden"
    )
    assert (
        _err(owner, t, "planhaven_move_task", task_id=tid, project_id=hidden)["code"] == "not_found"
    )
    assert (
        _err(owner, t, "planhaven_move_note", note_id=nid, project_id=hidden)["code"] == "not_found"
    )
    # The viewer can't move the owner's task out of a project they only view.
    assert (
        _err(viewer, vt, "planhaven_move_task", task_id=tid, project_id=theirs)["code"]
        == "forbidden"
    )
    err = _err(owner, t, "planhaven_move_task", task_id=tid, project_id=pid)
    assert err["field"] == "project_id"

    other = _ok(owner, t, "planhaven_create_project", title="Garage")["project_id"]
    task = next(
        x for x in _req(owner, "GET", f"/api/v1/projects/{pid}/tasks").json() if x["id"] == tid
    )
    r = _req(
        owner,
        "PUT",
        f"/api/v1/tasks/{tid}/chore",
        headers={"if-match": f'"{task["version"]}"'},
        json={"assignee_id": viewer.id, "proof": "none"},
    )
    assert r.status_code == 200, r.text
    err = _err(owner, t, "planhaven_move_task", task_id=tid, project_id=other)
    assert err["code"] == "not_allowed"
    assert _tasks(_project(owner, t, pid))["Sand"]["id"] == tid


def test_moves_wait_for_approval_like_other_changes(team: Team) -> None:
    owner, _, _, pid, nid = team
    apply = _connect(owner, mode="apply")["access_token"]
    other = _ok(owner, apply, "planhaven_create_project", title="Garage")["project_id"]
    t = _connect(owner, mode="approve")["access_token"]
    r = _ok(owner, t, "planhaven_move_note", note_id=nid, project_id=other)
    assert r["status"] == "waiting_for_approval"
    assert "Wiring plan" in r["summary"]
    assert "Garage" in r["summary"]
    assert [n["id"] for n in _project(owner, t, pid)["notes"]] == [nid]
