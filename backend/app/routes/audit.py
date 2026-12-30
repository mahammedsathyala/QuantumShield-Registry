"""REST API endpoints for hash-linked audit trail and signed checkpoints."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from app.audit.audit_service import (
    create_signed_checkpoint,
    simulate_full_history_rewrite,
    verify_audit_chain,
    verify_external_checkpoint_payload,
)
from app.models.models import AuditCheckpoint, AuditLog
from app.utils.auth import require_auth, require_roles

audit_bp = Blueprint("audit", __name__, url_prefix="/api/audit")


@audit_bp.get("")
@require_auth
def list_audit_events():
    query = AuditLog.query

    registry_id = (request.args.get("registry_id") or "").strip()
    if registry_id:
        query = query.filter(AuditLog.registry_id == registry_id)

    event_type = (request.args.get("event_type") or "").strip().upper()
    if event_type:
        query = query.filter(AuditLog.event_type == event_type)

    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = max(1, min(100, int(request.args.get("per_page", 25))))
    except ValueError:
        return jsonify({"error": "Pagination parameters must be integers."}), 400

    pagination = query.order_by(AuditLog.id.desc()).paginate(page=page, per_page=per_page, error_out=False)
    include_integrity = request.args.get("include_integrity", "true").lower() != "false"
    chain_integrity = verify_audit_chain() if include_integrity else None
    checkpoints = [cp.to_dict() for cp in AuditCheckpoint.query.order_by(AuditCheckpoint.id.desc()).limit(10).all()]

    event_types = [
        row[0]
        for row in AuditLog.query.with_entities(AuditLog.event_type)
        .distinct()
        .order_by(AuditLog.event_type.asc())
        .all()
    ]

    return jsonify(
        {
            "events": [e.to_dict() for e in pagination.items],
            "pagination": {
                "page": pagination.page,
                "per_page": pagination.per_page,
                "total": pagination.total,
                "pages": pagination.pages,
                "has_next": pagination.has_next,
                "has_prev": pagination.has_prev,
            },
            "chain_integrity": chain_integrity,
            "checkpoints": checkpoints,
            "event_types": event_types,
        }
    )


@audit_bp.get("/verify")
@require_auth
def verify_chain():
    return jsonify(verify_audit_chain())


@audit_bp.post("/checkpoint")
@require_roles("STATE_HQ")
def create_checkpoint():
    try:
        cp = create_signed_checkpoint()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": "ML-DSA-65 signed audit checkpoint created.", "checkpoint": cp.to_dict()}), 201


@audit_bp.post("/checkpoint/verify")
@require_auth
def verify_external_checkpoint():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Provide a valid checkpoint JSON object."}), 400
    result = verify_external_checkpoint_payload(payload)
    return jsonify(result), 200 if result.get("valid") else 400


@audit_bp.post("/simulate-rewrite")
@require_roles("STATE_HQ")
def simulate_rewrite():
    payload = request.get_json(silent=True) or {}
    checkpoint_id = payload.get("checkpoint_id")
    try:
        result = simulate_full_history_rewrite(checkpoint_id=str(checkpoint_id).strip() if checkpoint_id else None)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result), 200
