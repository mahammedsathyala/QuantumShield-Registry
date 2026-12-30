"""Synthetic sample dataset seeding."""

from __future__ import annotations

from app.audit.audit_service import create_signed_checkpoint
from app.models.models import LandRecord
from app.services.registry_service import register_land_record, verify_land_record

SYNTHETIC_DEMO_RECORDS = [
    {
        "owner_full_name": "Ananya Rao Deshmukh",
        "guardian_name": "Srinivas Rao Deshmukh",
        "district": "Hyderabad",
        "mandal": "Serilingampally",
        "village": "Gachibowli",
        "survey_number": "142/A",
        "plot_number": "P-18",
        "land_area": "320",
        "land_unit": "Sq. Yards",
        "land_classification": "Residential",
        "registration_date": "2026-10-14",
        "document_reference_number": "SYN-DOC-2026-1001",
        "additional_notes": "Synthetic residential parcel for evaluation only.",
    },
    {
        "owner_full_name": "Vikramaditya Reddy",
        "guardian_name": "Narayana Reddy",
        "district": "Rangareddy",
        "mandal": "Shamshabad",
        "village": "Mamidpally",
        "survey_number": "88/B",
        "plot_number": "AG-04",
        "land_area": "4.25",
        "land_unit": "Acres",
        "land_classification": "Agricultural",
        "registration_date": "2026-10-28",
        "document_reference_number": "SYN-DOC-2026-1002",
        "additional_notes": "Synthetic agricultural land parcel (non-legal sample record).",
    },
    {
        "owner_full_name": "Meera Krishnan Iyer",
        "guardian_name": "Subramanian Iyer",
        "district": "Medchal-Malkajgiri",
        "mandal": "Quthbullapur",
        "village": "Kompally",
        "survey_number": "215/C",
        "plot_number": "CM-11",
        "land_area": "650",
        "land_unit": "Sq. Yards",
        "land_classification": "Commercial",
        "registration_date": "2026-11-09",
        "document_reference_number": "SYN-DOC-2026-1003",
        "additional_notes": "Synthetic commercial plot signed with ML-DSA-65.",
    },
    {
        "owner_full_name": "Farhan Ahmed Siddiqui",
        "guardian_name": "Imran Ahmed Siddiqui",
        "district": "Warangal",
        "mandal": "Hanamkonda",
        "village": "Subedari",
        "survey_number": "63/D",
        "plot_number": "P-07",
        "land_area": "240.5",
        "land_unit": "Sq. Yards",
        "land_classification": "Residential",
        "registration_date": "2026-11-22",
        "document_reference_number": "SYN-DOC-2026-1004",
        "additional_notes": "Synthetic residential parcel for QR verification.",
    },
    {
        "owner_full_name": "Kavitha Devi Nair",
        "guardian_name": "Raghavan Nair",
        "district": "Visakhapatnam",
        "mandal": "Bheemunipatnam",
        "village": "Rushikonda",
        "survey_number": "309/2",
        "plot_number": "IND-02",
        "land_area": "1.5",
        "land_unit": "Hectares",
        "land_classification": "Industrial",
        "registration_date": "2026-12-03",
        "document_reference_number": "SYN-DOC-2026-1005",
        "additional_notes": "Synthetic industrial parcel record (sample only).",
    },
    {
        "owner_full_name": "Pranav Kulkarni",
        "guardian_name": "Mahesh Kulkarni",
        "district": "Pune",
        "mandal": "Haveli",
        "village": "Wakad",
        "survey_number": "54/1A",
        "plot_number": "MX-22",
        "land_area": "1200",
        "land_unit": "Sq. Meters",
        "land_classification": "Mixed Use",
        "registration_date": "2026-12-18",
        "document_reference_number": "SYN-DOC-2026-1006",
        "additional_notes": "Synthetic mixed-use land parcel for benchmark walkthrough.",
    },
]


def seed_demo_data() -> dict:
    """Seed clearly labeled synthetic land records if not already present."""
    created_ids = []
    skipped = 0

    for idx, payload in enumerate(SYNTHETIC_DEMO_RECORDS):
        existing = LandRecord.query.filter_by(
            document_reference_number=payload["document_reference_number"]
        ).first()
        if existing:
            skipped += 1
            continue

        result = register_land_record(payload, is_demo_data=True)
        reg_id = result["registry_id"]
        created_ids.append(reg_id)

        # Verify first 3 synthetic records to show realistic Signed vs Verified distinction
        if idx < 3:
            verify_land_record(reg_id, source="API")

    checkpoint = None
    if created_ids:
        checkpoint = create_signed_checkpoint().to_dict()

    return {
        "created_count": len(created_ids),
        "skipped_existing": skipped,
        "created_registry_ids": created_ids,
        "checkpoint": checkpoint,
        "notice": "All seeded records are clearly labeled synthetic sample data.",
    }


