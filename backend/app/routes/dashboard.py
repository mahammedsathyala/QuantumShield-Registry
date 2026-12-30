"""Dashboard analytics endpoint computing real metrics from SQLite."""

from __future__ import annotations

from collections import Counter

from flask import Blueprint, current_app, jsonify

from app.audit.audit_service import verify_audit_chain
from app.models.models import AuditLog, LandRecord, VerificationLog
from app.utils.auth import require_auth

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.get("")
@require_auth
def get_dashboard_summary():
    records = LandRecord.query.order_by(LandRecord.created_at.desc()).all()
    total_records = len(records)
    signed_records = sum(1 for r in records if r.signature_status == "SIGNED")
    verified_records = sum(1 for r in records if r.verification_status == "VERIFIED")

    failed_verifications = VerificationLog.query.filter_by(final_status="FAILED").count()
    tamper_events = AuditLog.query.filter(
        AuditLog.event_type.in_(["MODIFICATION_ATTEMPT_DETECTED", "TAMPER_DETECTED"])
    ).count()
    # Also count failed DB integrity checks where hash did not match
    tamper_events += VerificationLog.query.filter(
        VerificationLog.final_status == "FAILED",
        VerificationLog.hash_match.is_(False),
        VerificationLog.source != "TAMPER_SIMULATION",
    ).count()

    # Verification status distribution (real DB counts)
    status_counts = Counter(r.verification_status for r in records)
    status_distribution = [
        {"status": s, "count": status_counts.get(s, 0)}
        for s in ["VERIFIED", "SIGNED", "MODIFIED", "FAILED", "PENDING"]
    ]

    # Registration activity grouped by registration_date
    date_counts = Counter(r.registration_date for r in records)
    registration_activity = [
        {"date": d, "registrations": c} for d, c in sorted(date_counts.items())
    ]

    # District distribution
    district_counts = Counter(r.district for r in records)
    district_distribution = [
        {"district": d, "count": c} for d, c in district_counts.most_common(8)
    ]

    recent_records = [r.to_dict(include_details=False) for r in records[:6]]
    recent_audit = [
        e.to_dict() for e in AuditLog.query.order_by(AuditLog.id.desc()).limit(8).all()
    ]

    keystore = current_app.extensions["keystore"]
    key_meta = keystore.get_public_metadata()
    chain_integrity = verify_audit_chain()

    return jsonify(
        {
            "stats": {
                "total_records": total_records,
                "signed_records": signed_records,
                "verified_records": verified_records,
                "failed_verifications": failed_verifications,
                "tamper_events": tamper_events,
            },
            "status_distribution": status_distribution,
            "registration_activity": registration_activity,
            "district_distribution": district_distribution,
            "recent_records": recent_records,
            "recent_audit_events": recent_audit,
            "crypto_summary": {
                "hash_algorithm": current_app.config["HASH_ALGORITHM"],
                "signature_algorithm": current_app.config["SIGNATURE_ALGORITHM"],
                "signature_standard": current_app.config["SIGNATURE_STANDARD"],
                "key_id": key_meta["key_id"],
                "public_key_fingerprint": key_meta["fingerprint_sha256"],
                "audit_chain_status": chain_integrity["status"],
                "audit_event_count": chain_integrity["total_events"],
            },
            "prototype_notice": (
                "Synthetic data only. Cryptographic verification confirms record integrity "
                "and does not validate legal land ownership or government databases."
            ),
        }
    )
