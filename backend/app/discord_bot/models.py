"""Discord delivery records are separate from retained legacy Telegram data."""
import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class DiscordSettings(Base):
    __tablename__ = "discord_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    guild_id: Mapped[str]
    enabled: Mapped[bool]
    minimum_score: Mapped[int]
    notifications: Mapped[list] = mapped_column(sa.JSON)


class DiscordCursor(Base):
    __tablename__ = "discord_cursor"
    owner: Mapped[str] = mapped_column(primary_key=True)
    scans: Mapped[dict] = mapped_column(sa.JSON)


class Delivery(Base):
    __tablename__ = "discord_delivery"
    __table_args__ = (sa.Index("ix_discord_pending", "owner", "state", "due"),)
    owner: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    message: Mapped[str]
    attempts: Mapped[int]
    due: Mapped[int]
    state: Mapped[str]