def run_guided_sandbox_demo(tampered_area: str = "9999") -> dict:
    """Run an isolated, zero-DB-write guided walkthrough using real FIPS 204 ML-DSA-65.

    Generates a disposable ephemeral keypair strictly in memory (never persisted,
    logged, or returned), signs a synthetic parcel, verifies it (PASS), tampers an
    in-memory copy, re-verifies (FAIL), and produces a hash-linked sandbox audit trace.
    """
    from datetime import datetime, timezone

    from app.crypto.canonicalize import canonicalize_json, compute_record_integrity_bundle, sha256_hex
    from app.crypto.mldsa_service import ALGORITHM_NAME, STANDARD_NAME, generate_keypair, sign_message, verify_signature

    clean_area = str(tampered_area or "9999").strip()[:24] or "9999"
    if clean_area == "320":
        clean_area = "9999"

    now = datetime.now(timezone.utc)
    ctx = b"QuantumShield-GuidedSandbox-v1"
    # Ephemeral keypair discarded when this function returns
    eph_seed, pub_info = generate_keypair()

    sample_record = {
        "registry_id": "QS-SANDBOX-0001",
        "version": 1,
        "state": "Telangana",
        "owner_full_name": "Sandbox Sample Citizen",
        "guardian_name": "Sample Guardian",
        "district": "Hyderabad",
        "mandal": "Serilingampally",
        "village": "Gachibowli",
        "survey_number": "142/S",
        "subdivision_no": "1",
        "plot_number": "SB-01",
        "land_area": "320",
        "land_unit": "Sq. Yards",
        "land_classification": "Residential",
        "registration_date": now.date().isoformat(),
        "document_reference_number": "SYN-SANDBOX-0001",
        "additional_notes": "Ephemeral sandbox record; never saved to database.",
    }

    # Step 1: Canonicalize, hash, and sign with ML-DSA-65
    orig_canonical, orig_hash = compute_record_integrity_bundle(sample_record)
    sig_bytes = sign_message(eph_seed, orig_canonical.encode("utf-8"), context=ctx)
    del eph_seed  # explicitly drop reference

    # Step 2: Verify original (expected PASS)
    orig_recomputed_canon, orig_recomputed_hash = compute_record_integrity_bundle(sample_record)
    orig_hash_match = orig_recomputed_hash == orig_hash
    orig_sig_valid = verify_signature(pub_info.public_key_bytes, sig_bytes, orig_recomputed_canon.encode("utf-8"), context=ctx)

    # Step 3: Tamper sandbox copy in memory
    tampered_record = dict(sample_record, land_area=clean_area)

    # Step 4: Verify tampered copy (expected FAIL)
    tamp_canonical, tamp_hash = compute_record_integrity_bundle(tampered_record)
    tamp_hash_match = tamp_hash == orig_hash
    tamp_sig_valid = verify_signature(pub_info.public_key_bytes, sig_bytes, tamp_canonical.encode("utf-8"), context=ctx)

    # Step 5: Build hash-linked sandbox audit entries (in memory only)
    audit_entries = []
    prev_hash = "0" * 64
    raw_events = [
        ("SANDBOX_RECORD_REGISTERED", {"registry_id": sample_record["registry_id"], "sha256_hash": orig_hash, "algorithm": ALGORITHM_NAME}),
        ("SANDBOX_VERIFICATION_SUCCEEDED", {"hash_match": orig_hash_match, "signature_valid": orig_sig_valid, "final_status": "VALID" if (orig_hash_match and orig_sig_valid) else "FAILED"}),
        ("SANDBOX_TAMPER_APPLIED", {"field": "land_area", "original_value": "320", "tampered_value": clean_area}),
        ("SANDBOX_VERIFICATION_FAILED", {"hash_match": tamp_hash_match, "signature_valid": tamp_sig_valid, "final_status": "FAILED" if not (tamp_hash_match and tamp_sig_valid) else "VALID"}),
    ]
    for idx, (event_type, details) in enumerate(raw_events, start=1):
        ts = now.isoformat()
        event_id = f"SBX-AUD-{idx:03d}"
        details_canon = canonicalize_json(details)
        event_hash = sha256_hex(
            canonicalize_json(
                {
                    "event_id": event_id,
                    "event_type": event_type,
                    "timestamp": ts,
                    "previous_event_hash": prev_hash,
                    "event_details": details,
                }
            )
        )
        audit_entries.append(
            {
                "event_id": event_id,
                "event_type": event_type,
                "timestamp": ts,
                "previous_event_hash": prev_hash,
                "current_event_hash": event_hash,
                "event_details": details,
                "details_canonical": details_canon,
            }
        )
        prev_hash = event_hash

    return {
        "sandbox_only": True,
        "database_altered": False,
        "officer_rights_granted": False,
        "algorithm": ALGORITHM_NAME,
        "standard": STANDARD_NAME,
        "ephemeral_public_key_fingerprint": pub_info.fingerprint_sha256,
        "signature_size_bytes": len(sig_bytes),
        "steps": {
            "register": {
                "record": sample_record,
                "canonical_payload": orig_canonical,
                "sha256_hash": orig_hash,
                "signature_status": "SIGNED",
            },
            "verify_original": {
                "final_status": "VALID" if (orig_hash_match and orig_sig_valid) else "FAILED",
                "original_hash": orig_hash,
                "calculated_hash": orig_recomputed_hash,
                "hash_match": orig_hash_match,
                "signature_valid": orig_sig_valid,
            },
            "tamper": {
                "field": "land_area",
                "original_value": "320",
                "tampered_value": clean_area,
                "tampered_record": tampered_record,
            },
            "verify_tampered": {
                "final_status": "FAILED" if not (tamp_hash_match and tamp_sig_valid) else "VALID",
                "original_hash": orig_hash,
                "calculated_hash": tamp_hash,
                "hash_match": tamp_hash_match,
                "signature_valid": tamp_sig_valid,
            },
            "audit_entries": audit_entries,
        },
        "notice": "Isolated in-memory sandbox using an ephemeral ML-DSA-65 keypair. Real records and audit logs were not touched.",
    }
