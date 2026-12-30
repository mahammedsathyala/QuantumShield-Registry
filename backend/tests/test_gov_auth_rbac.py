"""Comprehensive RBAC, Jurisdiction Isolation, Workflow & Security tests for /api/gov/*."""

from __future__ import annotations

import io
import json
from datetime import timedelta
from pathlib import Path

import pytest

from app.extensions import db
from app.models.gov_models import (
    GovAuditLog,
    GovPropertyRegistration,
    GovSession,
    GovUser,
    gov_utcnow,
)
from app.utils.gov_auth import clear_all_rate_limits


class _AutoCsrfTestClient:
    """Tracks the session csrf_token returned by login and attaches X-CSRF-Token on cookie mutations."""

    def __init__(self, inner):
        self._inner = inner
        self.csrf_token: str | None = None

    def _call(self, method: str, *args, **kwargs):
        if method in {"POST", "PUT", "PATCH", "DELETE"} and self.csrf_token:
            headers = dict(kwargs.get("headers") or {})
            headers.setdefault("X-CSRF-Token", self.csrf_token)
            kwargs = dict(kwargs, headers=headers)
        resp = getattr(self._inner, method.lower())(*args, **kwargs)
        path = args[0] if args else ""
        if path == "/api/gov/auth/login" and resp.status_code == 200:
            body = resp.get_json(silent=True) or {}
            if body.get("csrf_token"):
                self.csrf_token = body["csrf_token"]
        elif path == "/api/gov/auth/logout" and resp.status_code == 200:
            self.csrf_token = None
        return resp

    def get(self, *args, **kwargs):
        return self._call("GET", *args, **kwargs)

    def post(self, *args, **kwargs):
        return self._call("POST", *args, **kwargs)

    def put(self, *args, **kwargs):
        return self._call("PUT", *args, **kwargs)

    def patch(self, *args, **kwargs):
        return self._call("PATCH", *args, **kwargs)

    def delete(self, *args, **kwargs):
        return self._call("DELETE", *args, **kwargs)


@pytest.fixture()
def client(app):
    return _AutoCsrfTestClient(app.test_client())


def _load_demo_creds(app) -> dict[str, dict]:
    path = Path(app.config["KEYS_DIR"]) / ".gov_demo_credentials.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _login(client, username: str, password: str):
    return client.post("/api/gov/auth/login", json={"username": username, "password": password})


def _logout(client):
    return client.post("/api/gov/auth/logout")


def _new_property_payload(village: str = "Gachibowli", mandal: str = "Serilingampally", district: str = "Hyderabad", survey: str = "777/A"):
    return {
        "state": "Telangana",
        "district": district,
        "mandal": mandal,
        "village": village,
        "survey_number": survey,
        "subdivision_no": "1",
        "plot_number": "P-77",
        "land_area": "350",
        "land_unit": "Sq. Yards",
        "land_classification": "Residential",
        "owner_full_name": "Kiran Test Owner",
        "guardian_name": "Suresh Test Guardian",
        "document_reference_number": f"DOC-GOV-TEST-{survey.replace('/', '-')}",
        "registration_date": "2026-12-22",
        "notes": "Automated workflow integration test parcel.",
    }


def test_argon2id_hashing_and_no_raw_session_tokens(app, client):
    creds = _load_demo_creds(app)
    for username, meta in creds.items():
        user = GovUser.query.filter_by(username=username).first()
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")
        assert meta["password"] not in user.password_hash

    res = _login(client, "vro_gachibowli", creds["vro_gachibowli"]["password"])
    assert res.status_code == 200
    set_cookie = res.headers.get("Set-Cookie", "")
    assert "qs_gov_session=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie

    # Raw cookie value must NOT appear anywhere in gov_sessions.token_hash
    raw_cookie = set_cookie.split("qs_gov_session=")[1].split(";")[0]
    assert GovSession.query.filter_by(token_hash=raw_cookie).first() is None
    assert GovSession.query.count() == 1


