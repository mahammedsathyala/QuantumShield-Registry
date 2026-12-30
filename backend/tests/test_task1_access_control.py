"""Task 1 Access Control, CSRF, Judge Restriction, Public PII Masking & Rate-Limit tests."""

from __future__ import annotations

import io
import json
import tempfile
from pathlib import Path

from app import create_app
from app.audit.audit_service import verify_audit_chain
from app.config import TestConfig
from app.models.gov_models import GovUser
from app.models.models import AuditLog, LandRecord


def _load_creds(app, filename: str = ".gov_demo_credentials.json") -> dict[str, dict]:
    path = Path(app.config["KEYS_DIR"]) / filename
    return json.loads(path.read_text(encoding="utf-8"))


def _login_judge_hq(app):
    creds = _load_creds(app, ".gov_judge_credentials.json")
    raw = app.test_client()
    resp = raw.post(
        "/api/gov/auth/login",
        json={"username": "judge_state_hq", "password": creds["judge_state_hq"]["password"]},
    )
    assert resp.status_code == 200
    csrf = resp.get_json()["csrf_token"]
    return raw, csrf


def _register_sample(vro_client, sample_record_payload, survey="901/A"):
    payload = dict(sample_record_payload, survey_number=survey, document_reference_number=f"DOC-SECRET-{survey}")
    resp = vro_client.post("/api/records", json=payload)
    assert resp.status_code == 201
    return resp.get_json()["record"]


def test_unauthenticated_non_public_api_endpoints_return_401(client, vro_client, sample_record_payload):
    rec = _register_sample(vro_client, sample_record_payload)
    reg_id = rec["registry_id"]

    protected_gets = [
        "/api/dashboard",
        "/api/settings",
        "/api/auth/roles",
        "/api/benchmarks?iterations=5",
        "/api/records",
        f"/api/records/{reg_id}",
        f"/api/records/{reg_id}/history",
        f"/api/records/{reg_id}/proof",
        "/api/transfers",
        f"/api/transfers/history/{reg_id}",
        "/api/audit",
        "/api/audit/verify",
        "/api/crypto/status",
    ]
    for path in protected_gets:
        resp = client.get(path)
        assert resp.status_code == 401, f"Expected 401 for GET {path}, got {resp.status_code}"

    protected_posts = [
        ("/api/records", sample_record_payload),
        (f"/api/records/{reg_id}/versions", {"owner_full_name": "Evil"}),
        (f"/api/records/{reg_id}/tamper-simulation", {"field": "land_area", "tampered_value": "999"}),
        ("/api/transfers", {}),
        ("/api/transfers/TXN-1/decision", {"decision": "APPROVED"}),
        ("/api/audit/checkpoint", {}),
        ("/api/audit/checkpoint/verify", {}),
        ("/api/audit/simulate-rewrite", {}),
        ("/api/crypto/self-test", {}),
        ("/api/crypto/demo-sign-verify", {"text": "hello"}),
        ("/api/crypto/keys/rotate", {}),
        ("/api/crypto/keys/FAKE/status", {"status": "REVOKED"}),
        ("/api/demo/seed", {}),
    ]
    for path, body in protected_posts:
        resp = client.post(path, json=body)
        assert resp.status_code == 401, f"Expected 401 for POST {path}, got {resp.status_code}"


def test_direct_role_token_minting_disabled(client):
    for role in ("REGISTRAR", "APPROVER", "AUDITOR", "CITIZEN", "VRO", "STATE_HQ"):
        resp = client.post("/api/auth/session", json={"role": role, "actor_name": "Attacker"})
        assert resp.status_code == 410


