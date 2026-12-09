"""passage full-text search (SQLite FTS5)

Revision ID: a1f3c9e2b7d4
Revises: fe4dc1526dc8
"""
from alembic import op

revision = "a1f3c9e2b7d4"
down_revision = "fe4dc1526dc8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(passage_id UNINDEXED, dataset_id UNINDEXED, text, tokenize='porter unicode61')")
    else:
        op.execute("CREATE INDEX IF NOT EXISTS ix_passages_text_fts ON passages USING gin (to_tsvector('english', text))")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("DROP TABLE IF EXISTS passages_fts")
    else:
        op.execute("DROP INDEX IF EXISTS ix_passages_text_fts")
