"""Clearly labeled synthetic demo dataset for hackathon evaluator walkthroughs."""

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
        "additional_notes": "Synthetic demonstration parcel for ABHINAVA 2K26 evaluation only.",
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
        "additional_notes": "Synthetic agricultural land parcel (non-legal demo record).",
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
        "additional_notes": "Synthetic commercial plot demonstrating ML-DSA-65 signing.",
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
        "additional_notes": "Synthetic residential parcel for QR verification demo.",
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
        "additional_notes": "Synthetic industrial parcel record (demo only).",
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
        "notice": "All seeded records are clearly labeled synthetic demonstration data.",
    }
