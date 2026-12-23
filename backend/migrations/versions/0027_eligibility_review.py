"""Persist provisional discovery eligibility without changing relevance."""
import sqlalchemy as sa
from alembic import op

revision = "0027_eligibility_review"
down_revision = "0026_discord"


def upgrade():
    op.add_column("discovered_job", sa.Column("eligibility_review", sa.JSON(none_as_null=True), nullable=True))


def downgrade():
    op.drop_column("discovered_job", "eligibility_review")