def test_wrong_role_matrix_returns_403(vro_client, mro_client, collector_client, state_hq_client, sample_record_payload):
    rec = _register_sample(vro_client, sample_record_payload)
    reg_id = rec["registry_id"]

    # Only VRO can register, version, and request transfers
    for denied in (mro_client, collector_client, state_hq_client):
        assert denied.post("/api/records", json=dict(sample_record_payload, survey_number="999/Z")).status_code == 403
        assert denied.post(f"/api/records/{reg_id}/versions", json={"owner_full_name": "Blocked"}).status_code == 403
        assert (
            denied.post(
                "/api/transfers",
                json={
                    "registry_id": reg_id,
                    "previous_owner_name": rec["owner_full_name"],
                    "new_owner_name": "New Owner",
                    "transaction_id": "TXN-DENY-1",
                    "transfer_date": "2026-12-10",
                    "approval_ref": "REF-1",
                },
            ).status_code
            == 403
        )

    # VRO creates a real transfer request
    tr = vro_client.post(
        "/api/transfers",
        json={
            "registry_id": reg_id,
            "previous_owner_name": rec["owner_full_name"],
            "new_owner_name": "Authorized Buyer",
            "transaction_id": "TXN-ROLE-1",
            "transfer_date": "2026-12-10",
            "approval_ref": "REF-ROLE-1",
        },
    )
    assert tr.status_code == 201

    # Only MRO can approve/reject transfers
    for denied in (vro_client, collector_client, state_hq_client):
        assert denied.post("/api/transfers/TXN-ROLE-1/decision", json={"decision": "APPROVED"}).status_code == 403
        assert denied.post("/api/transfers/TXN-ROLE-1/decision", json={"decision": "REJECTED", "reason": "No"}).status_code == 403

    # MRO approves cleanly
    assert mro_client.post("/api/transfers/TXN-ROLE-1/decision", json={"decision": "APPROVED"}).status_code == 200

    # Only STATE_HQ can seed demo data, create checkpoints, simulate rewrite, rotate/revoke keys
    for denied in (vro_client, mro_client, collector_client):
        assert denied.post("/api/demo/seed").status_code == 403
        assert denied.post("/api/audit/checkpoint").status_code == 403
        assert denied.post("/api/audit/simulate-rewrite").status_code == 403
        assert denied.post("/api/crypto/keys/rotate", json={"reason": "bad"}).status_code == 403
        assert denied.post(f"/api/crypto/keys/{rec['key_id']}/status", json={"status": "REVOKED"}).status_code == 403

    # COLLECTOR & STATE_HQ can read monitoring endpoints
    for monitor in (collector_client, state_hq_client):
        assert monitor.get("/api/dashboard").status_code == 200
        assert monitor.get("/api/records").status_code == 200
        assert monitor.get("/api/audit").status_code == 200
        assert monitor.get("/api/crypto/status").status_code == 200


def test_judge_state_hq_blocked_from_both_key_rotation_and_revocation(app, vro_client, state_hq_client, sample_record_payload):
    rec = _register_sample(vro_client, sample_record_payload)
    original_key_id = rec["key_id"]

    # Confirm judge accounts exist and are flagged + Argon2id hashed
    judge_creds = _load_creds(app, ".gov_judge_credentials.json")
    assert set(judge_creds.keys()) == {"judge_vro", "judge_mro", "judge_collector", "judge_state_hq"}
    for uname, meta in judge_creds.items():
        u = GovUser.query.filter_by(username=uname).first()
        assert u is not None and u.is_judge_account is True
        assert u.password_hash.startswith("$argon2id$")
        assert meta["password"] not in u.password_hash

    judge_raw, judge_csrf = _login_judge_hq(app)
    hdrs = {"X-CSRF-Token": judge_csrf}

    # Judge STATE_HQ CANNOT rotate keys
    rot_blocked = judge_raw.post("/api/crypto/keys/rotate", json={"reason": "judge attempt"}, headers=hdrs)
    assert rot_blocked.status_code == 403
    assert rot_blocked.get_json()["error_code"] == "JUDGE_ACTION_FORBIDDEN"

    # Real STATE_HQ rotates key -> old key becomes RETIRED
    rot_ok = state_hq_client.post("/api/crypto/keys/rotate", json={"reason": "admin rotation"})
    assert rot_ok.status_code == 201
    assert rot_ok.get_json()["active_key"]["key_id"] != original_key_id

    # Judge STATE_HQ CANNOT revoke the retired key either
    rev_blocked = judge_raw.post(
        f"/api/crypto/keys/{original_key_id}/status",
        json={"status": "REVOKED", "reason": "judge revoke attempt"},
        headers=hdrs,
    )
    assert rev_blocked.status_code == 403
    assert rev_blocked.get_json()["error_code"] == "JUDGE_ACTION_FORBIDDEN"


