from datetime import date, datetime, timedelta, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.capa import CapaAction, CapaStatus
from app.models.hazard import Hazard, HazardStatus
from app.models.notification import (
    Notification,
    NotificationSeverity,
    NotificationType,
)
from app.models.user import User, UserRole
from app.services.common import NotFoundError, commit_with_rollback


def create_notification(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    title: str,
    message: str,
    notification_type: NotificationType,
    severity: NotificationSeverity = NotificationSeverity.INFO,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    reminder_key: str | None = None,
) -> Notification | None:
    """Queue a notification in the session (skipping duplicate reminder_key)."""
    if reminder_key is not None:
        exists = db.scalar(
            select(Notification.id).where(
                Notification.user_id == user_id,
                Notification.reminder_key == reminder_key,
            )
        )
        if exists is not None:
            return None

    notif = Notification(
        organisation_id=organisation_id,
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type.value,
        severity=severity.value,
        entity_type=entity_type,
        entity_id=entity_id,
        reminder_key=reminder_key,
    )
    db.add(notif)
    return notif


def notify_role_recipients(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    roles: set[UserRole],
    site_id: uuid.UUID | None,
    exclude_user_id: uuid.UUID | None = None,
    title: str,
    message: str,
    notification_type: NotificationType,
    severity: NotificationSeverity = NotificationSeverity.INFO,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    reminder_key_prefix: str | None = None,
) -> int:
    """Notify active users in the org holding any of the given roles (respecting site scope)."""
    role_values = [r.value for r in roles]
    users = list(
        db.scalars(
            select(User).where(
                User.organisation_id == organisation_id,
                User.is_active.is_(True),
                User.role.in_(role_values),
            )
        ).all()
    )
    count = 0
    for user in users:
        if exclude_user_id is not None and user.id == exclude_user_id:
            continue
        if (
            site_id is not None
            and user.site_id is not None
            and user.site_id != site_id
            and user.role not in {UserRole.ORG_ADMIN.value, UserRole.HSE_MANAGER.value, UserRole.TEAMSOURCE_ADMIN.value}
        ):
            continue
        key = f"{reminder_key_prefix}:{user.id}" if reminder_key_prefix else None
        created = create_notification(
            db,
            organisation_id=organisation_id,
            user_id=user.id,
            title=title,
            message=message,
            notification_type=notification_type,
            severity=severity,
            entity_type=entity_type,
            entity_id=entity_id,
            reminder_key=key,
        )
        if created is not None:
            count += 1
    return count


