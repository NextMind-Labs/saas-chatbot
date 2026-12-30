
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.db.session import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    slug: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        index=True,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # ---- assistant behaviour, edited from the dashboard ----
    assistant_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    welcome_message: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    support_contact: Mapped[str] = mapped_column(String(200), default="", nullable=False)

    # ---- limits, changed only by the platform operator (scripts/manage.py) ----
    max_documents: Mapped[int] = mapped_column(
        Integer, default=lambda: settings.DEFAULT_MAX_DOCUMENTS, nullable=False
    )
    max_storage_mb: Mapped[int] = mapped_column(
        Integer, default=lambda: settings.DEFAULT_MAX_STORAGE_MB, nullable=False
    )
    monthly_messages: Mapped[int] = mapped_column(
        Integer, default=lambda: settings.DEFAULT_MONTHLY_MESSAGES, nullable=False
    )

    # Bumped whenever the indexed content changes; it invalidates cached answers.
    kb_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    users = relationship(
        "User",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )

    api_keys = relationship(
        "APIKey",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )
