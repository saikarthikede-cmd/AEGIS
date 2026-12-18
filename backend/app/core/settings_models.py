"""Application settings persistence.

Holds user-controlled, non-secret application settings that must survive a
restart — currently the user's external-egress choice. Values are stored in
SQLite (metadata only); no secrets, tokens or document content are ever written
here.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

EGRESS_USER_ENABLED_KEY = "egress_user_enabled"


def utcnow() -> datetime:
    return datetime.now(UTC)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
