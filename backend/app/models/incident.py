import uuid
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.organisation import Organisation
    from app.models.site import Site
    from app.models.user import User


class IncidentType(StrEnum):
    INJURY = "injury"
    NEAR_MISS = "near_miss"
    PROPERTY_DAMAGE = "property_damage"
    ENVIRONMENTAL_INCIDENT = "environmental_incident"
    UNSAFE_ACT = "unsafe_act"
    UNSAFE_CONDITION = "unsafe_condition"
    FIRE_OR_EXPLOSION = "fire_or_explosion"
    EQUIPMENT_FAILURE = "equipment_failure"
    OTHER = "other"


class IncidentSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentStatus(StrEnum):
    REPORTED = "reported"
    UNDER_INVESTIGATION = "under_investigation"
    RESOLVED = "resolved"
    CLOSED = "closed"


def _enum_values_sql(enum_cls: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


class Incident(TimestampMixin, Base):
    """HSE incident or near-miss record scoped to an organisation."""

    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            f"incident_type IN ({_enum_values_sql(IncidentType)})",
            name="ck_incidents_incident_type",
        ),
        CheckConstraint(
            f"severity IN ({_enum_values_sql(IncidentSeverity)})",
            name="ck_incidents_severity",
        ),
        CheckConstraint(
            f"status IN ({_enum_values_sql(IncidentStatus)})",
            name="ck_incidents_status",
        ),
        Index("ix_incidents_org_status", "organisation_id", "status"),
        Index("ix_incidents_org_severity", "organisation_id", "severity"),
        Index("ix_incidents_org_incident_datetime", "organisation_id", "incident_datetime"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reported_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(String(300))
    incident_type: Mapped[str] = mapped_column(String(50), index=True)
    severity: Mapped[str] = mapped_column(String(20), index=True)
    incident_datetime: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    status: Mapped[str] = mapped_column(
        String(30),
        default=IncidentStatus.REPORTED.value,
        server_default=IncidentStatus.REPORTED.value,
        index=True,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, index=True
    )

    organisation: Mapped["Organisation"] = relationship(back_populates="incidents")
    site: Mapped["Site | None"] = relationship(back_populates="incidents")
    reporter: Mapped["User | None"] = relationship(
        back_populates="reported_incidents",
        foreign_keys=[reported_by],
    )
