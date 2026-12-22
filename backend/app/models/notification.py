from datetime import datetime
from enum import StrEnum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.organisation import Organisation
    from app.models.user import User


class NotificationType(StrEnum):
    INCIDENT_REPORTED = "incident_reported"
    INCIDENT_UPDATED = "incident_updated"
    HAZARD_HIGH_RISK = "hazard_high_risk"
    HAZARD_REVIEW_DUE = "hazard_review_due"
    INSPECTION_SCHEDULED = "inspection_scheduled"
    INSPECTION_NON_CONFORMITY = "inspection_non_conformity"
    CAPA_ASSIGNED = "capa_assigned"
    CAPA_DUE_SOON = "capa_due_soon"
    CAPA_OVERDUE = "capa_overdue"
    CAPA_VERIFICATION_NEEDED = "capa_verification_needed"
    CAPA_CLOSED = "capa_closed"
    SYSTEM = "system"


class NotificationSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


def _enum_sql(enum_cls: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


class Notification(TimestampMixin, Base):
    """In-app notification and automated reminder delivered to a user."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            f"notification_type IN ({_enum_sql(NotificationType)})",
            name="ck_notifications_type",
        ),
        CheckConstraint(
            f"severity IN ({_enum_sql(NotificationSeverity)})",
            name="ck_notifications_severity",
        ),
        UniqueConstraint("user_id", "reminder_key", name="uq_notifications_user_reminder"),
        Index("ix_notifications_user_read", "user_id", "is_read"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    notification_type: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(
        String(20),
        default=NotificationSeverity.INFO.value,
        server_default=NotificationSeverity.INFO.value,
    )
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", index=True
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reminder_key: Mapped[str | None] = mapped_column(String(160), nullable=True)

    organisation: Mapped["Organisation"] = relationship(back_populates="notifications")
    user: Mapped["User"] = relationship(back_populates="notifications")