def test_judge_accounts_not_created_in_prod_without_env_vars(monkeypatch):
    for var in (
        "QS_JUDGE_PASSWORD",
        "QS_JUDGE_VRO_PASSWORD",
        "QS_JUDGE_MRO_PASSWORD",
        "QS_JUDGE_COLLECTOR_PASSWORD",
        "QS_JUDGE_STATE_HQ_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)

        class ProdLikeConfig(TestConfig):
            TESTING = False
            ENVIRONMENT = "prototype-production"
            INSTANCE_DIR = tmp_path / "instance"
            KEYS_DIR = tmp_path / "instance" / "keys"
            KEYSTORE_PATH = tmp_path / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = tmp_path / "instance" / "keys" / "ed25519_keystore.json"
            KEYSTORE_PASSPHRASE = "prod-like-test-passphrase"

        prod_app = create_app(ProdLikeConfig)
        with prod_app.app_context():
            assert GovUser.query.filter_by(is_judge_account=True).count() == 0


def test_csrf_enforced_on_cookie_authenticated_mutating_requests(app, sample_record_payload):
    creds = _load_creds(app)
    raw = app.test_client()
    login_resp = raw.post(
        "/api/gov/auth/login",
        json={"username": "vro_gachibowli", "password": creds["vro_gachibowli"]["password"]},
    )
    assert login_resp.status_code == 200
    csrf = login_resp.get_json()["csrf_token"]

    # Missing CSRF token -> 403 CSRF_INVALID on BOTH /api/* and /api/gov/*
    r1 = raw.post("/api/records", json=sample_record_payload)
    assert r1.status_code == 403
    assert r1.get_json()["error_code"] == "CSRF_INVALID"

    r2 = raw.post("/api/gov/notifications/read-all")
    assert r2.status_code == 403
    assert r2.get_json()["error_code"] == "CSRF_INVALID"

    r3 = raw.post("/api/gov/auth/logout")
    assert r3.status_code == 403
    assert r3.get_json()["error_code"] == "CSRF_INVALID"

    # Wrong CSRF token -> 403 CSRF_INVALID
    r4 = raw.post("/api/records", json=sample_record_payload, headers={"X-CSRF-Token": "wrong-token"})
    assert r4.status_code == 403
    assert r4.get_json()["error_code"] == "CSRF_INVALID"

    # Valid CSRF token -> succeeds (201)
    ok = raw.post("/api/records", json=sample_record_payload, headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 201


def test_public_endpoints_mask_personal_data_and_have_no_leaks(client, vro_client, sample_record_payload):
    rec = _register_sample(vro_client, sample_record_payload, survey="555/P")
    reg_id = rec["registry_id"]
    proof = vro_client.get(f"/api/records/{reg_id}/proof").get_json()

    # Health check is public
    assert client.get("/api/health").status_code == 200

    # Public verify (even with default source="API"!) returns NO unmasked personal data
    for src in ("API", "QR"):
        ver = client.post(f"/api/records/{reg_id}/verify", json={"source": src})
        assert ver.status_code == 200
        body = ver.get_json()
        assert body["final_status"] == "VALID"
        assert body["record"] is None
        pub = body["public_summary"]
        assert "*" in pub["masked_owner_name"]
        assert "document_reference_number" not in pub
        serialized = json.dumps(body)
        assert sample_record_payload["owner_full_name"] not in serialized
        assert sample_record_payload["guardian_name"] not in serialized
        assert "DOC-SECRET-555/P" not in serialized

    # Public offline verify returns zero personal data
    off = client.post("/api/records/verify-proof", json=proof)
    assert off.status_code == 200
    off_text = json.dumps(off.get_json())
    assert sample_record_payload["owner_full_name"] not in off_text
    assert sample_record_payload["guardian_name"] not in off_text
    assert "DOC-SECRET-555/P" not in off_text

    # Public QR metadata contains zero personal data
    qr_meta = client.get(f"/api/records/{reg_id}/qr?format=json")
    assert qr_meta.status_code == 200
    qr_text = json.dumps(qr_meta.get_json())
    assert qr_meta.get_json()["contains_personal_data"] is False
    assert qr_meta.get_json()["contains_private_key"] is False
    assert sample_record_payload["owner_full_name"] not in qr_text
    assert "DOC-SECRET-555/P" not in qr_text

    # Public QR upload endpoint is NOT 401 (returns 400 validation error for missing/bad image)
    upload_resp = client.post(
        "/api/records/verify-qr-upload",
        data={"file": (io.BytesIO(b""), "empty.png")},
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 400


def test_public_endpoints_are_rate_limited(app, client, vro_client, sample_record_payload):
    rec = _register_sample(vro_client, sample_record_payload, survey="666/R")
    reg_id = rec["registry_id"]
    app.config["PUBLIC_VERIFY_RATE_LIMIT"] = 3
    app.config["PUBLIC_QR_UPLOAD_RATE_LIMIT"] = 2

    # /verify rate limit -> 429 on 4th call
    statuses = [client.post(f"/api/records/{reg_id}/verify").status_code for _ in range(4)]
    assert statuses[:3] == [200, 200, 200]
    assert statuses[3] == 429

    # /qr rate limit -> 429 on 4th call
    qr_statuses = [client.get(f"/api/records/{reg_id}/qr?format=json").status_code for _ in range(4)]
    assert qr_statuses[:3] == [200, 200, 200]
    assert qr_statuses[3] == 429

    # /verify-proof rate limit -> 429 on 4th call
    proof_statuses = [client.post("/api/records/verify-proof", json={}).status_code for _ in range(4)]
    assert proof_statuses[:3] == [400, 400, 400]
    assert proof_statuses[3] == 429

    # /verify-qr-upload rate limit -> 429 on 3rd call
    up_statuses = [
        client.post(
            "/api/records/verify-qr-upload",
            data={"file": (io.BytesIO(b""), "x.png")},
            content_type="multipart/form-data",
        ).status_code
        for _ in range(3)
    ]
    assert up_statuses[:2] == [400, 400]
    assert up_statuses[2] == 429


def test_simulate_rewrite_never_mutates_real_audit_log(app, vro_client, state_hq_client, sample_record_payload):
    _register_sample(vro_client, sample_record_payload, survey="777/S")
    cp = state_hq_client.post("/api/audit/checkpoint")
    assert cp.status_code == 201

    with app.app_context():
        before = [(e.id, e.event_id, e.current_event_hash, e.event_details) for e in AuditLog.query.order_by(AuditLog.id.asc()).all()]

    sim = state_hq_client.post("/api/audit/simulate-rewrite")
    assert sim.status_code == 200
    assert sim.get_json()["sandbox_only"] is True
    assert sim.get_json()["database_altered"] is False
    assert sim.get_json()["checkpoint_detects_rewrite"] is True

    with app.app_context():
        after = [(e.id, e.event_id, e.current_event_hash, e.event_details) for e in AuditLog.query.order_by(AuditLog.id.asc()).all()]
        assert before == after
        assert verify_audit_chain()["chain_valid"] is True
        assert LandRecord.query.count() == 1
