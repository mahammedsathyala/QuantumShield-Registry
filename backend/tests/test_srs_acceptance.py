"""SRS v1.0 acceptance criteria tests covering AT-02..AT-22 gap fixes."""

from __future__ import annotations

import base64
import tempfile
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.config import TestConfig
from app.crypto.canonicalize import canonicalize_json
from app.crypto.mldsa_service import generate_keypair
from app.extensions import db
from app.models.models import AuditLog, LandRecord, PublicKey, RecordVersion


def test_at02_duplicate_parcel_rejected(vro_client, sample_record_payload):
    first = vro_client.post("/api/records", json=sample_record_payload)
    assert first.status_code == 201

    dup = vro_client.post("/api/records", json=sample_record_payload)
    assert dup.status_code == 409
    assert dup.get_json()["error_code"] == "DUPLICATE"
    assert LandRecord.query.count() == 1


def test_at03_unknown_fields_rejected_with_correlation_id(vro_client, sample_record_payload):
    bad = dict(sample_record_payload, unexpected_evil_field="inject")
    resp = vro_client.post("/api/records", json=bad)
    assert resp.status_code == 400
    body = resp.get_json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert body["correlation_id"].startswith("ERR-")
    assert "unexpected_evil_field" in body["field_errors"]


def test_at04_unicode_nfc_canonicalization():
    composed = {"owner": "José"}
    decomposed = {"owner": "Jose\u0301"}
    assert canonicalize_json(composed) == canonicalize_json(decomposed)


def test_fr07_external_pinned_public_key_detects_db_key_swap(client, vro_client, app, sample_record_payload):
    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]

    # Attacker swaps stored public key inside SQLite
    with app.app_context():
        _, rogue_pub = generate_keypair()
        pk_row = PublicKey.query.filter_by(status="ACTIVE").first()
        pk_row.public_key_b64 = rogue_pub.public_key_b64
        pk_row.fingerprint_sha256 = rogue_pub.fingerprint_sha256
        db.session.commit()

    ver = client.post(f"/api/records/{reg_id}/verify")
    assert ver.status_code == 200
    body = ver.get_json()
    assert body["final_status"] == "FAILED"
    assert body["key_pin_verified"] is False
    assert body["status_detail"] == "SIGNATURE_INVALID"


