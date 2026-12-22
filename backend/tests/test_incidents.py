from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models import (
    Incident,
    IncidentSeverity,
    IncidentStatus,
    IncidentType,
    Organisation,
    Site,
    User,
)


@pytest.fixture
def client(db_session, monkeypatch):
    monkeypatch.setenv("ALLOW_DEV_HEADERS", "true")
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


def _seed_tenant(
    db_session,
    *,
    org_name: str,
    site_name: str,
    user_email: str,
    org_active: bool = True,
):
    org = Organisation(name=org_name, is_active=org_active)
    site = Site(name=site_name, location=f"{site_name} Compound", organisation=org)
    user = User(
        email=user_email,
        full_name="HSE Reporter",
        role="hse_officer",
        organisation=org,
        site=site,
    )
    db_session.add_all([org, site, user])
    db_session.flush()
    return org, site, user


def _headers(org_id: uuid.UUID, user_id: uuid.UUID | None = None) -> dict[str, str]:
    headers = {"X-Organisation-Id": str(org_id)}
    if user_id is not None:
        headers["X-User-Id"] = str(user_id)
    return headers


def _incident_payload(**overrides) -> dict:
    payload = {
        "title": "Slip hazard near loading dock",
        "description": "Hydraulic oil leaked from pallet jack onto walkway.",
        "location": "Loading Dock B",
        "incident_type": IncidentType.NEAR_MISS.value,
        "severity": IncidentSeverity.MEDIUM.value,
        "incident_datetime": "2026-11-30T08:45:00Z",
    }
    payload.update(overrides)
    return payload


def test_incidents_table_and_relationships(migrated_engine, db_session):
    tables = set(inspect(migrated_engine).get_table_names())
    assert "incidents" in tables

    org, site, user = _seed_tenant(
        db_session,
        org_name="Delta Energy",
        site_name="Port Harcourt Rig",
        user_email="reporter@delta.test",
    )
    incident = Incident(
        organisation=org,
        site=site,
        reporter=user,
        title="Valve pressure spike",
        description="Pressure exceeded normal threshold for 30 seconds.",
        location="Manifold 2",
        incident_type=IncidentType.EQUIPMENT_FAILURE.value,
        severity=IncidentSeverity.HIGH.value,
        incident_datetime=datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc),
    )
    db_session.add(incident)
    db_session.flush()

    assert incident in org.incidents
    assert incident in site.incidents
    assert incident in user.reported_incidents
    assert incident.organisation_id == org.id
    assert incident.site_id == site.id
    assert incident.reported_by == user.id
    assert incident.status == IncidentStatus.REPORTED.value


