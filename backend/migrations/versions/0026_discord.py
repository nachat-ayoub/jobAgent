"""Replace live Telegram integration with opt-in Discord; preserve legacy records."""
from alembic import op
import sqlalchemy as sa

revision = "0026_discord"
down_revision = "0025_discovery_contract_kind"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "discord_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.String, nullable=False),
        sa.Column("guild_id", sa.String, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("minimum_score", sa.Integer, nullable=False),
        sa.Column("notifications", sa.JSON, nullable=False),
    )
    op.create_table(
        "discord_cursor",
        sa.Column("owner", sa.String, primary_key=True),
        sa.Column("scans", sa.JSON, nullable=False),
    )
    op.create_table(
        "discord_delivery",
        sa.Column("owner", sa.String, primary_key=True),
        sa.Column("key", sa.String, primary_key=True),
        sa.Column("message", sa.String, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("due", sa.Integer, nullable=False),
        sa.Column("state", sa.String, nullable=False),
    )
    op.create_index("ix_discord_pending", "discord_delivery", ["owner", "state", "due"])
    # Never transfer an external destination or credentials silently.
    op.execute("UPDATE telegram_settings SET enabled=0")


def downgrade():
    op.drop_table("discord_delivery")
    op.drop_table("discord_cursor")
    op.drop_table("discord_settings")
