"""System health, settings, and synthetic demo data endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.crypto.mldsa_service import get_backend_capabilities
from app.models.models import LandRecord
from app.services.demo_service import seed_demo_data
from app.utils.auth import ROLE_DESCRIPTIONS, VALID_ROLES, get_current_actor, issue_role_token, require_roles
from app.utils.validators import VALID_LAND_CLASSIFICATIONS, VALID_LAND_UNITS

system_bp = Blueprint("system", __name__, url_prefix="/api")


@system_bp.get("/health")
def health_check():
    capabilities = get_backend_capabilities()
    return jsonify(
        {
            "status": "ok" if capabilities["mldsa65_supported"] else "degraded",
            "app_name": current_app.config["APP_NAME"],
            "version": current_app.config["APP_VERSION"],
            "environment": current_app.config["ENVIRONMENT"],
            "mldsa65_supported": capabilities["mldsa65_supported"],
            "signature_algorithm": current_app.config["SIGNATURE_ALGORITHM"],
            "hash_algorithm": current_app.config["HASH_ALGORITHM"],
        }
    )


@system_bp.get("/settings")
def get_settings():
    keystore = current_app.extensions["keystore"]
    key_meta = keystore.get_public_metadata()
    return jsonify(
        {
            "app_name": current_app.config["APP_NAME"],
            "version": current_app.config["APP_VERSION"],
            "environment": current_app.config["ENVIRONMENT"],
            "prototype_mode": current_app.config["PROTOTYPE_MODE"],
            "hash_algorithm": current_app.config["HASH_ALGORITHM"],
            "signature_algorithm": current_app.config["SIGNATURE_ALGORITHM"],
            "signature_standard": current_app.config["SIGNATURE_STANDARD"],
            "frontend_base_url": current_app.config["FRONTEND_BASE_URL"],
            "default_signing_mode": current_app.config.get("DEFAULT_SIGNING_MODE", "mldsa65"),
            "auth_enforced": bool(current_app.config.get("AUTH_ENFORCED", False)),
            "database_engine": "SQLite (prototype only)",
            "record_count": LandRecord.query.count(),
            "key_storage": key_meta,
            "valid_land_units": sorted(VALID_LAND_UNITS),
            "valid_land_classifications": sorted(VALID_LAND_CLASSIFICATIONS),
            "limitations": [
                "Prototype uses synthetic/demo records only; no integration with real government land databases.",
                "Cryptographic verification confirms integrity since signing time, not legal ownership validity.",
                "Private key seed is encrypted locally in development keystore; production requires a FIPS 140-3 HSM/KMS.",
                "SQLite hash chain requires externally retained signed checkpoints to detect privileged full-database rewrites.",
                "Post-quantum algorithms mitigate known quantum attacks (e.g., Shor's algorithm) but do not provide unconditional 'quantum-proof' security.",
            ],
        }
    )


@system_bp.post("/demo/seed")
@require_roles("REGISTRAR")
def seed_demo():
    result = seed_demo_data()
    return jsonify(result), 201 if result["created_count"] > 0 else 200


@system_bp.get("/auth/roles")
def list_auth_roles():
    actor = get_current_actor()
    return jsonify(
        {
            "auth_enforced": bool(current_app.config.get("AUTH_ENFORCED", False)),
            "roles": [
                {"role": role, "description": ROLE_DESCRIPTIONS[role]}
                for role in sorted(VALID_ROLES)
            ],
            "current_actor": actor,
        }
    )


@system_bp.post("/auth/session")
def create_auth_session():
    payload = request.get_json(silent=True) or {}
    role = str(payload.get("role") or "").strip().upper()
    actor_name = str(payload.get("actor_name") or role.title()).strip()
    try:
        token = issue_role_token(role, actor_name)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(
        {
            "token": token,
            "role": role,
            "actor_name": actor_name,
            "auth_enforced": bool(current_app.config.get("AUTH_ENFORCED", False)),
        }
    ), 201