def test_unauthenticated_endpoints_blocked(client):
    assert client.get("/api/gov/auth/me").status_code == 401
    assert client.get("/api/gov/dashboard").status_code == 401
    assert client.get("/api/gov/properties").status_code == 401
    assert client.get("/api/gov/admin/users").status_code == 401
    assert client.get("/api/gov/audit").status_code == 401
    assert client.get("/api/gov/reports/export").status_code == 401


def test_login_logout_and_expired_session(app, client):
    creds = _load_demo_creds(app)
    pw = creds["mro_serilingampally"]["password"]

    assert _login(client, "mro_serilingampally", "WrongPass#1").status_code == 401
    # Selecting wrong role tab returns 403 ROLE_MISMATCH without issuing session
    mismatch = client.post(
        "/api/gov/auth/login",
        json={"username": "mro_serilingampally", "password": pw, "expected_role": "VRO"},
    )
    assert mismatch.status_code == 403
    assert mismatch.get_json()["error_code"] == "ROLE_MISMATCH"
    assert client.get("/api/gov/auth/me").status_code == 401

    res = client.post(
        "/api/gov/auth/login",
        json={"username": "mro_serilingampally", "password": pw, "expected_role": "MRO"},
    )
    assert res.status_code == 200
    assert res.get_json()["redirect_to"] == "/gov/mro"
    assert client.get("/api/gov/auth/me").status_code == 200

    # Simulate session expiration directly in DB
    sess = GovSession.query.order_by(GovSession.id.desc()).first()
    sess.expires_at = gov_utcnow() - timedelta(minutes=5)
    db.session.commit()
    assert client.get("/api/gov/auth/me").status_code == 401

    # Re-login and logout -> revoked session returns 401
    assert _login(client, "mro_serilingampally", pw).status_code == 200
    assert _logout(client).status_code == 200
    assert client.get("/api/gov/auth/me").status_code == 401


def test_account_lockout_after_five_failures(app, client):
    creds = _load_demo_creds(app)
    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = True
    for _ in range(5):
        r = _login(client, "vro_madhapur", "BadPassword!99")
        assert r.status_code == 401

    # 6th attempt even with CORRECT password must return 423 Locked
    locked = _login(client, "vro_madhapur", creds["vro_madhapur"]["password"])
    assert locked.status_code == 423
    assert locked.get_json()["error_code"] == "ACCOUNT_LOCKED"


def test_ip_rate_limiting_blocks_excessive_logins(app, client):
    clear_all_rate_limits()
    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = False
    for _ in range(12):
        r = _login(client, "nonexistent_user", "BadPass!1")
        assert r.status_code == 401

    blocked = _login(client, "nonexistent_user", "BadPass!1")
    assert blocked.status_code == 429
    assert blocked.get_json()["error_code"] == "RATE_LIMITED"


def test_forgot_and_reset_password_flow_revokes_sessions(app, client):
    creds = _load_demo_creds(app)
    meta = creds["vro_gachibowli"]
    assert _login(client, "vro_gachibowli", meta["password"]).status_code == 200

    # Wrong employee code must fail
    bad = client.post(
        "/api/gov/auth/forgot-password",
        json={"username": "vro_gachibowli", "email": meta["email"], "employee_code": "WRONG-001"},
    )
    assert bad.status_code == 400

    ok = client.post(
        "/api/gov/auth/forgot-password",
        json={"username": "vro_gachibowli", "email": meta["email"], "employee_code": meta["employee_code"]},
    )
    assert ok.status_code == 200
    preview = ok.get_json()["demo_reset_preview"]

    # Weak password rejected
    weak = client.post(
        "/api/gov/auth/reset-password",
        json={
            "reset_token": preview["reset_token"],
            "verification_code": preview["verification_code"],
            "new_password": "short",
        },
    )
    assert weak.status_code == 400

    # Wrong verification code rejected
    wrong_code = client.post(
        "/api/gov/auth/reset-password",
        json={
            "reset_token": preview["reset_token"],
            "verification_code": "000000",
            "new_password": "NewStrong#Password9",
        },
    )
    assert wrong_code.status_code == 400

    # Valid reset succeeds and revokes prior session
    reset = client.post(
        "/api/gov/auth/reset-password",
        json={
            "reset_token": preview["reset_token"],
            "verification_code": preview["verification_code"],
            "new_password": "NewStrong#Password9",
        },
    )
    assert reset.status_code == 200
    assert client.get("/api/gov/auth/me").status_code == 401

    # Single-use token cannot be reused
    reuse = client.post(
        "/api/gov/auth/reset-password",
        json={
            "reset_token": preview["reset_token"],
            "verification_code": preview["verification_code"],
            "new_password": "AnotherStrong#Password9",
        },
    )
    assert reuse.status_code == 400

    # Old password fails, new password succeeds
    assert _login(client, "vro_gachibowli", meta["password"]).status_code == 401
    assert _login(client, "vro_gachibowli", "NewStrong#Password9").status_code == 200


