from datetime import datetime, timezone
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.incident import IncidentSeverity, IncidentStatus, IncidentType


def _strip_optional_text(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


def _normalize_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class IncidentCreate(BaseModel):
    """Payload for reporting a new HSE incident."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=5000)
    location: str = Field(..., min_length=2, max_length=300)
    incident_type: IncidentType
    severity: IncidentSeverity
    incident_datetime: datetime
    status: IncidentStatus = IncidentStatus.REPORTED
    site_id: uuid.UUID | None = None

    @field_validator("title", "description", "location", mode="before")
    @classmethod
    def strip_text_fields(cls, value: object) -> object:
        return _strip_optional_text(value)

    @field_validator("incident_datetime", mode="after")
    @classmethod
    def ensure_timezone_aware(cls, value: datetime) -> datetime:
        normalized = _normalize_datetime(value)
        assert normalized is not None
        return normalized


class IncidentUpdate(BaseModel):
    """Payload for partially updating an existing HSE incident."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)
    location: str | None = Field(default=None, min_length=2, max_length=300)
    incident_type: IncidentType | None = None
    severity: IncidentSeverity | None = None
    incident_datetime: datetime | None = None
    status: IncidentStatus | None = None
    site_id: uuid.UUID | None = None

    @field_validator("title", "description", "location", mode="before")
    @classmethod
    def strip_text_fields(cls, value: object) -> object:
        return _strip_optional_text(value)

    @field_validator("incident_datetime", mode="after")
    @classmethod
    def ensure_timezone_aware(cls, value: datetime | None) -> datetime | None:
        return _normalize_datetime(value)

    @model_validator(mode="after")
    def validate_non_nullable_updates(self) -> "IncidentUpdate":
        nullable_fields = {"site_id"}
        for field_name in self.model_fields_set:
            if field_name not in nullable_fields and getattr(self, field_name) is None:
                raise ValueError(f"Field '{field_name}' cannot be null")
        return self


class IncidentResponse(BaseModel):
    """Serialized representation of an HSE incident."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    site_id: uuid.UUID | None
    reported_by: uuid.UUID | None
    title: str
    description: str
    location: str
    incident_type: IncidentType
    severity: IncidentSeverity
    incident_datetime: datetime
    status: IncidentStatus
    created_at: datetime
    updated_at: datetime


class IncidentListResponse(BaseModel):
    """Paginated list of organisation-scoped HSE incidents."""

    items: list[IncidentResponse]
    total: int
    limit: int
    offset: int
