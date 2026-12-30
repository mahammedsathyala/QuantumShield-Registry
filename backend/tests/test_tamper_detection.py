"""Automated tamper-detection test suite covering 60+ distinct attack scenarios."""

from __future__ import annotations

import base64

import pytest

from app.extensions import db
from app.models.models import DigitalSignature, LandRecord

# 50+ field-level mutation test cases executed directly against SQLite rows
FIELD_TAMPER_CASES = [
    ("owner_full_name", "Mallory Attacker"),
    ("owner_full_name", "Arjun Mehtb"),
    ("owner_full_name", "Arjun Mehta "),
    ("owner_full_name", "arjun mehta"),
    ("owner_full_name", "A. Mehta"),
    ("guardian_name", "Fake Guardian"),
    ("guardian_name", "Ramesh Mehtz"),
    ("guardian_name", "Unknown"),
    ("district", "Secunderabad"),
    ("district", "hyderabad"),
    ("district", "Hyderabad "),
    ("district", "Warangal"),
    ("mandal", "Begumpet"),
    ("mandal", "Serilingampallx"),
    ("mandal", "Gachibowli"),
    ("village", "Hitech City"),
    ("village", "Madhapura"),
    ("village", "Jubilee Hills"),
    ("survey_number", "104/B"),
    ("survey_number", "105/A"),
    ("survey_number", "104/A "),
    ("survey_number", "1040/A"),
    ("survey_number", "999/Z"),
    ("plot_number", "P-43"),
    ("plot_number", "P-420"),
    ("plot_number", "P-00"),
    ("plot_number", "p-42"),
    ("land_area", "300.51"),
    ("land_area", "300.50"),  # Non-canonical trailing zero
    ("land_area", "3000.5"),
    ("land_area", "30.5"),
    ("land_area", "9999"),
    ("land_area", "301"),
    ("land_area", "300.49"),
    ("land_area", "1"),
    ("land_unit", "Acres"),
    ("land_unit", "Hectares"),
    ("land_unit", "Sq. Feet"),
    ("land_unit", "Sq. Meters"),
    ("land_classification", "Commercial"),
    ("land_classification", "Agricultural"),
    ("land_classification", "Industrial"),
    ("land_classification", "Government / Public"),
    ("registration_date", "2026-11-16"),
    ("registration_date", "2025-11-15"),
    ("registration_date", "2026-10-15"),
    ("document_reference_number", "DOC-2026-FAKE-999"),
    ("document_reference_number", "DOC-2026-TEST-002"),
    ("additional_notes", "Altered note appended silently."),
    ("additional_notes", ""),
    ("additional_notes", " "),
]

# 10 signature byte-corruption indices across the 3309-byte ML-DSA-65 signature
SIGNATURE_FLIP_OFFSETS = [0, 1, 15, 64, 255, 512, 1024, 2048, 3000, 3308]


@pytest.mark.parametrize("field_name,tampered_value", FIELD_TAMPER_CASES)
def test_direct_db_field_tamper_rejected(client, vro_client, app, sample_record_payload, field_name, tampered_value):
    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]

    # Simulate privileged unauthorized SQLite modification
    with app.app_context():
        rec = LandRecord.query.filter_by(registry_id=reg_id).first()
        setattr(rec, field_name, tampered_value)
        db.session.commit()

    resp = client.post(f"/api/records/{reg_id}/verify")
    assert resp.status_code == 200
    report = resp.get_json()
    assert report["final_status"] == "FAILED"
    assert report["hash_match"] is False
    assert report["signature_valid"] is False
    assert report["record_status"] == "MODIFIED"


@pytest.mark.parametrize("offset", SIGNATURE_FLIP_OFFSETS)
def test_signature_bitflip_tamper_rejected(client, vro_client, app, sample_record_payload, offset):
    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]

    # Flip 1 bit in stored ML-DSA-65 signature without modifying the land record
    with app.app_context():
        rec = LandRecord.query.filter_by(registry_id=reg_id).first()
        sig_row = DigitalSignature.query.filter_by(record_id=rec.id).first()
        raw = bytearray(base64.b64decode(sig_row.signature_b64))
        raw[offset] ^= 0x01
        sig_row.signature_b64 = base64.b64encode(bytes(raw)).decode("ascii")
        db.session.commit()

    resp = client.post(f"/api/records/{reg_id}/verify")
    assert resp.status_code == 200
    report = resp.get_json()
    assert report["final_status"] == "FAILED"
    assert report["hash_match"] is True  # Record data unchanged
    assert report["signature_valid"] is False  # Signature caught!
    assert report["record_status"] == "FAILED"


def test_rehashed_record_without_valid_signature_still_rejected(client, vro_client, app, sample_record_payload):
    """Even if an attacker updates BOTH the field AND sha256_hash in SQLite,
    ML-DSA-65 signature verification MUST fail."""
    from app.crypto.canonicalize import compute_record_integrity_bundle

    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]

    with app.app_context():
        rec = LandRecord.query.filter_by(registry_id=reg_id).first()
        rec.owner_full_name = "Attacker Who Recomputed Hash"
        new_canon, new_hash = compute_record_integrity_bundle(rec.canonical_fields())
        rec.canonical_payload = new_canon
        rec.sha256_hash = new_hash
        db.session.commit()

    resp = client.post(f"/api/records/{reg_id}/verify")
    assert resp.status_code == 200
    report = resp.get_json()
    assert report["final_status"] == "FAILED"
    assert report["signature_valid"] is False


def test_tamper_simulation_does_not_alter_database_record(client, vro_client, sample_record_payload):
    reg_id = vro_client.post("/api/records", json=sample_record_payload).get_json()["record"]["registry_id"]

    sim = vro_client.post(
        f"/api/records/{reg_id}/tamper-simulation",
        json={"field": "land_area", "tampered_value": "99999"},
    )
    assert sim.status_code == 200
    sbody = sim.get_json()
    assert sbody["sandbox_only"] is True
    assert sbody["database_record_altered"] is False
    assert sbody["final_status"] == "FAILED"
    assert sbody["hash_match"] is False
    assert sbody["signature_valid"] is False

    # Original record in DB MUST still verify as VALID
    verify = client.post(f"/api/records/{reg_id}/verify")
    assert verify.status_code == 200
    assert verify.get_json()["final_status"] == "VALID"