def test_at11_sqlite_immutability_triggers_block_version_and_audit_edits(vro_client, app, sample_record_payload):
    vro_client.post("/api/records", json=sample_record_payload)

    with app.app_context():
        ver = RecordVersion.query.first()
        ver.change_summary = "illegal overwrite"
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        aud = AuditLog.query.first()
        db.session.delete(aud)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_at12_to_at17_ownership_transfer_workflow_and_superseded_verify(client, vro_client, mro_client, sample_record_payload):
    r1 = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]
    reg_id = r1["registry_id"]

    # AT-12: Valid transfer creates PENDING without changing owner (VRO requests)
    tr_req = vro_client.post(
        "/api/transfers",
        json={
            "registry_id": reg_id,
            "previous_owner_name": r1["owner_full_name"],
            "new_owner_name": "Suresh Kumar",
            "transaction_id": "TXN-AT-001",
            "transfer_date": "2026-12-01",
            "approval_ref": "SYN-APPR-001",
        },
    )
    assert tr_req.status_code == 201
    assert tr_req.get_json()["transfer"]["status"] == "PENDING"
    assert vro_client.get(f"/api/records/{reg_id}").get_json()["record"]["owner_full_name"] == r1["owner_full_name"]

    # AT-13: Duplicate transaction ID / second pending request refused
    tr_dup = vro_client.post(
        "/api/transfers",
        json={
            "registry_id": reg_id,
            "previous_owner_name": r1["owner_full_name"],
            "new_owner_name": "Another Buyer",
            "transaction_id": "TXN-AT-001",
            "transfer_date": "2026-12-01",
            "approval_ref": "SYN-APPR-002",
        },
    )
    assert tr_dup.status_code == 409

    # AT-14: Reject without reason fails (400); reject with reason leaves owner unchanged (MRO decides)
    bad_rej = mro_client.post("/api/transfers/TXN-AT-001/decision", json={"decision": "REJECTED", "reason": ""})
    assert bad_rej.status_code == 400
    rej = mro_client.post("/api/transfers/TXN-AT-001/decision", json={"decision": "REJECTED", "reason": "Incomplete deed"})
    assert rej.status_code == 200
    assert rej.get_json()["transfer"]["status"] == "REJECTED"
    assert vro_client.get(f"/api/records/{reg_id}").get_json()["record"]["current_version"] == 1

    # Cannot re-decide an already rejected transfer
    re_decide = mro_client.post("/api/transfers/TXN-AT-001/decision", json={"decision": "APPROVED"})
    assert re_decide.status_code == 409

    # AT-15: New transfer approved creates v2 linked via previous_version_hash
    vro_client.post(
        "/api/transfers",
        json={
            "registry_id": reg_id,
            "previous_owner_name": r1["owner_full_name"],
            "new_owner_name": "Suresh Kumar",
            "transaction_id": "TXN-AT-002",
            "transfer_date": "2026-12-02",
            "approval_ref": "SYN-APPR-003",
        },
    )
    app_resp = mro_client.post("/api/transfers/TXN-AT-002/decision", json={"decision": "APPROVED"})
    assert app_resp.status_code == 200
    assert app_resp.get_json()["record"]["current_version"] == 2
    assert app_resp.get_json()["record"]["owner_full_name"] == "Suresh Kumar"

    # AT-10 / FR-08: Verifying old v1 returns VALID_SUPERSEDED!
    v1_ver = client.post(f"/api/records/{reg_id}/verify", json={"source": "QR", "version": 1})
    assert v1_ver.status_code == 200
    v1_body = v1_ver.get_json()
    assert v1_body["final_status"] == "VALID"
    assert v1_body["status_detail"] == "VALID_SUPERSEDED"
    assert v1_body["is_superseded"] is True
    # NFR-18: Public QR response masks owner name and hides full record & doc ref
    assert v1_body["record"] is None
    assert "*" in v1_body["public_summary"]["masked_owner_name"]
    assert "document_reference_number" not in v1_body["public_summary"]

    # AT-17: Ownership history includes v1 -> v2 timeline and keeps rejected transfer separate
    hist = vro_client.get(f"/api/transfers/history/{reg_id}").get_json()
    assert len(hist["timeline"]) == 2
    assert hist["timeline"][1]["previous_version_hash"] == r1["sha256_hash"]
    assert len(hist["rejected_transfers"]) == 1


def test_at22_separation_of_duties_with_approver_role(vro_client, mro_client, sample_record_payload):
    rec = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]
    vro_client.post(
        "/api/transfers",
        json={
            "registry_id": rec["registry_id"],
            "previous_owner_name": rec["owner_full_name"],
            "new_owner_name": "Anil Kumar",
            "transaction_id": "TXN-SOD-1",
            "transfer_date": "2026-12-05",
            "approval_ref": "SYN-SOD-1",
        },
    )

    # VRO cannot approve transfers (403 FORBIDDEN)
    forbidden = vro_client.post(
        "/api/transfers/TXN-SOD-1/decision",
        json={"decision": "APPROVED"},
    )
    assert forbidden.status_code == 403

    # Separate MRO succeeds (200)
    ok = mro_client.post(
        "/api/transfers/TXN-SOD-1/decision",
        json={"decision": "APPROVED"},
    )
    assert ok.status_code == 200


def test_benchmark_reports_p95_latency(state_hq_client):
    resp = state_hq_client.get("/api/benchmarks?iterations=5")
    assert resp.status_code == 200
    first = resp.get_json()["results"][0]
    assert "p95_ms" in first["sign"]
    assert "p95_ms" in first["verify"]
