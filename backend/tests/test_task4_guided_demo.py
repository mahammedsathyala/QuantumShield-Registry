"""Task 4 Guided Demo tests: isolated public sandbox, PASS->FAIL flow, zero DB writes, no officer rights."""

from __future__ import annotations

import json

from app.models.gov_models import GovSession, GovUser
from app.models.models import (
    AuditLog,
    DigitalSignature,
    LandRecord,
    PublicKey,
    RecordVersion,
    VerificationLog,
)


def _table_snapshot():
    return {
        "land_records": LandRecord.query.count(),
        "record_versions": RecordVersion.query.count(),
        "digital_signatures": DigitalSignature.query.count(),
        "verification_logs": VerificationLog.query.count(),
        "audit_logs": AuditLog.query.count(),
        "public_keys": PublicKey.query.count(),
        "gov_users": GovUser.query.count(),
        "gov_sessions": GovSession.query.count(),
    }


def test_public_guided_demo_pass_tamper_fail_and_zero_db_mutations(app, client):
    with app.app_context():
        before = _table_snapshot()

    resp = client.post("/api/public/guided-demo", json={"tampered_area": "8888"})
    assert resp.status_code == 200
    assert "Set-Cookie" not in resp.headers  # grants zero session cookies / officer rights

    body = resp.get_json()
    assert body["sandbox_only"] is True
    assert body["database_altered"] is False
    assert body["officer_rights_granted"] is False

    # Never leaks ephemeral seed
    text = json.dumps(body).lower()
    assert "private_key" not in text
    assert "eph_seed" not in text
    assert "seed_b64" not in text

    steps = body["steps"]
    assert steps["register"]["signature_status"] == "SIGNED"
    assert steps["verify_original"]["final_status"] == "VALID"
    assert steps["verify_original"]["hash_match"] is True
    assert steps["verify_original"]["signature_valid"] is True

    assert steps["tamper"]["tampered_value"] == "8888"
    assert steps["verify_tampered"]["final_status"] == "FAILED"
    assert steps["verify_tampered"]["hash_match"] is False
    assert steps["verify_tampered"]["signature_valid"] is False

    # Hash-linked audit chain in sandbox links cleanly
    events = steps["audit_entries"]
    assert len(events) == 4
    assert events[0]["previous_event_hash"] == "0" * 64
    for i in range(1, len(events)):
        assert events[i]["previous_event_hash"] == events[i - 1]["current_event_hash"]

    # Real DB tables are completely untouched
    with app.app_context():
        after = _table_snapshot()
        assert before == after

    # Public user still has ZERO officer privileges
    assert client.get("/api/records").status_code == 401
    assert client.get("/api/dashboard").status_code == 401


def test_guided_demo_rate_limited(app, client):
    app.config["PUBLIC_VERIFY_RATE_LIMIT"] = 2
    statuses = [client.post("/api/public/guided-demo", json={}).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]
