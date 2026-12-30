"""T-0019: a Clinical Note's free text never enters rosetta."""
import json

import pytest

from app.services.gateway_client import CANONICAL_OBS_EXT, normalise

GUID = "00000000-0000-4000-8000-00000000c101"


def _obs(**over):
    return {"resourceType": "Observation", "id": "o-1",
            "subject": {"reference": "Patient/p-1"},
            "code": {"coding": [{"code": "concept-1", "display": "Glucose"}]},
            "valueQuantity": {"value": 5.0, "unit": "mmol/L"},
            "effectiveDateTime": "2026-01-01T08:00:00Z", **over}


@pytest.mark.parametrize("over", [
    {"code": {"coding": [{"system": "https://plan.pdhc.se/concepts", "code": GUID.upper()}]}},
    {"code": {"coding": [{"code": "x"}, {"system": "http://loinc.org", "code": "34109-9"}]}},
    {"category": [{"coding": [{"code": "clinical-note"}]}]},
    {"extension": [{"url": CANONICAL_OBS_EXT,
                    "valueString": json.dumps({"concept_guid": GUID, "value": "text"})}]},
])
def test_a_note_is_dropped_by_any_marker(over):
    assert normalise(_obs(valueString="Hemlig anteckning", **over), "org-1") is None


def test_other_observations_are_unchanged():
    n = normalise(_obs(category=[{"coding": [{"code": "laboratory"}]}]), "org-1")
    assert n is not None and n.value == 5.0
