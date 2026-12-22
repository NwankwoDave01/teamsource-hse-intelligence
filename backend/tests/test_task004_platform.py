from datetime import date, timedelta
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import app
from app.models import Organisation, Site, User, UserRole


@pytest.fixture
def client(db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_DEV_HEADERS", "false")
    get_settings.cache_clear()

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        subject=user.id, organisation_id=user.organisation_id, role=user.role
    )
    return {"Authorization": f"Bearer {token}"}


def _seed_org(db_session, name: str):
    org = Organisation(name=name, is_active=True)
    site_a = Site(name=f"{name} Site A", location="Location A", organisation=org)
    site_b = Site(name=f"{name} Site B", location="Location B", organisation=org)
    db_session.add_all([org, site_a, site_b])
    db_session.flush()

    pw = hash_password("SecretPass123!")
    admin = User(organisation_id=org.id, email=f"admin-{org.id.hex[:8]}@example.com", full_name="Org Admin", role=UserRole.ORG_ADMIN.value, password_hash=pw)
    manager = User(organisation_id=org.id, email=f"mgr-{org.id.hex[:8]}@example.com", full_name="HSE Manager", role=UserRole.HSE_MANAGER.value, password_hash=pw)
    officer_a = User(organisation_id=org.id, site_id=site_a.id, email=f"offa-{org.id.hex[:8]}@example.com", full_name="Officer A", role=UserRole.HSE_OFFICER.value, password_hash=pw)
    employee_a = User(organisation_id=org.id, site_id=site_a.id, email=f"empa-{org.id.hex[:8]}@example.com", full_name="Employee A", role=UserRole.EMPLOYEE.value, password_hash=pw)
    employee_b = User(organisation_id=org.id, site_id=site_b.id, email=f"empb-{org.id.hex[:8]}@example.com", full_name="Employee B", role=UserRole.EMPLOYEE.value, password_hash=pw)
    db_session.add_all([admin, manager, officer_a, employee_a, employee_b])
    db_session.flush()
    return org, site_a, site_b, admin, manager, officer_a, employee_a, employee_b


def test_task004_tables_created(migrated_engine):
    tables = set(inspect(migrated_engine).get_table_names())
    assert {
        "organisations",
        "sites",
        "users",
        "incidents",
        "hazards",
        "inspections",
        "inspection_items",
        "capa_actions",
        "notifications",
    } <= tables


def test_auth_register_login_me_and_dev_headers_blocked(client, db_session):
    org_name = f"Onboard Org {uuid.uuid4().hex[:6]}"
    email = f"founder-{uuid.uuid4().hex[:6]}@example.com"

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "organisation_name": org_name,
            "full_name": "Founder User",
            "email": email,
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    org_id = reg.json()["organisation"]["id"]
    assert reg.json()["user"]["role"] == UserRole.ORG_ADMIN.value

    # Dev header fallback MUST be rejected when ALLOW_DEV_HEADERS=false
    dev_header_attempt = client.get(
        "/api/v1/incidents", headers={"X-Organisation-Id": org_id}
    )
    assert dev_header_attempt.status_code == 401

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "wrong"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]

    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200
    assert me.json()["user"]["email"] == email

    ch = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "StrongPassword123!",
            "new_password": "NewPassword456!",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ch.status_code == 204
    assert client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "NewPassword456!"},
    ).status_code == 200


