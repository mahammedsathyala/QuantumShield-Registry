"""Tests for audit hardening, key rotation, hybrid signing, offline proofs, and RBAC."""

from __future__ import annotations

import base64
import tempfile
from pathlib import Path

from app import create_app
from app.audit.audit_service import verify_audit_chain
from app.config import TestConfig
from app.extensions import db
from app.models.models import AuditCheckpoint, DigitalSignature, LandRecord


def test_external_checkpoint_requires_public_key_id(client, sample_record_payload):
    client.post("/api/records", json=sample_record_payload)
    cp = client.post("/api/audit/checkpoint").get_json()["checkpoint"]
    cp_missing_key = dict(cp)
    cp_missing_key.pop("public_key_id", None)

    resp = client.post("/api/audit/checkpoint/verify", json=cp_missing_key)
    assert resp.status_code == 400
    assert resp.get_json()["valid"] is False
    assert resp.get_json()["verdict"] == "INVALID_PAYLOAD"


def test_audit_chain_checks_event_count_and_all_checkpoints(client, app, sample_record_payload):
    client.post("/api/records", json=sample_record_payload)
    cp1 = client.post("/api/audit/checkpoint").get_json()["checkpoint"]
    client.post("/api/records", json=dict(sample_record_payload, document_reference_number="DOC-CP2"))
    client.post("/api/audit/checkpoint")

    # Tamper with the OLDER checkpoint's stored event_count
    with app.app_context():
        older = AuditCheckpoint.query.filter_by(checkpoint_id=cp1["checkpoint_id"]).first()
        older.event_count = 999
        db.session.commit()

        integrity = verify_audit_chain()
        assert integrity["chain_valid"] is False
        assert integrity["checkpoints_checked"] == 2
        assert len(integrity["checkpoint_failures"]) == 1


def test_full_history_rewrite_simulation_does_not_alter_db(client, sample_record_payload):
    client.post("/api/records", json=sample_record_payload)
    client.post("/api/audit/checkpoint")

    sim = client.post("/api/audit/simulate-rewrite")
    assert sim.status_code == 200
    body = sim.get_json()
    assert body["sandbox_only"] is True
    assert body["database_altered"] is False
    assert body["hash_chain_alone_detects_rewrite"] is False
    assert body["checkpoint_detects_rewrite"] is True
    assert body["verdict"] == "CAUGHT_BY_MLDSA65_CHECKPOINT"

    # Real audit chain stays intact
    check = client.get("/api/audit/verify").get_json()
    assert check["chain_valid"] is True


def test_date_filter_validation(client):
    resp_bad_from = client.get("/api/records?date_from=not-a-date")
    assert resp_bad_from.status_code == 400
    resp_bad_to = client.get("/api/records?date_to=31-12-2026")
    assert resp_bad_to.status_code == 400


def test_key_rotation_and_revocation_lifecycle(client, sample_record_payload):
    # Register record under key K1
    r1 = client.post("/api/records", json=sample_record_payload).get_json()["record"]
    key1_id = r1["key_id"]

    # Rotate key K1 -> K2
    rot = client.post("/api/crypto/keys/rotate", json={"reason": "Routine rotation test"})
    assert rot.status_code == 201
    key2_id = rot.get_json()["active_key"]["key_id"]
    assert key2_id != key1_id

    # Register record under new active key K2 (distinct parcel survey_number)
    r2 = client.post(
        "/api/records",
        json=dict(sample_record_payload, survey_number="104/B", document_reference_number="DOC-AFTER-ROT"),
    ).get_json()["record"]
    assert r2["key_id"] == key2_id

    # Old record signed by RETIRED key still verifies VALID with notice
    v1 = client.post(f"/api/records/{r1['registry_id']}/verify")
    assert v1.status_code == 200
    v1_body = v1.get_json()
    assert v1_body["final_status"] == "VALID"
    assert v1_body["public_key_status"] == "RETIRED"
    assert v1_body["key_status_notice"] is not None

    # Revoke old key K1 -> record signed by K1 now fails verification
    rev = client.post(
        f"/api/crypto/keys/{key1_id}/status",
        json={"status": "REVOKED", "reason": "Simulated compromise"},
    )
    assert rev.status_code == 200
    v1_revoked = client.post(f"/api/records/{r1['registry_id']}/verify")
    assert v1_revoked.status_code == 200
    assert v1_revoked.get_json()["final_status"] == "FAILED"
    assert "REVOKED" in v1_revoked.get_json()["failure_reason"]

    # Cannot revoke ACTIVE key directly
    bad_rev = client.post(f"/api/crypto/keys/{key2_id}/status", json={"status": "REVOKED"})
    assert bad_rev.status_code == 400


