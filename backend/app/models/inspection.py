from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.organisation import Organisation
    from app.models.site import Site
    from app.models.user import User


class InspectionType(StrEnum):
    ROUTINE = "routine"
    AUDIT = "audit"
    EQUIPMENT = "equipment"
    ENVIRONMENTAL = "environmental"
    FIRE_SAFETY = "fire_safety"
    PPE = "ppe"
    COMPLIANCE = "compliance"
    FOLLOW_UP = "follow_up"
    OTHER = "other"


class InspectionStatus(StrEnum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ChecklistResult(StrEnum):
    PENDING = "pending"
    PASS = "pass"
    FAIL = "fail"
    NA = "na"


class FindingSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


def _enum_sql(enum_cls: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


class Inspection(TimestampMixin, Base):
    """Scheduled or completed HSE safety inspection / audit."""

    __tablename__ = "inspections"
    __table_args__ = (
        CheckConstraint(
            f"inspection_type IN ({_enum_sql(InspectionType)})",
            name="ck_inspections_type",
        ),
        CheckConstraint(
            f"status IN ({_enum_sql(InspectionStatus)})",
            name="ck_inspections_status",
        ),
        CheckConstraint(
            "overall_score IS NULL OR (overall_score >= 0 AND overall_score <= 100)",
            name="ck_inspections_overall_score",
        ),
        Index("ix_inspections_org_status", "organisation_id", "status"),
        Index("ix_inspections_org_scheduled", "organisation_id", "scheduled_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inspector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    inspection_type: Mapped[str] = mapped_column(String(40), index=True)
    scheduled_date: Mapped[date] = mapped_column(Date, index=True)
    completed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30),
        default=InspectionStatus.SCHEDULED.value,
        server_default=InspectionStatus.SCHEDULED.value,
        index=True,
    )
    overall_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    findings_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, index=True
    )

    organisation: Mapped["Organisation"] = relationship(back_populates="inspections")
    site: Mapped["Site | None"] = relationship(back_populates="inspections")
    inspector: Mapped["User | None"] = relationship(foreign_keys=[inspector_id])
    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])
    items: Mapped[list["InspectionItem"]] = relationship(
        back_populates="inspection",
        cascade="all, delete-orphan",
        order_by="InspectionItem.order_index, InspectionItem.created_at",
    )


class InspectionItem(TimestampMixin, Base):
    """Individual checklist item and finding inside an inspection."""

    __tablename__ = "inspection_items"
    __table_args__ = (
        CheckConstraint(
            f"result IN ({_enum_sql(ChecklistResult)})",
            name="ck_inspection_items_result",
        ),
        CheckConstraint(
            f"severity IS NULL OR severity IN ({_enum_sql(FindingSeverity)})",
            name="ck_inspection_items_severity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    inspection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("inspections.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    question: Mapped[str] = mapped_column(String(500))
    result: Mapped[str] = mapped_column(
        String(20),
        default=ChecklistResult.PENDING.value,
        server_default=ChecklistResult.PENDING.value,
    )
    is_non_conformity: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    severity: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    inspection: Mapped["Inspection"] = relationship(back_populates="items")
