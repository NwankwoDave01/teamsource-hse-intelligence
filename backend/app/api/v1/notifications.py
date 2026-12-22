from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import TenantContext, get_tenant_context, require_roles
from app.db.session import get_db
from app.models.user import OPERATIONAL_ROLES
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
    ReminderGenerationResponse,
)
from app.services.common import NotFoundError
from app.services.notification_service import (
    generate_reminders,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)

router = APIRouter(prefix="/notifications", tags=["Notifications & Reminders"])


@router.get("", response_model=NotificationListResponse)
def list_notifications_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationListResponse:
    if context.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User authentication required",
        )
    items, total, unread_count = list_notifications(
        db,
        organisation_id=context.organisation_id,
        user_id=context.user_id,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
    )
    return NotificationListResponse(
        items=[NotificationResponse.model_validate(item) for item in items],
        total=total,
        unread_count=unread_count,
        limit=limit,
        offset=offset,
    )


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_read_endpoint(
    notification_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> NotificationResponse:
    if context.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User authentication required",
        )
    try:
        notif = mark_notification_read(
            db,
            notification_id=notification_id,
            organisation_id=context.organisation_id,
            user_id=context.user_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return NotificationResponse.model_validate(notif)


@router.post("/read-all")
def mark_all_read_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> dict[str, int]:
    if context.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User authentication required",
        )
    updated = mark_all_notifications_read(
        db,
        organisation_id=context.organisation_id,
        user_id=context.user_id,
    )
    return {"marked_read": updated}


@router.post("/generate-reminders", response_model=ReminderGenerationResponse)
def generate_reminders_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
    due_soon_days: Annotated[int, Query(ge=1, le=30)] = 3,
) -> ReminderGenerationResponse:
    result = generate_reminders(
        db,
        organisation_id=context.organisation_id,
        due_soon_days=due_soon_days,
    )
    return ReminderGenerationResponse(**result)
