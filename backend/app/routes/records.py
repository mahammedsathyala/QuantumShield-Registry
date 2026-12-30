"""REST API endpoints for land records, versioning, verification, tamper simulation, and QR."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import parse_qs, urlparse

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import asc, desc, or_

from app.config import is_localhost_url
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
from app.utils.auth import require_auth, require_roles
from app.utils.gov_auth import check_public_rate_limit, resolve_authenticated_session
from app.utils.validators import REGISTRY_ID_PATTERN, ValidationError, validate_registration_payload

records_bp = Blueprint("records", __name__, url_prefix="/api/records")


def _rate_limit_response(scope: str, limit_cfg_key: str, default_limit: int):
    limit = int(current_app.config.get(limit_cfg_key, default_limit))
    window = int(current_app.config.get("PUBLIC_VERIFY_WINDOW_SECONDS", 60))
    allowed, retry_after = check_public_rate_limit(scope, limit, window)
    if not allowed:
        resp = jsonify(
            {
                "error_code": "RATE_LIMITED",
                "error": f"Too many public verification requests. Retry after {retry_after} seconds.",
            }
        )
        resp.headers["Retry-After"] = str(retry_after)
        return resp, 429
    return None


@records_bp.post("")
@require_roles("VRO")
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
@require_auth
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
@require_auth
def get_record(registry_id: str):
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        return jsonify({"error": f"Record '{registry_id}' not found."}), 404
    return jsonify({"record": record.to_dict(include_details=True)})


@records_bp.post("/<string:registry_id>/versions")
@require_roles("VRO")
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
    limited = _rate_limit_response("verify", "PUBLIC_VERIFY_RATE_LIMIT", 30)
    if limited is not None:
        return limited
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
    sess, user = resolve_authenticated_session()
    include_unmasked = bool(sess and user and not user.must_change_password and source != "QR")
    report, status_code = verify_land_record(
        registry_id,
        source=source,
        version_no=version_no,
        include_unmasked_record=include_unmasked,
    )
    return jsonify(report), status_code


@records_bp.post("/<string:registry_id>/tamper-simulation")
@require_auth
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
@require_auth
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
@require_auth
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
    limited = _rate_limit_response("verify_proof", "PUBLIC_VERIFY_RATE_LIMIT", 30)
    if limited is not None:
        return limited
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Upload a valid JSON proof bundle object."}), 400
    result = verify_offline_proof_bundle(payload)
    return jsonify(result), 200 if result.get("valid") else 400


_ALLOWED_QR_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_MAX_QR_BYTES = 5 * 1024 * 1024


def _extract_registry_id_from_qr_text(raw_text: str) -> tuple[str | None, int | None]:
    """Extract (registry_id, optional_version) from a decoded QR URL or plain ID."""
    text = (raw_text or "").strip()
    if not text:
        return None, None
    version_no: int | None = None
    if text.startswith("http://") or text.startswith("https://"):
        parsed = urlparse(text)
        qs = parse_qs(parsed.query)
        raw_ver = (qs.get("version") or [None])[0]
        if raw_ver and raw_ver.isdigit() and int(raw_ver) >= 1:
            version_no = int(raw_ver)
        segments = [seg for seg in parsed.path.split("/") if seg]
        candidate = segments[-1].upper() if segments else ""
    else:
        candidate = text.upper()

    if REGISTRY_ID_PATTERN.match(candidate):
        return candidate, version_no
    match = re.search(r"QS[R]?-\d{4}-[A-Z0-9]{4,12}", text.upper())
    if match:
        return match.group(0), version_no
    return None, None


@records_bp.post("/verify-qr-upload")
def verify_qr_upload():
    """Decode an uploaded QR image (PNG/JPG/WEBP) and verify the linked land record live."""
    limited = _rate_limit_response("qr_upload", "PUBLIC_QR_UPLOAD_RATE_LIMIT", 15)
    if limited is not None:
        return limited
    file_obj = request.files.get("file")
    if not file_obj or not file_obj.filename:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "Upload a QR code image file."}), 400
    lower_name = file_obj.filename.lower()
    if not any(lower_name.endswith(ext) for ext in _ALLOWED_QR_EXTS):
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "Unsupported image type. Upload PNG, JPG, JPEG, WEBP, or BMP.",
                }
            ),
            400,
        )
    raw_bytes = file_obj.read(_MAX_QR_BYTES + 1)
    if len(raw_bytes) == 0:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "Uploaded image is empty."}), 400
    if len(raw_bytes) > _MAX_QR_BYTES:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "QR image exceeds 5 MB limit."}), 400

    try:
        import cv2
        import numpy as np
    except ImportError:
        return (
            jsonify(
                {
                    "error_code": "DECODER_UNAVAILABLE",
                    "error": "Server QR image decoder (OpenCV) is not installed on this host. Enter the unique Registry ID directly.",
                }
            ),
            503,
        )

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    mat = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if mat is None:
        return jsonify({"error_code": "INVALID_IMAGE", "error": "Could not read the uploaded image file."}), 400

    detector = cv2.QRCodeDetector()
    decoded_text, _, _ = detector.detectAndDecode(mat)
    if not decoded_text:
        # Retry on grayscale for higher contrast photos/screenshots
        gray = cv2.cvtColor(mat, cv2.COLOR_BGR2GRAY)
        decoded_text, _, _ = detector.detectAndDecode(gray)

    if not decoded_text:
        return (
            jsonify(
                {
                    "error_code": "QR_NOT_FOUND",
                    "error": "No readable QR code found in this image. Upload a clear, uncropped QR code image.",
                }
            ),
            400,
        )

    reg_id, version_no = _extract_registry_id_from_qr_text(decoded_text)
    if not reg_id:
        return (
            jsonify(
                {
                    "error_code": "INVALID_QR_PAYLOAD",
                    "error": f"Decoded QR content does not contain a valid QuantumShield Registry ID: {decoded_text[:120]}",
                }
            ),
            400,
        )

    report, status_code = verify_land_record(reg_id, source="QR", version_no=version_no)
    report["decoded_qr_text"] = decoded_text
    return jsonify(report), status_code


@records_bp.get("/<string:registry_id>/qr")
def get_record_qr(registry_id: str):
    limited = _rate_limit_response("qr_image", "PUBLIC_VERIFY_RATE_LIMIT", 30)
    if limited is not None:
        return limited
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        return jsonify({"error": f"Record '{registry_id}' not found."}), 404

    base_url = str(current_app.config.get("FRONTEND_BASE_URL") or "").strip().rstrip("/")
    env_name = str(current_app.config.get("ENVIRONMENT", "")).lower()
    is_prod_like = env_name in {"production", "prod", "prototype-production"}

    requested_origin = (request.args.get("origin") or "").strip().rstrip("/")
    if requested_origin:
        allowed_origins = {o.rstrip("/") for o in current_app.config.get("CORS_ORIGINS", [])}
        allow_override = (requested_origin in allowed_origins or requested_origin == base_url) and not (
            is_prod_like and is_localhost_url(requested_origin)
        )
        if allow_override:
            base_url = requested_origin

    if is_prod_like and is_localhost_url(base_url):
        current_app.logger.warning(
            "Generating QR code with localhost URL (%s) in %s; set QS_FRONTEND_URL to your public URL.",
            base_url,
            env_name,
        )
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
