"""Retain the verified discovery contract category."""
import sqlalchemy as sa
from alembic import op

revision = "0025_discovery_contract_kind"
down_revision = "0024_discovery_source_control"


def upgrade():
    op.add_column("discovered_job", sa.Column("contract_kind", sa.String(), nullable=True))
    op.add_column("discovered_job", sa.Column("provider_status", sa.String(), nullable=True))
    op.add_column("discovered_job", sa.Column("provider_expires_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("discovered_job", "provider_expires_at")
    op.drop_column("discovered_job", "provider_status")
    op.drop_column("discovered_job", "contract_kind")
