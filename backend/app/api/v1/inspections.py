from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import TenantContext, get_tenant_context, require_roles
from app.db.session import get_db
from app.models.inspection import InspectionStatus, InspectionType
from app.models.user import OPERATIONAL_ROLES, ORG_WIDE_ROLES
from app.schemas.capa import CapaResponse
from app.schemas.inspection import (
    CreateCapaFromFindingRequest,
    InspectionCreate,
    InspectionItemCreate,
    InspectionItemResponse,
    InspectionItemUpdate,
    InspectionListResponse,
    InspectionResponse,
    InspectionUpdate,
)
from app.services.capa_service import is_capa_overdue
from app.services.common import NotFoundError
from app.services.inspection_service import (
    add_inspection_item,
    create_capa_from_finding,
    create_inspection,
    delete_inspection,
    get_inspection,
    list_inspections,
    update_inspection,
    update_inspection_item,
)

router = APIRouter(prefix="/inspections", tags=["Inspections & Audits"])


@router.post("", response_model=InspectionResponse, status_code=status.HTTP_201_CREATED)
def create_inspection_endpoint(
    payload: InspectionCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> InspectionResponse:
    site_id = context.resolve_write_site_id(payload.site_id)
    scoped_payload = payload.model_copy(update={"site_id": site_id})
    try:
        inspection = create_inspection(
            db,
            organisation_id=context.organisation_id,
            created_by=context.user_id,
            payload=scoped_payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return InspectionResponse.model_validate(inspection)


@router.get("", response_model=InspectionListResponse)
def list_inspections_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    inspection_status: Annotated[InspectionStatus | None, Query(alias="status")] = None,
    inspection_type: InspectionType | None = None,
    site_id: uuid.UUID | None = None,
) -> InspectionListResponse:
    effective_site_id = context.resolve_filter_site_id(site_id)
    items, total = list_inspections(
        db,
        organisation_id=context.organisation_id,
        limit=limit,
        offset=offset,
        status=inspection_status,
        inspection_type=inspection_type,
        site_id=effective_site_id,
    )
    return InspectionListResponse(
        items=[InspectionResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{inspection_id}", response_model=InspectionResponse)
def get_inspection_endpoint(
    inspection_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> InspectionResponse:
    try:
        inspection = get_inspection(
            db,
            inspection_id=inspection_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return InspectionResponse.model_validate(inspection)


@router.patch("/{inspection_id}", response_model=InspectionResponse)
def update_inspection_endpoint(
    inspection_id: uuid.UUID,
    payload: InspectionUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> InspectionResponse:
    if "site_id" in payload.model_fields_set and context.is_site_restricted:
        context.ensure_site_access(payload.site_id)
    try:
        inspection = update_inspection(
            db,
            inspection_id=inspection_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return InspectionResponse.model_validate(inspection)


@router.delete("/{inspection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inspection_endpoint(
    inspection_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ORG_WIDE_ROLES))],
) -> Response:
    try:
        delete_inspection(
            db,
            inspection_id=inspection_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{inspection_id}/items",
    response_model=InspectionItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_item_endpoint(
    inspection_id: uuid.UUID,
    payload: InspectionItemCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> InspectionItemResponse:
    try:
        item = add_inspection_item(
            db,
            inspection_id=inspection_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return InspectionItemResponse.model_validate(item)


@router.patch(
    "/{inspection_id}/items/{item_id}",
    response_model=InspectionItemResponse,
)
def update_item_endpoint(
    inspection_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: InspectionItemUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> InspectionItemResponse:
    try:
        item = update_inspection_item(
            db,
            inspection_id=inspection_id,
            item_id=item_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
            actor_id=context.user_id,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return InspectionItemResponse.model_validate(item)


@router.post(
    "/{inspection_id}/items/{item_id}/create-capa",
    response_model=CapaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a linked corrective CAPA directly from an inspection finding",
)
def create_capa_from_finding_endpoint(
    inspection_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: CreateCapaFromFindingRequest,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> CapaResponse:
    try:
        capa = create_capa_from_finding(
            db,
            inspection_id=inspection_id,
            item_id=item_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
            created_by=context.user_id,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    resp = CapaResponse.model_validate(capa)
    resp.is_overdue = is_capa_overdue(capa)
    return resp
