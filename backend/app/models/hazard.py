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
    from app.models.organisation import Organisation
    from app.models.site import Site
    from app.models.user import User


class HazardCategory(StrEnum):
    PHYSICAL = "physical"
    CHEMICAL = "chemical"
    BIOLOGICAL = "biological"
    ERGONOMIC = "ergonomic"
    PSYCHOSOCIAL = "psychosocial"
    ELECTRICAL = "electrical"
    MECHANICAL = "mechanical"
    FIRE = "fire"
    ENVIRONMENTAL = "environmental"
    WORKING_AT_HEIGHT = "working_at_height"
    OTHER = "other"


class RiskRating(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class HazardStatus(StrEnum):
    OPEN = "open"
    ASSESSED = "assessed"
    MITIGATING = "mitigating"
    CONTROLLED = "controlled"
    CLOSED = "closed"


def _enum_sql(enum_cls: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


def calculate_risk(likelihood: int, severity: int) -> tuple[int, RiskRating]:
    """Compute risk score (1..25) and qualitative rating from a 5x5 matrix."""
    score = likelihood * severity
    if score >= 17:
        return score, RiskRating.CRITICAL
    if score >= 10:
        return score, RiskRating.HIGH
    if score >= 5:
        return score, RiskRating.MEDIUM
    return score, RiskRating.LOW


class Hazard(TimestampMixin, Base):
    """Workplace hazard identification and risk assessment record."""

    __tablename__ = "hazards"
    __table_args__ = (
        CheckConstraint(
            f"category IN ({_enum_sql(HazardCategory)})",
            name="ck_hazards_category",
        ),
        CheckConstraint(
            f"risk_rating IN ({_enum_sql(RiskRating)})",
            name="ck_hazards_risk_rating",
        ),
        CheckConstraint(
            f"residual_risk_rating IS NULL OR residual_risk_rating IN ({_enum_sql(RiskRating)})",
            name="ck_hazards_residual_risk_rating",
        ),
        CheckConstraint(
            f"status IN ({_enum_sql(HazardStatus)})",
            name="ck_hazards_status",
        ),
        CheckConstraint("likelihood BETWEEN 1 AND 5", name="ck_hazards_likelihood"),
        CheckConstraint("severity BETWEEN 1 AND 5", name="ck_hazards_severity"),
        CheckConstraint("risk_score BETWEEN 1 AND 25", name="ck_hazards_risk_score"),
        CheckConstraint(
            "residual_likelihood IS NULL OR residual_likelihood BETWEEN 1 AND 5",
            name="ck_hazards_residual_likelihood",
        ),
        CheckConstraint(
            "residual_severity IS NULL OR residual_severity BETWEEN 1 AND 5",
            name="ck_hazards_residual_severity",
        ),
        CheckConstraint(
            "residual_risk_score IS NULL OR residual_risk_score BETWEEN 1 AND 25",
            name="ck_hazards_residual_risk_score",
        ),
        Index("ix_hazards_org_status", "organisation_id", "status"),
        Index("ix_hazards_org_rating", "organisation_id", "risk_rating"),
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
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(50), index=True)
    likelihood: Mapped[int] = mapped_column(Integer)
    severity: Mapped[int] = mapped_column(Integer)
    risk_score: Mapped[int] = mapped_column(Integer, index=True)
    risk_rating: Mapped[str] = mapped_column(String(20), index=True)
    existing_controls: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_mitigation: Mapped[str | None] = mapped_column(Text, nullable=True)
    residual_likelihood: Mapped[int | None] = mapped_column(Integer, nullable=True)
    residual_severity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    residual_risk_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    residual_risk_rating: Mapped[str | None] = mapped_column(String(20), nullable=True)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(30),
        default=HazardStatus.OPEN.value,
        server_default=HazardStatus.OPEN.value,
        index=True,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None, index=True
    )

    organisation: Mapped["Organisation"] = relationship(back_populates="hazards")
    site: Mapped["Site | None"] = relationship(back_populates="hazards")
    reporter: Mapped["User | None"] = relationship(foreign_keys=[reported_by])
    assignee: Mapped["User | None"] = relationship(foreign_keys=[assigned_to])
