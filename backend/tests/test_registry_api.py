"""End-to-end API tests for registration, validation, querying, versioning, verification, and QR."""

from __future__ import annotations

from app.models.models import LandRecord


def test_health_and_settings_endpoints(client, vro_client):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.get_json()
    assert body["status"] == "ok"
    assert body["mldsa65_supported"] is True

    settings = vro_client.get("/api/settings")
    assert settings.status_code == 200
    sbody = settings.get_json()
    assert sbody["signature_algorithm"] == "ML-DSA-65"
    assert sbody["key_storage"]["stored_in_sqlite"] is False
    assert sbody["key_storage"]["private_key_exposed"] is False


def test_register_and_verify_valid_record(vro_client, sample_record_payload):
    create_resp = vro_client.post("/api/records", json=sample_record_payload)
    assert create_resp.status_code == 201
    record = create_resp.get_json()["record"]

    assert record["registry_id"].startswith("QS-")
    assert record["land_area"] == "300.5"  # Canonicalized decimal
    assert len(record["sha256_hash"]) == 64
    assert record["signature_status"] == "SIGNED"
    assert record["verification_status"] == "SIGNED"  # Signed != Verified yet

    verify_resp = vro_client.post(f"/api/records/{record['registry_id']}/verify", json={"source": "API"})
    assert verify_resp.status_code == 200
    report = verify_resp.get_json()
    assert report["final_status"] == "VALID"
    assert report["hash_match"] is True
    assert report["hash_comparison_result"] == "MATCH"
    assert report["signature_valid"] is True
    assert report["signature_verification_result"] == "VALID"
    assert report["original_hash"] == report["calculated_hash"]

    # Record state should now be VERIFIED
    get_resp = vro_client.get(f"/api/records/{record['registry_id']}")
    assert get_resp.status_code == 200
    assert get_resp.get_json()["record"]["verification_status"] == "VERIFIED"


def test_unique_registry_ids_across_multiple_records(vro_client, sample_record_payload):
    ids = set()
    for i in range(10):
        payload = dict(
            sample_record_payload,
            survey_number=f"104/{i}",
            document_reference_number=f"DOC-UNIQ-{i}",
        )
        resp = vro_client.post("/api/records", json=payload)
        assert resp.status_code == 201
        ids.add(resp.get_json()["record"]["registry_id"])
    assert len(ids) == 10


def test_validation_rejects_invalid_inputs(vro_client, sample_record_payload):
    # Invalid land area
    for bad_area in ["0", "-10", "abc", "", "999999999"]:
        bad = dict(sample_record_payload, land_area=bad_area)
        resp = vro_client.post("/api/records", json=bad)
        assert resp.status_code == 400
        assert "land_area" in resp.get_json()["field_errors"]

    # Missing required fields
    resp = vro_client.post("/api/records", json={})
    assert resp.status_code == 400
    field_errors = resp.get_json()["field_errors"]
    for req in ["owner_full_name", "district", "survey_number", "land_area", "registration_date"]:
        assert req in field_errors

    # Invalid date
    bad_date = dict(sample_record_payload, registration_date="31-12-2026")
    resp = vro_client.post("/api/records", json=bad_date)
    assert resp.status_code == 400
    assert "registration_date" in resp.get_json()["field_errors"]


def test_verify_unknown_registry_id_returns_not_found(client):
    resp = client.post("/api/records/QS-2026-UNKNOWN0/verify")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body["final_status"] == "NOT_FOUND"
    assert body["hash_match"] is False
    assert body["signature_valid"] is False


def test_qr_endpoint_metadata_and_png(client, vro_client, sample_record_payload):
    create_resp = vro_client.post("/api/records", json=sample_record_payload)
    reg_id = create_resp.get_json()["record"]["registry_id"]

    meta = client.get(f"/api/records/{reg_id}/qr?format=json")
    assert meta.status_code == 200
    mbody = meta.get_json()
    assert mbody["verification_url"].endswith(f"/verify/{reg_id}")
    assert mbody["contains_private_key"] is False
    assert mbody["contains_personal_data"] is False

    # PNG endpoint (returns 200 when qrcode installed, else 503 with clear install message)
    png_resp = client.get(f"/api/records/{reg_id}/qr")
    if png_resp.status_code == 200:
        assert png_resp.mimetype == "image/png"
        assert png_resp.data[:8] == b"\x89PNG\r\n\x1a\n"
    else:
        assert png_resp.status_code == 503


def test_search_filter_sort_and_pagination(vro_client, sample_record_payload):
    vro_client.post("/api/records", json=dict(sample_record_payload, owner_full_name="Alice Rao", district="Hyderabad", survey_number="201/A"))
    vro_client.post("/api/records", json=dict(sample_record_payload, owner_full_name="Bob Nair", district="Warangal", survey_number="202/B"))
    vro_client.post("/api/records", json=dict(sample_record_payload, owner_full_name="Carol Das", district="Hyderabad", survey_number="203/C"))

    by_district = vro_client.get("/api/records?district=Hyderabad")
    assert by_district.status_code == 200
    assert by_district.get_json()["pagination"]["total"] == 2

    by_owner = vro_client.get("/api/records?search=Bob")
    assert by_owner.status_code == 200
    assert by_owner.get_json()["pagination"]["total"] == 1

    paged = vro_client.get("/api/records?page=1&per_page=2")
    assert paged.status_code == 200
    assert len(paged.get_json()["records"]) == 2
    assert paged.get_json()["pagination"]["pages"] == 2


def test_record_versioning_and_history(vro_client, sample_record_payload):
    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]
    orig_hash = LandRecord.query.filter_by(registry_id=reg_id).first().sha256_hash

    v2_resp = vro_client.post(
        f"/api/records/{reg_id}/versions",
        json={"owner_full_name": "Arjun Mehta (Transferred)", "change_summary": "Authorized transfer deed"},
    )
    assert v2_resp.status_code == 201
    v2 = v2_resp.get_json()["record"]
    assert v2["current_version"] == 2
    assert v2["sha256_hash"] != orig_hash

    # Verify v2 succeeds
    ver = vro_client.post(f"/api/records/{reg_id}/verify")
    assert ver.status_code == 200
    assert ver.get_json()["final_status"] == "VALID"

    history = vro_client.get(f"/api/records/{reg_id}/history")
    assert history.status_code == 200
    hbody = history.get_json()
    assert len(hbody["versions"]) == 2
    assert len(hbody["verifications"]) == 1


def test_dashboard_uses_live_database_metrics(state_hq_client, sample_record_payload):
    # Empty state
    empty = state_hq_client.get("/api/dashboard").get_json()
    assert empty["stats"]["total_records"] == 0
    assert empty["stats"]["signed_records"] == 0
    assert empty["stats"]["verified_records"] == 0

    # After seeding sample data (STATE_HQ)
    seed = state_hq_client.post("/api/demo/seed")
    assert seed.status_code == 201
    after = state_hq_client.get("/api/dashboard").get_json()
    assert after["stats"]["total_records"] == 6
    assert after["stats"]["signed_records"] == 6
    assert after["stats"]["verified_records"] == 3
