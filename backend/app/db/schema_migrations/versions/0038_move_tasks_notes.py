"""Tasks and notes can move to another project (maintainer, 2026-12-11; ADR 0023).

- The app role may change a task's or note's project_id. Row security still decides: the
  update policies check write access on the row's project before (USING) and after (WITH
  CHECK), so a person can only move between projects they can edit, and a share link (whose
  check names the old project) can never move anything.
- The change feed names a move in both projects: a 'delete' in the project the row left, then
  an 'upsert' in the one it joined, so an offline copy of the old project drops it.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-11
"""

from app.db.schema_migrations.sqlscript import execute_script

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    execute_script("""
        GRANT UPDATE (project_id) ON tasks, notes TO planhaven_app;

        CREATE OR REPLACE FUNCTION app.record_change() RETURNS trigger
            LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public
            AS $$
            DECLARE
                r jsonb := to_jsonb(CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END);
                was jsonb;
                kind text := TG_TABLE_NAME;
                op text;
                item uuid;
            BEGIN
                IF TG_TABLE_NAME IN ('project_members', 'asset_members', 'contact_members') THEN
                    IF TG_OP = 'UPDATE' THEN
                        RETURN NULL;  -- a role change: the items stay visible
                    END IF;
                    op := CASE WHEN TG_OP = 'DELETE' THEN 'access_lost' ELSE 'access_gained' END;
                    item := coalesce(r->>'project_id', r->>'asset_id', r->>'contact_id')::uuid;
                    kind := CASE TG_TABLE_NAME WHEN 'project_members' THEN 'projects'
                                               WHEN 'asset_members' THEN 'assets'
                                               ELSE 'contacts' END;
                    INSERT INTO changes (kind, item_id, op, user_id)
                    VALUES (kind, item, op, (r->>'user_id')::uuid);
                    RETURN NULL;
                END IF;
                item := (r->>'id')::uuid;
                IF TG_OP = 'UPDATE' AND kind <> 'projects' THEN
                    was := to_jsonb(OLD);
                    IF (was->>'project_id') IS DISTINCT FROM (r->>'project_id') THEN
                        -- moved: gone from the project it left
                        INSERT INTO changes (kind, item_id, op, project_id, asset_id, contact_id)
                        VALUES (kind, item, 'delete', (was->>'project_id')::uuid,
                                (was->>'asset_id')::uuid, (was->>'contact_id')::uuid);
                    END IF;
                END IF;
                op := CASE WHEN TG_OP = 'DELETE' OR r->>'deleted_at' IS NOT NULL
                           THEN 'delete' ELSE 'upsert' END;
                INSERT INTO changes (kind, item_id, op, project_id, asset_id, contact_id)
                VALUES (
                    kind, item, op,
                    CASE WHEN kind = 'projects' THEN item ELSE (r->>'project_id')::uuid END,
                    CASE WHEN kind = 'assets' THEN item ELSE (r->>'asset_id')::uuid END,
                    CASE WHEN kind = 'contacts' THEN item ELSE (r->>'contact_id')::uuid END
                );
                RETURN NULL;
            END
            $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Downgrades are not supported; restore from backup.")
