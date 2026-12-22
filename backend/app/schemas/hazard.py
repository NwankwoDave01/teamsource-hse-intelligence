from datetime import date, datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.hazard import HazardCategory, HazardStatus, RiskRating


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class _HazardInputBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator(
        "title",
        "description",
        "location",
        "existing_controls",
        "recommended_mitigation",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def strip_text(cls, value: object) -> object:
        return _strip(value)


class HazardCreate(_HazardInputBase):
    """Create a new hazard record. Risk score and rating are calculated server-side."""

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=5000)
    location: str = Field(..., min_length=2, max_length=300)
    category: HazardCategory
    likelihood: int = Field(..., ge=1, le=5)
    severity: int = Field(..., ge=1, le=5)
    existing_controls: str | None = Field(default=None, max_length=5000)
    recommended_mitigation: str | None = Field(default=None, max_length=5000)
    review_date: date | None = None
    site_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None


class HazardUpdate(_HazardInputBase):
    """Update hazard details, risk assessment, residual risk, or status."""

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)
    location: str | None = Field(default=None, min_length=2, max_length=300)
    category: HazardCategory | None = None
    likelihood: int | None = Field(default=None, ge=1, le=5)
    severity: int | None = Field(default=None, ge=1, le=5)
    existing_controls: str | None = Field(default=None, max_length=5000)
    recommended_mitigation: str | None = Field(default=None, max_length=5000)
    residual_likelihood: int | None = Field(default=None, ge=1, le=5)
    residual_severity: int | None = Field(default=None, ge=1, le=5)
    review_date: date | None = None
    status: HazardStatus | None = None
    site_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "HazardUpdate":
        nullable = {
            "existing_controls",
            "recommended_mitigation",
            "residual_likelihood",
            "residual_severity",
            "review_date",
            "site_id",
            "assigned_to",
        }
        for name in self.model_fields_set:
            if name not in nullable and getattr(self, name) is None:
                raise ValueError(f"Field '{name}' cannot be null")
        return self


class HazardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organisation_id: uuid.UUID
    site_id: uuid.UUID | None
    reported_by: uuid.UUID | None
    assigned_to: uuid.UUID | None
    title: str
    description: str
    location: str
    category: HazardCategory
    likelihood: int
    severity: int
    risk_score: int
    risk_rating: RiskRating
    existing_controls: str | None
    recommended_mitigation: str | None
    residual_likelihood: int | None
    residual_severity: int | None
    residual_risk_score: int | None
    residual_risk_rating: RiskRating | None
    review_date: date | None
    status: HazardStatus
    created_at: datetime
    updated_at: datetime


class HazardListResponse(BaseModel):
    items: list[HazardResponse]
    total: int
    limit: int
    offset: int


class RiskMatrixCell(BaseModel):
    likelihood: int
    severity: int
    score: int
    rating: RiskRating
    count: int


class RiskMatrixResponse(BaseModel):
    cells: list[RiskMatrixCell]
    total_hazards: int