def test_hybrid_ed25519_mldsa65_signing_and_tamper_detection(client, app, sample_record_payload):
    payload = dict(sample_record_payload, signing_mode="hybrid")
    resp = client.post("/api/records", json=payload)
    assert resp.status_code == 201
    rec = resp.get_json()["record"]
    assert rec["signature"]["signing_mode"] == "HYBRID"
    assert rec["signature"]["classical_algorithm"] == "Ed25519"

    # Both signatures valid
    ver = client.post(f"/api/records/{rec['registry_id']}/verify")
    assert ver.status_code == 200
    body = ver.get_json()
    assert body["final_status"] == "VALID"
    assert body["signature_valid"] is True
    assert body["classical_signature_valid"] is True

    # Corrupt ONLY the Ed25519 companion signature -> hybrid verification MUST fail
    with app.app_context():
        land = LandRecord.query.filter_by(registry_id=rec["registry_id"]).first()
        sig_row = DigitalSignature.query.filter_by(record_id=land.id).first()
        ed_sig = bytearray(base64.b64decode(sig_row.classical_signature_b64))
        ed_sig[0] ^= 0xFF
        sig_row.classical_signature_b64 = base64.b64encode(bytes(ed_sig)).decode("ascii")
        db.session.commit()

    ver_bad = client.post(f"/api/records/{rec['registry_id']}/verify")
    assert ver_bad.status_code == 200
    bad_body = ver_bad.get_json()
    assert bad_body["final_status"] == "FAILED"
    assert bad_body["signature_valid"] is True
    assert bad_body["classical_signature_valid"] is False


def test_portable_proof_bundle_verifies_offline_without_db(client, app, sample_record_payload):
    payload = dict(sample_record_payload, signing_mode="hybrid")
    reg_id = client.post("/api/records", json=payload).get_json()["record"]["registry_id"]

    proof_resp = client.get(f"/api/records/{reg_id}/proof")
    assert proof_resp.status_code == 200
    bundle = proof_resp.get_json()
    assert bundle["bundle_format"] == "quantumshield-proof-v1"
    assert "private" not in str(bundle).lower()

    # Delete record completely from SQLite to prove verification is truly stateless
    with app.app_context():
        db.session.execute(db.text("DROP TRIGGER IF EXISTS trg_record_versions_no_delete"))
        rec = LandRecord.query.filter_by(registry_id=reg_id).first()
        db.session.delete(rec)
        db.session.commit()

    offline_ok = client.post("/api/records/verify-proof", json=bundle)
    assert offline_ok.status_code == 200
    ok_body = offline_ok.get_json()
    assert ok_body["valid"] is True
    assert ok_body["verdict"] == "OFFLINE_VALID"
    assert ok_body["pqc_signature_valid"] is True
    assert ok_body["classical_signature_valid"] is True

    # Tamper a field inside bundle -> rejected offline
    tampered_bundle = dict(bundle, canonical_fields=dict(bundle["canonical_fields"], land_area="99999"))
    offline_bad = client.post("/api/records/verify-proof", json=tampered_bundle)
    assert offline_bad.status_code == 400
    assert offline_bad.get_json()["valid"] is False
    assert offline_bad.get_json()["verdict"] == "OFFLINE_INVALID"


def test_rbac_enforcement_when_enabled(sample_record_payload):
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)

        class RbacTestConfig(TestConfig):
            INSTANCE_DIR = tmp_path / "instance"
            KEYS_DIR = tmp_path / "instance" / "keys"
            KEYSTORE_PATH = tmp_path / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = tmp_path / "instance" / "keys" / "ed25519_keystore.json"
            KEYSTORE_PASSPHRASE = "rbac-test-passphrase"
            AUTH_ENFORCED = True

        rbac_app = create_app(RbacTestConfig)
        client = rbac_app.test_client()

        # Unauthenticated write -> 401
        assert client.post("/api/records", json=sample_record_payload).status_code == 401

        # Citizen token -> cannot register (403)
        citizen_token = client.post("/api/auth/session", json={"role": "CITIZEN", "actor_name": "Public User"}).get_json()["token"]
        assert (
            client.post(
                "/api/records",
                json=sample_record_payload,
                headers={"X-QS-Role-Token": citizen_token},
            ).status_code
            == 403
        )

        # Registrar token -> can register (201)
        registrar_token = client.post("/api/auth/session", json={"role": "REGISTRAR", "actor_name": "Sub-Registrar"}).get_json()["token"]
        reg_resp = client.post(
            "/api/records",
            json=sample_record_payload,
            headers={"X-QS-Role-Token": registrar_token},
        )
        assert reg_resp.status_code == 201

        # Auditor token -> cannot register (403), CAN create checkpoint (201)
        auditor_token = client.post("/api/auth/session", json={"role": "AUDITOR", "actor_name": "Chief Auditor"}).get_json()["token"]
        assert (
            client.post(
                "/api/records",
                json=sample_record_payload,
                headers={"X-QS-Role-Token": auditor_token},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/audit/checkpoint",
                headers={"X-QS-Role-Token": auditor_token},
            ).status_code
            == 201
        )


def test_benchmark_includes_hybrid_mode(client):
    resp = client.get("/api/benchmarks?iterations=5")
    assert resp.status_code == 200
    algos = [r["algorithm"] for r in resp.get_json()["results"]]
    assert any("Hybrid" in a for a in algos)
