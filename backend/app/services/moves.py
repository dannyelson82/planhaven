"""Moving a task or a note to another project (ADR 0023).

A move keeps the row (its id, history, done state and due date). The person must be able to edit
both projects; row security checks the same again in the database. A task's required items
(task_needs) are list items of its project, so moving the task copies them into the new project
(into a list of the same title and kind, made if there is none) and links the copies. Undo
moves it back with its old links (`relink`) and removes the copies.

Chores (assigned or repeating tasks) don't move: their assignee and approvals belong to the
project's members.
"""

import json
import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncConnection

from app import authz
from app.db import auth as audit
from app.db import lists as list_store
from app.db import notes as note_store
from app.db import projects as store
from app.db import task_needs as needs_store
from app.db.database import Database
from app.services import live
from app.services.auth import CurrentSession


class MoveError(ValueError):
    """The move can't be done (said in words for the person)."""


@dataclass(frozen=True, slots=True)
class MovedTask:
    task: store.TaskRow
    from_project_id: uuid.UUID
    old_needs: list[uuid.UUID]  # the items it needed in the project it left
    copied_items: list[uuid.UUID] = field(default_factory=list)  # their copies in the new one
    new_lists: list[uuid.UUID] = field(default_factory=list)  # lists made for the copies


async def _editable(conn: AsyncConnection, session: CurrentSession, project_id: uuid.UUID) -> None:
    access = authz.ProjectAccess(await store.role(conn, project_id))
    authz.require(session.principal, authz.Action.PROJECT_VIEW, access)
    authz.require(session.principal, authz.Action.PROJECT_EDIT, access)
    if await store.get_project(conn, project_id) is None:
        raise authz.NotFoundError("Not found.")


async def move_task(
    db: Database,
    session: CurrentSession,
    task_id: uuid.UUID,
    to_project_id: uuid.UUID,
    *,
    ip: str | None,
    relink: list[uuid.UUID] | None = None,
) -> MovedTask:
    """`relink`: link these items of the new project instead of copying (undo)."""
    user_id = session.principal.user_id
    copied: list[uuid.UUID] = []
    made: list[uuid.UUID] = []
    async with db.user_transaction(user_id) as conn:
        task = await store.get_task(conn, task_id)
        if task is None:
            raise authz.NotFoundError("Not found.")
        from_id = task.project_id
        await _editable(conn, session, from_id)
        await _editable(conn, session, to_project_id)
        if to_project_id == from_id:
            raise MoveError("The task is already in that project.")
        if task.assignee_id is not None or task.assigned_by is not None or task.repeat_freq:
            raise MoveError(
                "Chores (assigned or repeating tasks) can't be moved to another project."
            )
        old_needs = await needs_store.needs_of_task(conn, task_id)
        if relink is not None:
            there = await needs_store.items_in_project(conn, to_project_id, relink)
            new_needs = [i for i in relink if i in there]
        else:
            new_needs = []
            lists = {
                (lst.title.casefold(), lst.kind): lst.id
                for lst in await list_store.lists_for_project(conn, to_project_id)
            }
            for item_id in old_needs:
                item = await list_store.get_item(conn, item_id)
                source = await list_store.get_list(conn, item.list_id) if item else None
                if item is None or source is None:
                    continue
                key = (source.title.casefold(), source.kind)
                if key not in lists:
                    lists[key] = await list_store.create_list(
                        conn,
                        project_id=to_project_id,
                        user_id=user_id,
                        title=source.title,
                        kind=source.kind,
                    )
                    made.append(lists[key])
                copy = uuid.uuid7()
                await list_store.create_item(
                    conn,
                    item_id=copy,
                    list_id=lists[key],
                    project_id=to_project_id,
                    user_id=user_id,
                    text_=item.text,
                    quantity=item.quantity,
                    unit=item.unit,
                    price_cents=item.price_cents,
                )
                if item.checked_at is not None:
                    await list_store.update_item(
                        conn,
                        copy,
                        user_id=user_id,
                        expected_version=None,
                        text_=None,
                        quantity=None,
                        set_quantity=False,
                        unit=None,
                        set_unit=False,
                        price_cents=None,
                        set_price=False,
                        checked=True,
                    )
                copied.append(copy)
                new_needs.append(copy)
        await needs_store.set_needs(conn, task_id, from_id, [])
        if not await store.move_task(conn, task_id, to_project_id):
            raise authz.NotFoundError("Not found.")
        await needs_store.set_needs(conn, task_id, to_project_id, new_needs)
        await audit.record_audit(
            conn,
            action="task.moved",
            actor_user_id=user_id,
            ip=ip,
            details=json.dumps({"from": str(from_id), "copied_items": len(copied)}),
            project_id=to_project_id,
            resource_type="task",
            resource_id=task_id,
        )
        row = await store.get_task(conn, task_id)
    if row is None:
        raise RuntimeError("moved task not visible")
    for project_id in (from_id, to_project_id):
        live.publish(project_id, "tasks")
    if copied:
        live.publish(to_project_id, "lists")
    return MovedTask(row, from_id, old_needs, copied, made)


async def move_note(
    db: Database,
    session: CurrentSession,
    note_id: uuid.UUID,
    to_project_id: uuid.UUID,
    *,
    ip: str | None,
) -> uuid.UUID:
    """Moves the note; returns the project it left."""
    user_id = session.principal.user_id
    async with db.user_transaction(user_id) as conn:
        note = await note_store.get_note(conn, note_id)
        if note is None:
            raise authz.NotFoundError("Not found.")
        from_id = note.project_id
        await _editable(conn, session, from_id)
        await _editable(conn, session, to_project_id)
        if to_project_id == from_id:
            raise MoveError("The note is already in that project.")
        if not await note_store.move_note(conn, note_id, to_project_id):
            raise authz.NotFoundError("Not found.")
        await audit.record_audit(
            conn,
            action="note.moved",
            actor_user_id=user_id,
            ip=ip,
            details=json.dumps({"from": str(from_id)}),
            project_id=to_project_id,
            resource_type="note",
            resource_id=note_id,
        )
    for project_id in (from_id, to_project_id):
        live.publish(project_id, "notes")
    return from_id
