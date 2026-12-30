"""Client for gateway.pdhc — read observations for an organisation.

Reuses the same pattern as dashboard.pdhc: forwards the user's SSO bearer
token to gateway's /api/v1/observations endpoint. All matching is GUID-based
(Rule 18). Consumed payloads follow FHIR R5 Observation shape (Rule 15).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
import requests

# #500/#501: gateway carries the canonical typed observation as this extension so
# the openEHR projection reads the real typed value, not the lossy FHIR value[x].
CANONICAL_OBS_EXT = "urn:pdhc:fhir:extension:canonical-observation"

from app.models import db, ObservationCache, RefreshLog
from app.services.session_headers import outbound_session_headers


@dataclass
class NormalisedObservation:
    source_obs_guid: str
    patient_guid: str
    org_guid: str
    concept_guid: str
    concept_name: str
    value: float | None
    unit: str | None
    observed_at: datetime
    raw: dict


class GatewayClient:
    def __init__(self, token: str, base_url: str | None = None, timeout: float = 30.0):
        if not token:
            raise ValueError("GatewayClient requires an SSO bearer token")
        self.token = token
        self.base_url = (base_url or os.environ.get("GATEWAY_BASE_URL", "")).rstrip("/")
        self.timeout = timeout

    def _headers(self):
        return {
            "Accept": "application/fhir+json",
            "Authorization": f"Bearer {self.token}",
            **outbound_session_headers(),
        }

    def fetch_observations(self, org_guid: str) -> list[dict]:
        url = f"{self.base_url}/api/v1/observations"
        r = requests.get(url, params={"organization": org_guid},
                         headers=self._headers(), timeout=self.timeout)
        r.raise_for_status()
        bundle = r.json()
        return [e.get("resource", {}) for e in (bundle.get("entry") or [])]


def _canonical_from_resource(resource: dict) -> dict | None:
    """Extract the gateway canonical observation block, if present (#501)."""
    for ext in (resource.get("extension") or []):
        if ext.get("url") == CANONICAL_OBS_EXT and ext.get("valueString"):
            try:
                return json.loads(ext["valueString"])
            except (ValueError, TypeError):
                return None
    return None


#: T-0019: any ONE of these marks a PDHC Clinical Note.
NOTE_CONCEPT_GUID = "00000000-0000-4000-8000-00000000c101"
NOTE_LOINC = "34109-9"
NOTE_CATEGORY = "clinical-note"


def _codes(concept) -> set[str]:
    codings = concept.get("coding") if isinstance(concept, dict) else None
    return {str(c.get("code") or "").strip().lower()
            for c in (codings if isinstance(codings, list) else [])
            if isinstance(c, dict)}


def is_clinical_note(resource: dict) -> bool:
    """A Clinical Note is free text about a patient. rosetta serves analysis,
    so a note is never cached or re-represented here (T-0019). Fails closed:
    a note that lost its concept coding is still recognised."""
    canonical = _canonical_from_resource(resource)
    guid = canonical.get("concept_guid") if isinstance(canonical, dict) else None
    categories = resource.get("category")
    return (str(guid or "").strip().lower() == NOTE_CONCEPT_GUID
            or bool(_codes(resource.get("code")) & {NOTE_CONCEPT_GUID, NOTE_LOINC})
            or any(NOTE_CATEGORY in _codes(c)
                   for c in (categories if isinstance(categories, list) else [])))


def normalise(resource: dict, org_guid: str) -> NormalisedObservation | None:
    if resource.get("resourceType") != "Observation" or is_clinical_note(resource):
        return None
    obs_guid = resource.get("id")
    subject = (resource.get("subject") or {}).get("reference", "")
    patient_guid = subject.split("/")[-1] if subject else None
    coding = ((resource.get("code") or {}).get("coding") or [{}])[0]
    concept_name = coding.get("display", "") or (resource.get("code") or {}).get("text", "")

    # #501: prefer the canonical typed block (source-of-truth) over the lossy
    # FHIR value[x]. A categorical/boolean no longer silently becomes a number.
    canonical = _canonical_from_resource(resource)
    if canonical:
        concept_guid = canonical.get("concept_guid") or coding.get("code", "")
        raw_value = canonical.get("value")
        # observation_cache.value is Float — only numeric lands there; the full
        # typed value survives in `raw` for non-numeric renderers.
        value = float(raw_value) if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool) else None
        unit = canonical.get("unit") or canonical.get("unit_display")
        eff = canonical.get("effective_at")
    else:
        concept_guid = coding.get("code", "")
        vq = resource.get("valueQuantity") or {}
        value = vq.get("value")
        unit = vq.get("unit")
        eff = resource.get("effectiveDateTime")

    if eff:
        try:
            observed_at = datetime.fromisoformat(eff.replace("Z", "+00:00"))
        except ValueError:
            observed_at = datetime.now(timezone.utc)
    else:
        observed_at = datetime.now(timezone.utc)

    if not (obs_guid and patient_guid and concept_guid):
        return None
    return NormalisedObservation(
        source_obs_guid=obs_guid,
        patient_guid=patient_guid,
        org_guid=org_guid,
        concept_guid=concept_guid,
        concept_name=concept_name,
        value=value,
        unit=unit,
        observed_at=observed_at,
        raw=resource,
    )


def refresh_org(user_guid: str, org_guid: str, client: GatewayClient | None = None) -> RefreshLog:
    """Clear + repopulate ObservationCache for a single org."""
    client = client or GatewayClient(token="")
    log = RefreshLog(user_guid=user_guid, org_guid=org_guid, status="running")
    db.session.add(log)
    db.session.commit()
    try:
        resources = client.fetch_observations(org_guid)
        ObservationCache.query.filter_by(org_guid=org_guid).delete()
        count = 0
        for r in resources:
            n = normalise(r, org_guid)
            if not n:
                continue
            db.session.add(ObservationCache(
                source_obs_guid=n.source_obs_guid,
                patient_guid=n.patient_guid,
                org_guid=n.org_guid,
                concept_guid=n.concept_guid,
                concept_name=n.concept_name,
                value=n.value,
                unit=n.unit,
                observed_at=n.observed_at,
                raw=n.raw,
            ))
            count += 1
        log.rows_fetched = count
        log.status = "ok"
        log.finished_at = datetime.now(timezone.utc)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        log = db.session.get(RefreshLog, log.guid)
        log.status = "error"
        log.error = str(exc)
        log.finished_at = datetime.now(timezone.utc)
        db.session.commit()
        raise
    return log
