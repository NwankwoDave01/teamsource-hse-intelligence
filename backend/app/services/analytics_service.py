import csv
from datetime import date, datetime, time, timezone
import io
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.capa import CapaAction, CapaStatus
from app.models.hazard import Hazard, RiskRating
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.inspection import Inspection, InspectionItem, InspectionStatus
from app.models.organisation import Organisation
from app.models.site import Site


def _month_keys(num_months: int = 6) -> list[str]:
    today = date.today()
    keys: list[str] = []
    year = today.year
    month = today.month
    for _ in range(num_months):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    keys.reverse()
    return keys


def _safe_cell(value: object) -> object:
    """Stop spreadsheet apps from running user text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


class _SafeWriter:
    def __init__(self, buffer: io.StringIO) -> None:
        self._writer = csv.writer(buffer)

    def writerow(self, row: list) -> None:
        self._writer.writerow([_safe_cell(v) for v in row])


def _count_group(db: Session, column, filters: list) -> list[dict]:
    rows = db.execute(
        select(column, func.count()).where(*filters).group_by(column).order_by(column)
    ).all()
    return [{"key": str(row[0]), "count": int(row[1])} for row in rows]


def build_dashboard(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    site_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    today = date.today()

    inc_filters = [Incident.organisation_id == organisation_id, Incident.deleted_at.is_(None)]
    haz_filters = [Hazard.organisation_id == organisation_id, Hazard.deleted_at.is_(None)]
    ins_filters = [Inspection.organisation_id == organisation_id, Inspection.deleted_at.is_(None)]
    capa_filters = [CapaAction.organisation_id == organisation_id, CapaAction.deleted_at.is_(None)]

    if site_id is not None:
        inc_filters.append(Incident.site_id == site_id)
        haz_filters.append(Hazard.site_id == site_id)
        ins_filters.append(Inspection.site_id == site_id)
        capa_filters.append(CapaAction.site_id == site_id)

    if date_from is not None:
        dt_from = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        inc_filters.append(Incident.incident_datetime >= dt_from)
        haz_filters.append(Hazard.created_at >= dt_from)
        ins_filters.append(Inspection.scheduled_date >= date_from)
        capa_filters.append(CapaAction.created_at >= dt_from)

    if date_to is not None:
        dt_to = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        inc_filters.append(Incident.incident_datetime <= dt_to)
        haz_filters.append(Hazard.created_at <= dt_to)
        ins_filters.append(Inspection.scheduled_date <= date_to)
        capa_filters.append(CapaAction.created_at <= dt_to)

    # Incidents KPIs
    total_incidents = db.scalar(select(func.count()).select_from(Incident).where(*inc_filters)) or 0
    open_incidents = db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(
            *inc_filters,
            Incident.status.in_(
                [IncidentStatus.REPORTED.value, IncidentStatus.UNDER_INVESTIGATION.value]
            ),
        )
    ) or 0
    critical_high_incidents = db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(
            *inc_filters,
            Incident.severity.in_(
                [IncidentSeverity.HIGH.value, IncidentSeverity.CRITICAL.value]
            ),
        )
    ) or 0

    # Hazards KPIs
    total_hazards = db.scalar(select(func.count()).select_from(Hazard).where(*haz_filters)) or 0
    high_critical_hazards = db.scalar(
        select(func.count())
        .select_from(Hazard)
        .where(
            *haz_filters,
            Hazard.risk_rating.in_([RiskRating.HIGH.value, RiskRating.CRITICAL.value]),
        )
    ) or 0

    # Inspections KPIs
    total_inspections = db.scalar(select(func.count()).select_from(Inspection).where(*ins_filters)) or 0
    completed_inspections = db.scalar(
        select(func.count())
        .select_from(Inspection)
        .where(*ins_filters, Inspection.status == InspectionStatus.COMPLETED.value)
    ) or 0
    avg_score_raw = db.scalar(
        select(func.avg(Inspection.overall_score)).where(
            *ins_filters, Inspection.overall_score.is_not(None)
        )
    )
    avg_score = round(float(avg_score_raw), 2) if avg_score_raw is not None else None

    nc_stmt = (
        select(func.count())
        .select_from(InspectionItem)
        .join(Inspection, Inspection.id == InspectionItem.inspection_id)
        .where(*ins_filters, InspectionItem.is_non_conformity.is_(True))
    )
    non_conformities = db.scalar(nc_stmt) or 0

    # CAPA KPIs
    total_capas = db.scalar(select(func.count()).select_from(CapaAction).where(*capa_filters)) or 0
    closed_capas = db.scalar(
        select(func.count())
        .select_from(CapaAction)
        .where(*capa_filters, CapaAction.status == CapaStatus.CLOSED.value)
    ) or 0
    open_capas = db.scalar(
        select(func.count())
        .select_from(CapaAction)
        .where(
            *capa_filters,
            CapaAction.status.in_(
                [
                    CapaStatus.OPEN.value,
                    CapaStatus.IN_PROGRESS.value,
                    CapaStatus.PENDING_VERIFICATION.value,
                ]
            ),
        )
    ) or 0
    overdue_capas = db.scalar(
        select(func.count())
        .select_from(CapaAction)
        .where(
            *capa_filters,
            CapaAction.status.notin_([CapaStatus.CLOSED.value, CapaStatus.CANCELLED.value]),
            CapaAction.due_date < today,
        )
    ) or 0
    closure_rate = round((closed_capas / total_capas) * 100.0, 1) if total_capas > 0 else 0.0

    # Monthly trends (last 6 months)
    months = _month_keys(6)
    inc_by_month: dict[str, int] = {m: 0 for m in months}
    haz_by_month: dict[str, int] = {m: 0 for m in months}
    ins_by_month: dict[str, int] = {m: 0 for m in months}

    for dt in db.scalars(select(Incident.incident_datetime).where(*inc_filters)).all():
        key = dt.strftime("%Y-%m")
        if key in inc_by_month:
            inc_by_month[key] += 1
    for dt in db.scalars(select(Hazard.created_at).where(*haz_filters)).all():
        key = dt.strftime("%Y-%m")
        if key in haz_by_month:
            haz_by_month[key] += 1
    for d in db.scalars(select(Inspection.scheduled_date).where(*ins_filters)).all():
        key = d.strftime("%Y-%m")
        if key in ins_by_month:
            ins_by_month[key] += 1

    monthly_trend = [
        {
            "month": m,
            "incidents": inc_by_month[m],
            "hazards": haz_by_month[m],
            "inspections": ins_by_month[m],
        }
        for m in months
    ]

    # Site performance breakdown
    site_filters = [Site.organisation_id == organisation_id]
    if site_id is not None:
        site_filters.append(Site.id == site_id)
    sites = list(db.scalars(select(Site).where(*site_filters).order_by(Site.name)).all())

    site_performance = []
    for s in sites:
        s_inc_total = db.scalar(
            select(func.count()).select_from(Incident).where(*inc_filters, Incident.site_id == s.id)
        ) or 0
        s_inc_open = db.scalar(
            select(func.count()).select_from(Incident).where(
                *inc_filters,
                Incident.site_id == s.id,
                Incident.status.in_([IncidentStatus.REPORTED.value, IncidentStatus.UNDER_INVESTIGATION.value]),
            )
        ) or 0
        s_haz_high = db.scalar(
            select(func.count()).select_from(Hazard).where(
                *haz_filters,
                Hazard.site_id == s.id,
                Hazard.risk_rating.in_([RiskRating.HIGH.value, RiskRating.CRITICAL.value]),
            )
        ) or 0
        s_ins_done = db.scalar(
            select(func.count()).select_from(Inspection).where(
                *ins_filters,
                Inspection.site_id == s.id,
                Inspection.status == InspectionStatus.COMPLETED.value,
            )
        ) or 0
        s_capa_overdue = db.scalar(
            select(func.count()).select_from(CapaAction).where(
                *capa_filters,
                CapaAction.site_id == s.id,
                CapaAction.status.notin_([CapaStatus.CLOSED.value, CapaStatus.CANCELLED.value]),
                CapaAction.due_date < today,
            )
        ) or 0
        site_performance.append(
            {
                "site_id": s.id,
                "site_name": s.name,
                "total_incidents": s_inc_total,
                "open_incidents": s_inc_open,
                "high_risk_hazards": s_haz_high,
                "completed_inspections": s_ins_done,
                "overdue_capas": s_capa_overdue,
            }
        )

    return {
        "overview": {
            "total_incidents": total_incidents,
            "open_incidents": open_incidents,
            "critical_high_incidents": critical_high_incidents,
            "total_hazards": total_hazards,
            "high_critical_hazards": high_critical_hazards,
            "total_inspections": total_inspections,
            "completed_inspections": completed_inspections,
            "average_inspection_score": avg_score,
            "non_conformities": non_conformities,
            "total_capas": total_capas,
            "open_capas": open_capas,
            "overdue_capas": overdue_capas,
            "closed_capas": closed_capas,
            "capa_closure_rate": closure_rate,
        },
        "incidents_by_severity": _count_group(db, Incident.severity, inc_filters),
        "incidents_by_status": _count_group(db, Incident.status, inc_filters),
        "incidents_by_type": _count_group(db, Incident.incident_type, inc_filters),
        "hazards_by_risk_rating": _count_group(db, Hazard.risk_rating, haz_filters),
        "hazards_by_category": _count_group(db, Hazard.category, haz_filters),
        "inspections_by_status": _count_group(db, Inspection.status, ins_filters),
        "capas_by_status": _count_group(db, CapaAction.status, capa_filters),
        "capas_by_priority": _count_group(db, CapaAction.priority, capa_filters),
        "monthly_trend": monthly_trend,
        "site_performance": site_performance,
    }


def build_summary_report(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    site_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    org = db.scalar(select(Organisation).where(Organisation.id == organisation_id))
    dash = build_dashboard(
        db,
        organisation_id=organisation_id,
        site_id=site_id,
        date_from=date_from,
        date_to=date_to,
    )
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "date_from": date_from,
        "date_to": date_to,
        "site_id": site_id,
        "organisation_name": org.name if org else "Unknown",
        "overview": dash["overview"],
        "incidents_by_severity": dash["incidents_by_severity"],
        "hazards_by_risk_rating": dash["hazards_by_risk_rating"],
        "capas_by_status": dash["capas_by_status"],
        "site_performance": dash["site_performance"],
    }


def export_csv(
    db: Session,
    *,
    organisation_id: uuid.UUID,
    module: str,
    site_id: uuid.UUID | None = None,
) -> str:
    buf = io.StringIO()
    writer = _SafeWriter(buf)

    if module == "incidents":
        filters = [Incident.organisation_id == organisation_id, Incident.deleted_at.is_(None)]
        if site_id is not None:
            filters.append(Incident.site_id == site_id)
        writer.writerow(["ID", "Title", "Type", "Severity", "Status", "Location", "Incident Datetime", "Site ID"])
        for row in db.scalars(select(Incident).where(*filters).order_by(Incident.incident_datetime.desc())).all():
            writer.writerow([row.id, row.title, row.incident_type, row.severity, row.status, row.location, row.incident_datetime.isoformat(), row.site_id or ""])
    elif module == "hazards":
        filters = [Hazard.organisation_id == organisation_id, Hazard.deleted_at.is_(None)]
        if site_id is not None:
            filters.append(Hazard.site_id == site_id)
        writer.writerow(["ID", "Title", "Category", "Likelihood", "Severity", "Risk Score", "Risk Rating", "Status", "Location", "Review Date"])
        for row in db.scalars(select(Hazard).where(*filters).order_by(Hazard.risk_score.desc())).all():
            writer.writerow([row.id, row.title, row.category, row.likelihood, row.severity, row.risk_score, row.risk_rating, row.status, row.location, row.review_date or ""])
    elif module == "inspections":
        filters = [Inspection.organisation_id == organisation_id, Inspection.deleted_at.is_(None)]
        if site_id is not None:
            filters.append(Inspection.site_id == site_id)
        writer.writerow(["ID", "Title", "Type", "Status", "Scheduled Date", "Completed Date", "Overall Score", "Site ID"])
        for row in db.scalars(select(Inspection).where(*filters).order_by(Inspection.scheduled_date.desc())).all():
            writer.writerow([row.id, row.title, row.inspection_type, row.status, row.scheduled_date, row.completed_date or "", row.overall_score or "", row.site_id or ""])
    elif module == "capa":
        filters = [CapaAction.organisation_id == organisation_id, CapaAction.deleted_at.is_(None)]
        if site_id is not None:
            filters.append(CapaAction.site_id == site_id)
        writer.writerow(["ID", "Title", "Action Type", "Priority", "Status", "Due Date", "Progress %", "Site ID", "Assigned To"])
        for row in db.scalars(select(CapaAction).where(*filters).order_by(CapaAction.due_date.asc())).all():
            writer.writerow([row.id, row.title, row.action_type, row.priority, row.status, row.due_date, row.progress_percent, row.site_id or "", row.assigned_to or ""])
    else:
        raise ValueError(f"Unsupported export module: {module}")

    return buf.getvalue()
