from datetime import date, datetime, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.capa import CapaAction, CapaActionType, CapaPriority, CapaStatus
from app.models.hazard import Hazard
from app.models.incident import Incident
from app.models.inspection import Inspection, InspectionItem
from app.models.notification import NotificationSeverity, NotificationType
from app.models.user import HSE_STAFF_ROLES, UserRole
from app.schemas.capa import CapaCreate, CapaUpdate
from app.services.common import (
    ForbiddenOperationError,
    NotFoundError,
    commit_with_rollback,
    validate_site_in_org,
    validate_user_in_org,
)
from app.services.notification_service import create_notification, notify_role_recipients


def is_capa_overdue(capa: CapaAction, today: date | None = None) -> bool:
    ref = today or date.today()
    return (
        capa.status not in {CapaStatus.CLOSED.value, CapaStatus.CANCELLED.value}
        and capa.due_date < ref
    )


def _validate_linked_entities(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    incident_id: uuid.UUID | None,
    hazard_id: uuid.UUID | None,
    inspection_id: uuid.UUID | None,
    inspection_item_id: uuid.UUID | None,
) -> None:
    if incident_id is not None:
        exists = db.scalar(
            select(Incident.id).where(
                Incident.id == incident_id,
                Incident.organisation_id == organisation_id,
                Incident.deleted_at.is_(None),
            )
        )
        if exists is None:
            raise NotFoundError("Linked incident not found in active organisation")
    if hazard_id is not None:
        exists = db.scalar(
            select(Hazard.id).where(
                Hazard.id == hazard_id,
                Hazard.organisation_id == organisation_id,
                Hazard.deleted_at.is_(None),
            )
        )
        if exists is None:
            raise NotFoundError("Linked hazard not found in active organisation")
    if inspection_id is not None:
        exists = db.scalar(
            select(Inspection.id).where(
                Inspection.id == inspection_id,
                Inspection.organisation_id == organisation_id,
                Inspection.deleted_at.is_(None),
            )
        )
        if exists is None:
            raise NotFoundError("Linked inspection not found in active organisation")
    if inspection_item_id is not None:
        exists = db.scalar(
            select(InspectionItem.id).where(
                InspectionItem.id == inspection_item_id,
                InspectionItem.organisation_id == organisation_id,
            )
        )
        if exists is None:
            raise NotFoundError("Linked inspection item not found in active organisation")


