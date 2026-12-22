from datetime import date, datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.capa import CapaActionType, CapaPriority, CapaStatus


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class _CapaInputBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator(
        "title",
        "description",
        "closure_notes",
        "closure_evidence",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def strip_text(cls, value: object) -> object:
        return _strip(value)


class CapaCreate(_CapaInputBase):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=5000)
    action_type: CapaActionType = CapaActionType.CORRECTIVE
    priority: CapaPriority = CapaPriority.MEDIUM
    due_date: date
    site_id: uuid.UUID | None = None
    incident_id: uuid.UUID | None = None
    hazard_id: uuid.UUID | None = None
    inspection_id: uuid.UUID | None = None
    inspection_item_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None


class CapaUpdate(_CapaInputBase):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)
    action_type: CapaActionType | None = None
    priority: CapaPriority | None = None
    status: CapaStatus | None = None
    due_date: date | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    closure_notes: str | None = Field(default=None, max_length=5000)
    closure_evidence: str | None = Field(default=None, max_length=5000)
    site_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None

    @model_validator(mode="after")
    def validate_non_nullable(self) -> "CapaUpdate":
        nullable = {"closure_notes", "closure_evidence", "site_id", "assigned_to"}
        for name in self.model_fields_set:
            if name not in nullable and getattr(self, name) is None:
                raise ValueError(f"Field '{name}' cannot be null")
        return self


class CapaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    site_id: uuid.UUID | None
    incident_id: uuid.UUID | None
    hazard_id: uuid.UUID | None
    inspection_id: uuid.UUID | None
    inspection_item_id: uuid.UUID | None
    assigned_to: uuid.UUID | None
    created_by: uuid.UUID | None
    verified_by: uuid.UUID | None
    title: str
    description: str
    action_type: CapaActionType
    priority: CapaPriority
    status: CapaStatus
    due_date: date
    progress_percent: int
    closure_notes: str | None
    closure_evidence: str | None
    completed_at: datetime | None
    verified_at: datetime | None
    is_overdue: bool = False
    created_at: datetime
    updated_at: datetime


class CapaListResponse(BaseModel):
    items: list[CapaResponse]
    total: int
    limit: int
    offset: int
    overdue_count: int
