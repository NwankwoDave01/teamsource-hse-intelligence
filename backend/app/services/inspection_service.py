from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.capa import CapaAction, CapaActionType, CapaPriority, CapaStatus
from app.models.inspection import (
    ChecklistResult,
    Inspection,
    InspectionItem,
    InspectionStatus,
    InspectionType,
)
from app.models.notification import NotificationSeverity, NotificationType
from app.models.user import UserRole
from app.schemas.inspection import (
    CreateCapaFromFindingRequest,
    InspectionCreate,
    InspectionItemCreate,
    InspectionItemUpdate,
    InspectionUpdate,
)
from app.services.common import (
    NotFoundError,
    commit_with_rollback,
    validate_site_in_org,
    validate_user_in_org,
)
from app.services.notification_service import create_notification, notify_role_recipients


def _recalculate_inspection_score(inspection: Inspection) -> None:
    applicable = [
        item
        for item in inspection.items
        if item.result in {ChecklistResult.PASS.value, ChecklistResult.FAIL.value}
    ]
    if not applicable:
        inspection.overall_score = None
        return
    passed = sum(1 for item in applicable if item.result == ChecklistResult.PASS.value)
    score = (Decimal(passed) / Decimal(len(applicable))) * Decimal(100)
    inspection.overall_score = score.quantize(Decimal("0.01"))


