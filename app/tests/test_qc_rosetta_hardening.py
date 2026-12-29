"""QC batch 2 — DEBT-29 / DEBT-30 hardening.

* DEBT-29: patient API (fhir/openehr/omop) and POST /patient/<guid>/convert
  are scoped to the caller's organisations; SU admins see all; else 403.
* DEBT-30: service key fails closed and is compared in constant time;
  AUTH_MODE / SECRET_KEY / DATABASE_URL boot guards; ?next= open-redirect
  and missing-OAuth-state rejection; /healthz no longer reveals auth_mode.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from werkzeug.middleware.proxy_fix import ProxyFix

from app import create_app
from app import auth as rosetta_auth
from app.models import db, ObservationCache, FhirRepresentation, OmopMeasurement
from app.routes import api as api_routes
from app.services import analysis_consent as ac

PAT = "7e1c2f00-0000-4000-8000-00000000d001"
OBS = "7e1c2f00-0000-4000-8000-00000000d002"
ORG_A = "7e1c2f00-0000-4000-8000-00000000a0a0"   # where the patient is cached
ORG_B = "7e1c2f00-0000-4000-8000-00000000b0b0"   # an unrelated care unit
USER = "7e1c2f00-0000-4000-8000-00000000e001"

_ENV_KEYS = ("AUTH_MODE", "SECRET_KEY", "DATABASE_URL", "ROSETTA_ENV",
             "ROSETTA_SERVICE_KEY", "SESSION_COOKIE_SECURE")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)


def _allow(*_a, **_kw):
    return {"allowed": [PAT], "excluded": []}


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "AUTH_MODE": "off",
        "IPS_BASE_URL": "http://ips.test",
    })
    with app.app_context():
        db.create_all()
        db.session.add(ObservationCache(
            guid=OBS, source_obs_guid=OBS, patient_guid=PAT, org_guid=ORG_A,
            concept_guid=OBS, concept_name="test", value=1.0, unit="mmol/L",
            observed_at=datetime.now(timezone.utc)))
        db.session.add(FhirRepresentation(
            patient_guid=PAT, resource_type="Observation",
            observation_cache_guid=OBS,
            resource_json={"resourceType": "Observation"}))
        now = datetime.now(timezone.utc)
        db.session.add(OmopMeasurement(
            observation_cache_guid=OBS, person_id=PAT,
            measurement_concept_id="0", measurement_date=now.date(),
            measurement_datetime=now))
        db.session.commit()
    return app


def _as_user(app, *, orgs, su=False):
    """Replace the AUTH_MODE=off dev SU with a chosen caller."""
    blob = dict(rosetta_auth._DEV_BLOB)
    blob["user_guid"] = USER
    blob["is_su_admin"] = su
    blob["affiliations"] = [
        {"affiliation_guid": f"aff-{i}", "role": "doctor", "care_unit_guid": o}
        for i, o in enumerate(orgs)]

    @app.before_request
    def _override():
        from flask import g
        g.access_blob = blob
        g.current_user = rosetta_auth._blob_to_user(blob)


# ---------------------------------------------------------------------------
# DEBT-29 — organisation scoping
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fmt", ["fhir", "openehr", "omop"])
def test_patient_api_cross_org_is_403(app, fmt):
    _as_user(app, orgs=[ORG_B])
    with patch.object(ac, "_analysis_filter",
                      side_effect=AssertionError("scope check must run first")):
        r = app.test_client().get(f"/api/v1/patient/{PAT}/{fmt}")
    assert r.status_code == 403


@pytest.mark.parametrize("fmt", ["fhir", "openehr", "omop"])
def test_patient_api_without_any_org_is_403(app, fmt):
    _as_user(app, orgs=[])
    r = app.test_client().get(f"/api/v1/patient/{PAT}/{fmt}")
    assert r.status_code == 403


def test_patient_api_unknown_patient_is_403_not_404_for_non_admin(app):
    _as_user(app, orgs=[ORG_A])
    r = app.test_client().get(
        "/api/v1/patient/7e1c2f00-0000-4000-8000-00000000ffff/fhir")
    assert r.status_code == 403


def test_patient_api_same_org_is_allowed(app):
    _as_user(app, orgs=[ORG_A])
    with patch.object(ac, "_analysis_filter", side_effect=_allow):
        r = app.test_client().get(f"/api/v1/patient/{PAT}/fhir")
    assert r.status_code == 200
    assert r.get_json()["total"] == 1


def test_patient_api_su_admin_sees_all(app):
    # default AUTH_MODE=off dev blob is SU with no organisations
    r = app.test_client().get(f"/api/v1/patient/{PAT}/fhir")
    assert r.status_code == 200


def test_convert_cross_org_is_403(app):
    _as_user(app, orgs=[ORG_B])
    with patch("app.routes.views.convert_patient_fhir",
               side_effect=AssertionError("must not convert")):
        r = app.test_client().post(f"/patient/{PAT}/convert")
    assert r.status_code == 403


def test_convert_same_org_is_allowed(app):
    _as_user(app, orgs=[ORG_A])
    with patch.object(ac, "_analysis_filter", side_effect=_allow), \
         patch("app.routes.views.convert_patient_fhir", return_value=1), \
         patch("app.routes.views.convert_patient_openehr", return_value=1), \
         patch("app.routes.views.convert_patient_omop", return_value=1):
        r = app.test_client().post(f"/patient/{PAT}/convert")
    assert r.status_code == 302
    assert f"/patient/{PAT}" in r.headers["Location"]


# ---------------------------------------------------------------------------
# DEBT-30 — service key
# ---------------------------------------------------------------------------

def _svc_client(key):
    return create_app({"TESTING": True, "AUTH_MODE": "off",
                       "ROSETTA_SERVICE_KEY": key}).test_client()


@pytest.mark.parametrize("path", ["/api/v1/openehr/realisable",
                                  "/api/v1/openehr/template-spec"])
@pytest.mark.parametrize("blank", ["", "   ", None])
def test_service_key_blank_fails_closed(path, blank):
    c = _svc_client(blank)
    assert c.post(path, json={"concept_guids": []}).status_code == 401
    assert c.post(path, json={"concept_guids": []},
                  headers={"X-Service-Key": ""}).status_code == 401
    assert c.post(path, json={"concept_guids": []},
                  headers={"X-Service-Key": "anything"}).status_code == 401


def test_service_key_wrong_and_right():
    c = _svc_client("s3cr3t-value")
    path = "/api/v1/openehr/realisable"
    assert c.post(path, json={"concept_guids": []},
                  headers={"X-Service-Key": "s3cr3t-valuX"}).status_code == 401
    assert c.post(path, json={"concept_guids": []},
                  headers={"X-Service-Key": "s3cr3t-value"}).status_code == 200


def test_service_key_uses_constant_time_compare():
    c = _svc_client("s3cr3t-value")
    with patch.object(api_routes.hmac, "compare_digest",
                      wraps=api_routes.hmac.compare_digest) as spy:
        r = c.post("/api/v1/openehr/realisable", json={"concept_guids": []},
                   headers={"X-Service-Key": "s3cr3t-value"})
    assert r.status_code == 200
    assert spy.called


# ---------------------------------------------------------------------------
# DEBT-30 — boot guards (INV-04 fail-closed)
# ---------------------------------------------------------------------------

GOOD_PROD = {
    "AUTH_MODE": "sso",
    "SECRET_KEY": "x" * 64,
    "DATABASE_URL": "postgresql+psycopg2://u:p@db:5432/rosetta_pdhc_db",
}


def _prod(**over):
    cfg = dict(GOOD_PROD)
    cfg.update(over)
    return create_app(cfg)


def test_prod_config_boots():
    app = _prod()
    assert app.config["AUTH_MODE"] == "sso"
    assert app.config["SESSION_COOKIE_SECURE"] is True


def test_auth_mode_defaults_to_sso():
    a = create_app({"TESTING": True})
    assert a.config["AUTH_MODE"] == "sso"


def test_auth_mode_env_defaults_to_sso_in_prod(monkeypatch):
    for k, v in GOOD_PROD.items():
        if k != "AUTH_MODE":
            monkeypatch.setenv(k, v)
    assert create_app().config["AUTH_MODE"] == "sso"


def test_auth_mode_off_refused_outside_dev():
    with pytest.raises(RuntimeError, match="AUTH_MODE"):
        _prod(AUTH_MODE="off")


def test_auth_mode_off_allowed_with_rosetta_env_development(monkeypatch):
    monkeypatch.setenv("ROSETTA_ENV", "development")
    a = create_app({"AUTH_MODE": "off"})
    assert a.config["AUTH_MODE"] == "off"


def test_flask_env_development_does_not_unlock_guards(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "development")
    with pytest.raises(RuntimeError, match="AUTH_MODE"):
        _prod(AUTH_MODE="off")


@pytest.mark.parametrize("secret", ["", "dev", "change-me", "changeme",
                                    "replace-me-with-random-string", "short"])
def test_placeholder_secret_key_refused(secret):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _prod(SECRET_KEY=secret)


@pytest.mark.parametrize("url", ["", "sqlite:///:memory:", "sqlite:////tmp/x.db"])
def test_empty_or_sqlite_database_refused(url):
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        _prod(DATABASE_URL=url)


def test_testing_gets_random_secret_not_dev():
    a = create_app({"TESTING": True})
    b = create_app({"TESTING": True})
    assert a.config["SECRET_KEY"] not in ("", "dev")
    assert a.config["SECRET_KEY"] != b.config["SECRET_KEY"]


def test_proxyfix_installed():
    assert isinstance(_prod().wsgi_app, ProxyFix)


def test_healthz_does_not_expose_auth_mode(app):
    r = app.test_client().get("/healthz")
    assert "auth_mode" not in (r.get_json() or {})


def test_metadata_describes_flat_openehr(app):
    body = app.test_client().get("/metadata").get_data(as_text=True)
    assert "report-result" not in body
    assert "FLAT" in body


# ---------------------------------------------------------------------------
# DEBT-30 — login redirect target + OAuth state
# ---------------------------------------------------------------------------

@pytest.fixture
def sso_app():
    a = create_app({
        "TESTING": True,
        "AUTH_MODE": "sso",
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SSO_BASE_URL": "https://sso.test",
        "SSO_CALLBACK_URL": "https://rosetta.test/auth/callback",
    })
    with a.app_context():
        db.create_all()
    return a


@pytest.mark.parametrize("evil", [
    "https://evil.example/x",
    "http://evil.example",
    "//evil.example/x",
    "/\\evil.example",
    "javascript:alert(1)",
    "evil.example",
    "/ok\r\nSet-Cookie: x=y",
])
def test_login_next_rejects_offsite(sso_app, evil):
    c = sso_app.test_client()
    r = c.get("/auth/login", query_string={"next": evil})
    assert r.status_code == 302
    with c.session_transaction() as s:
        assert s["sso_next"] == "/"


def test_login_next_keeps_relative_path(sso_app):
    c = sso_app.test_client()
    c.get("/auth/login", query_string={"next": f"/patient/{PAT}?tab=omop"})
    with c.session_transaction() as s:
        assert s["sso_next"] == f"/patient/{PAT}?tab=omop"


def test_loader_stores_relative_next(sso_app):
    c = sso_app.test_client()
    c.get(f"/patient/{PAT}", headers={"X-Forwarded-Proto": "https"})
    with c.session_transaction() as s:
        assert s["sso_next"] == f"/patient/{PAT}"


@pytest.mark.parametrize("state", [None, ""])
def test_callback_rejects_missing_state(sso_app, state):
    c = sso_app.test_client()
    qs = {"token": "t"}
    if state is not None:
        qs["state"] = state
    with patch("app.routes.auth.validate_sso_token",
               side_effect=AssertionError("must not validate")):
        r = c.get("/auth/callback", query_string=qs)
    assert r.status_code == 302
    assert "/auth/login" in r.headers["Location"]
    with c.session_transaction() as s:
        assert "sso_token" not in s


def test_callback_ignores_offsite_next_in_session(sso_app):
    c = sso_app.test_client()
    with c.session_transaction() as s:
        s["sso_state"] = "st-1"
        s["sso_next"] = "https://evil.example/x"
    blob = dict(rosetta_auth._DEV_BLOB)
    blob["user_guid"] = USER
    with patch("app.routes.auth.validate_sso_token", return_value=blob):
        r = c.get("/auth/callback", query_string={"token": "t", "state": "st-1"})
    assert r.status_code == 302
    assert r.headers["Location"] == "/"
