import os
import logging
import secrets
from datetime import datetime, timezone
from flask import Flask, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_migrate import Migrate
from app.models import db
from app.eps_env import eps_env


def _results_dir():
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ_results")
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "results", ts))
    os.makedirs(root, exist_ok=True)
    return root


# DEBT-30 / INV-04 — values that must never sign a production session.
_PLACEHOLDER_SECRETS = {
    "dev", "development", "secret", "changeme", "change-me", "change_me",
    "replace-me", "replace-me-with-random-string", "test", "testing",
}
# Only these switch the boot guards off. FLASK_ENV is deliberately NOT one of
# them: the live .env still carries a stale FLASK_ENV=development.
_DEV_ENVS = {"development", "dev", "test", "testing"}


def _is_dev_or_test(app) -> bool:
    if app.config.get("TESTING"):
        return True
    return (os.environ.get("ROSETTA_ENV", "").strip().lower() in _DEV_ENVS)


def _enforce_boot_guards(app) -> None:
    """INV-04 fail-closed: refuse to boot an insecure production config.

    Outside testing/development (TESTING=True or ROSETTA_ENV=development):
    AUTH_MODE must be "sso", SECRET_KEY must be a real value, and
    DATABASE_URL must be set and not SQLite. Inside dev/test an empty
    SECRET_KEY gets a random per-process key instead of a guessable one.
    """
    secret = (app.config.get("SECRET_KEY") or "").strip()
    if _is_dev_or_test(app):
        if not secret:
            app.config["SECRET_KEY"] = secrets.token_hex(32)
        return
    problems = []
    if app.config.get("AUTH_MODE") != "sso":
        problems.append("AUTH_MODE must be 'sso' (AUTH_MODE=off is dev/test only)")
    if not secret or secret.lower() in _PLACEHOLDER_SECRETS or len(secret) < 16:
        problems.append("SECRET_KEY is empty, a placeholder or too short")
    db_url = (app.config.get("DATABASE_URL") or "").strip()
    if not db_url or db_url.lower().startswith("sqlite"):
        problems.append("DATABASE_URL is empty or SQLite")
    if problems:
        raise RuntimeError(
            "rosetta.pdhc refuses to start (INV-04 fail-closed): "
            + "; ".join(problems)
            + ". Set ROSETTA_ENV=development for local development.")


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        DATABASE_URL=os.environ.get("DATABASE_URL", ""),
        # DEBT-30: fail closed — SSO unless explicitly switched off (dev/test only).
        AUTH_MODE=os.environ.get("AUTH_MODE", "sso").strip().lower() or "sso",
        GATEWAY_BASE_URL=os.environ.get("GATEWAY_BASE_URL", ""),
        # #422 — consent verdicts (analysis-filter) come from eps.pdhc
        # (formerly ips.pdhc). #1018: EPS_BASE_URL first, the deprecated
        # IPS_BASE_URL as fallback; the config key keeps its old name.
        IPS_BASE_URL=eps_env("BASE_URL", ""),
        DEFAULT_ORG_GUIDS=os.environ.get("DEFAULT_ORG_GUIDS", ""),
        # #523 — inbound service key for the openEHR-realisability endpoint
        # (plan.pdhc proxies to it). Unset = open (dev); set = required.
        ROSETTA_SERVICE_KEY=os.environ.get("ROSETTA_SERVICE_KEY", ""),
        # #505 — openEHR EHR subject namespace (contractual, agreed with the CDR).
        OPENEHR_SUBJECT_NAMESPACE=os.environ.get(
            "OPENEHR_SUBJECT_NAMESPACE", "urn:pdhc:patient-guid"),
        # #506 — openEHR delivery client. OFF by default: wiring ships before the
        # sandbox is live, and delivery is a hard no-op until this is truthy.
        OPENEHR_DELIVERY_ENABLED=os.environ.get(
            "OPENEHR_DELIVERY_ENABLED", "").strip().lower() in ("1", "true", "yes"),
        OPENEHR_DELIVERY_TRANSPORT=os.environ.get("OPENEHR_DELIVERY_TRANSPORT", "asha"),
        OEHR_BASE=os.environ.get("OEHR_BASE", ""),
        OEHR_USER=os.environ.get("OEHR_USER", ""),
        OEHR_PASS=os.environ.get("OEHR_PASS", ""),
        OEHR_INSTANCE=os.environ.get("OEHR_INSTANCE", "cdr1"),
        OEHR_TOKEN=os.environ.get("OEHR_TOKEN", ""),  # reserved for spec_rest transport
        # #1058 — disclosures (BALP AuditEvent) to record.pdhc. NO default:
        # unset reads as unset and is named on the outbox row
        # ("record_not_configured: RECORD_BASE_URL unset"), never a guessed URL.
        RECORD_BASE_URL=os.environ.get("RECORD_BASE_URL", ""),
        RECORD_DISCLOSURE_KEY=os.environ.get("RECORD_DISCLOSURE_KEY", ""),
    )
    if config:
        app.config.update(config)
    _enforce_boot_guards(app)

    # DEBT-30: nginx terminates TLS and proxies to gunicorn; trust exactly one
    # hop of X-Forwarded-For/-Proto/-Host so url_for/request.url are https.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.config["SQLALCHEMY_DATABASE_URI"] = app.config.get("DATABASE_URL") or "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # ---- #816: session cookie hardening ------------------------------
    # This cookie carries the SSO token and the access blob. nginx terminates
    # TLS and proxies plain HTTP to gunicorn, so Flask sees an http request
    # and cannot infer Secure; it has to be set deliberately. The vhost's
    # `return 301 https://` does not close the gap — a browser holding a
    # non-Secure cookie attaches it to the cleartext request and only THEN
    # gets the redirect. HSTS prevents that first request and is absent from
    # rosetta.pdhc.se.conf (operator-only, #816 Part B).
    #
    # Read AFTER the `config` override above, so a test passing AUTH_MODE in
    # the mapping gets a consistent answer.
    #
    # SESSION_COOKIE_SECURE in the environment overrides it, for debugging a
    # logged-in page on 127.0.0.1:9092 through an ssh forward, which is plain
    # HTTP. An EMPTY value counts as unset, not false.
    _cookie_secure = os.environ.get("SESSION_COOKIE_SECURE", "").strip()
    app.config["SESSION_COOKIE_SECURE"] = (
        _cookie_secure.lower() in ("1", "true", "yes") if _cookie_secure
        else app.config.get("AUTH_MODE", "off") != "off")
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    # 'Lax', NOT 'Strict', and load-bearing: SSO login finishes with a
    # top-level GET redirect from sso.pdhc.se back to this service's
    # callback. Lax sends the cookie on a top-level navigation; Strict
    # withholds it and breaks login with no error anyone can read.
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config.setdefault("SSO_BASE_URL", os.environ.get("SSO_BASE_URL", ""))
    app.config.setdefault("SSO_CLIENT_ID", os.environ.get("SSO_CLIENT_ID", ""))
    app.config.setdefault("SSO_CLIENT_SECRET", os.environ.get("SSO_CLIENT_SECRET", ""))
    app.config.setdefault("SSO_CALLBACK_URL", os.environ.get("SSO_CALLBACK_URL", ""))
    db.init_app(app)
    Migrate(app, db, directory=os.path.join(os.path.dirname(__file__), "migrations"))

    from app.auth import install_request_loader
    install_request_loader(app)
    from app.services.disclosure import register_cli as register_disclosure_cli
    register_disclosure_cli(app)

    from app.routes.views import bp as views_bp
    from app.routes.api import bp as api_bp
    from app.routes.auth import bp as auth_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    log_dir = _results_dir()
    handler = logging.FileHandler(os.path.join(log_dir, "app.log"))
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)

    @app.get("/healthz")
    def healthz():
        # CORS: allow www.pdhc.se/services.html to read this JSON cross-origin
        # so it can drive real status dots instead of no-cors opaque guesses
        # (ticket #70 / CLAUDE.md §10). Specific origin + Vary: Origin (not "*")
        # so any future Allow-Credentials stays spec-compliant.
        # Ticket #72: add real DB probe so the services.html DB dot reflects
        # reality. Canonical shape per CLAUDE.md §10: database:"connected"|
        # "unavailable" + HTTP 503 on degraded.
        try:
            db.session.execute(db.text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        status = "ok" if db_ok else "degraded"
        resp = jsonify(
            status=status,
            service="rosetta.pdhc",
            database="connected" if db_ok else "unavailable",
        )
        resp.headers["Access-Control-Allow-Origin"] = "https://www.pdhc.se"
        resp.headers["Access-Control-Allow-Methods"] = "GET"
        resp.headers["Vary"] = "Origin"
        resp.headers["Cache-Control"] = "no-store"
        return resp, 200 if db_ok else 503

    @app.get("/metadata")
    def metadata():
        return jsonify({
            "resourceType": "CapabilityStatement",
            "id": "rosetta-pdhc",
            "url": "https://rosetta.pdhc.se/metadata",
            "version": "1.0.0",
            "name": "RosettaPDHCCapabilityStatement",
            "title": "rosetta.pdhc Clinical Data Translator",
            "status": "active",
            "date": datetime.now(timezone.utc).isoformat(),
            "publisher": "PDHC",
            "description": (
                "Translates patient observation data from gateway.pdhc into three "
                "clinical data standards: FHIR R5, openEHR Compositions, and OMOP CDM. "
                "Each standard has its own per-patient API endpoint."
            ),
            "kind": "instance",
            "software": {"name": "rosetta.pdhc", "version": "1.0.0"},
            "fhirVersion": "5.0.0",
            "format": ["json"],
            "rest": [{
                "mode": "server",
                "security": {
                    "service": [{"coding": [{
                        "system": "http://terminology.hl7.org/CodeSystem/restful-security-service",
                        "code": "OAuth",
                        "display": "SSO/OAuth via sso.pdhc.se",
                    }]}],
                    "description": "Authentication via SSO Bearer token validated against sso.pdhc.se /api/auth/me/service.",
                },
                "resource": [
                    {
                        "type": "Observation",
                        "profile": "http://hl7.org/fhir/uv/ips/StructureDefinition/Observation-results-laboratory-uv-ips",
                        "interaction": [{"code": "read"}, {"code": "search-type"}],
                        "documentation": (
                            "FHIR R5 Observations with full metadata: basedOn (ServiceRequest, PlanDefinition), "
                            "performer (provider Organization), referenceRange, and pdhc extensions "
                            "(Contract, requesting Organization, Practitioner requester, goals, transaction, requirement-type). "
                            "GET /api/v1/patient/{guid}/fhir returns a searchset Bundle."
                        ),
                    },
                    {
                        "type": "Bundle",
                        "profile": "http://hl7.org/fhir/StructureDefinition/Bundle",
                        "interaction": [{"code": "read"}],
                        "documentation": "Searchset bundles returned by the FHIR patient endpoint.",
                    },
                    {
                        "type": "Composition",
                        "documentation": (
                            "openEHR compositions in FLAT (simSDT) format, one per PDHC "
                            "operational template (e.g. pdhc_vitals.v1), keyed by template_id. "
                            "GET /api/v1/patient/{guid}/openehr returns all compositions for a patient. "
                            "This is a non-FHIR endpoint returning openEHR FLAT JSON."
                        ),
                    },
                ],
                "operation": [
                    {
                        "name": "patient-fhir",
                        "definition": "GET /api/v1/patient/{guid}/fhir",
                        "documentation": "Returns FHIR R5 searchset Bundle of Observation resources for a patient.",
                    },
                    {
                        "name": "patient-openehr",
                        "definition": "GET /api/v1/patient/{guid}/openehr",
                        "documentation": (
                            "Returns openEHR Compositions for a patient. Response: "
                            "{patient_guid, total, format: \"flat\", "
                            "compositions: [{template_id, flat}]}. "
                            "Each composition is FLAT (simSDT) JSON for its template_id."
                        ),
                    },
                    {
                        "name": "patient-omop",
                        "definition": "GET /api/v1/patient/{guid}/omop",
                        "documentation": (
                            "Returns OMOP CDM measurement rows for a patient. Response: "
                            "{patient_guid, total, measurements: [...]}. "
                            "Each measurement contains measurement_concept_id, measurement_date, "
                            "value_as_number, unit_source_value, measurement_source_value."
                        ),
                    },
                    {
                        "name": "convert",
                        "definition": "POST /patient/{guid}/convert",
                        "documentation": "Re-convert all cached observations for a patient into FHIR, openEHR, and OMOP.",
                    },
                    {
                        "name": "refresh",
                        "definition": "POST /refresh",
                        "documentation": "Pull latest observations from gateway.pdhc for all accessible organisations.",
                    },
                ],
            }],
        })

    return app
