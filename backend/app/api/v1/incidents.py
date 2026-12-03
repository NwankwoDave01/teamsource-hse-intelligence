from datetime import datetime, timezone
from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import TenantContext, get_tenant_context
from app.db.session import get_db
from app.models.incident import IncidentSeverity, IncidentStatus, IncidentType
from app.schemas.incident import (
    IncidentCreate,
    IncidentListResponse,
    IncidentResponse,
    IncidentUpdate,
)
from app.services.incident_service import (
    IncidentNotFoundError,
    InvalidSiteReferenceError,
    create_incident,
    delete_incident,
    get_incident,
    list_incidents,
    update_incident,
)

router = APIRouter(prefix="/incidents", tags=["Incidents"])


def _normalize_query_datetime(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a new HSE incident",
)
def create_incident_endpoint(
    payload: IncidentCreate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> IncidentResponse:
    try:
        incident = create_incident(
            db,
            organisation_id=context.organisation_id,
            reported_by=context.user_id,
            payload=payload,
        )
    except InvalidSiteReferenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return IncidentResponse.model_validate(incident)


@router.get(
    "",
    response_model=IncidentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List incidents for the active organisation",
)
def list_incidents_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    severity: IncidentSeverity | None = None,
    incident_status: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    incident_type: IncidentType | None = None,
    site_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> IncidentListResponse:
    normalized_from = _normalize_query_datetime(date_from)
    normalized_to = _normalize_query_datetime(date_to)
    if (
        normalized_from is not None
        and normalized_to is not None
        and normalized_from > normalized_to
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be earlier than or equal to date_to",
        )

    items, total = list_incidents(
        db,
        organisation_id=context.organisation_id,
        limit=limit,
        offset=offset,
        severity=severity,
        status=incident_status,
        incident_type=incident_type,
        site_id=site_id,
        date_from=normalized_from,
        date_to=normalized_to,
    )
    return IncidentListResponse(
        items=[IncidentResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a single incident",
)
def get_incident_endpoint(
    incident_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> IncidentResponse:
    try:
        incident = get_incident(
            db,
            incident_id=incident_id,
            organisation_id=context.organisation_id,
        )
    except IncidentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return IncidentResponse.model_validate(incident)


@router.patch(
    "/{incident_id}",
    response_model=IncidentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update an incident",
)
def update_incident_endpoint(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> IncidentResponse:
    try:
        incident = update_incident(
            db,
            incident_id=incident_id,
            organisation_id=context.organisation_id,
            payload=payload,
        )
    except (IncidentNotFoundError, InvalidSiteReferenceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return IncidentResponse.model_validate(incident)


@router.delete(
    "/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archive (soft-delete) an incident",
)
def delete_incident_endpoint(
    incident_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Response:
    try:
        delete_incident(
            db,
            incident_id=incident_id,
            organisation_id=context.organisation_id,
        )
    except IncidentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
