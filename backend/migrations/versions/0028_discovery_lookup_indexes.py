"""Index the listing URL used during discovery deduplication."""
from alembic import op

revision = "0028_discovery_lookup_indexes"
down_revision = "0027_eligibility_review"


def upgrade():
    op.create_index("ix_discovered_job_listing_url", "discovered_job", ["listing_url"])


def downgrade():
    op.drop_index("ix_discovered_job_listing_url", table_name="discovered_job")