def _get_active_capa(
    db: Session,
    *,
    capa_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> CapaAction:
    filters = [
        CapaAction.id == capa_id,
        CapaAction.organisation_id == organisation_id,
        CapaAction.deleted_at.is_(None),
    ]
    if scoped_site_id is not None:
        filters.append(CapaAction.site_id == scoped_site_id)
    capa = db.scalar(select(CapaAction).where(*filters))
    if capa is None:
        raise NotFoundError("CAPA action not found")
    return capa


def create_capa(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    created_by: uuid.UUID | None,
    payload: CapaCreate,
) -> CapaAction:
    validate_site_in_org(db, site_id=payload.site_id, organisation_id=organisation_id)
    validate_user_in_org(db, user_id=payload.assigned_to, organisation_id=organisation_id)
    _validate_linked_entities(
        db,
        organisation_id=organisation_id,
        incident_id=payload.incident_id,
        hazard_id=payload.hazard_id,
        inspection_id=payload.inspection_id,
        inspection_item_id=payload.inspection_item_id,
    )

    capa = CapaAction(
        organisation_id=organisation_id,
        site_id=payload.site_id,
        incident_id=payload.incident_id,
        hazard_id=payload.hazard_id,
        inspection_id=payload.inspection_id,
        inspection_item_id=payload.inspection_item_id,
        assigned_to=payload.assigned_to,
        created_by=created_by,
        title=payload.title,
        description=payload.description,
        action_type=payload.action_type.value,
        priority=payload.priority.value,
        status=CapaStatus.OPEN.value,
        due_date=payload.due_date,
        progress_percent=0,
    )
    db.add(capa)
    db.flush()

    if payload.assigned_to is not None and payload.assigned_to != created_by:
        create_notification(
            db,
            organisation_id=organisation_id,
            user_id=payload.assigned_to,
            title=f"CAPA assigned: {capa.title}",
            message=f"You have been assigned a {capa.priority} priority {capa.action_type} action due {capa.due_date.isoformat()}.",
            notification_type=NotificationType.CAPA_ASSIGNED,
            severity=(
                NotificationSeverity.WARNING
                if capa.priority in {CapaPriority.HIGH.value, CapaPriority.CRITICAL.value}
                else NotificationSeverity.INFO
            ),
            entity_type="capa",
            entity_id=capa.id,
        )

    commit_with_rollback(db)
    db.refresh(capa)
    return capa


def list_capas(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
    status: CapaStatus | None = None,
    priority: CapaPriority | None = None,
    action_type: CapaActionType | None = None,
    assigned_to: uuid.UUID | None = None,
    site_id: uuid.UUID | None = None,
    overdue_only: bool = False,
) -> tuple[list[CapaAction], int, int]:
    today = date.today()
    base_filters = [
        CapaAction.organisation_id == organisation_id,
        CapaAction.deleted_at.is_(None),
    ]
    if site_id is not None:
        base_filters.append(CapaAction.site_id == site_id)

    overdue_count = db.scalar(
        select(func.count())
        .select_from(CapaAction)
        .where(
            *base_filters,
            CapaAction.status.notin_([CapaStatus.CLOSED.value, CapaStatus.CANCELLED.value]),
            CapaAction.due_date < today,
        )
    ) or 0

    filters = list(base_filters)
    if status is not None:
        filters.append(CapaAction.status == status.value)
    if priority is not None:
        filters.append(CapaAction.priority == priority.value)
    if action_type is not None:
        filters.append(CapaAction.action_type == action_type.value)
    if assigned_to is not None:
        filters.append(CapaAction.assigned_to == assigned_to)
    if overdue_only:
        filters.append(
            CapaAction.status.notin_([CapaStatus.CLOSED.value, CapaStatus.CANCELLED.value])
        )
        filters.append(CapaAction.due_date < today)

    total = db.scalar(select(func.count()).select_from(CapaAction).where(*filters)) or 0
    items = list(
        db.scalars(
            select(CapaAction)
            .where(*filters)
            .order_by(CapaAction.due_date.asc(), CapaAction.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, total, overdue_count


def get_capa(
    db: Session,
    *,
    capa_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> CapaAction:
    return _get_active_capa(
        db,
        capa_id=capa_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )


def update_capa(
    db: Session,
    *,
    capa_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    actor_role: UserRole,
    payload: CapaUpdate,
) -> CapaAction:
    capa = _get_active_capa(
        db,
        capa_id=capa_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    updates = payload.model_dump(exclude_unset=True)

    # Employees can only update progress/evidence on actions assigned to them
    if actor_role == UserRole.EMPLOYEE:
        if capa.assigned_to != actor_id:
            raise ForbiddenOperationError("You can only update CAPA actions assigned to you.")
        allowed_employee_fields = {"progress_percent", "closure_notes", "closure_evidence", "status"}
        if not set(updates.keys()).issubset(allowed_employee_fields):
            raise ForbiddenOperationError("Employees cannot modify CAPA assignment, priority, or metadata.")
        if "status" in updates and updates["status"] not in {
            CapaStatus.IN_PROGRESS,
            CapaStatus.PENDING_VERIFICATION,
        }:
            raise ForbiddenOperationError("Employees can only mark actions in progress or pending verification.")

    if "status" in updates and updates["status"] == CapaStatus.CLOSED:
        if actor_role not in HSE_STAFF_ROLES:
            raise ForbiddenOperationError("Only HSE officers, managers, or admins can verify and close CAPAs.")

    if "site_id" in updates:
        validate_site_in_org(db, site_id=updates["site_id"], organisation_id=organisation_id)
    if "assigned_to" in updates:
        validate_user_in_org(db, user_id=updates["assigned_to"], organisation_id=organisation_id)

    prev_status = capa.status
    prev_assignee = capa.assigned_to

    for field_name, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(capa, field_name, value)

    now = datetime.now(timezone.utc)
    if capa.status == CapaStatus.PENDING_VERIFICATION.value and prev_status != capa.status:
        capa.progress_percent = 100
        capa.completed_at = now
        notify_role_recipients(
            db,
            organisation_id=organisation_id,
            roles={UserRole.HSE_MANAGER, UserRole.HSE_OFFICER},
            site_id=capa.site_id,
            exclude_user_id=actor_id,
            title=f"CAPA ready for verification: {capa.title}",
            message=f"Action '{capa.title}' has been submitted for closure verification.",
            notification_type=NotificationType.CAPA_VERIFICATION_NEEDED,
            severity=NotificationSeverity.INFO,
            entity_type="capa",
            entity_id=capa.id,
        )
    elif capa.status == CapaStatus.CLOSED.value and prev_status != capa.status:
        capa.progress_percent = 100
        capa.completed_at = capa.completed_at or now
        capa.verified_at = now
        capa.verified_by = actor_id
        if capa.assigned_to is not None and capa.assigned_to != actor_id:
            create_notification(
                db,
                organisation_id=organisation_id,
                user_id=capa.assigned_to,
                title=f"CAPA verified & closed: {capa.title}",
                message=f"Your action '{capa.title}' has been verified and closed.",
                notification_type=NotificationType.CAPA_CLOSED,
                severity=NotificationSeverity.INFO,
                entity_type="capa",
                entity_id=capa.id,
            )

    if capa.assigned_to is not None and capa.assigned_to != prev_assignee and capa.assigned_to != actor_id:
        create_notification(
            db,
            organisation_id=organisation_id,
            user_id=capa.assigned_to,
            title=f"CAPA assigned: {capa.title}",
            message=f"You have been assigned '{capa.title}' (due {capa.due_date.isoformat()}).",
            notification_type=NotificationType.CAPA_ASSIGNED,
            severity=NotificationSeverity.INFO,
            entity_type="capa",
            entity_id=capa.id,
        )

    commit_with_rollback(db)
    db.refresh(capa)
    return capa


def delete_capa(
    db: Session,
    *,
    capa_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> None:
    capa = _get_active_capa(
        db,
        capa_id=capa_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    capa.deleted_at = datetime.now(timezone.utc)
    commit_with_rollback(db)
