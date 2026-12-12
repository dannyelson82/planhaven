"""Keyword search for AI apps (ADR 0019): user transaction, so RLS shows only what the person
can see; projects marked local_ai_only are left out."""

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


@dataclass(frozen=True, slots=True)
class HitRow:
    kind: str  # project | task | note | list_item
    id: uuid.UUID
    project_id: uuid.UUID
    project_title: str
    title: str
    snippet: str


def _like(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def search(conn: AsyncConnection, query: str, limit: int) -> list[HitRow]:
    rows = await conn.execute(
        text("""
            WITH visible AS (
                SELECT id, title FROM projects
                WHERE deleted_at IS NULL AND NOT local_ai_only
            )
            SELECT * FROM (
                SELECT 'project' AS kind, p.id, p.id AS project_id, p.title AS project_title,
                       p.title, left(p.description, 200) AS snippet
                FROM projects p JOIN visible v ON v.id = p.id
                WHERE p.title ILIKE :q OR p.description ILIKE :q
                UNION ALL
                SELECT 'task', t.id, t.project_id, v.title, t.title, left(t.notes, 200)
                FROM tasks t JOIN visible v ON v.id = t.project_id
                WHERE t.deleted_at IS NULL AND (t.title ILIKE :q OR t.notes ILIKE :q)
                UNION ALL
                SELECT 'note', n.id, n.project_id, v.title, n.title, left(n.text_content, 200)
                FROM notes n JOIN visible v ON v.id = n.project_id
                WHERE n.deleted_at IS NULL AND (n.title ILIKE :q OR n.text_content ILIKE :q)
                UNION ALL
                SELECT 'list_item', i.id, i.project_id, v.title, i.text, l.title
                FROM list_items i JOIN lists l ON l.id = i.list_id AND l.deleted_at IS NULL
                JOIN visible v ON v.id = i.project_id
                WHERE i.deleted_at IS NULL AND (i.text ILIKE :q OR i.notes ILIKE :q)
            ) hits
            -- whole-title matches first, then title matches, then the rest
            ORDER BY lower(title) = lower(:exact) DESC, title ILIKE :q DESC
            LIMIT :n
        """),
        {"q": _like(query), "exact": query, "n": limit},
    )
    return [HitRow(**r._mapping) for r in rows]


# Titles are compared without case, punctuation or extra spaces ("Corolla winter service" =
# "corolla winter-service!"). Projects also match when one title starts with the other as whole
# words, e.g. "Corolla winter service (Claude's plan)".
_SIMILAR = text("""
    WITH visible AS (
        SELECT id, title FROM projects WHERE deleted_at IS NULL AND NOT local_ai_only
    ),
    wanted AS (SELECT unnest(CAST(:wanted AS text[])) AS n),
    hits AS (
        SELECT 'project' AS kind, p.id, p.id AS project_id, p.title AS project_title, p.title,
               p.stage AS snippet,
               btrim(lower(regexp_replace(p.title, '[^[:alnum:]]+', ' ', 'g'))) AS norm
        FROM projects p JOIN visible v ON v.id = p.id
        WHERE :kind = 'project'
        UNION ALL
        SELECT 'task', t.id, t.project_id, v.title, t.title,
               CASE WHEN t.done_at IS NULL THEN 'open' ELSE 'done' END,
               btrim(lower(regexp_replace(t.title, '[^[:alnum:]]+', ' ', 'g')))
        FROM tasks t JOIN visible v ON v.id = t.project_id
        WHERE :kind = 'task' AND t.deleted_at IS NULL
        UNION ALL
        SELECT 'note', n.id, n.project_id, v.title, n.title, '',
               btrim(lower(regexp_replace(n.title, '[^[:alnum:]]+', ' ', 'g')))
        FROM notes n JOIN visible v ON v.id = n.project_id
        WHERE :kind = 'note' AND n.deleted_at IS NULL
    )
    SELECT DISTINCT ON (h.id) h.kind, h.id, h.project_id, h.project_title, h.title, h.snippet
    FROM hits h JOIN wanted w
         ON h.norm = w.n
         OR (h.kind = 'project' AND length(w.n) >= 6 AND h.norm LIKE w.n || ' %')
         OR (h.kind = 'project' AND length(h.norm) >= 6 AND w.n LIKE h.norm || ' %')
    WHERE h.id <> ALL(:exclude)
    ORDER BY h.id
    LIMIT :n
""")


def normalized(title: str) -> str:
    """The same comparison form as _SIMILAR's, for the titles asked about."""
    return " ".join("".join(c if c.isalnum() else " " for c in title.lower()).split())


async def similar_titles(
    conn: AsyncConnection,
    kind: str,
    titles: list[str],
    exclude: list[uuid.UUID],
    limit: int = 10,
) -> list[HitRow]:
    """Visible projects, tasks or notes (`kind`) whose titles match one of `titles`, other than
    `exclude`."""
    wanted = sorted({n for n in (normalized(t) for t in titles) if n})
    if not wanted:
        return []
    rows = await conn.execute(
        _SIMILAR, {"kind": kind, "wanted": wanted, "exclude": exclude, "n": limit}
    )
    return [HitRow(**r._mapping) for r in rows]
