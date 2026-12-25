# air log
# Revision ID: 0004
# Revises: 0003
# Create Date: 2026-12-25 17:40:00.000000

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.add_column("plays", sa.Column("airing_id", sa.Uuid(), nullable=True))
    op.add_column("plays", sa.Column("track_key", sa.String(length=255), nullable=True))
    op.add_column("plays", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))

    # Plays from before the air log are not sent.
    op.execute("UPDATE plays SET published_at = now()")
    op.create_index(
        "ix_plays_unpublished",
        "plays",
        ["started_at", "id"],
        unique=False,
        postgresql_where=sa.text("published_at IS NULL"),
    )


def downgrade() -> None:
    """Revert this revision."""
    op.drop_index("ix_plays_unpublished", table_name="plays")
    op.drop_column("plays", "published_at")
    op.drop_column("plays", "track_key")
    op.drop_column("plays", "airing_id")