def test_rbac_and_site_restrictions_enforced(client, db_session):
    org_1, site_1a, site_1b, admin_1, manager_1, officer_1a, emp_1a, emp_1b = _seed_org(
        db_session, "RBAC Corp"
    )
    org_2, _, _, admin_2, *_ = _seed_org(db_session, "Other Corp")

    # Org admin cannot create teamsource_admin
    esc = client.post(
        "/api/v1/users",
        json={
            "email": f"bad-{uuid.uuid4().hex[:6]}@example.com",
            "full_name": "Bad Actor",
            "password": "Password123!",
            "role": "teamsource_admin",
        },
        headers=_bearer(admin_1),
    )
    assert esc.status_code == 403

    # Employee A reports an incident at Site A (auto-defaults to Site A & status=reported)
    inc_a = client.post(
        "/api/v1/incidents",
        json={
            "title": "Slippery walkway at Site A",
            "description": "Wet floor near entrance after washdown.",
            "location": "Entrance A",
            "incident_type": "near_miss",
            "severity": "medium",
            "incident_datetime": "2026-12-10T10:00:00Z",
        },
        headers=_bearer(emp_1a),
    )
    assert inc_a.status_code == 201
    inc_a_id = inc_a.json()["id"]
    assert inc_a.json()["site_id"] == str(site_1a.id)
    assert inc_a.json()["status"] == "reported"

    # Employee A cannot report for Site B
    cross_site_create = client.post(
        "/api/v1/incidents",
        json={
            "title": "Cross site attempt",
            "description": "Should be rejected by site scope.",
            "location": "Site B",
            "incident_type": "near_miss",
            "severity": "low",
            "incident_datetime": "2026-12-10T11:00:00Z",
            "site_id": str(site_1b.id),
        },
        headers=_bearer(emp_1a),
    )
    assert cross_site_create.status_code == 403

    # Employee B (Site B) cannot read Site A incident
    assert client.get(f"/api/v1/incidents/{inc_a_id}", headers=_bearer(emp_1b)).status_code == 404
    assert client.get("/api/v1/incidents", headers=_bearer(emp_1b)).json()["total"] == 0

    # Officer A (Site A) cannot filter by Site B
    assert (
        client.get(
            "/api/v1/incidents",
            params={"site_id": str(site_1b.id)},
            headers=_bearer(officer_1a),
        ).status_code
        == 403
    )

    # Employee A cannot change status or delete
    assert (
        client.patch(
            f"/api/v1/incidents/{inc_a_id}",
            json={"status": "closed"},
            headers=_bearer(emp_1a),
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/incidents/{inc_a_id}", headers=_bearer(officer_1a)).status_code == 403
    # Manager (org-wide) can see & close
    assert client.patch(
        f"/api/v1/incidents/{inc_a_id}",
        json={"status": "closed"},
        headers=_bearer(manager_1),
    ).status_code == 200

    # Cross-org admin blocked completely
    assert client.get(f"/api/v1/incidents/{inc_a_id}", headers=_bearer(admin_2)).status_code == 404
    assert (
        client.get(
            "/api/v1/incidents",
            headers={**_bearer(admin_2), "X-Organisation-Id": str(org_1.id)},
        ).status_code
        == 403
    )


def test_hazards_risk_scoring_matrix_and_notifications(client, db_session):
    _, site_a, _, admin, manager, officer_a, emp_a, _ = _seed_org(db_session, "Hazard Org")

    # Employee identifies a critical hazard (4 * 5 = 20 -> critical)
    haz = client.post(
        "/api/v1/hazards",
        json={
            "title": "Exposed high-voltage busbar",
            "description": "Missing protective shroud on distribution panel.",
            "location": "Switchgear Room",
            "category": "electrical",
            "likelihood": 4,
            "severity": 5,
            "review_date": (date.today() - timedelta(days=1)).isoformat(),
        },
        headers=_bearer(emp_a),
    )
    assert haz.status_code == 201
    h_data = haz.json()
    assert h_data["risk_score"] == 20
    assert h_data["risk_rating"] == "critical"
    assert h_data["site_id"] == str(site_a.id)

    # Manager received automatic high-risk notification
    notifs = client.get("/api/v1/notifications", headers=_bearer(manager)).json()
    assert notifs["unread_count"] >= 1
    assert any(n["notification_type"] == "hazard_high_risk" for n in notifs["items"])

    # Employee cannot update risk assessment
    assert (
        client.patch(
            f"/api/v1/hazards/{h_data['id']}",
            json={"likelihood": 1, "severity": 1},
            headers=_bearer(emp_a),
        ).status_code
        == 403
    )

    # Officer updates residual risk
    updated = client.patch(
        f"/api/v1/hazards/{h_data['id']}",
        json={"residual_likelihood": 1, "residual_severity": 3, "status": "mitigating"},
        headers=_bearer(officer_a),
    )
    assert updated.status_code == 200
    assert updated.json()["residual_risk_score"] == 3
    assert updated.json()["residual_risk_rating"] == "low"

    # Risk matrix reflects the active hazard
    matrix = client.get("/api/v1/hazards/risk-matrix", headers=_bearer(admin)).json()
    assert matrix["total_hazards"] == 1
    cell_4_5 = next(c for c in matrix["cells"] if c["likelihood"] == 4 and c["severity"] == 5)
    assert cell_4_5["count"] == 1


def test_inspections_capa_reminders_analytics_and_exports(client, db_session):
    _, site_a, _, admin, manager, officer_a, emp_a, _ = _seed_org(db_session, "Ops Org")

    # Create inspection with 2 checklist items
    ins = client.post(
        "/api/v1/inspections",
        json={
            "title": "Weekly Fire Safety Audit",
            "inspection_type": "fire_safety",
            "scheduled_date": date.today().isoformat(),
            "site_id": str(site_a.id),
            "inspector_id": str(officer_a.id),
            "items": [
                {"question": "Extinguishers charged?"},
                {"question": "Exits unobstructed?"},
            ],
        },
        headers=_bearer(manager),
    )
    assert ins.status_code == 201
    ins_id = ins.json()["id"]
    item_1_id = ins.json()["items"][0]["id"]
    item_2_id = ins.json()["items"][1]["id"]

    # Mark item 1 pass, item 2 fail -> score = 50.00, NC flagged
    r1 = client.patch(
        f"/api/v1/inspections/{ins_id}/items/{item_1_id}",
        json={"result": "pass"},
        headers=_bearer(officer_a),
    )
    assert r1.status_code == 200
    r2 = client.patch(
        f"/api/v1/inspections/{ins_id}/items/{item_2_id}",
        json={"result": "fail", "severity": "high"},
        headers=_bearer(officer_a),
    )
    assert r2.status_code == 200
    assert r2.json()["is_non_conformity"] is True

    fresh_ins = client.get(f"/api/v1/inspections/{ins_id}", headers=_bearer(manager)).json()
    assert float(fresh_ins["overall_score"]) == 50.0
    assert fresh_ins["status"] == "in_progress"

    # Complete inspection
    comp = client.patch(
        f"/api/v1/inspections/{ins_id}",
        json={"status": "completed"},
        headers=_bearer(officer_a),
    )
    assert comp.status_code == 200
    assert comp.json()["status"] == "completed"

    # One-click create CAPA from failed finding (overdue due date)
    capa_res = client.post(
        f"/api/v1/inspections/{ins_id}/items/{item_2_id}/create-capa",
        json={
            "assigned_to": str(emp_a.id),
            "due_date": (date.today() - timedelta(days=2)).isoformat(),
        },
        headers=_bearer(officer_a),
    )
    assert capa_res.status_code == 201
    capa = capa_res.json()
    assert capa["is_overdue"] is True
    assert capa["priority"] == "high"
    assert capa["inspection_item_id"] == item_2_id

    # Employee can submit assigned CAPA for verification, NOT close it
    assert (
        client.patch(
            f"/api/v1/capa/{capa['id']}",
            json={"status": "closed"},
            headers=_bearer(emp_a),
        ).status_code
        == 403
    )
    sub = client.patch(
        f"/api/v1/capa/{capa['id']}",
        json={
            "status": "pending_verification",
            "closure_notes": "Cleared exit doorway completely.",
            "closure_evidence": "Photo #EX-101",
        },
        headers=_bearer(emp_a),
    )
    assert sub.status_code == 200
    assert sub.json()["progress_percent"] == 100

    # Generate reminders BEFORE closing -> creates overdue reminder; second run is idempotent (0 new)
    rem1 = client.post("/api/v1/notifications/generate-reminders", headers=_bearer(manager)).json()
    assert rem1["overdue_capa_reminders"] >= 1
    rem2 = client.post("/api/v1/notifications/generate-reminders", headers=_bearer(manager)).json()
    assert rem2["created_count"] == 0

    # Manager verifies and closes CAPA
    closed = client.patch(
        f"/api/v1/capa/{capa['id']}",
        json={"status": "closed"},
        headers=_bearer(manager),
    )
    assert closed.status_code == 200
    assert closed.json()["verified_by"] == str(manager.id)
    assert closed.json()["is_overdue"] is False

    # Dashboard analytics computed from real DB rows
    dash = client.get("/api/v1/analytics/dashboard", headers=_bearer(admin)).json()
    assert dash["overview"]["completed_inspections"] == 1
    assert dash["overview"]["non_conformities"] == 1
    assert dash["overview"]["average_inspection_score"] == 50.0
    assert dash["overview"]["closed_capas"] == 1
    assert dash["overview"]["capa_closure_rate"] == 100.0

    # Summary report & CSV export
    report = client.get("/api/v1/analytics/reports/summary", headers=_bearer(admin))
    assert report.status_code == 200
    assert report.json()["organisation_name"] == "Ops Org"

    for module in ("incidents", "hazards", "inspections", "capa"):
        exp = client.get(f"/api/v1/analytics/reports/export?module={module}", headers=_bearer(admin))
        assert exp.status_code == 200
        assert "text/csv" in exp.headers["content-type"]

    # Mark all notifications read
    mark_all = client.post("/api/v1/notifications/read-all", headers=_bearer(manager))
    assert mark_all.status_code == 200
    assert client.get("/api/v1/notifications", headers=_bearer(manager)).json()["unread_count"] == 0


def test_site_with_assigned_users_cannot_be_deleted(client, db_session):
    _org, site_a, _site_b, admin, *_ = _seed_org(db_session, "Guarded Site Org")
    response = client.delete(f"/api/v1/sites/{site_a.id}", headers=_bearer(admin))
    assert response.status_code == 409


def test_csv_export_neutralises_formulas(client, db_session):
    _org, _a, _b, admin, *_ = _seed_org(db_session, "Csv Org")
    created = client.post(
        "/api/v1/incidents",
        headers=_bearer(admin),
        json={
            "title": "=HYPERLINK(1)", "description": "Formula in title", "location": "Yard",
            "incident_type": "other", "severity": "low", "incident_datetime": "2026-12-01T10:00:00Z",
        },
    )
    assert created.status_code == 201
    export = client.get("/api/v1/analytics/reports/export?module=incidents", headers=_bearer(admin))
    assert "'=HYPERLINK(1)" in export.text
