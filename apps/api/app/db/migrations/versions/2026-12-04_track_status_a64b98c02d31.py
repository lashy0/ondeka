"""Track whether an audio upload is ready for the catalog."""

import sqlalchemy as sa
from alembic import op

revision = "a64b98c02d31"
down_revision = "4ef2d389d1a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the status and keep existing tracks visible."""
    op.add_column(
        "track",
        sa.Column("status", sa.String(7), server_default="ready", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_track_track_status"), "track", "status IN ('pending', 'ready')"
    )


def downgrade() -> None:
    """Remove the status once all tracks are visible in the catalog."""
    op.execute("LOCK TABLE track IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM track WHERE status = 'pending') THEN
                RAISE EXCEPTION 'Finish pending track uploads before downgrading.';
            END IF;
        END
        $$"""
    )
    op.drop_column("track", "status")
