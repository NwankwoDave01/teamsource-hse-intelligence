from datetime import datetime, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.hazard import (
    Hazard,
    HazardCategory,
    HazardStatus,
    RiskRating,
    calculate_risk,
)
from app.models.notification import NotificationSeverity, NotificationType
from app.models.user import UserRole
from app.schemas.hazard import HazardCreate, HazardUpdate
from app.services.common import (
    NotFoundError,
    commit_with_rollback,
    validate_site_in_org,
    validate_user_in_org,
)
from app.services.notification_service import notify_role_recipients


def _get_active_hazard(
    db: Session,
    *,
    hazard_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> Hazard:
    filters = [
        Hazard.id == hazard_id,
        Hazard.organisation_id == organisation_id,
        Hazard.deleted_at.is_(None),
    ]
    if scoped_site_id is not None:
        filters.append(Hazard.site_id == scoped_site_id)
    hazard = db.scalar(select(Hazard).where(*filters))
    if hazard is None:
        raise NotFoundError("Hazard not found")
    return hazard


def create_hazard(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    reported_by: uuid.UUID | None,
    payload: HazardCreate,
) -> Hazard:
    validate_site_in_org(db, site_id=payload.site_id, organisation_id=organisation_id)
    validate_user_in_org(db, user_id=payload.assigned_to, organisation_id=organisation_id)

    risk_score, risk_rating = calculate_risk(payload.likelihood, payload.severity)
    hazard = Hazard(
        organisation_id=organisation_id,
        site_id=payload.site_id,
        reported_by=reported_by,
        assigned_to=payload.assigned_to,
        title=payload.title,
        description=payload.description,
        location=payload.location,
        category=payload.category.value,
        likelihood=payload.likelihood,
        severity=payload.severity,
        risk_score=risk_score,
        risk_rating=risk_rating.value,
        existing_controls=payload.existing_controls,
        recommended_mitigation=payload.recommended_mitigation,
        review_date=payload.review_date,
        status=HazardStatus.OPEN.value,
    )
    db.add(hazard)
    db.flush()

    if risk_rating in {RiskRating.HIGH, RiskRating.CRITICAL}:
        notify_role_recipients(
            db,
            organisation_id=organisation_id,
            roles={UserRole.HSE_MANAGER, UserRole.HSE_OFFICER, UserRole.ORG_ADMIN},
            site_id=payload.site_id,
            exclude_user_id=reported_by,
            title=f"{risk_rating.value.title()} risk hazard identified",
            message=f"{hazard.title} at {hazard.location} (risk score {risk_score}/25).",
            notification_type=NotificationType.HAZARD_HIGH_RISK,
            severity=(
                NotificationSeverity.CRITICAL
                if risk_rating == RiskRating.CRITICAL
                else NotificationSeverity.WARNING
            ),
            entity_type="hazard",
            entity_id=hazard.id,
        )

    commit_with_rollback(db)
    db.refresh(hazard)
    return hazard


def list_hazards(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
    category: HazardCategory | None = None,
    risk_rating: RiskRating | None = None,
    status: HazardStatus | None = None,
    site_id: uuid.UUID | None = None,
) -> tuple[list[Hazard], int]:
    filters = [
        Hazard.organisation_id == organisation_id,
        Hazard.deleted_at.is_(None),
    ]
    if category is not None:
        filters.append(Hazard.category == category.value)
    if risk_rating is not None:
        filters.append(Hazard.risk_rating == risk_rating.value)
    if status is not None:
        filters.append(Hazard.status == status.value)
    if site_id is not None:
        filters.append(Hazard.site_id == site_id)

    total = db.scalar(select(func.count()).select_from(Hazard).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Hazard)
            .where(*filters)
            .order_by(Hazard.risk_score.desc(), Hazard.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, total


def get_hazard(
    db: Session,
    *,
    hazard_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> Hazard:
    return _get_active_hazard(
        db,
        hazard_id=hazard_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )


def update_hazard(
    db: Session,
    *,
    hazard_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None,
    payload: HazardUpdate,
) -> Hazard:
    hazard = _get_active_hazard(
        db,
        hazard_id=hazard_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    updates = payload.model_dump(exclude_unset=True)
    if "site_id" in updates:
        validate_site_in_org(db, site_id=updates["site_id"], organisation_id=organisation_id)
    if "assigned_to" in updates:
        validate_user_in_org(db, user_id=updates["assigned_to"], organisation_id=organisation_id)

    for field_name, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(hazard, field_name, value)

    # Recompute inherent risk score and rating whenever likelihood/severity change
    score, rating = calculate_risk(hazard.likelihood, hazard.severity)
    hazard.risk_score = score
    hazard.risk_rating = rating.value

    # Recompute residual risk score and rating
    if hazard.residual_likelihood is not None and hazard.residual_severity is not None:
        res_score, res_rating = calculate_risk(
            hazard.residual_likelihood, hazard.residual_severity
        )
        hazard.residual_risk_score = res_score
        hazard.residual_risk_rating = res_rating.value
    elif hazard.residual_likelihood is None and hazard.residual_severity is None:
        hazard.residual_risk_score = None
        hazard.residual_risk_rating = None

    commit_with_rollback(db)
    db.refresh(hazard)
    return hazard


def delete_hazard(
    db: Session,
    *,
    hazard_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> None:
    hazard = _get_active_hazard(
        db,
        hazard_id=hazard_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    hazard.deleted_at = datetime.now(timezone.utc)
    commit_with_rollback(db)


def get_risk_matrix(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    site_id: uuid.UUID | None = None,
) -> tuple[list[dict], int]:
    filters = [
        Hazard.organisation_id == organisation_id,
        Hazard.deleted_at.is_(None),
        Hazard.status != HazardStatus.CLOSED.value,
    ]
    if site_id is not None:
        filters.append(Hazard.site_id == site_id)

    rows = db.execute(
        select(Hazard.likelihood, Hazard.severity, func.count())
        .where(*filters)
        .group_by(Hazard.likelihood, Hazard.severity)
    ).all()
    counts = {(r[0], r[1]): r[2] for r in rows}

    cells = []
    total = 0
    for likelihood in range(1, 6):
        for severity in range(1, 6):
            score, rating = calculate_risk(likelihood, severity)
            c = counts.get((likelihood, severity), 0)
            total += c
            cells.append(
                {
                    "likelihood": likelihood,
                    "severity": severity,
                    "score": score,
                    "rating": rating,
                    "count": c,
                }
            )
    return cells, total
