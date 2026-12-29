"""Auth + org-scoping for rosetta.pdhc.

AUTH_MODE=off  → dev SU user (Rule 23).
AUTH_MODE=sso  → OAuth against sso.pdhc (Rule 24, analysis phase).

There is no local-password login. The legacy ``flask create-su`` command
(unsalted SHA-256, never verified anywhere) was removed in DEBT-30; SU
rights come from sso.pdhc's ``is_su_admin``.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Optional
from urllib.parse import urlsplit

import requests
from flask import current_app, g, request, session, redirect, url_for, abort

from app.models import db, User, ObservationCache


_DEV_BLOB = {
    "user_guid": "00000000-0000-0000-0000-000000000000",
    "email": "dev@local",
    "display_name": "Dev SU",
    "user_type": "professional",
    "is_su_admin": True,
    "effective_phases": ["analysis"],
    "organization_ids": [],
}


def _phases(blob: dict) -> list:
    """Reform-canonical phases (M0 #417): prefer session_phases (Option C,
    role-intersected); fall back to the dual-emitted legacy effective_phases
    for pre-reform tokens."""
    return blob.get("session_phases") or blob.get("effective_phases") or []


def _scope_org_guids(blob: dict) -> list:
    """Zone-1 read scope (M0 #417): affiliations[].care_unit_guid — the exact
    equivalent of the legacy flat organization_ids semantics — with a dual-read
    fallback to organization_ids for tokens issued before the reform blob went
    live. Zone-2 (parent care organisation / inre sekretess) is deliberately
    NOT folded in here; that broadening belongs to a later step."""
    affs = blob.get("affiliations") or []
    if affs:
        return [a["care_unit_guid"] for a in affs if a.get("care_unit_guid")]
    return list(blob.get("organization_ids") or [])


def _blob_to_user(blob: dict) -> SimpleNamespace:
    return SimpleNamespace(
        guid=blob.get("user_guid"),
        username=blob.get("email") or blob.get("user_guid"),
        is_admin=bool(blob.get("is_su_admin")),
        is_su=bool(blob.get("is_su_admin")),
        org_ids=_scope_org_guids(blob),
        blob=blob,
    )


def has_analysis_access(blob: Optional[dict]) -> bool:
    if not blob:
        return False
    if blob.get("is_su_admin"):
        return True
    return (
        blob.get("user_type") == "professional"
        and "analysis" in _phases(blob)
    )


def validate_sso_token(token: str) -> Optional[dict]:
    base = current_app.config.get("SSO_BASE_URL", "").rstrip("/")
    cid = current_app.config.get("SSO_CLIENT_ID", "")
    sec = current_app.config.get("SSO_CLIENT_SECRET", "")
    if not (base and cid and sec):
        return None
    try:
        r = requests.get(
            f"{base}/api/auth/me/service",
            headers={
                "Authorization": f"Bearer {token}",
                "X-SSO-Client-Id": cid,
                "X-SSO-Client-Secret": sec,
            },
            timeout=10,
        )
        return r.json() if r.status_code == 200 else None
    except requests.RequestException:
        return None


def initiate_sso_login(next_url: str, state: str) -> str:
    base = current_app.config.get("SSO_BASE_URL", "").rstrip("/")
    cb = current_app.config.get("SSO_CALLBACK_URL", "")
    return f"{base}/login?next={cb}&state={state}"


def _upsert_local_user(blob: dict) -> None:
    guid = blob.get("user_guid")
    if not guid:
        return
    u = User.query.filter_by(guid=guid).first()
    if not u:
        u = User(guid=guid, username=blob.get("email") or guid,
                 is_admin=bool(blob.get("is_su_admin")), is_su=bool(blob.get("is_su_admin")))
        db.session.add(u)
        db.session.commit()


def _public_path(path: str) -> bool:
    return (
        path.startswith("/auth/")
        or path == "/healthz"
        or path == "/metadata"
        # #523 openEHR-realisability: modelling metadata only (no patient data).
        # Skips the SSO redirect loader; the view itself enforces the
        # ROSETTA_SERVICE_KEY when one is configured (prod).
        or path == "/api/v1/openehr/realisable"
        or path == "/api/v1/openehr/template-spec"  # #524 (same modelling-metadata surface)
        or path.startswith("/static/")
    )


def install_request_loader(app):
    @app.before_request
    def _loader():
        if _public_path(request.path):
            return None
        mode = app.config.get("AUTH_MODE", "off")
        if mode == "off":
            g.access_blob = _DEV_BLOB
            g.current_user = _blob_to_user(_DEV_BLOB)
            return None
        token = session.get("sso_token")
        if not token:
            session["sso_next"] = _request_path()
            return redirect(url_for("auth.login"))
        blob = validate_sso_token(token)
        if not blob:
            session.clear()
            session["sso_next"] = _request_path()
            return redirect(url_for("auth.login"))
        session["access_blob"] = blob
        # Ticket #54 / SSO #43: forced password reset — bounce to SSO's
        # change-password page until SSO clears the flag on the next blob.
        if blob.get("must_change_password"):
            base = app.config.get("SSO_BASE_URL", "").rstrip("/")
            return redirect(f"{base}/change-password")
        if not has_analysis_access(blob):
            abort(403)
        g.access_blob = blob
        g.current_user = _blob_to_user(blob)
        return None


def org_guids_for(user) -> list[str]:
    if getattr(user, "is_admin", False):
        return []
    return list(getattr(user, "org_ids", []) or [])


def scope_to_user_orgs(query, model_attr):
    user = g.current_user
    if user.is_admin:
        return query
    orgs = org_guids_for(user)
    if not orgs:
        return query.filter(model_attr == "__none__")
    return query.filter(model_attr.in_(orgs))


def _request_path() -> str:
    """The current request as a same-origin relative path (for sso_next)."""
    fp = request.full_path
    return fp[:-1] if fp.endswith("?") else fp


def safe_next_path(candidate, default: str) -> str:
    """DEBT-30: only same-origin relative paths may be a post-login target.

    Rejects absolute URLs (``https://evil``), scheme-relative ``//evil``,
    backslash tricks (``/\\evil``), and control characters. Anything else
    falls back to ``default``.
    """
    if not candidate or not isinstance(candidate, str):
        return default
    if not candidate.startswith("/") or candidate.startswith("//"):
        return default
    if "\\" in candidate or any(ord(ch) < 32 or ord(ch) == 127 for ch in candidate):
        return default
    parts = urlsplit(candidate)
    if parts.scheme or parts.netloc:
        return default
    return candidate


def require_patient_in_scope(patient_guid: str) -> None:
    """DEBT-29: abort(403) unless the caller may see this patient.

    SU admins (is_su_admin) see all. Everyone else must hold an authorised
    organisation (Zone-1 care units, see _scope_org_guids) under which this
    patient has cached observations — the same rule as the patient view and
    the X1 audit's same_unit basis. No org, or no overlap, is 403 (not 404),
    so out-of-scope callers cannot probe which patients exist.
    """
    user = g.current_user
    if getattr(user, "is_admin", False):
        return
    orgs = org_guids_for(user)
    if not orgs:
        abort(403)
    hit = (ObservationCache.query
           .filter(ObservationCache.patient_guid == patient_guid,
                   ObservationCache.org_guid.in_(orgs))
           .first())
    if hit is None:
        abort(403)

