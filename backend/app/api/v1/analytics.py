from datetime import date
from typing import Annotated, Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import TenantContext, get_tenant_context
from app.db.session import get_db
from app.schemas.analytics import DashboardResponse, SummaryReportResponse
from app.services.analytics_service import (
    build_dashboard,
    build_summary_report,
    export_csv,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Reports"])


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    site_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DashboardResponse:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be earlier than or equal to date_to",
        )
    effective_site_id = context.resolve_filter_site_id(site_id)
    data = build_dashboard(
        db,
        organisation_id=context.organisation_id,
        site_id=effective_site_id,
        date_from=date_from,
        date_to=date_to,
    )
    return DashboardResponse(**data)


@router.get("/reports/summary", response_model=SummaryReportResponse)
def summary_report_endpoint(
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    site_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> SummaryReportResponse:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be earlier than or equal to date_to",
        )
    effective_site_id = context.resolve_filter_site_id(site_id)
    data = build_summary_report(
        db,
        organisation_id=context.organisation_id,
        site_id=effective_site_id,
        date_from=date_from,
        date_to=date_to,
    )
    return SummaryReportResponse(**data)


@router.get("/reports/export")
def export_report_endpoint(
    module: Literal["incidents", "hazards", "inspections", "capa"],
    db: Annotated[Session, Depends(get_db)],
    context: Annotated[TenantContext, Depends(get_tenant_context)],
    site_id: uuid.UUID | None = None,
) -> Response:
    effective_site_id = context.resolve_filter_site_id(site_id)
    csv_data = export_csv(
        db,
        organisation_id=context.organisation_id,
        module=module,
        site_id=effective_site_id,
    )
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="hse_{module}_report.csv"'
        },
    )
