"""REST API endpoints for land records, versioning, verification, tamper simulation, and QR."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import asc, desc, or_

from app.models.models import LandRecord, RecordVersion, VerificationLog
from app.services.registry_service import (
    build_portable_proof_bundle,
    create_record_version,
    generate_qr_image_png,
    register_land_record,
    simulate_tamper_verification,
    verify_land_record,
    verify_offline_proof_bundle,
)
from app.utils.auth import require_roles
from app.utils.validators import ValidationError, validate_registration_payload

records_bp = Blueprint("records", __name__, url_prefix="/api/records")


@records_bp.post("")
@require_roles("REGISTRAR")
def create_record():
    payload = request.get_json(silent=True)
    cleaned = validate_registration_payload(payload)
    try:
        # Keep public API records clearly distinct from seeded demo dataset unless explicitly allowed
        is_demo = bool(payload.get("is_demo_data", False)) and current_app.config.get("PROTOTYPE_MODE", False)
        signing_mode = str(payload.get("signing_mode") or "").strip() or None
        created = register_land_record(cleaned, is_demo_data=is_demo, signing_mode=signing_mode)
    except ValueError as exc:
        return jsonify({"error_code": "DUPLICATE", "error": str(exc)}), 409
    return jsonify({"message": "Land record registered and signed with ML-DSA-65.", "record": created}), 201


@records_bp.get("")
def list_records():
    query = LandRecord.query

    search = (request.args.get("search") or "").strip()
    if search:
        like_term = f"%{search}%"
        query = query.filter(
            or_(
                LandRecord.registry_id.ilike(like_term),
                LandRecord.owner_full_name.ilike(like_term),
                LandRecord.survey_number.ilike(like_term),
            )
        )

    district = (request.args.get("district") or "").strip()
    if district:
        query = query.filter(LandRecord.district == district)

    status = (request.args.get("status") or "").strip().upper()
    if status:
        query = query.filter(LandRecord.verification_status == status)

    date_from = (request.args.get("date_from") or "").strip()
    if date_from:
        try:
            date.fromisoformat(date_from)
        except ValueError:
            return jsonify({"error": "date_from must use YYYY-MM-DD format."}), 400
        query = query.filter(LandRecord.registration_date >= date_from)

    date_to = (request.args.get("date_to") or "").strip()
    if date_to:
        try:
            date.fromisoformat(date_to)
        except ValueError:
            return jsonify({"error": "date_to must use YYYY-MM-DD format."}), 400
        query = query.filter(LandRecord.registration_date <= date_to)

    sort_by = request.args.get("sort_by", "created_at")
    sort_dir = request.args.get("sort_dir", "desc").lower()
    sort_map = {
        "created_at": LandRecord.created_at,
        "registration_date": LandRecord.registration_date,
        "owner_full_name": LandRecord.owner_full_name,
        "registry_id": LandRecord.registry_id,
        "district": LandRecord.district,
        "verification_status": LandRecord.verification_status,
    }
    column = sort_map.get(sort_by, LandRecord.created_at)
    query = query.order_by(asc(column) if sort_dir == "asc" else desc(column))

    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = max(1, min(100, int(request.args.get("per_page", 10))))
    except ValueError:
        return jsonify({"error": "Pagination parameters must be integers."}), 400

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    # Distinct districts for filter dropdown
    districts = [
        row[0]
        for row in LandRecord.query.with_entities(LandRecord.district)
        .distinct()
        .order_by(LandRecord.district.asc())
        .all()
    ]

    return jsonify(
        {
            "records": [rec.to_dict(include_details=False) for rec in pagination.items],
            "pagination": {
                "page": pagination.page,
                "per_page": pagination.per_page,
                "total": pagination.total,
                "pages": pagination.pages,
                "has_next": pagination.has_next,
                "has_prev": pagination.has_prev,
            },
            "facets": {"districts": districts},
        }
    )


@records_bp.get("/<string:registry_id>")
def get_record(registry_id: str):
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        return jsonify({"error": f"Record '{registry_id}' not found."}), 404
    return jsonify({"record": record.to_dict(include_details=True)})


@records_bp.post("/<string:registry_id>/versions")
@require_roles("REGISTRAR")
def add_version(registry_id: str):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400
    change_summary = str(payload.get("change_summary") or "").strip()
    updates = validate_registration_payload(payload, partial=True)
    try:
        updated = create_record_version(registry_id, updates, change_summary=change_summary)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": "New signed record version created.", "record": updated}), 201


@records_bp.post("/<string:registry_id>/verify")
def verify_record(registry_id: str):
    payload = request.get_json(silent=True) or {}
    source = str(payload.get("source") or "API").upper()
    if source not in {"API", "QR"}:
        source = "API"
    raw_version = payload.get("version") or request.args.get("version")
    version_no = None
    if raw_version is not None and str(raw_version).strip() != "":
        try:
            version_no = int(raw_version)
            if version_no < 1:
                raise ValueError()
        except ValueError:
            return jsonify({"error_code": "VALIDATION_ERROR", "error": "version must be a positive integer."}), 400
    report, status_code = verify_land_record(registry_id, source=source, version_no=version_no)
    return jsonify(report), status_code


@records_bp.post("/<string:registry_id>/tamper-simulation")
def tamper_simulation(registry_id: str):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    field = str(payload.get("field") or "land_area").strip()
    tampered_value = str(payload.get("tampered_value") or "").strip()
    corrupt_signature = bool(payload.get("corrupt_signature", False))

    if not corrupt_signature and not tampered_value:
        return jsonify({"error": "Provide a tampered_value or enable corrupt_signature."}), 400

    report, status_code = simulate_tamper_verification(
        registry_id=registry_id,
        field_to_tamper=field,
        tampered_value=tampered_value,
        corrupt_signature=corrupt_signature,
    )
    return jsonify(report), status_code


@records_bp.get("/<string:registry_id>/history")
def get_record_history(registry_id: str):
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        return jsonify({"error": f"Record '{registry_id}' not found."}), 404

    versions = (
        RecordVersion.query.filter_by(record_id=record.id)
        .order_by(RecordVersion.version.desc())
        .all()
    )
    verifications = (
        VerificationLog.query.filter_by(record_id=record.id)
        .order_by(VerificationLog.verified_at.desc())
        .limit(50)
        .all()
    )
    return jsonify(
        {
            "registry_id": registry_id,
            "current_version": record.current_version,
            "versions": [v.to_dict() for v in versions],
            "verifications": [vl.to_dict() for vl in verifications],
        }
    )


@records_bp.get("/<string:registry_id>/proof")
def export_record_proof(registry_id: str):
    """Export a self-contained portable JSON proof bundle (no secret material)."""
    try:
        bundle = build_portable_proof_bundle(registry_id)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(bundle), 200


@records_bp.post("/verify-proof")
def verify_proof_bundle():
    """Statelessly verify an uploaded portable JSON proof bundle without querying DB records."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Upload a valid JSON proof bundle object."}), 400
    result = verify_offline_proof_bundle(payload)
    return jsonify(result), 200 if result.get("valid") else 400


@records_bp.get("/<string:registry_id>/qr")
def get_record_qr(registry_id: str):
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        return jsonify({"error": f"Record '{registry_id}' not found."}), 404

    base_url = current_app.config["FRONTEND_BASE_URL"].rstrip("/")
    requested_origin = (request.args.get("origin") or "").strip().rstrip("/")
    if requested_origin:
        allowed_origins = {o.rstrip("/") for o in current_app.config.get("CORS_ORIGINS", [])}
        if requested_origin in allowed_origins or requested_origin == base_url:
            base_url = requested_origin
    verification_url = f"{base_url}/verify/{record.registry_id}"

    # Optional JSON metadata mode so frontend can render the verification URL alongside PNG
    if request.args.get("format") == "json":
        return jsonify(
            {
                "registry_id": record.registry_id,
                "verification_url": verification_url,
                "qr_image_url": f"/api/records/{record.registry_id}/qr",
                "contains_private_key": False,
                "contains_personal_data": False,
            }
        )

    try:
        png_bytes = generate_qr_image_png(record.registry_id, verification_url)
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503

    return Response(
        png_bytes,
        mimetype="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Verification-URL": verification_url,
        },
    )
