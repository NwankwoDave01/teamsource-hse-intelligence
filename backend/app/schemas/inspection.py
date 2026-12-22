from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.inspection import (
    ChecklistResult,
    FindingSeverity,
    InspectionStatus,
    InspectionType,
)


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class InspectionItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str | None = Field(default=None, max_length=100)
    question: str = Field(..., min_length=3, max_length=500)
    result: ChecklistResult = ChecklistResult.PENDING
    is_non_conformity: bool = False
    severity: FindingSeverity | None = None
    notes: str | None = Field(default=None, max_length=3000)
    order_index: int = Field(default=0, ge=0)

    @field_validator("category", "question", "notes", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return _strip(value)


class InspectionItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str | None = Field(default=None, max_length=100)
    question: str | None = Field(default=None, min_length=3, max_length=500)
    result: ChecklistResult | None = None
    is_non_conformity: bool | None = None
    severity: FindingSeverity | None = None
    notes: str | None = Field(default=None, max_length=3000)
    order_index: int | None = Field(default=None, ge=0)

    @field_validator("category", "question", "notes", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return _strip(value)

    @model_validator(mode="after")
    def validate_non_nullable(self) -> "InspectionItemUpdate":
        nullable = {"category", "severity", "notes"}
        for name in self.model_fields_set:
            if name not in nullable and getattr(self, name) is None:
                raise ValueError(f"Field '{name}' cannot be null")
        return self


class InspectionItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    inspection_id: uuid.UUID
    category: str | None
    question: str
    result: ChecklistResult
    is_non_conformity: bool
    severity: FindingSeverity | None
    notes: str | None
    order_index: int
    created_at: datetime
    updated_at: datetime


class InspectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    inspection_type: InspectionType
    scheduled_date: date
    site_id: uuid.UUID | None = None
    inspector_id: uuid.UUID | None = None
    items: list[InspectionItemCreate] = Field(default_factory=list, max_length=100)

    @field_validator("title", "description", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return _strip(value)


class InspectionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    inspection_type: InspectionType | None = None
    scheduled_date: date | None = None
    completed_date: date | None = None
    status: InspectionStatus | None = None
    findings_summary: str | None = Field(default=None, max_length=5000)
    site_id: uuid.UUID | None = None
    inspector_id: uuid.UUID | None = None

    @field_validator("title", "description", "findings_summary", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return _strip(value)

    @model_validator(mode="after")
    def validate_non_nullable(self) -> "InspectionUpdate":
        nullable = {"description", "completed_date", "findings_summary", "site_id", "inspector_id"}
        for name in self.model_fields_set:
            if name not in nullable and getattr(self, name) is None:
                raise ValueError(f"Field '{name}' cannot be null")
        return self


class InspectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    site_id: uuid.UUID | None
    inspector_id: uuid.UUID | None
    created_by: uuid.UUID | None
    title: str
    description: str | None
    inspection_type: InspectionType
    scheduled_date: date
    completed_date: date | None
    status: InspectionStatus
    overall_score: Decimal | None
    findings_summary: str | None
    items: list[InspectionItemResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class InspectionListResponse(BaseModel):
    items: list[InspectionResponse]
    total: int
    limit: int
    offset: int


class CreateCapaFromFindingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)
    assigned_to: uuid.UUID | None = None
    due_date: date
