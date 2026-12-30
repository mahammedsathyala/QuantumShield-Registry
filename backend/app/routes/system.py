"""System health, settings, and synthetic demo data endpoints."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.crypto.mldsa_service import get_backend_capabilities
from app.models.models import LandRecord
from app.services.demo_service import run_guided_sandbox_demo, seed_demo_data
from app.utils.auth import ROLE_DESCRIPTIONS, VALID_ROLES, get_current_actor, require_auth, require_roles
from app.utils.gov_auth import check_public_rate_limit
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
            "prototype_only": True,
            "is_government_portal": False,
            "prototype_notice": "Synthetic prototype only — not a government portal.",
            "mldsa65_supported": capabilities["mldsa65_supported"],
            "signature_algorithm": current_app.config["SIGNATURE_ALGORITHM"],
            "hash_algorithm": current_app.config["HASH_ALGORITHM"],
        }
    )


@system_bp.get("/settings")
@require_auth
def get_settings():
    keystore = current_app.extensions["keystore"]
    key_meta = keystore.get_public_metadata()
    return jsonify(
        {
            "app_name": current_app.config["APP_NAME"],
            "version": current_app.config["APP_VERSION"],
            "environment": current_app.config["ENVIRONMENT"],
            "prototype_mode": current_app.config["PROTOTYPE_MODE"],
            "prototype_only": True,
            "is_government_portal": False,
            "prototype_notice": "Synthetic prototype only — not a government portal.",
            "hash_algorithm": current_app.config["HASH_ALGORITHM"],
            "signature_algorithm": current_app.config["SIGNATURE_ALGORITHM"],
            "signature_standard": current_app.config["SIGNATURE_STANDARD"],
            "frontend_base_url": current_app.config["FRONTEND_BASE_URL"],
            "default_signing_mode": current_app.config.get("DEFAULT_SIGNING_MODE", "mldsa65"),
            "auth_enforced": True,
            "database_engine": (
                "PostgreSQL (DATABASE_URL)"
                if str(current_app.config.get("SQLALCHEMY_DATABASE_URI", "")).startswith("postgresql")
                else "SQLite (local fallback)"
            ),
            "record_count": LandRecord.query.count(),
            "key_storage": key_meta,
            "valid_land_units": sorted(VALID_LAND_UNITS),
            "valid_land_classifications": sorted(VALID_LAND_CLASSIFICATIONS),
            "limitations": [
                "Synthetic prototype only — NOT an official government portal and NOT integrated with any real government land database.",
                "Cryptographic verification confirms integrity since signing time, not legal ownership validity.",
                "Env-secret or encrypted-file keys are used in this prototype; production requires a FIPS 140-3 HSM/KMS.",
                "Append-only database triggers guard against accidental mutation; externally retained signed checkpoints are required to detect privileged full-database rewrites.",
                "Post-quantum algorithms mitigate known quantum attacks (e.g., Shor's algorithm) but do not provide unconditional 'quantum-proof' security.",
                "Rate limiting is in-memory per process (suitable for single-worker prototype hosting only).",
                "Per-jurisdiction scoping is enforced on /api/gov/*, not yet on /api/* console record listings.",
                "Supporting document uploads are stored on local disk (ephemeral on free-tier container restarts without object storage).",
            ],
        }
    )


@system_bp.post("/demo/seed")
@require_roles("STATE_HQ")
def seed_demo():
    result = seed_demo_data()
    return jsonify(result), 201 if result["created_count"] > 0 else 200


@system_bp.post("/public/guided-demo")
def public_guided_demo():
    """Public isolated 'Try the demo' sandbox flow: zero DB writes, zero officer rights."""
    limit = int(current_app.config.get("PUBLIC_VERIFY_RATE_LIMIT", 30))
    window = int(current_app.config.get("PUBLIC_VERIFY_WINDOW_SECONDS", 60))
    allowed, retry_after = check_public_rate_limit("guided_demo", limit, window)
    if not allowed:
        resp = jsonify(
            {
                "error_code": "RATE_LIMITED",
                "error": f"Too many sandbox demo requests. Retry after {retry_after} seconds.",
            }
        )
        resp.headers["Retry-After"] = str(retry_after)
        return resp, 429

    payload = request.get_json(silent=True) or {}
    tampered_area = str(payload.get("tampered_area") or "9999").strip()
    return jsonify(run_guided_sandbox_demo(tampered_area=tampered_area)), 200


@system_bp.get("/auth/roles")
@require_auth
def list_auth_roles():
    actor = get_current_actor()
    return jsonify(
        {
            "auth_enforced": True,
            "roles": [
                {"role": role, "description": ROLE_DESCRIPTIONS[role]}
                for role in sorted(VALID_ROLES)
            ],
            "current_actor": actor,
        }
    )


@system_bp.post("/auth/session")
def create_auth_session():
    return (
        jsonify(
            {
                "error_code": "ENDPOINT_DISABLED",
                "error": "Direct role-token minting is disabled. Sign in via POST /api/gov/auth/login.",
            }
        ),
        410,
    )
