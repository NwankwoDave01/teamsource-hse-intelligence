from datetime import date, datetime
from enum import StrEnum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.hazard import Hazard
    from app.models.incident import Incident
    from app.models.inspection import Inspection, InspectionItem
    from app.models.organisation import Organisation
    from app.models.site import Site
    from app.models.user import User


class CapaActionType(StrEnum):
    CORRECTIVE = "corrective"
    PREVENTIVE = "preventive"


class CapaPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CapaStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    PENDING_VERIFICATION = "pending_verification"
    CLOSED = "closed"
    CANCELLED = "cancelled"


def _enum_sql(enum_cls: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


class CapaAction(TimestampMixin, Base):
    """Corrective and Preventive Action (CAPA) record linked to HSE findings."""

    __tablename__ = "capa_actions"
    __table_args__ = (
        CheckConstraint(
            f"action_type IN ({_enum_sql(CapaActionType)})",
            name="ck_capa_action_type",
        ),
        CheckConstraint(
            f"priority IN ({_enum_sql(CapaPriority)})",
            name="ck_capa_priority",
        ),
        CheckConstraint(
            f"status IN ({_enum_sql(CapaStatus)})",
            name="ck_capa_status",
        ),
        CheckConstraint(
            "progress_percent BETWEEN 0 AND 100",
            name="ck_capa_progress_percent",
        ),
        Index("ix_capa_org_status", "organisation_id", "status"),
        Index("ix_capa_org_due_date", "organisation_id", "due_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    hazard_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hazards.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inspection_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("inspections.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inspection_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("inspection_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    action_type: Mapped[str] = mapped_column(String(20), index=True)
    priority: Mapped[str] = mapped_column(String(20), index=True)
    status: Mapped[str] = mapped_column(
        String(30),
        default=CapaStatus.OPEN.value,
        server_default=CapaStatus.OPEN.value,
        index=True,
    )
    due_date: Mapped[date] = mapped_column(Date, index=True)
    progress_percent: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    closure_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    closure_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, index=True
    )

    organisation: Mapped["Organisation"] = relationship(back_populates="capa_actions")
    site: Mapped["Site | None"] = relationship(back_populates="capa_actions")
    incident: Mapped["Incident | None"] = relationship()
    hazard: Mapped["Hazard | None"] = relationship()
    inspection: Mapped["Inspection | None"] = relationship()
    inspection_item: Mapped["InspectionItem | None"] = relationship()
    assignee: Mapped["User | None"] = relationship(foreign_keys=[assigned_to])
    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])
    verifier: Mapped["User | None"] = relationship(foreign_keys=[verified_by])
