from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from app.models.notification import NotificationSeverity, NotificationType


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    message: str
    notification_type: NotificationType
    severity: NotificationSeverity
    entity_type: str | None
    entity_id: uuid.UUID | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    limit: int
    offset: int


class ReminderGenerationResponse(BaseModel):
    created_count: int
    overdue_capa_reminders: int
    due_soon_capa_reminders: int
    hazard_review_reminders: int
