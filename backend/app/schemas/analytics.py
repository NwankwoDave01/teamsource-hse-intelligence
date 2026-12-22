from datetime import date
import uuid

from pydantic import BaseModel


class CountBucket(BaseModel):
    key: str
    count: int


class MonthlyTrendPoint(BaseModel):
    month: str
    incidents: int
    hazards: int
    inspections: int


class SitePerformanceRow(BaseModel):
    site_id: uuid.UUID | None
    site_name: str
    total_incidents: int
    open_incidents: int
    high_risk_hazards: int
    completed_inspections: int
    overdue_capas: int


class DashboardOverview(BaseModel):
    total_incidents: int
    open_incidents: int
    critical_high_incidents: int
    total_hazards: int
    high_critical_hazards: int
    total_inspections: int
    completed_inspections: int
    average_inspection_score: float | None
    non_conformities: int
    total_capas: int
    open_capas: int
    overdue_capas: int
    closed_capas: int
    capa_closure_rate: float


class DashboardResponse(BaseModel):
    overview: DashboardOverview
    incidents_by_severity: list[CountBucket]
    incidents_by_status: list[CountBucket]
    incidents_by_type: list[CountBucket]
    hazards_by_risk_rating: list[CountBucket]
    hazards_by_category: list[CountBucket]
    inspections_by_status: list[CountBucket]
    capas_by_status: list[CountBucket]
    capas_by_priority: list[CountBucket]
    monthly_trend: list[MonthlyTrendPoint]
    site_performance: list[SitePerformanceRow]


class SummaryReportResponse(BaseModel):
    generated_at: str
    date_from: date | None
    date_to: date | None
    site_id: uuid.UUID | None
    organisation_name: str
    overview: DashboardOverview
    incidents_by_severity: list[CountBucket]
    hazards_by_risk_rating: list[CountBucket]
    capas_by_status: list[CountBucket]
    site_performance: list[SitePerformanceRow]
