from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import TenantContext, get_tenant_context, require_roles
from app.db.session import get_db
from app.models.hazard import HazardCategory, HazardStatus, RiskRating
from app.models.user import OPERATIONAL_ROLES, ORG_WIDE_ROLES
from app.schemas.hazard import (
    HazardCreate,
    HazardListResponse,
    HazardResponse,
    HazardUpdate,
    RiskMatrixCell,
    RiskMatrixResponse,
)
from app.services.common import NotFoundError
from app.services.hazard_service import (
    create_hazard,
    delete_hazard,
    get_hazard,
    get_risk_matrix,
    list_hazards,
    update_hazard,
)

router = APIRouter(prefix="/hazards", tags=["Hazards & Risk Assessment"])


@router.get("/risk-matrix", response_model=RiskMatrixResponse)
def risk_matrix_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    site_id: uuid.UUID | None = None,
) -> RiskMatrixResponse:
    effective_site_id = context.resolve_filter_site_id(site_id)
    cells, total = get_risk_matrix(
        db,
        organisation_id=context.organisation_id,
        site_id=effective_site_id,
    )
    return RiskMatrixResponse(
        cells=[RiskMatrixCell(**c) for c in cells],
        total_hazards=total,
    )


@router.post("", response_model=HazardResponse, status_code=status.HTTP_201_CREATED)
def create_hazard_endpoint(
    payload: HazardCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> HazardResponse:
    site_id = context.resolve_write_site_id(payload.site_id)
    scoped_payload = payload.model_copy(update={"site_id": site_id})
    try:
        hazard = create_hazard(
            db,
            organisation_id=context.organisation_id,
            reported_by=context.user_id,
            payload=scoped_payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return HazardResponse.model_validate(hazard)


@router.get("", response_model=HazardListResponse)
def list_hazards_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    category: HazardCategory | None = None,
    risk_rating: RiskRating | None = None,
    hazard_status: Annotated[HazardStatus | None, Query(alias="status")] = None,
    site_id: uuid.UUID | None = None,
) -> HazardListResponse:
    effective_site_id = context.resolve_filter_site_id(site_id)
    items, total = list_hazards(
        db,
        organisation_id=context.organisation_id,
        limit=limit,
        offset=offset,
        category=category,
        risk_rating=risk_rating,
        status=hazard_status,
        site_id=effective_site_id,
    )
    return HazardListResponse(
        items=[HazardResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{hazard_id}", response_model=HazardResponse)
def get_hazard_endpoint(
    hazard_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> HazardResponse:
    try:
        hazard = get_hazard(
            db,
            hazard_id=hazard_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return HazardResponse.model_validate(hazard)


@router.patch("/{hazard_id}", response_model=HazardResponse)
def update_hazard_endpoint(
    hazard_id: uuid.UUID,
    payload: HazardUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> HazardResponse:
    if "site_id" in payload.model_fields_set and context.is_site_restricted:
        context.ensure_site_access(payload.site_id)
    try:
        hazard = update_hazard(
            db,
            hazard_id=hazard_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return HazardResponse.model_validate(hazard)


@router.delete("/{hazard_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hazard_endpoint(
    hazard_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ORG_WIDE_ROLES))],
) -> Response:
    try:
        delete_hazard(
            db,
            hazard_id=hazard_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
