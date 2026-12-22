"""Persist per-source discovery controls."""
import sqlalchemy as sa
from alembic import op

revision = "0024_discovery_source_control"
down_revision = "0023_localized_drafts"


def upgrade():
    op.create_table(
        "discovery_source_control",
        sa.Column("source", sa.String(), primary_key=True),
        sa.Column("mode", sa.String(), nullable=False),
        sa.CheckConstraint("mode IN ('active', 'paused', 'disabled')", name="ck_discovery_source_mode"),
    )


def downgrade():
    op.drop_table("discovery_source_control")
