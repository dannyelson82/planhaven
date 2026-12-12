"""A per-connection "No rate limit" developer switch for AI apps (maintainer, 2026-12-11).

oauth_grants.unlimited_until: while it's in the future, the connection's tool-call and change
limits are raised to a hard ceiling about ten times the normal ones; it turns itself off by
passing. Only the person who owns the connection sets it, and turning it on needs a fresh
second factor (services/oauth.py).

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-11
"""

from app.db.schema_migrations.sqlscript import execute_script

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    execute_script("""
        ALTER TABLE oauth_grants ADD COLUMN unlimited_until timestamptz;
        GRANT UPDATE (unlimited_until) ON oauth_grants TO planhaven_app;
    """)


def downgrade() -> None:
    raise NotImplementedError("Downgrades are not supported; restore from backup.")
