"""Tests for hash-linked audit trail integrity and ML-DSA-65 signed checkpoints."""

from __future__ import annotations

import json

from app.audit.audit_service import verify_audit_chain
from app.extensions import db
from app.models.models import AuditLog


def test_audit_chain_valid_after_operations(vro_client, app, sample_record_payload):
    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]
    vro_client.post(f"/api/records/{reg_id}/verify")
    vro_client.post(
        f"/api/records/{reg_id}/tamper-simulation",
        json={"field": "owner_full_name", "tampered_value": "Eve"},
    )

    resp = vro_client.get("/api/audit")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["pagination"]["total"] >= 4
    assert body["chain_integrity"]["status"] == "VALID"
    assert body["chain_integrity"]["chain_valid"] is True
    assert len(body["chain_integrity"]["broken_events"]) == 0


def test_audit_chain_detects_modified_event(vro_client, app, sample_record_payload):
    vro_client.post("/api/records", json=sample_record_payload)

    with app.app_context():
        # Per SRS 6.7: drop append-only trigger on disposable test DB copy to simulate file tampering
        db.session.execute(db.text("DROP TRIGGER IF EXISTS trg_audit_logs_no_update"))
        first = AuditLog.query.order_by(AuditLog.id.asc()).first()
        details = json.loads(first.event_details)
        details["district"] = "TamperedDistrict"
        first.event_details = json.dumps(details)
        db.session.commit()

        result = verify_audit_chain()
        assert result["status"] == "TAMPERED"
        assert result["chain_valid"] is False
        assert len(result["broken_events"]) >= 1
        assert "current_event_hash_mismatch" in result["broken_events"][0]["issues"]


def test_signed_checkpoint_creation_and_external_verification(vro_client, state_hq_client, app, sample_record_payload):
    vro_client.post("/api/records", json=sample_record_payload)
    cp_resp = state_hq_client.post("/api/audit/checkpoint")
    assert cp_resp.status_code == 201
    cp = cp_resp.get_json()["checkpoint"]
    assert cp["algorithm"] == "ML-DSA-65"
    assert cp["chain_head_hash"]

    # Valid external checkpoint passes verification
    ver_ok = state_hq_client.post("/api/audit/checkpoint/verify", json=cp)
    assert ver_ok.status_code == 200
    assert ver_ok.get_json()["valid"] is True
    assert ver_ok.get_json()["verdict"] == "MATCHED"

    # Simulated full-database rewrite: attacker recomputes hash chain with new event hash
    tampered_cp = dict(cp, chain_head_hash="a" * 64)
    ver_bad_sig = state_hq_client.post("/api/audit/checkpoint/verify", json=tampered_cp)
    assert ver_bad_sig.status_code == 400
    assert ver_bad_sig.get_json()["verdict"] == "SIGNATURE_INVALID"

    # Modify the anchored DB row's hash directly and verify external checkpoint catches DB rewrite
    with app.app_context():
        db.session.execute(db.text("DROP TRIGGER IF EXISTS trg_audit_logs_no_update"))
        anchor = AuditLog.query.filter_by(event_id=cp["chain_head_event_id"]).first()
        anchor.current_event_hash = "b" * 64
        db.session.commit()

    ver_db_rewrite = state_hq_client.post("/api/audit/checkpoint/verify", json=cp)
    assert ver_db_rewrite.status_code == 400
    assert ver_db_rewrite.get_json()["signature_valid"] is True
    assert ver_db_rewrite.get_json()["head_matches_database"] is False
    assert ver_db_rewrite.get_json()["verdict"] == "DATABASE_HISTORY_MISMATCH"