def list_notifications(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
    unread_only: bool = False,
    limit: int = 30,
    offset: int = 0,
) -> tuple[list[Notification], int, int]:
    base_filters = [
        Notification.organisation_id == organisation_id,
        Notification.user_id == user_id,
    ]
    unread_count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(*base_filters, Notification.is_read.is_(False))
    ) or 0

    filters = list(base_filters)
    if unread_only:
        filters.append(Notification.is_read.is_(False))

    total = db.scalar(
        select(func.count()).select_from(Notification).where(*filters)
    ) or 0
    items = list(
        db.scalars(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, total, unread_count


def mark_notification_read(
    db: Session,
    *,
    notification_id: uuid.UUID,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Notification:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.organisation_id == organisation_id,
            Notification.user_id == user_id,
        )
    )
    if notif is None:
        raise NotFoundError("Notification not found")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        commit_with_rollback(db)
        db.refresh(notif)
    return notif


def mark_all_notifications_read(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    user_id: uuid.UUID,
) -> int:
    now = datetime.now(timezone.utc)
    notifications = list(
        db.scalars(
            select(Notification).where(
                Notification.organisation_id == organisation_id,
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        ).all()
    )
    for n in notifications:
        n.is_read = True
        n.read_at = now
    if notifications:
        commit_with_rollback(db)
    return len(notifications)


def generate_reminders(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    due_soon_days: int = 3,
    today: date | None = None,
) -> dict[str, int]:
    """Scan open CAPAs and hazards and generate idempotent reminder notifications."""
    ref_date = today or date.today()
    soon_date = ref_date + timedelta(days=due_soon_days)

    overdue_count = 0
    due_soon_count = 0
    hazard_count = 0

    active_capa_statuses = [
        CapaStatus.OPEN.value,
        CapaStatus.IN_PROGRESS.value,
        CapaStatus.PENDING_VERIFICATION.value,
    ]
    capas = list(
        db.scalars(
            select(CapaAction).where(
                CapaAction.organisation_id == organisation_id,
                CapaAction.deleted_at.is_(None),
                CapaAction.status.in_(active_capa_statuses),
                CapaAction.due_date <= soon_date,
            )
        ).all()
    )
    for capa in capas:
        is_overdue = capa.due_date < ref_date
        notif_type = (
            NotificationType.CAPA_OVERDUE if is_overdue else NotificationType.CAPA_DUE_SOON
        )
        severity = (
            NotificationSeverity.CRITICAL if is_overdue else NotificationSeverity.WARNING
        )
        title = (
            f"Overdue CAPA: {capa.title}"
            if is_overdue
            else f"CAPA due soon: {capa.title}"
        )
        message = (
            f"Action '{capa.title}' was due on {capa.due_date.isoformat()} and requires immediate follow-up."
            if is_overdue
            else f"Action '{capa.title}' is due on {capa.due_date.isoformat()}."
        )
        key_base = f"capa:{capa.id}:{'overdue' if is_overdue else 'due_soon'}:{ref_date.isoformat()}"

        targets: set[uuid.UUID] = set()
        if capa.assigned_to is not None:
            targets.add(capa.assigned_to)
        if capa.created_by is not None:
            targets.add(capa.created_by)

        created_here = 0
        for target_id in targets:
            if create_notification(
                db,
                organisation_id=organisation_id,
                user_id=target_id,
                title=title,
                message=message,
                notification_type=notif_type,
                severity=severity,
                entity_type="capa",
                entity_id=capa.id,
                reminder_key=f"{key_base}:{target_id}",
            ) is not None:
                created_here += 1

        if not targets:
            created_here += notify_role_recipients(
                db,
                organisation_id=organisation_id,
                roles={UserRole.HSE_MANAGER, UserRole.ORG_ADMIN},
                site_id=capa.site_id,
                title=title,
                message=message,
                notification_type=notif_type,
                severity=severity,
                entity_type="capa",
                entity_id=capa.id,
                reminder_key_prefix=key_base,
            )

        if is_overdue:
            overdue_count += created_here
        else:
            due_soon_count += created_here

    # Upcoming or overdue hazard reviews
    hazards = list(
        db.scalars(
            select(Hazard).where(
                Hazard.organisation_id == organisation_id,
                Hazard.deleted_at.is_(None),
                Hazard.status != HazardStatus.CLOSED.value,
                Hazard.review_date.is_not(None),
                Hazard.review_date <= soon_date,
            )
        ).all()
    )
    for hazard in hazards:
        key_base = f"hazard:{hazard.id}:review:{ref_date.isoformat()}"
        is_past = hazard.review_date < ref_date
        title = f"Hazard review due: {hazard.title}"
        message = (
            f"Hazard '{hazard.title}' review date ({hazard.review_date.isoformat()}) has passed."
            if is_past
            else f"Hazard '{hazard.title}' is scheduled for review on {hazard.review_date.isoformat()}."
        )
        if hazard.assigned_to is not None:
            if create_notification(
                db,
                organisation_id=organisation_id,
                user_id=hazard.assigned_to,
                title=title,
                message=message,
                notification_type=NotificationType.HAZARD_REVIEW_DUE,
                severity=NotificationSeverity.WARNING if not is_past else NotificationSeverity.CRITICAL,
                entity_type="hazard",
                entity_id=hazard.id,
                reminder_key=f"{key_base}:{hazard.assigned_to}",
            ) is not None:
                hazard_count += 1
        else:
            hazard_count += notify_role_recipients(
                db,
                organisation_id=organisation_id,
                roles={UserRole.HSE_MANAGER, UserRole.HSE_OFFICER},
                site_id=hazard.site_id,
                title=title,
                message=message,
                notification_type=NotificationType.HAZARD_REVIEW_DUE,
                severity=NotificationSeverity.WARNING if not is_past else NotificationSeverity.CRITICAL,
                entity_type="hazard",
                entity_id=hazard.id,
                reminder_key_prefix=key_base,
            )

    total_created = overdue_count + due_soon_count + hazard_count
    if total_created > 0:
        commit_with_rollback(db)

    return {
        "created_count": total_created,
        "overdue_capa_reminders": overdue_count,
        "due_soon_capa_reminders": due_soon_count,
        "hazard_review_reminders": hazard_count,
    }
