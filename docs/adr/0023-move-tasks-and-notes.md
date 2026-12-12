# ADR 0023: Moving tasks and notes between projects

- **Status:** Accepted
- **Date:** 2026-12-11

## Context

The maintainer (2026-11-25): fix the cause of duplicate projects and tasks. There was no way to
move a task or a note to another project, so AI apps merging projects copied them, and the same
task ended up in two or three projects. A task's project was fixed: the app role had no
`UPDATE (project_id)` on `tasks` or `notes`, and the change feed (ADR 0021) only names the
project a row is in now, so an offline copy of the old project would keep a moved row.

## Options considered

1. **Copy, then delete the original.** No schema change, but the row gets a new id and loses its
   history and change log, which is what caused the duplicates.
2. **Move the row; drop its required items.** A task's `task_needs` point at list items of its
   own project (checked by trigger), so they can't follow it.
3. **Move the row; copy its required items along.**

## Decision

Option 3 (maintainer, 2026-12-11: "keep required items").

- Migration 0038 grants `UPDATE (project_id)` on `tasks` and `notes`. Row security already
  checks write access on the row's project before and after an update, so a person can only
  move between projects they can edit; a share link's update policies name the old project and
  never allow a move.
- `app.record_change()` adds a `delete` in the project a row left before its `upsert` in the new
  one. Someone who sees only the old project gets the delete; someone in both gets the upsert
  with its new `project_id` (the feed keeps the last word on each item).
- `services/moves.py`: one transaction checks edit access to both projects, refuses chores
  (assigned or repeating tasks: their assignee and approvals belong to the old project's
  members), copies each needed list item (text, quantity, unit, price, ticked) into a list of the
  same title and kind in the new project (made if missing), relinks, and moves the task to the
  end of the new project's tasks. Audit `task.moved` / `note.moved` with the old project.
- AI tools `planhaven_move_task` and `planhaven_move_note` (approve first applies). Undo moves it
  back with its old links and removes the copies (and a list made only for them).

## Consequences

- AI apps can merge projects without leaving copies behind.
- The iPhone app must treat an upsert whose `project_id` differs from its copy as a move.
- No web or REST route yet; the service is ready for one.
