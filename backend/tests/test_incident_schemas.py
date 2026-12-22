from datetime import datetime, timezone
import uuid

import pytest
from pydantic import ValidationError

from app.models.incident import IncidentSeverity, IncidentStatus, IncidentType
from app.schemas.incident import IncidentCreate, IncidentUpdate


def test_incident_create_valid_and_strips_whitespace():
    payload = IncidentCreate(
        title="  Forklift near miss in bay 3  ",
        description="  Operator braked sharply to avoid pallet stack.  ",
        location="  Warehouse Bay 3  ",
        incident_type=IncidentType.NEAR_MISS,
        severity=IncidentSeverity.MEDIUM,
        incident_datetime=datetime(2026, 11, 30, 9, 30),
    )

    assert payload.title == "Forklift near miss in bay 3"
    assert payload.description == "Operator braked sharply to avoid pallet stack."
    assert payload.location == "Warehouse Bay 3"
    assert not hasattr(payload, "status")
    assert payload.incident_datetime.tzinfo == timezone.utc


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "   "},
        {"description": "   "},
        {"location": " "},
        {"incident_type": "alien_attack"},
        {"severity": "catastrophic"},
        {"status": "archived"},
        {"status": "reported"},
        {"status": "under_investigation"},
        {"status": "resolved"},
        {"status": "closed"},
        {"organisation_id": str(uuid.uuid4())},
        {"reported_by": str(uuid.uuid4())},
        {"id": str(uuid.uuid4())},
    ],
)
def test_incident_create_rejects_invalid_and_protected_fields(overrides):
    base = {
        "title": "Chemical spill near tank 4",
        "description": "Minor coolant leak contained with absorbent pads.",
        "location": "Plant A - Tank 4",
        "incident_type": "environmental_incident",
        "severity": "low",
        "incident_datetime": "2026-11-30T10:15:00Z",
    }
    base.update(overrides)

    with pytest.raises(ValidationError):
        IncidentCreate(**base)


def test_incident_update_partial_and_protected_fields():
    partial = IncidentUpdate(status=IncidentStatus.UNDER_INVESTIGATION)
    assert partial.model_dump(exclude_unset=True) == {
        "status": IncidentStatus.UNDER_INVESTIGATION
    }

    with pytest.raises(ValidationError):
        IncidentUpdate(title=None)

    with pytest.raises(ValidationError):
        IncidentUpdate(organisation_id=uuid.uuid4())

    with pytest.raises(ValidationError):
        IncidentUpdate(reported_by=uuid.uuid4())