def _get_active_inspection(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> Inspection:
    filters = [
        Inspection.id == inspection_id,
        Inspection.organisation_id == organisation_id,
        Inspection.deleted_at.is_(None),
    ]
    if scoped_site_id is not None:
        filters.append(Inspection.site_id == scoped_site_id)
    inspection = db.scalar(
        select(Inspection).options(selectinload(Inspection.items)).where(*filters)
    )
    if inspection is None:
        raise NotFoundError("Inspection not found")
    return inspection


def create_inspection(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    created_by: uuid.UUID | None,
    payload: InspectionCreate,
) -> Inspection:
    validate_site_in_org(db, site_id=payload.site_id, organisation_id=organisation_id)
    validate_user_in_org(db, user_id=payload.inspector_id, organisation_id=organisation_id)

    inspection = Inspection(
        organisation_id=organisation_id,
        site_id=payload.site_id,
        inspector_id=payload.inspector_id,
        created_by=created_by,
        title=payload.title,
        description=payload.description,
        inspection_type=payload.inspection_type.value,
        scheduled_date=payload.scheduled_date,
        status=InspectionStatus.SCHEDULED.value,
    )
    db.add(inspection)
    db.flush()

    for idx, item_in in enumerate(payload.items):
        is_nc = item_in.is_non_conformity or item_in.result == ChecklistResult.FAIL
        item = InspectionItem(
            organisation_id=organisation_id,
            inspection_id=inspection.id,
            category=item_in.category,
            question=item_in.question,
            result=item_in.result.value,
            is_non_conformity=is_nc,
            severity=item_in.severity.value if item_in.severity else None,
            notes=item_in.notes,
            order_index=item_in.order_index or idx,
        )
        db.add(item)
        inspection.items.append(item)

    _recalculate_inspection_score(inspection)

    if payload.inspector_id is not None and payload.inspector_id != created_by:
        create_notification(
            db,
            organisation_id=organisation_id,
            user_id=payload.inspector_id,
            title=f"Inspection assigned: {inspection.title}",
            message=f"You have been assigned to inspect on {inspection.scheduled_date.isoformat()}.",
            notification_type=NotificationType.INSPECTION_SCHEDULED,
            severity=NotificationSeverity.INFO,
            entity_type="inspection",
            entity_id=inspection.id,
        )

    commit_with_rollback(db)
    return _get_active_inspection(
        db, inspection_id=inspection.id, organisation_id=organisation_id
    )


def list_inspections(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
    status: InspectionStatus | None = None,
    inspection_type: InspectionType | None = None,
    site_id: uuid.UUID | None = None,
) -> tuple[list[Inspection], int]:
    filters = [
        Inspection.organisation_id == organisation_id,
        Inspection.deleted_at.is_(None),
    ]
    if status is not None:
        filters.append(Inspection.status == status.value)
    if inspection_type is not None:
        filters.append(Inspection.inspection_type == inspection_type.value)
    if site_id is not None:
        filters.append(Inspection.site_id == site_id)

    total = db.scalar(select(func.count()).select_from(Inspection).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Inspection)
            .options(selectinload(Inspection.items))
            .where(*filters)
            .order_by(Inspection.scheduled_date.desc(), Inspection.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, total


def get_inspection(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> Inspection:
    return _get_active_inspection(
        db,
        inspection_id=inspection_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )


def update_inspection(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None,
    payload: InspectionUpdate,
) -> Inspection:
    inspection = _get_active_inspection(
        db,
        inspection_id=inspection_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    updates = payload.model_dump(exclude_unset=True)
    if "site_id" in updates:
        validate_site_in_org(db, site_id=updates["site_id"], organisation_id=organisation_id)
    if "inspector_id" in updates:
        validate_user_in_org(db, user_id=updates["inspector_id"], organisation_id=organisation_id)

    for field_name, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(inspection, field_name, value)

    if inspection.status == InspectionStatus.COMPLETED.value and inspection.completed_date is None:
        inspection.completed_date = date.today()
    _recalculate_inspection_score(inspection)

    commit_with_rollback(db)
    return _get_active_inspection(
        db, inspection_id=inspection_id, organisation_id=organisation_id
    )


def delete_inspection(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None = None,
) -> None:
    inspection = _get_active_inspection(
        db,
        inspection_id=inspection_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    inspection.deleted_at = datetime.now(timezone.utc)
    commit_with_rollback(db)


def add_inspection_item(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None,
    payload: InspectionItemCreate,
) -> InspectionItem:
    inspection = _get_active_inspection(
        db,
        inspection_id=inspection_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    is_nc = payload.is_non_conformity or payload.result == ChecklistResult.FAIL
    item = InspectionItem(
        organisation_id=organisation_id,
        inspection_id=inspection.id,
        category=payload.category,
        question=payload.question,
        result=payload.result.value,
        is_non_conformity=is_nc,
        severity=payload.severity.value if payload.severity else None,
        notes=payload.notes,
        order_index=payload.order_index or len(inspection.items),
    )
    db.add(item)
    inspection.items.append(item)
    _recalculate_inspection_score(inspection)
    commit_with_rollback(db)
    db.refresh(item)
    return item


def update_inspection_item(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    item_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    payload: InspectionItemUpdate,
) -> InspectionItem:
    inspection = _get_active_inspection(
        db,
        inspection_id=inspection_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    item = next((i for i in inspection.items if i.id == item_id), None)
    if item is None:
        raise NotFoundError("Inspection checklist item not found")

    was_nc = item.is_non_conformity
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        if hasattr(value, "value"):
            value = value.value
        setattr(item, field_name, value)

    if item.result == ChecklistResult.FAIL.value and "is_non_conformity" not in updates:
        item.is_non_conformity = True

    if inspection.status == InspectionStatus.SCHEDULED.value and item.result != ChecklistResult.PENDING.value:
        inspection.status = InspectionStatus.IN_PROGRESS.value

    _recalculate_inspection_score(inspection)

    if item.is_non_conformity and not was_nc:
        notify_role_recipients(
            db,
            organisation_id=organisation_id,
            roles={UserRole.HSE_MANAGER, UserRole.HSE_OFFICER, UserRole.ORG_ADMIN},
            site_id=inspection.site_id,
            exclude_user_id=actor_id,
            title=f"Non-conformity found: {inspection.title}",
            message=f"Checklist item failed: {item.question}",
            notification_type=NotificationType.INSPECTION_NON_CONFORMITY,
            severity=NotificationSeverity.WARNING,
            entity_type="inspection",
            entity_id=inspection.id,
        )

    commit_with_rollback(db)
    db.refresh(item)
    return item


def create_capa_from_finding(
    db: Session,
    *,
    inspection_id: uuid.UUID,
    item_id: uuid.UUID,
    organisation_id: uuid.UUID,
    scoped_site_id: uuid.UUID | None,
    created_by: uuid.UUID | None,
    payload: CreateCapaFromFindingRequest,
) -> CapaAction:
    inspection = _get_active_inspection(
        db,
        inspection_id=inspection_id,
        organisation_id=organisation_id,
        scoped_site_id=scoped_site_id,
    )
    item = next((i for i in inspection.items if i.id == item_id), None)
    if item is None:
        raise NotFoundError("Inspection checklist item not found")

    validate_user_in_org(db, user_id=payload.assigned_to, organisation_id=organisation_id)

    priority_map = {
        "low": CapaPriority.LOW.value,
        "medium": CapaPriority.MEDIUM.value,
        "high": CapaPriority.HIGH.value,
        "critical": CapaPriority.CRITICAL.value,
    }
    priority = priority_map.get(item.severity or "medium", CapaPriority.MEDIUM.value)

    capa = CapaAction(
        organisation_id=organisation_id,
        site_id=inspection.site_id,
        inspection_id=inspection.id,
        inspection_item_id=item.id,
        assigned_to=payload.assigned_to,
        created_by=created_by,
        title=payload.title or f"Address finding: {item.question[:160]}",
        description=payload.description
        or f"Non-conformity identified during inspection '{inspection.title}': {item.question}. {item.notes or ''}".strip(),
        action_type=CapaActionType.CORRECTIVE.value,
        priority=priority,
        status=CapaStatus.OPEN.value,
        due_date=payload.due_date,
    )
    db.add(capa)
    db.flush()

    if payload.assigned_to is not None and payload.assigned_to != created_by:
        create_notification(
            db,
            organisation_id=organisation_id,
            user_id=payload.assigned_to,
            title=f"New CAPA assigned: {capa.title}",
            message=f"Due {capa.due_date.isoformat()} from inspection '{inspection.title}'.",
            notification_type=NotificationType.CAPA_ASSIGNED,
            severity=NotificationSeverity.WARNING,
            entity_type="capa",
            entity_id=capa.id,
        )

    commit_with_rollback(db)
    db.refresh(capa)
    return capa
