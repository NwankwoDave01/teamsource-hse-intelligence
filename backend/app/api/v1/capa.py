from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import TenantContext, get_tenant_context, require_roles
from app.db.session import get_db
from app.models.capa import CapaAction, CapaActionType, CapaPriority, CapaStatus
from app.models.user import OPERATIONAL_ROLES, ORG_WIDE_ROLES
from app.schemas.capa import CapaCreate, CapaListResponse, CapaResponse, CapaUpdate
from app.services.capa_service import (
    create_capa,
    delete_capa,
    get_capa,
    is_capa_overdue,
    list_capas,
    update_capa,
)
from app.services.common import ForbiddenOperationError, NotFoundError

router = APIRouter(prefix="/capa", tags=["CAPA"])


def _to_response(capa: CapaAction) -> CapaResponse:
    resp = CapaResponse.model_validate(capa)
    resp.is_overdue = is_capa_overdue(capa)
    return resp


@router.post("", response_model=CapaResponse, status_code=status.HTTP_201_CREATED)
def create_capa_endpoint(
    payload: CapaCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(OPERATIONAL_ROLES))],
) -> CapaResponse:
    site_id = context.resolve_write_site_id(payload.site_id)
    scoped_payload = payload.model_copy(update={"site_id": site_id})
    try:
        capa = create_capa(
            db,
            organisation_id=context.organisation_id,
            created_by=context.user_id,
            payload=scoped_payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_response(capa)


@router.get("", response_model=CapaListResponse)
def list_capas_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    capa_status: Annotated[CapaStatus | None, Query(alias="status")] = None,
    priority: CapaPriority | None = None,
    action_type: CapaActionType | None = None,
    assigned_to: uuid.UUID | None = None,
    site_id: uuid.UUID | None = None,
    overdue_only: bool = False,
) -> CapaListResponse:
    effective_site_id = context.resolve_filter_site_id(site_id)
    items, total, overdue_count = list_capas(
        db,
        organisation_id=context.organisation_id,
        limit=limit,
        offset=offset,
        status=capa_status,
        priority=priority,
        action_type=action_type,
        assigned_to=assigned_to,
        site_id=effective_site_id,
        overdue_only=overdue_only,
    )
    return CapaListResponse(
        items=[_to_response(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
        overdue_count=overdue_count,
    )


@router.get("/{capa_id}", response_model=CapaResponse)
def get_capa_endpoint(
    capa_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> CapaResponse:
    try:
        capa = get_capa(
            db,
            capa_id=capa_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_response(capa)


@router.patch("/{capa_id}", response_model=CapaResponse)
def update_capa_endpoint(
    capa_id: uuid.UUID,
    payload: CapaUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> CapaResponse:
    if "site_id" in payload.model_fields_set and context.is_site_restricted:
        context.ensure_site_access(payload.site_id)
    try:
        capa = update_capa(
            db,
            capa_id=capa_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
            actor_id=context.user_id,
            actor_role=context.role,
            payload=payload,
        )
    except ForbiddenOperationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _to_response(capa)


@router.delete("/{capa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_capa_endpoint(
    capa_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(require_roles(ORG_WIDE_ROLES))],
) -> Response:
    try:
        delete_capa(
            db,
            capa_id=capa_id,
            organisation_id=context.organisation_id,
            scoped_site_id=context.effective_site_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
