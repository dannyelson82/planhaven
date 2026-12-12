"""One-time upload links for AI apps (maintainer, 2026-12-11).

An AI app with a "make changes" connection asks for a link to add one file to a project (or a
list item of it); the app then sends the file there with the link's token. Links last 15
minutes and work once. Only the token's hash is stored. The table is system-only: links are
made after the person's rights are checked, and redeemed by token, then the file is added as
the person (their rights checked again).

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-11
"""

from app.db.schema_migrations.sqlscript import execute_script

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    execute_script("""
        CREATE TABLE ai_upload_links (
            id            uuid PRIMARY KEY DEFAULT uuidv7(),
            token_hash    bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),
            user_id       uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            grant_id      uuid NOT NULL REFERENCES oauth_grants (id) ON DELETE CASCADE,
            project_id    uuid NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
            list_item_id  uuid REFERENCES list_items (id) ON DELETE CASCADE,
            filename      text NOT NULL CHECK (length(filename) BETWEEN 1 AND 255),
            created_at    timestamptz NOT NULL DEFAULT now(),
            expires_at    timestamptz NOT NULL,
            used_at       timestamptz
        );
        CREATE INDEX ai_upload_links_grant_idx ON ai_upload_links (grant_id);
        ALTER TABLE ai_upload_links ENABLE ROW LEVEL SECURITY;
        ALTER TABLE ai_upload_links FORCE ROW LEVEL SECURITY;
        CREATE POLICY ai_upload_links_system ON ai_upload_links FOR ALL TO planhaven_app
            USING (app.is_system()) WITH CHECK (app.is_system());
        REVOKE ALL ON ai_upload_links FROM PUBLIC;
        GRANT SELECT, INSERT, DELETE ON ai_upload_links TO planhaven_app;
        GRANT UPDATE (used_at) ON ai_upload_links TO planhaven_app;
    """)


def downgrade() -> None:
    raise NotImplementedError("Downgrades are not supported; restore from backup.")