def test_full_vro_mro_collector_mldsa65_workflow_and_state_monitoring(app, client):
    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = True
    creds = _load_demo_creds(app)

    # 1. VRO creates draft, uploads supporting PDF, submits to MRO
    assert _login(client, "vro_gachibowli", creds["vro_gachibowli"]["password"]).status_code == 200
    created = client.post("/api/gov/properties", json=_new_property_payload(survey="888/A"))
    assert created.status_code == 201
    prop = created.get_json()["property"]
    reg_id = prop["id"]
    assert prop["workflow_status"] == "DRAFT_VRO"

    # Reject disallowed .exe upload
    bad_upload = client.post(
        f"/api/gov/properties/{reg_id}/documents",
        data={"file": (io.BytesIO(b"MZ"), "malware.exe"), "document_type": "SUPPORTING_DEED"},
        content_type="multipart/form-data",
    )
    assert bad_upload.status_code == 400

    # Allow .pdf upload & record SHA-256
    good_upload = client.post(
        f"/api/gov/properties/{reg_id}/documents",
        data={"file": (io.BytesIO(b"%PDF-1.4 demo deed"), "sale_deed.pdf"), "document_type": "SUPPORTING_DEED"},
        content_type="multipart/form-data",
    )
    assert good_upload.status_code == 201
    doc_id = good_upload.get_json()["document"]["id"]
    assert len(good_upload.get_json()["document"]["sha256_hash"]) == 64

    # Submit to MRO
    sub = client.post(f"/api/gov/properties/{reg_id}/submit-to-mro", json={"remarks": "Field boundaries verified."})
    assert sub.status_code == 200
    assert sub.get_json()["property"]["workflow_status"] == "SUBMITTED_TO_MRO"
    _logout(client)

    # 2. MRO verifies & forwards to District Collector
    assert _login(client, "mro_serilingampally", creds["mro_serilingampally"]["password"]).status_code == 200
    mro_v = client.post(
        f"/api/gov/properties/{reg_id}/mro-verify",
        json={"decision": "VERIFY", "remarks": "Mandal ledger matches."},
    )
    assert mro_v.status_code == 200
    assert mro_v.get_json()["property"]["workflow_status"] == "MRO_VERIFIED"
    # MRO can download uploaded document in its mandal
    dl = client.get(f"/api/gov/documents/{doc_id}/download")
    assert dl.status_code == 200
    assert dl.headers.get("X-Content-Type-Options") == "nosniff"
    dl.close()
    _logout(client)

    # 3. District Collector approves -> signs into main ML-DSA-65 land_records!
    assert _login(client, "collector_hyderabad", creds["collector_hyderabad"]["password"]).status_code == 200
    dc_app = client.post(
        f"/api/gov/properties/{reg_id}/district-decision",
        json={"decision": "APPROVE", "remarks": "Approved for ML-DSA-65 signing."},
    )
    assert dc_app.status_code == 200
    approved_prop = dc_app.get_json()["property"]
    assert approved_prop["workflow_status"] == "APPROVED_DISTRICT"
    linked_id = approved_prop["linked_registry_id"]
    assert linked_id is not None and linked_id.startswith("QS")

    # Verify the signed record in main QuantumShield verification endpoint returns VALID
    verify_res = client.post(f"/api/records/{linked_id}/verify", json={"source": "API"})
    assert verify_res.status_code == 200
    vdata = verify_res.get_json()
    assert vdata["final_status"] == "VALID"
    assert vdata["hash_match"] is True
    assert vdata["signature_valid"] is True
    # District CSV report export works
    csv_res = client.get("/api/gov/reports/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.content_type
    assert approved_prop["application_id"] in csv_res.get_data(as_text=True)
    _logout(client)

    # 4. State HQ monitors record separately from approval authority
    assert _login(client, "state_hq_admin", creds["state_hq_admin"]["password"]).status_code == 200
    mon = client.post(
        f"/api/gov/properties/{reg_id}/state-monitor",
        json={"flag": "MONITORED", "remarks": "Routine statewide audit check."},
    )
    assert mon.status_code == 200
    assert mon.get_json()["property"]["state_monitoring_flag"] == "MONITORED"
    assert mon.get_json()["property"]["requires_state_approval"] is False


def test_strict_cross_jurisdiction_and_privilege_isolation(app, client):
    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = True
    creds = _load_demo_creds(app)

    madhapur_app = GovPropertyRegistration.query.filter_by(village="Madhapur").first()
    shamshabad_app = GovPropertyRegistration.query.filter_by(mandal="Shamshabad").first()
    hyd_app = GovPropertyRegistration.query.filter_by(district="Hyderabad").first()
    assert madhapur_app and shamshabad_app and hyd_app

    # VRO (Gachibowli) cannot read Madhapur record, cannot create in Madhapur, cannot MRO-verify or approve or manage users
    assert _login(client, "vro_gachibowli", creds["vro_gachibowli"]["password"]).status_code == 200
    assert client.get(f"/api/gov/properties/{madhapur_app.id}").status_code == 403
    assert client.post("/api/gov/properties", json=_new_property_payload(village="Madhapur", survey="901/X")).status_code == 403
    assert client.post(f"/api/gov/properties/{hyd_app.id}/mro-verify", json={"decision": "VERIFY"}).status_code == 403
    assert client.post(f"/api/gov/properties/{hyd_app.id}/district-decision", json={"decision": "APPROVE"}).status_code == 403
    assert client.get("/api/gov/admin/users").status_code == 403
    assert client.get("/api/gov/reports/export").status_code == 403

    # Upload doc on Gachibowli draft to verify cross-village download block
    own_draft = GovPropertyRegistration.query.filter_by(application_id="APP-2026-DEMO01").first()
    up = client.post(
        f"/api/gov/properties/{own_draft.id}/documents",
        data={"file": (io.BytesIO(b"secret village note"), "note.txt"), "document_type": "TAX_RECEIPT"},
        content_type="multipart/form-data",
    )
    assert up.status_code == 201
    secret_doc_id = up.get_json()["document"]["id"]
    _logout(client)

    # Madhapur VRO cannot download Gachibowli document
    assert _login(client, "vro_madhapur", creds["vro_madhapur"]["password"]).status_code == 200
    assert client.get(f"/api/gov/documents/{secret_doc_id}/download").status_code == 403
    _logout(client)

    # MRO (Serilingampally) cannot access Shamshabad, cannot approve district, cannot manage users
    assert _login(client, "mro_serilingampally", creds["mro_serilingampally"]["password"]).status_code == 200
    assert client.get(f"/api/gov/properties/{shamshabad_app.id}").status_code == 403
    assert client.post(f"/api/gov/properties/{shamshabad_app.id}/mro-verify", json={"decision": "VERIFY"}).status_code == 403
    assert client.post(f"/api/gov/properties/{hyd_app.id}/district-decision", json={"decision": "APPROVE"}).status_code == 403
    assert client.get("/api/gov/admin/users").status_code == 403
    _logout(client)

    # District Collector (Hyderabad) cannot access/decide Rangareddy records or manage users
    assert _login(client, "collector_hyderabad", creds["collector_hyderabad"]["password"]).status_code == 200
    assert client.get(f"/api/gov/properties/{shamshabad_app.id}").status_code == 403
    assert (
        client.post(
            f"/api/gov/properties/{shamshabad_app.id}/district-decision",
            json={"decision": "REJECT", "reason": "Unauthorized cross-district test"},
        ).status_code
        == 403
    )
    assert client.get("/api/gov/admin/users").status_code == 403
    _logout(client)

    # Collector reject requires mandatory reason
    assert _login(client, "collector_rangareddy", creds["collector_rangareddy"]["password"]).status_code == 200
    no_reason = client.post(
        f"/api/gov/properties/{shamshabad_app.id}/district-decision",
        json={"decision": "REJECT", "remarks": "missing reason field"},
    )
    assert no_reason.status_code == 400
    _logout(client)


def test_admin_user_management_self_protection_and_audit_chain(app, client):
    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = True
    creds = _load_demo_creds(app)

    assert _login(client, "state_hq_admin", creds["state_hq_admin"]["password"]).status_code == 200
    me = client.get("/api/gov/auth/me").get_json()["user"]

    # Cannot deactivate self or alter own role
    assert client.patch(f"/api/gov/admin/users/{me['id']}", json={"is_active": False}).status_code == 403
    assert client.post(f"/api/gov/admin/users/{me['id']}/deactivate").status_code == 403
    assert client.patch(f"/api/gov/admin/users/{me['id']}", json={"role": "VRO"}).status_code == 403

    # Create a new VRO account (system-generated ID + temp password, starts PENDING_ACTIVATION)
    new_u = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "Demo Kondapur VRO",
            "email": "vro.kondapur@demo.quantumshield.local",
            "identity_ref": "TS-REV-2026-9901",
            "role": "VRO",
            "jurisdiction": {
                "state": "Telangana",
                "district": "Hyderabad",
                "mandal": "Serilingampally",
                "village": "Kondapur",
            },
        },
    )
    assert new_u.status_code == 201
    new_body = new_u.get_json()
    new_id = new_body["user"]["id"]
    new_officer_id = new_body["officer_id"]
    new_temp_pw = new_body["temporary_password"]
    assert new_officer_id == "VRO-HYD-0003"
    assert new_body["user"]["account_status"] == "PENDING_ACTIVATION"

    # Duplicate identity ref (even stripped/lowercased) rejected cleanly with 409
    dup_u = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "Dup Officer",
            "email": "dup@demo.quantumshield.local",
            "identity_ref": "tsrev20269901",
            "role": "VRO",
            "jurisdiction": {"state": "Telangana", "district": "Hyderabad", "mandal": "Serilingampally", "village": "Kondapur"},
        },
    )
    assert dup_u.status_code == 409
    assert dup_u.get_json()["error_code"] == "DUPLICATE_OFFICER_IDENTITY"

    # Activate then deactivate -> login blocked with 403
    assert client.post(f"/api/gov/admin/users/{new_id}/activate").status_code == 200
    assert client.post(f"/api/gov/admin/users/{new_id}/deactivate").status_code == 200
    _logout(client)
    assert _login(client, new_officer_id, new_temp_pw).status_code == 403

    # Verify hash-linked gov_audit_logs chain continuity
    logs = GovAuditLog.query.order_by(GovAuditLog.id.asc()).all()
    assert len(logs) >= 5
    for idx in range(1, len(logs)):
        assert logs[idx].previous_event_hash == logs[idx - 1].current_event_hash


