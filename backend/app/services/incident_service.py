from datetime import datetime, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.incident import (
    Incident,
    IncidentSeverity,
    IncidentStatus,
    IncidentType,
)
from app.models.notification import NotificationSeverity, NotificationType
from app.models.site import Site
from app.models.user import UserRole
from app.schemas.incident import IncidentCreate, IncidentUpdate
from app.services.notification_service import notify_role_recipients


class IncidentNotFoundError(Exception):
    """Raised when an incident does not exist in the active organisation/site scope."""


class InvalidSiteReferenceError(Exception):
    """Raised when a referenced site does not exist in the active organisation."""


def _commit_with_rollback(db: Session) -> None:
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise


def _validate_site_in_organisation(
    db: Session,
    *,
    site_id: uuid.UUID | None,
    organisation_id: uuid.UUID,
) -> None:
    if site_id is None:
        return
    exists = db.scalar(
        select(Site.id).where(
            Site.id == site_id,
            Site.organisation_id == organisation_id,
        )
    )
    if exists is None:
        raise InvalidSiteReferenceError(
            "Site not found within the active organisation"
        )


def _get_active_incident(
    db: Session,
    *,
    incident_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> Incident:
    filters = [
        Incident.id == incident_id,
        Incident.organisation_id == organisation_id,
        Incident.deleted_at.is_(None),
    ]
    if scoped_site_id is not None:
        filters.append(Incident.site_id == scoped_site_id)
    incident = db.scalar(select(Incident).where(*filters))
    if incident is None:
        raise IncidentNotFoundError("Incident not found")
    return incident


def create_incident(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    reported_by: uuid.UUID | None,
    payload: IncidentCreate,
    site_id_override: uuid.UUID | None = None,
) -> Incident:
    """Create a new HSE incident scoped to the given organisation.

    Every new incident automatically starts with 'reported' status.
    """
    effective_site_id = site_id_override if site_id_override is not None else payload.site_id
    _validate_site_in_organisation(
        db, site_id=effective_site_id, organisation_id=organisation_id
    )

    incident = Incident(
        organisation_id=organisation_id,
        site_id=effective_site_id,
        reported_by=reported_by,
        title=payload.title,
        description=payload.description,
        location=payload.location,
        incident_type=payload.incident_type.value,
        severity=payload.severity.value,
        incident_datetime=payload.incident_datetime,
        status=IncidentStatus.REPORTED.value,
    )
    db.add(incident)
    db.flush()

    notif_severity = (
        NotificationSeverity.CRITICAL
        if incident.severity == IncidentSeverity.CRITICAL.value
        else (
            NotificationSeverity.WARNING
            if incident.severity == IncidentSeverity.HIGH.value
            else NotificationSeverity.INFO
        )
    )
    notify_role_recipients(
        db,
        organisation_id=organisation_id,
        roles={UserRole.HSE_MANAGER, UserRole.HSE_OFFICER, UserRole.ORG_ADMIN},
        site_id=effective_site_id,
        exclude_user_id=reported_by,
        title=f"New {incident.severity} incident reported",
        message=f"{incident.title} at {incident.location}.",
        notification_type=NotificationType.INCIDENT_REPORTED,
        severity=notif_severity,
        entity_type="incident",
        entity_id=incident.id,
    )

    _commit_with_rollback(db)
    db.refresh(incident)
    return incident


def list_incidents(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
    severity: IncidentSeverity | None = None,
    status: IncidentStatus | None = None,
    incident_type: IncidentType | None = None,
    site_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> tuple[list[Incident], int]:
    """Return paginated active incidents and total count for an organisation."""
    filters = [
        Incident.organisation_id == organisation_id,
        Incident.deleted_at.is_(None),
    ]
    if severity is not None:
        filters.append(Incident.severity == severity.value)
    if status is not None:
        filters.append(Incident.status == status.value)
    if incident_type is not None:
        filters.append(Incident.incident_type == incident_type.value)
    if site_id is not None:
        filters.append(Incident.site_id == site_id)
    if date_from is not None:
        filters.append(Incident.incident_datetime >= date_from)
    if date_to is not None:
        filters.append(Incident.incident_datetime <= date_to)

    total = db.scalar(
        select(func.count()).select_from(Incident).where(*filters)
    ) or 0

    stmt = (
        select(Incident)
        .where(*filters)
        .order_by(Incident.incident_datetime.desc(), Incident.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(stmt).all())
    return items, total


def get_incident(
    db: Session,
    *,
    incident_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> Incident:
    """Retrieve a single active incident belonging to the organisation/site scope."""
    return _get_active_incident(
        db,
        incident_id=incident_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )


def update_incident(
    db: Session,
    *,
    incident_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
    payload: IncidentUpdate,
) -> Incident:
    """Partially update an active incident belonging to the organisation/site scope."""
    incident = _get_active_incident(
        db,
        incident_id=incident_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    updates = payload.model_dump(exclude_unset=True)
    if "site_id" in updates:
        _validate_site_in_organisation(
            db, site_id=updates["site_id"], organisation_id=organisation_id
        )

    for field_name, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(incident, field_name, value)

    _commit_with_rollback(db)
    db.refresh(incident)
    return incident


def delete_incident(
    db: Session,
    *,
    incident_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> None:
    """Soft-delete (archive) an active incident belonging to the organisation/site scope."""
    incident = _get_active_incident(
        db,
        incident_id=incident_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    incident.deleted_at = datetime.now(timezone.utc)
    _commit_with_rollback(db)