@pytest.mark.parametrize(
    "bad_overrides",
    [
        {"severity": "invalid_level"},
        {"incident_type": "invalid_type"},
        {"status": "invalid_status"},
    ],
)
def test_incident_db_constraints_enforced(db_session, bad_overrides):
    org, _, _ = _seed_tenant(
        db_session,
        org_name="Constraint Org",
        site_name="Main Plant",
        user_email="ops@constraint.test",
    )
    fields = {
        "organisation_id": org.id,
        "title": "Invalid enum constraint test",
        "description": "Should fail DB check constraint.",
        "location": "Line 1",
        "incident_type": IncidentType.OTHER.value,
        "severity": IncidentSeverity.LOW.value,
        "status": IncidentStatus.REPORTED.value,
        "incident_datetime": datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc),
    }
    fields.update(bad_overrides)
    bad_incident = Incident(**fields)
    db_session.add(bad_incident)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_create_incident_success(client, db_session):
    org, site, user = _seed_tenant(
        db_session,
        org_name="Apex Manufacturing",
        site_name="Ikeja Factory",
        user_email="safety@apex.test",
    )

    response = client.post(
        "/api/v1/incidents",
        json=_incident_payload(site_id=str(site.id)),
        headers=_headers(org.id, user.id),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["organisation_id"] == str(org.id)
    assert body["site_id"] == str(site.id)
    assert body["reported_by"] == str(user.id)
    assert body["status"] == IncidentStatus.REPORTED.value
    assert body["severity"] == IncidentSeverity.MEDIUM.value
    assert body["incident_type"] == IncidentType.NEAR_MISS.value
    assert "id" in body
    assert "created_at" in body
    assert "updated_at" in body


def test_create_incident_rejects_invalid_data(client, db_session):
    org, _, user = _seed_tenant(
        db_session,
        org_name="Validation Org",
        site_name="Site A",
        user_email="user@validation.test",
    )

    response = client.post(
        "/api/v1/incidents",
        json=_incident_payload(title="  ", severity="extreme"),
        headers=_headers(org.id, user.id),
    )
    assert response.status_code == 422

    missing_header = client.post("/api/v1/incidents", json=_incident_payload())
    assert missing_header.status_code == 401

    for disallowed_status in ("under_investigation", "resolved", "closed", "reported"):
        status_resp = client.post(
            "/api/v1/incidents",
            json=_incident_payload(status=disallowed_status),
            headers=_headers(org.id, user.id),
        )
        assert status_resp.status_code == 422


def test_create_incident_rejects_cross_org_user_and_site(client, db_session):
    org_a, _, _ = _seed_tenant(
        db_session,
        org_name="Org Alpha",
        site_name="Alpha Site",
        user_email="a@alpha.test",
    )
    org_b, site_b, user_b = _seed_tenant(
        db_session,
        org_name="Org Beta",
        site_name="Beta Site",
        user_email="b@beta.test",
    )

    wrong_user_resp = client.post(
        "/api/v1/incidents",
        json=_incident_payload(),
        headers=_headers(org_a.id, user_b.id),
    )
    assert wrong_user_resp.status_code == 403

    wrong_site_resp = client.post(
        "/api/v1/incidents",
        json=_incident_payload(site_id=str(site_b.id)),
        headers=_headers(org_a.id),
    )
    assert wrong_site_resp.status_code == 404


def test_inactive_org_and_inactive_user_rejected(client, db_session):
    inactive_org, _, inactive_org_user = _seed_tenant(
        db_session,
        org_name="Inactive Org",
        site_name="Closed Site",
        user_email="inactive_org@test.local",
        org_active=False,
    )
    inactive_org_resp = client.post(
        "/api/v1/incidents",
        json=_incident_payload(),
        headers=_headers(inactive_org.id, inactive_org_user.id),
    )
    assert inactive_org_resp.status_code == 403

    active_org, _, active_user = _seed_tenant(
        db_session,
        org_name="Active Org",
        site_name="Open Site",
        user_email="active_user@test.local",
    )
    active_user.is_active = False
    db_session.flush()

    inactive_user_resp = client.post(
        "/api/v1/incidents",
        json=_incident_payload(),
        headers=_headers(active_org.id, active_user.id),
    )
    assert inactive_user_resp.status_code == 403


def test_list_and_filter_incidents_isolated_by_organisation(client, db_session):
    org_a, _, user_a = _seed_tenant(
        db_session,
        org_name="Tenant One",
        site_name="Site One",
        user_email="one@tenant.test",
    )
    org_b, _, user_b = _seed_tenant(
        db_session,
        org_name="Tenant Two",
        site_name="Site Two",
        user_email="two@tenant.test",
    )

    base_dt = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    client.post(
        "/api/v1/incidents",
        json=_incident_payload(
            title="Org A Low Incident",
            severity="low",
            incident_type="unsafe_act",
            incident_datetime=base_dt.isoformat(),
        ),
        headers=_headers(org_a.id, user_a.id),
    )
    created_fire = client.post(
        "/api/v1/incidents",
        json=_incident_payload(
            title="Org A Critical Fire",
            severity="critical",
            incident_type="fire_or_explosion",
            incident_datetime=(base_dt + timedelta(days=2)).isoformat(),
        ),
        headers=_headers(org_a.id, user_a.id),
    ).json()
    assert created_fire["status"] == IncidentStatus.REPORTED.value
    client.patch(
        f"/api/v1/incidents/{created_fire['id']}",
        json={"status": "under_investigation"},
        headers=_headers(org_a.id, user_a.id),
    )
    client.post(
        "/api/v1/incidents",
        json=_incident_payload(
            title="Org B Critical Incident",
            severity="critical",
            incident_datetime=(base_dt + timedelta(days=3)).isoformat(),
        ),
        headers=_headers(org_b.id, user_b.id),
    )

    list_a = client.get("/api/v1/incidents", headers=_headers(org_a.id))
    assert list_a.status_code == 200
    data_a = list_a.json()
    assert data_a["total"] == 2
    assert [item["title"] for item in data_a["items"]] == [
        "Org A Critical Fire",
        "Org A Low Incident",
    ]
    assert all(item["organisation_id"] == str(org_a.id) for item in data_a["items"])

    filtered = client.get(
        "/api/v1/incidents",
        params={
            "severity": "critical",
            "status": "under_investigation",
            "incident_type": "fire_or_explosion",
        },
        headers=_headers(org_a.id),
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "Org A Critical Fire"

    paginated = client.get(
        "/api/v1/incidents",
        params={"limit": 1, "offset": 1},
        headers=_headers(org_a.id),
    )
    assert paginated.status_code == 200
    assert paginated.json()["total"] == 2
    assert len(paginated.json()["items"]) == 1
    assert paginated.json()["items"][0]["title"] == "Org A Low Incident"

    date_filtered = client.get(
        "/api/v1/incidents",
        params={
            "date_from": (base_dt + timedelta(days=1)).isoformat(),
            "date_to": (base_dt + timedelta(days=3)).isoformat(),
        },
        headers=_headers(org_a.id),
    )
    assert date_filtered.status_code == 200
    assert date_filtered.json()["total"] == 1
    assert date_filtered.json()["items"][0]["title"] == "Org A Critical Fire"

    bad_dates = client.get(
        "/api/v1/incidents",
        params={
            "date_from": (base_dt + timedelta(days=5)).isoformat(),
            "date_to": base_dt.isoformat(),
        },
        headers=_headers(org_a.id),
    )
    assert bad_dates.status_code == 422


def test_get_incident_not_found_and_cross_org_blocked(client, db_session):
    org_a, _, user_a = _seed_tenant(
        db_session,
        org_name="Get Org A",
        site_name="Get Site A",
        user_email="geta@org.test",
    )
    org_b, _, _ = _seed_tenant(
        db_session,
        org_name="Get Org B",
        site_name="Get Site B",
        user_email="getb@org.test",
    )

    created = client.post(
        "/api/v1/incidents",
        json=_incident_payload(),
        headers=_headers(org_a.id, user_a.id),
    ).json()
    incident_id = created["id"]

    ok_resp = client.get(
        f"/api/v1/incidents/{incident_id}", headers=_headers(org_a.id)
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["id"] == incident_id

    missing_resp = client.get(
        f"/api/v1/incidents/{uuid.uuid4()}", headers=_headers(org_a.id)
    )
    assert missing_resp.status_code == 404

    cross_org_resp = client.get(
        f"/api/v1/incidents/{incident_id}", headers=_headers(org_b.id)
    )
    assert cross_org_resp.status_code == 404


def test_update_incident_partial_validation_and_isolation(client, db_session):
    org_a, site_a, user_a = _seed_tenant(
        db_session,
        org_name="Update Org A",
        site_name="Update Site A",
        user_email="upa@org.test",
    )
    org_b, site_b, _ = _seed_tenant(
        db_session,
        org_name="Update Org B",
        site_name="Update Site B",
        user_email="upb@org.test",
    )

    created = client.post(
        "/api/v1/incidents",
        json=_incident_payload(site_id=str(site_a.id)),
        headers=_headers(org_a.id, user_a.id),
    ).json()
    incident_id = created["id"]

    patch_resp = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"status": "resolved", "severity": "high"},
        headers=_headers(org_a.id),
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["status"] == "resolved"
    assert updated["severity"] == "high"
    assert updated["title"] == created["title"]
    assert updated["site_id"] == str(site_a.id)

    clear_site_resp = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"site_id": None},
        headers=_headers(org_a.id),
    )
    assert clear_site_resp.status_code == 200
    assert clear_site_resp.json()["site_id"] is None

    cross_org_site_patch = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"site_id": str(site_b.id)},
        headers=_headers(org_a.id),
    )
    assert cross_org_site_patch.status_code == 404

    for protected_payload in (
        {"organisation_id": str(org_b.id)},
        {"reported_by": str(user_a.id)},
        {"id": str(uuid.uuid4())},
    ):
        protected_resp = client.patch(
            f"/api/v1/incidents/{incident_id}",
            json=protected_payload,
            headers=_headers(org_a.id),
        )
        assert protected_resp.status_code == 422

    null_title_resp = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"title": None},
        headers=_headers(org_a.id),
    )
    assert null_title_resp.status_code == 422

    invalid_resp = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"severity": "unknown"},
        headers=_headers(org_a.id),
    )
    assert invalid_resp.status_code == 422

    cross_org_patch = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"status": "closed"},
        headers=_headers(org_b.id),
    )
    assert cross_org_patch.status_code == 404

    still_resolved = client.get(
        f"/api/v1/incidents/{incident_id}", headers=_headers(org_a.id)
    ).json()
    assert still_resolved["status"] == "resolved"
    assert still_resolved["organisation_id"] == str(org_a.id)