def test_unique_officer_identity_management_lifecycle(app, client):
    from sqlalchemy.exc import IntegrityError
    import pytest

    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = True
    creds = _load_demo_creds(app)

    # Admin creates officers with exact designation/jurisdiction ID formats
    assert _login(client, "state_hq_admin", creds["state_hq_admin"]["password"]).status_code == 200

    # Officer 1: Ramesh Kumar in YSR Kadapa, Village A (manual employee_code ignored!)
    r1 = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "Ramesh Kumar",
            "email": "ramesh.proddatur@ap.demo.local",
            "employee_code": "FAKE-MANUAL-999",
            "identity_ref": "AP-HRMS-2026-1001",
            "role": "VRO",
            "jurisdiction": {"state": "Andhra Pradesh", "district": "YSR", "mandal": "Proddatur", "village": "Kallur"},
        },
    )
    assert r1.status_code == 201
    b1 = r1.get_json()
    assert b1["officer_id"] == "VRO-YSR-0001"
    assert b1["must_change_password"] is True
    assert len(b1["temporary_password"]) >= 12

    # Officer 2: SAME officer name ("Ramesh Kumar") in a DIFFERENT village succeeds with distinct ID!
    r2 = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "Ramesh Kumar",
            "email": "ramesh.pulivendula@ap.demo.local",
            "identity_ref": "AP-HRMS-2026-1002",
            "role": "VRO",
            "jurisdiction": {"state": "Andhra Pradesh", "district": "YSR", "mandal": "Pulivendula", "village": "Vempalli"},
        },
    )
    assert r2.status_code == 201
    assert r2.get_json()["officer_id"] == "VRO-YSR-0002"

    # MRO in YSR -> MRO-YSR-0001
    r_mro = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "Sujatha Devi",
            "email": "sujatha.mro@ap.demo.local",
            "identity_ref": "AP-HRMS-2026-2001",
            "role": "MRO",
            "jurisdiction": {"state": "Andhra Pradesh", "district": "YSR", "mandal": "Proddatur"},
        },
    )
    assert r_mro.status_code == 201
    assert r_mro.get_json()["officer_id"] == "MRO-YSR-0001"

    # District Collector in AP -> DC-AP-0001
    r_dc = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "IAS Kiran Rao",
            "email": "kiran.dc@ap.demo.local",
            "identity_ref": "AP-IAS-2026-3001",
            "role": "DISTRICT_COLLECTOR",
            "jurisdiction": {"state": "Andhra Pradesh", "district": "YSR"},
        },
    )
    assert r_dc.status_code == 201
    assert r_dc.get_json()["officer_id"] == "DC-AP-0001"

    # State HQ Admin -> STATE-ADMIN-0002 (STATE-ADMIN-0001 already seeded)
    r_hq = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "State Deputy Admin",
            "email": "deputy.hq@ap.demo.local",
            "identity_ref": "TS-HQ-2026-4001",
            "role": "STATE_HQ",
            "jurisdiction": {"state": "Telangana"},
        },
    )
    assert r_hq.status_code == 201
    assert r_hq.get_json()["officer_id"] == "STATE-ADMIN-0002"

    # Duplicate email blocked (409)
    dup_email = client.post(
        "/api/gov/admin/users",
        json={
            "full_name": "Another Name",
            "email": "ramesh.proddatur@ap.demo.local",
            "identity_ref": "AP-HRMS-2026-9999",
            "role": "VRO",
            "jurisdiction": {"state": "Andhra Pradesh", "district": "YSR", "mandal": "Proddatur", "village": "X"},
        },
    )
    assert dup_email.status_code == 409
    assert dup_email.get_json()["error_code"] == "DUPLICATE_OFFICER_EMAIL"

    # DB-level unique constraint on employee_code rejects duplicate insertion
    existing_user = GovUser.query.filter_by(employee_code="VRO-YSR-0001").first()
    with pytest.raises(IntegrityError):
        db.session.add(
            GovUser(
                username="raw_dup_uid",
                full_name="Raw Dup",
                email="raw.dup@ap.demo.local",
                employee_code="VRO-YSR-0001",
                password_hash="hash",
                role_id=existing_user.role_id,
            )
        )
        db.session.flush()
    db.session.rollback()

    _logout(client)

    # Non-admin cannot create or activate officer accounts
    assert _login(client, "vro_gachibowli", creds["vro_gachibowli"]["password"]).status_code == 200
    assert client.post(f"/api/gov/admin/users/{b1['user']['id']}/activate").status_code == 403
    _logout(client)

    # Login by OFFICER NAME ("Ramesh Kumar") MUST fail
    assert _login(client, "Ramesh Kumar", b1["temporary_password"]).status_code == 401

    # Pending activation account cannot log in yet (403)
    pending = _login(client, "VRO-YSR-0001", b1["temporary_password"])
    assert pending.status_code == 403
    assert pending.get_json()["error_code"] == "ACCOUNT_PENDING_ACTIVATION"

    # Admin activates Officer 1
    assert _login(client, "state_hq_admin", creds["state_hq_admin"]["password"]).status_code == 200
    act = client.post(f"/api/gov/admin/users/{b1['user']['id']}/activate")
    assert act.status_code == 200
    assert act.get_json()["user"]["account_status"] == "ACTIVE"
    _logout(client)

    # First login with generated Officer ID + temp password -> must_change_password!
    first_login = _login(client, "VRO-YSR-0001", b1["temporary_password"])
    assert first_login.status_code == 200
    assert first_login.get_json()["must_change_password"] is True
    assert first_login.get_json()["redirect_to"] == "/gov/change-password"

    # Protected dashboard & properties blocked until temp password is changed
    blocked = client.get("/api/gov/dashboard")
    assert blocked.status_code == 403
    assert blocked.get_json()["error_code"] == "PASSWORD_CHANGE_REQUIRED"

    # Reusing temporary password is rejected
    reuse = client.post(
        "/api/gov/auth/change-password",
        json={"current_password": b1["temporary_password"], "new_password": b1["temporary_password"]},
    )
    assert reuse.status_code == 400

    # Changing to new strong password unlocks dashboard
    changed = client.post(
        "/api/gov/auth/change-password",
        json={"current_password": b1["temporary_password"], "new_password": "OfficerNew#2026!"},
    )
    assert changed.status_code == 200
    assert changed.get_json()["redirect_to"] == "/gov/vro"
    assert client.get("/api/gov/dashboard").status_code == 200

    # Admin auto-reset generates new temp password & revokes active session
    _logout(client)
    assert _login(client, "state_hq_admin", creds["state_hq_admin"]["password"]).status_code == 200
    rst = client.post(f"/api/gov/admin/users/{b1['user']['id']}/reset-password", json={})
    assert rst.status_code == 200
    new_temp = rst.get_json()["temporary_password"]
    assert rst.get_json()["must_change_password"] is True
    _logout(client)

    relogin = _login(client, "VRO-YSR-0001", new_temp)
    assert relogin.status_code == 200
    assert relogin.get_json()["must_change_password"] is True

    # Confirm complete account & login audit trail recorded
    actions = {ev.action for ev in GovAuditLog.query.all()}
    for required in {
        "OFFICER_ID_GENERATED",
        "OFFICER_ACCOUNT_CREATED",
        "OFFICER_DUPLICATE_IDENTITY_BLOCKED",
        "LOGIN_BLOCKED_PENDING_ACTIVATION",
        "OFFICER_ACCOUNT_ACTIVATED",
        "PASSWORD_CHANGE_FORCED_BLOCK",
        "PASSWORD_CHANGED",
        "ADMIN_RESET_PASSWORD",
    }:
        assert required in actions


def test_duplicate_suspect_not_auto_signed_on_district_approval(app, client):
    app.config["GOV_DISABLE_IP_RATE_LIMIT"] = True
    creds = _load_demo_creds(app)

    dup_app = GovPropertyRegistration.query.filter_by(application_id="APP-2026-DEMO06").first()
    assert dup_app is not None and dup_app.is_duplicate_suspect is True

    assert _login(client, "collector_hyderabad", creds["collector_hyderabad"]["password"]).status_code == 200
    res = client.post(
        f"/api/gov/properties/{dup_app.id}/district-decision",
        json={"decision": "APPROVE", "remarks": "Reviewed duplicate flag manually."},
    )
    assert res.status_code == 200
    assert res.get_json()["property"]["linked_registry_id"] is None
