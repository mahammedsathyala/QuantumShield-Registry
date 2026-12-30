"""REST API endpoints for the two-step ownership transfer workflow (SRS FR-13, FR-14, FR-15)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.models.models import LandRecord, OwnershipTransfer
from app.services.registry_service import (
    create_ownership_transfer_request,
    decide_ownership_transfer,
    get_ownership_history,
)
from app.utils.auth import get_actor_label, require_auth, require_roles
from app.utils.validators import (
    validate_transfer_decision_payload,
    validate_transfer_request_payload,
)

transfers_bp = Blueprint("transfers", __name__, url_prefix="/api/transfers")


@transfers_bp.get("")
@require_auth
def list_transfers():
    status = (request.args.get("status") or "").strip().upper()
    registry_id = (request.args.get("registry_id") or "").strip()

    query = OwnershipTransfer.query
    if status:
        query = query.filter(OwnershipTransfer.status == status)
    if registry_id:
        query = query.filter(OwnershipTransfer.registry_id == registry_id)

    transfers = query.order_by(OwnershipTransfer.requested_at.desc()).all()
    return jsonify({"transfers": [t.to_dict() for t in transfers]})


@transfers_bp.post("")
@require_roles("VRO")
def create_transfer():
    payload = request.get_json(silent=True)
    cleaned = validate_transfer_request_payload(payload)
    actor = get_actor_label(default="VRO:unknown")
    try:
        created = create_ownership_transfer_request(cleaned, actor=actor)
    except LookupError as exc:
        return jsonify({"error_code": "NOT_FOUND", "error": str(exc)}), 404
    except RuntimeError as exc:
        return jsonify({"error_code": "INTEGRITY_FAILURE", "error": str(exc)}), 409
    except ValueError as exc:
        return jsonify({"error_code": "DUPLICATE" if "already" in str(exc).lower() else "STATE_CONFLICT", "error": str(exc)}), 409
    return jsonify({"message": "Ownership transfer request saved as PENDING. Current owner unchanged.", "transfer": created}), 201


@transfers_bp.post("/<string:transaction_id>/decision")
@require_roles("MRO")
def decide_transfer(transaction_id: str):
    payload = request.get_json(silent=True)
    cleaned = validate_transfer_decision_payload(payload)
    actor = get_actor_label(default="MRO:unknown")
    try:
        result = decide_ownership_transfer(
            transaction_id=transaction_id,
            decision=cleaned["decision"],
            reason=cleaned.get("reason", ""),
            actor=actor,
            signing_mode=cleaned.get("signing_mode"),
        )
    except LookupError as exc:
        return jsonify({"error_code": "NOT_FOUND", "error": str(exc)}), 404
    except PermissionError as exc:
        return jsonify({"error_code": "FORBIDDEN", "error": str(exc)}), 403
    except RuntimeError as exc:
        return jsonify({"error_code": "INTEGRITY_FAILURE", "error": str(exc)}), 409
    except ValueError as exc:
        return jsonify({"error_code": "STATE_CONFLICT", "error": str(exc)}), 409
    return jsonify(result), 200


@transfers_bp.get("/history/<string:registry_id>")
@require_auth
def transfer_history(registry_id: str):
    if not LandRecord.query.filter_by(registry_id=registry_id).first():
        return jsonify({"error_code": "NOT_FOUND", "error": f"Record '{registry_id}' not found."}), 404
    return jsonify(get_ownership_history(registry_id)), 200