def test_delete_incident_archives_and_blocks_cross_org(client, db_session):
    org_a, _, user_a = _seed_tenant(
        db_session,
        org_name="Delete Org A",
        site_name="Delete Site A",
        user_email="dela@org.test",
    )
    org_b, _, _ = _seed_tenant(
        db_session,
        org_name="Delete Org B",
        site_name="Delete Site B",
        user_email="delb@org.test",
    )

    created = client.post(
        "/api/v1/incidents",
        json=_incident_payload(),
        headers=_headers(org_a.id, user_a.id),
    ).json()
    incident_id = created["id"]

    cross_org_delete = client.delete(
        f"/api/v1/incidents/{incident_id}", headers=_headers(org_b.id)
    )
    assert cross_org_delete.status_code == 404

    delete_resp = client.delete(
        f"/api/v1/incidents/{incident_id}", headers=_headers(org_a.id)
    )
    assert delete_resp.status_code == 204

    after_get = client.get(
        f"/api/v1/incidents/{incident_id}", headers=_headers(org_a.id)
    )
    assert after_get.status_code == 404

    after_list = client.get("/api/v1/incidents", headers=_headers(org_a.id)).json()
    assert after_list["total"] == 0

    stored = db_session.scalar(
        select(Incident).where(Incident.id == uuid.UUID(incident_id))
    )
    assert stored is not None
    assert stored.deleted_at is not None
