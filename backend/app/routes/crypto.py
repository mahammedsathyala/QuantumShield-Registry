"""Cryptographic security status and interactive SHA-256 / ML-DSA-65 demonstration endpoints."""

from __future__ import annotations

import base64

from flask import Blueprint, current_app, jsonify, request

from app.crypto.canonicalize import canonicalize_json, sha256_hex
from app.crypto.mldsa_service import (
    get_backend_capabilities,
    run_self_test,
    verify_signature,
)
from app.models.models import DigitalSignature, PublicKey, VerificationLog
from app.services.registry_service import rotate_active_signing_key, update_public_key_status
from app.utils.auth import require_auth, require_roles

crypto_bp = Blueprint("crypto", __name__, url_prefix="/api/crypto")


@crypto_bp.get("/status")
@require_auth
def crypto_status():
    keystore = current_app.extensions["keystore"]
    key_meta = keystore.get_public_metadata()
    capabilities = get_backend_capabilities()

    total_signatures = DigitalSignature.query.count()
    passed_verifications = VerificationLog.query.filter_by(final_status="VALID").count()
    failed_verifications = VerificationLog.query.filter_by(final_status="FAILED").count()
    public_keys = [pk.to_dict() for pk in PublicKey.query.order_by(PublicKey.id.desc()).all()]

    ed_keystore = current_app.extensions.get("ed25519_keystore")
    hybrid_meta = ed_keystore.get_public_metadata() if ed_keystore else None

    return jsonify(
        {
            "capabilities": capabilities,
            "active_key": key_meta,
            "hybrid_companion_key": hybrid_meta,
            "default_signing_mode": current_app.config.get("DEFAULT_SIGNING_MODE", "mldsa65"),
            "public_keys": public_keys,
            "runtime_metrics": {
                "signatures_generated": total_signatures,
                "verifications_passed": passed_verifications,
                "verifications_failed": failed_verifications,
            },
            "signature_context": current_app.config["SIGNATURE_CONTEXT"].decode("utf-8"),
        }
    )


@crypto_bp.post("/keys/rotate")
@require_roles("STATE_HQ", block_judge=True)
def rotate_signing_key():
    """Rotate the active ML-DSA-65 signing key (old key moves to RETIRED)."""
    payload = request.get_json(silent=True) or {}
    reason = str(payload.get("reason") or "Manual key rotation from security console").strip()
    result = rotate_active_signing_key(reason=reason)
    return jsonify({"message": "ML-DSA-65 signing key rotated successfully.", **result}), 201


@crypto_bp.post("/keys/<string:key_id>/status")
@require_roles("STATE_HQ", block_judge=True)
def set_key_status(key_id: str):
    """Transition a non-active public key between RETIRED and REVOKED."""
    payload = request.get_json(silent=True) or {}
    new_status = str(payload.get("status") or "").strip()
    reason = str(payload.get("reason") or "").strip()
    if not new_status:
        return jsonify({"error": "Provide target status ('RETIRED' or 'REVOKED')."}), 400
    try:
        updated = update_public_key_status(key_id, new_status, reason=reason)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"message": f"Public key '{key_id}' status updated to {updated['status']}.", "key": updated}), 200


@crypto_bp.post("/self-test")
@require_auth
def trigger_self_test():
    return jsonify(run_self_test())


@crypto_bp.post("/demo-sign-verify")
@require_auth
def demo_sign_verify():
    """Live lab: hash arbitrary text with SHA-256, sign with ML-DSA-65, and verify."""
    payload = request.get_json(silent=True) or {}
    raw_text = str(payload.get("text") or "").strip()
    if not raw_text:
        return jsonify({"error": "Provide non-empty text to hash and sign."}), 400
    if len(raw_text) > 4000:
        return jsonify({"error": "Input text must be 4000 characters or fewer."}), 400

    tamper_text = payload.get("tamper_text")
    canonical = canonicalize_json({"demo_input": raw_text})
    digest = sha256_hex(canonical)

    keystore = current_app.extensions["keystore"]
    ctx = b"QuantumShield-InteractiveDemo-v1"
    key_id, sig_bytes = keystore.sign(canonical.encode("utf-8"), context=ctx)
    pub_key = PublicKey.query.filter_by(key_id=key_id).first()
    if not pub_key:
        return jsonify({"error": f"Active public key '{key_id}' is not registered in the database."}), 500
    pk_bytes = base64.b64decode(pub_key.public_key_b64)

    original_valid = verify_signature(pk_bytes, sig_bytes, canonical.encode("utf-8"), context=ctx)

    tamper_result = None
    if tamper_text is not None:
        tampered_canonical = canonicalize_json({"demo_input": str(tamper_text).strip()})
        tampered_digest = sha256_hex(tampered_canonical)
        tamper_valid = verify_signature(pk_bytes, sig_bytes, tampered_canonical.encode("utf-8"), context=ctx)
        tamper_result = {
            "tampered_canonical": tampered_canonical,
            "tampered_sha256": tampered_digest,
            "hash_match": tampered_digest == digest,
            "signature_valid": tamper_valid,
        }

    sig_b64 = base64.b64encode(sig_bytes).decode("ascii")
    return jsonify(
        {
            "canonical_input": canonical,
            "sha256_hash": digest,
            "algorithm": "ML-DSA-65",
            "standard": "FIPS 204",
            "public_key_id": key_id,
            "signature_size_bytes": len(sig_bytes),
            "signature_preview": f"{sig_b64[:64]}...{sig_b64[-32:]}",
            "original_verification_valid": original_valid,
            "tamper_check": tamper_result,
        }
    )
