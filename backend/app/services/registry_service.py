"""Core business logic for land record registration, verification, versioning, and QR codes."""

from __future__ import annotations

import base64
import io
import secrets
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app.audit.audit_service import log_audit_event
from app.crypto.canonicalize import (
    GENESIS_VERSION_HASH,
    PAYLOAD_SCHEMA_V1,
    compute_record_integrity_bundle,
    sha256_hex,
)
from app.crypto.hybrid_service import CLASSICAL_ALGORITHM_NAME, verify_ed25519_signature
from app.crypto.mldsa_service import (
    ALGORITHM_NAME,
    STANDARD_NAME,
    verify_signature,
)
from app.extensions import db
from app.models.models import (
    DigitalSignature,
    LandRecord,
    OwnershipTransfer,
    PublicKey,
    RecordVersion,
    VerificationLog,
)
from app.utils.auth import get_actor_label
from app.utils.validators import mask_owner_name


def ensure_active_public_key() -> PublicKey:
    """Ensure the backend keystore's active ML-DSA-65 public key exists in SQLite."""
    keystore = current_app.extensions["keystore"]
    key_id, pub_info = keystore.ensure_initialized()

    pub_key = PublicKey.query.filter_by(key_id=key_id).first()
    if pub_key:
        return pub_key

    pub_key = PublicKey(
        key_id=key_id,
        algorithm=pub_info.algorithm,
        standard=pub_info.standard,
        public_key_b64=pub_info.public_key_b64,
        fingerprint_sha256=pub_info.fingerprint_sha256,
        key_size_bytes=pub_info.key_size_bytes,
        status="ACTIVE",
        purpose="LAND_RECORD_SIGNING",
    )
    db.session.add(pub_key)
    db.session.commit()
    return pub_key


def generate_registry_id(year: int | None = None) -> str:
    """Generate a collision-free unique Registry ID (e.g., QS-2026-A7F3C91E)."""
    target_year = year or datetime.now(timezone.utc).year
    for _ in range(25):
        token = secrets.token_hex(4).upper()
        candidate = f"QS-{target_year}-{token}"
        if not LandRecord.query.filter_by(registry_id=candidate).first():
            return candidate
    raise RuntimeError("Unable to generate a unique Registry ID after 25 attempts.")


def rotate_active_signing_key(reason: str = "Scheduled key rotation") -> dict:
    """Rotate the active ML-DSA-65 signing key, retiring the previous key in SQLite."""
    keystore = current_app.extensions["keystore"]
    old_key_id, new_key_id, pub_info = keystore.rotate_key()

    if old_key_id:
        old_pk = PublicKey.query.filter_by(key_id=old_key_id).first()
        if old_pk and old_pk.status == "ACTIVE":
            old_pk.status = "RETIRED"

    new_pk = PublicKey.query.filter_by(key_id=new_key_id).first()
    if not new_pk:
        new_pk = PublicKey(
            key_id=new_key_id,
            algorithm=pub_info.algorithm,
            standard=pub_info.standard,
            public_key_b64=pub_info.public_key_b64,
            fingerprint_sha256=pub_info.fingerprint_sha256,
            key_size_bytes=pub_info.key_size_bytes,
            status="ACTIVE",
            purpose="LAND_RECORD_SIGNING",
        )
        db.session.add(new_pk)
    else:
        new_pk.status = "ACTIVE"

    log_audit_event(
        event_type="KEY_ROTATED",
        registry_id=None,
        event_details={
            "previous_key_id": old_key_id,
            "new_key_id": new_key_id,
            "new_key_fingerprint": pub_info.fingerprint_sha256,
            "reason": (reason or "Scheduled key rotation")[:200],
            "algorithm": pub_info.algorithm,
        },
        commit=False,
    )
    db.session.commit()
    return {
        "previous_key_id": old_key_id,
        "active_key": new_pk.to_dict(),
        "reason": reason or "Scheduled key rotation",
    }


def update_public_key_status(key_id: str, new_status: str, reason: str = "") -> dict:
    """Update status of a non-active public key (RETIRED or REVOKED)."""
    normalized = new_status.strip().upper()
    if normalized not in {"RETIRED", "REVOKED"}:
        raise ValueError("Allowed status transitions are RETIRED or REVOKED.")

    pk = PublicKey.query.filter_by(key_id=key_id).first()
    if not pk:
        raise LookupError(f"Public key '{key_id}' not found.")
    if pk.status == "ACTIVE":
        raise ValueError("Cannot retire or revoke the ACTIVE key directly. Rotate the key first.")

    old_status = pk.status
    pk.status = normalized
    log_audit_event(
        event_type="KEY_STATUS_UPDATED",
        registry_id=None,
        event_details={
            "key_id": key_id,
            "previous_status": old_status,
            "new_status": normalized,
            "reason": (reason or "Manual key lifecycle update")[:200],
        },
        commit=False,
    )
    db.session.commit()
    return pk.to_dict()


def register_land_record(
    cleaned_data: dict,
    registry_id: str | None = None,
    is_demo_data: bool = False,
    signing_mode: str | None = None,
) -> dict:
    """Atomically register, canonicalize, hash (SHA-256), sign (ML-DSA-65 or Hybrid), and audit a record."""
    if registry_id:
        if LandRecord.query.filter_by(registry_id=registry_id).first():
            raise ValueError(f"Registry ID '{registry_id}' already exists.")
        reg_id = registry_id
    else:
        reg_id = generate_registry_id()

    state_val = cleaned_data.get("state") or "Telangana"
    subdivision_val = cleaned_data.get("subdivision_no") or ""

    # Duplicate parcel prevention (SRS FR-01 / FR-02 / AT-02)
    dup = LandRecord.query.filter(
        db.func.lower(LandRecord.state) == state_val.lower(),
        db.func.lower(LandRecord.district) == cleaned_data["district"].lower(),
        db.func.lower(LandRecord.mandal) == cleaned_data["mandal"].lower(),
        db.func.lower(LandRecord.village) == cleaned_data["village"].lower(),
        db.func.lower(LandRecord.survey_number) == cleaned_data["survey_number"].lower(),
        db.func.lower(LandRecord.subdivision_no) == subdivision_val.lower(),
    ).first()
    if dup:
        raise ValueError(
            f"Duplicate parcel already registered under Registry ID '{dup.registry_id}' "
            f"({cleaned_data['district']} / {cleaned_data['village']} / Survey {cleaned_data['survey_number']})."
        )

    mode_raw = (signing_mode or current_app.config.get("DEFAULT_SIGNING_MODE", "mldsa65")).strip().lower()
    use_hybrid = mode_raw in {"hybrid", "ed25519+ml-dsa-65", "ed25519+mldsa65"}
    stored_mode = "HYBRID" if use_hybrid else "ML-DSA-65"

    pub_key = ensure_active_public_key()
    keystore = current_app.extensions["keystore"]
    context = current_app.config["SIGNATURE_CONTEXT"]
    actor = get_actor_label(default="REGISTRAR:demo")

    record = LandRecord(
        registry_id=reg_id,
        state=state_val,
        owner_full_name=cleaned_data["owner_full_name"],
        guardian_name=cleaned_data["guardian_name"],
        district=cleaned_data["district"],
        mandal=cleaned_data["mandal"],
        village=cleaned_data["village"],
        survey_number=cleaned_data["survey_number"],
        subdivision_no=subdivision_val,
        plot_number=cleaned_data["plot_number"],
        land_area=cleaned_data["land_area"],
        land_unit=cleaned_data["land_unit"],
        land_classification=cleaned_data["land_classification"],
        registration_date=cleaned_data["registration_date"],
        document_reference_number=cleaned_data["document_reference_number"],
        additional_notes=cleaned_data.get("additional_notes", ""),
        current_version=1,
        canonical_payload="",
        sha256_hash="",
        signature_status="PENDING",
        verification_status="PENDING",
        is_demo_data=is_demo_data,
    )

    canonical_str, sha256_digest = compute_record_integrity_bundle(record.canonical_fields())
    record.canonical_payload = canonical_str
    record.sha256_hash = sha256_digest

    # Sign canonical UTF-8 payload using ML-DSA-65 (FIPS 204)
    canonical_bytes = canonical_str.encode("utf-8")
    key_id, sig_bytes = keystore.sign(canonical_bytes, context=context)
    if key_id != pub_key.key_id:
        pub_key = ensure_active_public_key()

    # Self-verify signature before committing (SRS FR-06 step 4)
    if not verify_signature(base64.b64decode(pub_key.public_key_b64), sig_bytes, canonical_bytes, context=context):
        raise RuntimeError("Self-verification of generated ML-DSA-65 signature failed; transaction aborted.")

    classical_algo = None
    classical_pub_b64 = None
    classical_sig_b64 = None
    if use_hybrid:
        ed_keystore = current_app.extensions["ed25519_keystore"]
        _, ed_pub_bytes, ed_sig_bytes = ed_keystore.sign(canonical_bytes)
        classical_algo = CLASSICAL_ALGORITHM_NAME
        classical_pub_b64 = base64.b64encode(ed_pub_bytes).decode("ascii")
        classical_sig_b64 = base64.b64encode(ed_sig_bytes).decode("ascii")

    try:
        record.signature_status = "SIGNED"
        record.verification_status = "SIGNED"
        db.session.add(record)
        db.session.flush()  # Populate record.id inside transaction

        signature = DigitalSignature(
            record_id=record.id,
            public_key_id=pub_key.id,
            version=1,
            algorithm=ALGORITHM_NAME,
            standard=STANDARD_NAME,
            signed_hash_sha256=sha256_digest,
            signature_b64=base64.b64encode(sig_bytes).decode("ascii"),
            signature_size_bytes=len(sig_bytes),
            context_label=context.decode("utf-8"),
            signing_mode=stored_mode,
            classical_algorithm=classical_algo,
            classical_public_key_b64=classical_pub_b64,
            classical_signature_b64=classical_sig_b64,
        )
        db.session.add(signature)
        db.session.flush()

        version_row = RecordVersion(
            record_id=record.id,
            registry_id=record.registry_id,
            version=1,
            payload_schema=PAYLOAD_SCHEMA_V1,
            previous_version_hash=GENESIS_VERSION_HASH,
            canonical_payload=canonical_str,
            sha256_hash=sha256_digest,
            signature_id=signature.id,
            transaction_id=None,
            created_by=actor,
            change_summary="Initial synthetic registration" if is_demo_data else "Initial registration",
        )
        db.session.add(version_row)

        log_audit_event(
            event_type="RECORD_REGISTERED",
            registry_id=record.registry_id,
            actor=actor,
            event_details={
                "state": record.state,
                "district": record.district,
                "survey_number": record.survey_number,
                "version": 1,
                "sha256_hash": sha256_digest,
                "signing_mode": stored_mode,
                "is_demo_data": is_demo_data,
            },
            commit=False,
        )
        log_audit_event(
            event_type="RECORD_SIGNED",
            registry_id=record.registry_id,
            actor=actor,
            event_details={
                "algorithm": f"{classical_algo}+{ALGORITHM_NAME}" if use_hybrid else ALGORITHM_NAME,
                "signing_mode": stored_mode,
                "standard": STANDARD_NAME,
                "public_key_id": pub_key.key_id,
                "signature_size_bytes": len(sig_bytes),
                "signed_hash_sha256": sha256_digest,
            },
            commit=False,
        )

        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ValueError("Duplicate Registry ID or database constraint violation.") from exc
    except Exception:
        db.session.rollback()
        raise

    return record.to_dict(include_details=True)


def create_record_version(
    registry_id: str,
    updates: dict,
    change_summary: str,
    transaction_id: str | None = None,
    actor: str | None = None,
    signing_mode: str | None = None,
) -> dict:
    """Create a new authorized version of an existing record, chained via previous_version_hash."""
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        raise LookupError(f"Record '{registry_id}' not found.")

    pub_key = ensure_active_public_key()
    keystore = current_app.extensions["keystore"]
    context = current_app.config["SIGNATURE_CONTEXT"]
    actor_label = actor or get_actor_label(default="REGISTRAR:demo")

    prev_hash = record.sha256_hash

    allowed_fields = [
        "state",
        "owner_full_name",
        "guardian_name",
        "district",
        "mandal",
        "village",
        "survey_number",
        "subdivision_no",
        "plot_number",
        "land_area",
        "land_unit",
        "land_classification",
        "registration_date",
        "document_reference_number",
        "additional_notes",
    ]
    changed_fields = []
    for field in allowed_fields:
        if field in updates and getattr(record, field) != updates[field]:
            changed_fields.append(field)
            setattr(record, field, updates[field])

    if not changed_fields:
        raise ValueError("No field changes detected for new version.")

    mode_raw = (signing_mode or current_app.config.get("DEFAULT_SIGNING_MODE", "mldsa65")).strip().lower()
    use_hybrid = mode_raw in {"hybrid", "ed25519+ml-dsa-65", "ed25519+mldsa65"}
    stored_mode = "HYBRID" if use_hybrid else "ML-DSA-65"

    new_version = record.current_version + 1
    record.current_version = new_version
    canonical_str, sha256_digest = compute_record_integrity_bundle(record.canonical_fields())
    record.canonical_payload = canonical_str
    record.sha256_hash = sha256_digest
    record.signature_status = "SIGNED"
    record.verification_status = "SIGNED"

    canonical_bytes = canonical_str.encode("utf-8")
    _, sig_bytes = keystore.sign(canonical_bytes, context=context)

    if not verify_signature(base64.b64decode(pub_key.public_key_b64), sig_bytes, canonical_bytes, context=context):
        db.session.rollback()
        raise RuntimeError("Self-verification of new version signature failed; transaction rolled back.")

    classical_algo = None
    classical_pub_b64 = None
    classical_sig_b64 = None
    if use_hybrid:
        ed_keystore = current_app.extensions["ed25519_keystore"]
        _, ed_pub_bytes, ed_sig_bytes = ed_keystore.sign(canonical_bytes)
        classical_algo = CLASSICAL_ALGORITHM_NAME
        classical_pub_b64 = base64.b64encode(ed_pub_bytes).decode("ascii")
        classical_sig_b64 = base64.b64encode(ed_sig_bytes).decode("ascii")

    signature = DigitalSignature(
        record_id=record.id,
        public_key_id=pub_key.id,
        version=new_version,
        algorithm=ALGORITHM_NAME,
        standard=STANDARD_NAME,
        signed_hash_sha256=sha256_digest,
        signature_b64=base64.b64encode(sig_bytes).decode("ascii"),
        signature_size_bytes=len(sig_bytes),
        context_label=context.decode("utf-8"),
        signing_mode=stored_mode,
        classical_algorithm=classical_algo,
        classical_public_key_b64=classical_pub_b64,
        classical_signature_b64=classical_sig_b64,
    )
    db.session.add(signature)
    db.session.flush()

    version_row = RecordVersion(
        record_id=record.id,
        registry_id=record.registry_id,
        version=new_version,
        payload_schema=PAYLOAD_SCHEMA_V1,
        previous_version_hash=prev_hash,
        canonical_payload=canonical_str,
        sha256_hash=sha256_digest,
        signature_id=signature.id,
        transaction_id=transaction_id,
        created_by=actor_label,
        change_summary=change_summary.strip()[:255] or f"Updated fields: {', '.join(changed_fields)}",
    )
    db.session.add(version_row)

    log_audit_event(
        event_type="RECORD_VERSION_CREATED",
        registry_id=record.registry_id,
        actor=actor_label,
        event_details={
            "version": new_version,
            "previous_version_hash": prev_hash,
            "transaction_id": transaction_id,
            "changed_fields": changed_fields,
            "change_summary": version_row.change_summary,
            "sha256_hash": sha256_digest,
            "algorithm": ALGORITHM_NAME,
            "signing_mode": stored_mode,
        },
        commit=False,
    )
    db.session.commit()
    return record.to_dict(include_details=True)


def verify_land_record(
    registry_id: str,
    source: str = "API",
    version_no: int | None = None,
    include_unmasked_record: bool = False,
) -> tuple[dict, int]:
    """Cryptographically verify a land record (current or historical version).

    Implements SRS FR-07, FR-08, FR-09, and NFR-18:
    - Never returns VALID simply because a row exists in SQLite.
    - Checks external pinned public-key fingerprint outside SQLite.
    - Verifies version chain continuity (`previous_version_hash`).
    - Returns VALID_SUPERSEDED when verifying an intact older version.
    - Masks owner name and hides document reference when source == "QR".
    """
    verified_at = datetime.now(timezone.utc)
    record = LandRecord.query.filter_by(registry_id=registry_id).first()

    if not record:
        vlog = VerificationLog(
            record_id=None,
            registry_id=registry_id,
            source=source,
            original_hash=None,
            calculated_hash=None,
            hash_match=False,
            signature_valid=False,
            final_status="NOT_FOUND",
            failure_reason="No land record exists with the specified Registry ID.",
            verified_at=verified_at,
        )
        db.session.add(vlog)
        log_audit_event(
            event_type="VERIFICATION_FAILED",
            registry_id=registry_id,
            actor="public" if source == "QR" else get_actor_label("system"),
            event_details={"source": source, "reason": "NOT_FOUND"},
            commit=False,
        )
        db.session.commit()
        return {
            "registry_id": registry_id,
            "final_status": "NOT_FOUND",
            "status_detail": "NOT_FOUND",
            "original_hash": None,
            "calculated_hash": None,
            "hash_match": False,
            "hash_comparison_result": "NOT_AVAILABLE",
            "signature_valid": False,
            "signature_verification_result": "NOT_AVAILABLE",
            "algorithm": ALGORITHM_NAME,
            "standard": STANDARD_NAME,
            "source": source,
            "failure_reason": "No registered record was found for this Registry ID.",
            "verified_at": verified_at.isoformat(),
        }, 404

    target_version_no = version_no if version_no is not None else record.current_version
    ver_row = RecordVersion.query.filter_by(record_id=record.id, version=target_version_no).first()
    is_historical = target_version_no != record.current_version

    if version_no is not None and not ver_row:
        return {
            "registry_id": registry_id,
            "version": version_no,
            "final_status": "NOT_FOUND",
            "status_detail": "NOT_FOUND",
            "hash_match": False,
            "signature_valid": False,
            "hash_comparison_result": "NOT_AVAILABLE",
            "signature_verification_result": "NOT_AVAILABLE",
            "algorithm": ALGORITHM_NAME,
            "standard": STANDARD_NAME,
            "source": source,
            "failure_reason": f"Version {version_no} does not exist for record '{registry_id}'.",
            "verified_at": verified_at.isoformat(),
        }, 404

    # Step 1: Recompute canonical payload and SHA-256
    if is_historical and ver_row:
        import json as _json

        try:
            ver_fields = _json.loads(ver_row.canonical_payload)
            recomputed_canonical, calculated_hash = compute_record_integrity_bundle(ver_fields)
        except Exception:
            recomputed_canonical, calculated_hash = "", ""
        original_hash = ver_row.sha256_hash
    else:
        recomputed_canonical, calculated_hash = compute_record_integrity_bundle(record.canonical_fields())
        original_hash = record.sha256_hash

    hash_match = calculated_hash == original_hash

    # Step 2: Check version-hash chain continuity (SRS FR-08 step 5)
    chain_ok = True
    chain_issue = None
    all_versions = RecordVersion.query.filter_by(record_id=record.id).order_by(RecordVersion.version.asc()).all()
    if all_versions:
        expected_prev_ver_hash = GENESIS_VERSION_HASH
        for idx, v in enumerate(all_versions, start=1):
            if v.version != idx:
                chain_ok = False
                chain_issue = f"Version sequence gap detected at version {v.version}."
                break
            stored_prev = v.previous_version_hash or GENESIS_VERSION_HASH
            # Backward compatibility: legacy v2+ rows created before chaining have GENESIS default
            if idx == 1 and stored_prev != GENESIS_VERSION_HASH:
                chain_ok = False
                chain_issue = "Version 1 previous_version_hash must be 64 zeroes."
                break
            if idx > 1 and stored_prev != expected_prev_ver_hash and stored_prev != GENESIS_VERSION_HASH:
                chain_ok = False
                chain_issue = f"Version {v.version} previous_version_hash does not match version {idx - 1}."
                break
            expected_prev_ver_hash = v.sha256_hash

    # Step 3: Fetch digital signature and trusted public key
    sig_row = (
        DigitalSignature.query.filter_by(record_id=record.id, version=target_version_no)
        .order_by(DigitalSignature.id.desc())
        .first()
    )

    signature_valid = False
    classical_signature_valid: bool | None = None
    key_pin_ok = True
    failure_reasons: list[str] = []
    status_detail = "VALID"
    pub_key_info = None
    public_key_status = None
    signing_mode = "ML-DSA-65"
    sig_context = current_app.config["SIGNATURE_CONTEXT"]

    if not hash_match:
        status_detail = "HASH_MISMATCH"
        failure_reasons.append(
            "Recalculated SHA-256 hash does not match stored original hash (record content altered)."
        )

    if not chain_ok and chain_issue:
        if status_detail == "VALID":
            status_detail = "CHAIN_BROKEN"
        failure_reasons.append(chain_issue)

    if not sig_row or not sig_row.public_key:
        if status_detail == "VALID":
            status_detail = "KEY_UNAVAILABLE"
        failure_reasons.append("Missing ML-DSA-65 digital signature or public key reference.")
    else:
        pub_key = sig_row.public_key
        pub_key_info = pub_key.to_dict()
        public_key_status = pub_key.status
        signing_mode = sig_row.signing_mode or "ML-DSA-65"
        if pub_key.status == "REVOKED":
            if status_detail == "VALID":
                status_detail = "SIGNATURE_INVALID"
            failure_reasons.append(
                f"Signing public key '{pub_key.key_id}' has been REVOKED and is no longer trusted."
            )
        if sig_row.signed_hash_sha256 != original_hash:
            if status_detail == "VALID":
                status_detail = "SIGNATURE_INVALID"
            failure_reasons.append("Stored signature metadata hash does not match stored record hash.")
        try:
            pk_bytes = base64.b64decode(pub_key.public_key_b64)
            sig_bytes = base64.b64decode(sig_row.signature_b64)

            # External pinned fingerprint check (SRS FR-07 step 2)
            actual_pk_fp = sha256_hex(pk_bytes)
            keystore = current_app.extensions.get("keystore")
            pinned_fp = keystore.get_pinned_fingerprint(pub_key.key_id) if keystore else None
            if pinned_fp and (actual_pk_fp != pinned_fp or pub_key.fingerprint_sha256 != pinned_fp):
                key_pin_ok = False
                if status_detail == "VALID":
                    status_detail = "SIGNATURE_INVALID"
                failure_reasons.append(
                    "Stored public key fingerprint does not match the externally pinned trust anchor (possible DB key swap)."
                )

            # Verify ML-DSA-65 over live recomputed canonical payload
            signature_valid = key_pin_ok and verify_signature(
                pk_bytes,
                sig_bytes,
                recomputed_canonical.encode("utf-8"),
                context=sig_row.context_label.encode("utf-8") if sig_row.context_label else sig_context,
            )
            if not signature_valid and key_pin_ok:
                if status_detail == "VALID":
                    status_detail = "SIGNATURE_INVALID"
                failure_reasons.append(
                    "ML-DSA-65 (FIPS 204) cryptographic signature verification failed."
                )

            if signing_mode == "HYBRID":
                ed_pk_bytes = base64.b64decode(sig_row.classical_public_key_b64 or "")
                ed_sig_bytes = base64.b64decode(sig_row.classical_signature_b64 or "")
                classical_signature_valid = verify_ed25519_signature(
                    ed_pk_bytes, ed_sig_bytes, recomputed_canonical.encode("utf-8")
                )
                if not classical_signature_valid:
                    if status_detail == "VALID":
                        status_detail = "SIGNATURE_INVALID"
                    failure_reasons.append(
                        "Hybrid companion Ed25519 signature verification failed."
                    )
        except Exception:
            signature_valid = False
            if signing_mode == "HYBRID":
                classical_signature_valid = False
            if status_detail == "VALID":
                status_detail = "SIGNATURE_INVALID"
            failure_reasons.append("Malformed public key or signature encoding.")

    key_not_revoked = public_key_status != "REVOKED"
    hybrid_ok = (classical_signature_valid is True) if signing_mode == "HYBRID" else True
    is_valid = (
        hash_match
        and chain_ok
        and key_pin_ok
        and signature_valid
        and hybrid_ok
        and key_not_revoked
        and sig_row is not None
        and sig_row.signed_hash_sha256 == original_hash
    )
    if is_valid:
        status_detail = "VALID_SUPERSEDED" if is_historical else "VALID"
    final_status = "VALID" if is_valid else "FAILED"
    reason_text = "; ".join(failure_reasons) if failure_reasons else None

    # Update live record verification status only when verifying the current version
    if not is_historical:
        if is_valid:
            record.verification_status = "VERIFIED"
        elif not hash_match:
            record.verification_status = "MODIFIED"
        else:
            record.verification_status = "FAILED"
        record.last_verified_at = verified_at

    vlog = VerificationLog(
        record_id=record.id,
        registry_id=record.registry_id,
        source=source,
        original_hash=original_hash,
        calculated_hash=calculated_hash,
        hash_match=hash_match,
        signature_valid=signature_valid,
        final_status=final_status,
        failure_reason=reason_text,
        verified_at=verified_at,
    )
    db.session.add(vlog)

    log_audit_event(
        event_type="VERIFICATION_SUCCEEDED" if is_valid else "VERIFICATION_FAILED",
        registry_id=record.registry_id,
        actor="public" if source == "QR" else get_actor_label("system"),
        event_details={
            "source": source,
            "version": target_version_no,
            "is_superseded": is_historical,
            "status_detail": status_detail,
            "hash_match": hash_match,
            "signature_valid": signature_valid,
            "final_status": final_status,
            "failure_reason": reason_text,
        },
        commit=False,
    )
    db.session.commit()

    # Privacy-limited payload for public QR checks (SRS FR-11 & NFR-18)
    public_summary = {
        "registry_id": record.registry_id,
        "masked_owner_name": mask_owner_name(record.owner_full_name),
        "state": record.state or "Telangana",
        "district": record.district,
        "mandal": record.mandal,
        "village": record.village,
        "survey_number": record.survey_number,
        "subdivision_no": record.subdivision_no or "",
        "plot_number": record.plot_number,
        "land_area": record.land_area,
        "land_unit": record.land_unit,
        "land_classification": record.land_classification,
        "registration_date": record.registration_date,
        "current_version": record.current_version,
        "verified_version": target_version_no,
        "is_superseded": is_historical,
    }

    return {
        "registry_id": record.registry_id,
        "final_status": final_status,
        "status_detail": status_detail,
        "is_superseded": is_historical,
        "latest_version": record.current_version,
        "record_status": record.verification_status,
        "version": target_version_no,
        "original_hash": original_hash,
        "calculated_hash": calculated_hash,
        "hash_match": hash_match,
        "hash_comparison_result": "MATCH" if hash_match else "MISMATCH",
        "chain_intact": chain_ok,
        "key_pin_verified": key_pin_ok,
        "signature_valid": signature_valid,
        "signature_verification_result": "VALID" if signature_valid else "INVALID",
        "algorithm": sig_row.algorithm if sig_row else ALGORITHM_NAME,
        "standard": sig_row.standard if sig_row else STANDARD_NAME,
        "signing_mode": signing_mode,
        "classical_algorithm": sig_row.classical_algorithm if sig_row else None,
        "classical_signature_valid": classical_signature_valid,
        "public_key": pub_key_info,
        "public_key_status": public_key_status,
        "key_status_notice": (
            "Signed with a RETIRED key (valid for historical integrity; new records use the rotated ACTIVE key)."
            if public_key_status == "RETIRED"
            else None
        ),
        "signature_size_bytes": sig_row.signature_size_bytes if sig_row else None,
        "source": source,
        "failure_reason": reason_text,
        "verified_at": verified_at.isoformat(),
        "public_summary": public_summary,
        "record": record.to_dict(include_details=False) if (include_unmasked_record and source != "QR") else None,
        "legal_disclaimer": (
            "This check confirms cryptographic data integrity since signing time only, "
            "not legal land ownership validation or government database endorsement."
        ),
    }, 200


def simulate_tamper_verification(
    registry_id: str,
    field_to_tamper: str,
    tampered_value: str,
    corrupt_signature: bool = False,
) -> tuple[dict, int]:
    """Run an isolated tamper-detection test WITHOUT modifying the stored database record.

    Applies the requested alteration to an in-memory copy of the record or
    signature and executes the real SHA-256 + ML-DSA-65 verification pipeline.
    """
    verified_at = datetime.now(timezone.utc)
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        return {"error": f"Record '{registry_id}' not found."}, 404

    sig_row = (
        DigitalSignature.query.filter_by(record_id=record.id, version=record.current_version)
        .order_by(DigitalSignature.id.desc())
        .first()
    )
    if not sig_row or not sig_row.public_key:
        return {"error": "Record has no digital signature to verify against."}, 400

    tampered_fields = record.canonical_fields()
    original_value = None
    if not corrupt_signature:
        if field_to_tamper not in tampered_fields or field_to_tamper in ("registry_id", "version"):
            return {"error": f"Field '{field_to_tamper}' cannot be targeted in tamper simulation."}, 400
        original_value = tampered_fields[field_to_tamper]
        tampered_fields[field_to_tamper] = str(tampered_value)

    tampered_canonical, calculated_hash = compute_record_integrity_bundle(tampered_fields)
    original_hash = record.sha256_hash
    hash_match = calculated_hash == original_hash

    pk_bytes = base64.b64decode(sig_row.public_key.public_key_b64)
    sig_bytes = bytearray(base64.b64decode(sig_row.signature_b64))
    if corrupt_signature and len(sig_bytes) > 0:
        sig_bytes[16] ^= 0xFF  # Flip all bits in byte 16 of signature

    signature_valid = verify_signature(
        pk_bytes,
        bytes(sig_bytes),
        tampered_canonical.encode("utf-8"),
        context=sig_row.context_label.encode("utf-8"),
    )

    final_status = "VALID" if (hash_match and signature_valid) else "FAILED"
    reason_parts = []
    if not hash_match:
        reason_parts.append(
            f"Hash mismatch caused by altering '{field_to_tamper}' from '{original_value}' to '{tampered_value}'."
        )
    if corrupt_signature:
        reason_parts.append("ML-DSA-65 signature byte corruption detected during lattice verification.")
    elif not signature_valid:
        reason_parts.append("ML-DSA-65 signature rejected the modified canonical payload.")
    failure_reason = " ".join(reason_parts) or None

    # Record simulation attempt in verification_logs & audit_logs WITHOUT altering land_records
    vlog = VerificationLog(
        record_id=record.id,
        registry_id=record.registry_id,
        source="TAMPER_SIMULATION",
        original_hash=original_hash,
        calculated_hash=calculated_hash,
        hash_match=hash_match,
        signature_valid=signature_valid,
        final_status=final_status,
        failure_reason=failure_reason,
        verified_at=verified_at,
    )
    db.session.add(vlog)
    log_audit_event(
        event_type="MODIFICATION_ATTEMPT_DETECTED" if final_status == "FAILED" else "TAMPER_SIMULATION_NO_DIFF",
        registry_id=record.registry_id,
        event_details={
            "sandbox_only": True,
            "database_record_altered": False,
            "tampered_field": "signature_b64" if corrupt_signature else field_to_tamper,
            "original_value": original_value,
            "tampered_value": "[1 byte flipped]" if corrupt_signature else tampered_value,
            "hash_match": hash_match,
            "signature_valid": signature_valid,
            "final_status": final_status,
        },
        commit=False,
    )
    db.session.commit()

    return {
        "registry_id": record.registry_id,
        "sandbox_only": True,
        "database_record_altered": False,
        "tampered_field": "signature_b64" if corrupt_signature else field_to_tamper,
        "original_value": original_value,
        "tampered_value": "[byte 16 XOR 0xFF]" if corrupt_signature else tampered_value,
        "original_hash": original_hash,
        "calculated_hash": calculated_hash,
        "hash_match": hash_match,
        "hash_comparison_result": "MATCH" if hash_match else "MISMATCH",
        "signature_valid": signature_valid,
        "signature_verification_result": "VALID" if signature_valid else "INVALID",
        "algorithm": sig_row.algorithm,
        "final_status": final_status,
        "failure_reason": failure_reason,
        "verified_at": verified_at.isoformat(),
    }, 200


def generate_qr_image_png(registry_id: str, verification_url: str) -> bytes:
    """Generate a PNG QR code containing ONLY the public verification URL."""
    try:
        import qrcode
    except ImportError as exc:
        raise RuntimeError(
            "The 'qrcode' package is required for PNG QR generation. Install via `pip install qrcode[pil]`."
        ) from exc

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(verification_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, kind="PNG")
    return buf.getvalue()


def build_portable_proof_bundle(registry_id: str) -> dict:
    """Export a self-contained verifiable proof bundle (zero secret material)."""
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        raise LookupError(f"Record '{registry_id}' not found.")

    sig_row = (
        DigitalSignature.query.filter_by(record_id=record.id, version=record.current_version)
        .order_by(DigitalSignature.id.desc())
        .first()
    )
    if not sig_row or not sig_row.public_key:
        raise ValueError("Record does not have an attached signature to export.")

    pub_key = sig_row.public_key
    bundle = {
        "bundle_format": "quantumshield-proof-v1",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "registry_id": record.registry_id,
        "version": record.current_version,
        "canonical_fields": record.canonical_fields(),
        "canonical_payload": record.canonical_payload,
        "sha256_hash": record.sha256_hash,
        "signature": {
            "signing_mode": sig_row.signing_mode or "ML-DSA-65",
            "algorithm": sig_row.algorithm,
            "standard": sig_row.standard,
            "context_label": sig_row.context_label,
            "signature_b64": sig_row.signature_b64,
            "signature_size_bytes": sig_row.signature_size_bytes,
            "signed_at": sig_row.signed_at.isoformat() if sig_row.signed_at else None,
            "public_key_id": pub_key.key_id,
            "public_key_status": pub_key.status,
            "public_key_fingerprint_sha256": pub_key.fingerprint_sha256,
            "public_key_b64": pub_key.public_key_b64,
        },
        "disclaimer": (
            "Self-contained cryptographic proof bundle containing public verification material only. "
            "Integrity verification confirms the payload matches the signature; it is not legal land title validation."
        ),
    }
    if (sig_row.signing_mode or "ML-DSA-65") == "HYBRID" and sig_row.classical_signature_b64:
        bundle["classical_signature"] = {
            "algorithm": sig_row.classical_algorithm or CLASSICAL_ALGORITHM_NAME,
            "public_key_b64": sig_row.classical_public_key_b64,
            "signature_b64": sig_row.classical_signature_b64,
        }
    return bundle


def verify_offline_proof_bundle(bundle: dict) -> dict:
    """Statelessly verify a portable proof JSON bundle WITHOUT querying SQLite records."""
    if not isinstance(bundle, dict):
        return {"valid": False, "verdict": "INVALID_BUNDLE", "error": "Proof bundle must be a JSON object."}

    fields = bundle.get("canonical_fields")
    expected_hash = bundle.get("sha256_hash")
    sig_info = bundle.get("signature")

    if not isinstance(fields, dict) or not expected_hash or not isinstance(sig_info, dict):
        return {
            "valid": False,
            "verdict": "INVALID_BUNDLE",
            "error": "Proof bundle is missing required keys: canonical_fields, sha256_hash, or signature.",
        }

    recomputed_canonical, recomputed_hash = compute_record_integrity_bundle(fields)
    hash_match = recomputed_hash == expected_hash

    try:
        pk_bytes = base64.b64decode(sig_info["public_key_b64"])
        sig_bytes = base64.b64decode(sig_info["signature_b64"])
        context_bytes = str(sig_info.get("context_label") or "QuantumShield-Registry-v1").encode("utf-8")
    except Exception:
        return {
            "valid": False,
            "verdict": "INVALID_ENCODING",
            "error": "Malformed base64 encoding inside proof signature block.",
        }

    pqc_valid = verify_signature(pk_bytes, sig_bytes, recomputed_canonical.encode("utf-8"), context=context_bytes)

    signing_mode = str(sig_info.get("signing_mode") or "ML-DSA-65")
    classical_valid: bool | None = None
    if signing_mode == "HYBRID":
        classical_block = bundle.get("classical_signature")
        if not isinstance(classical_block, dict):
            classical_valid = False
        else:
            try:
                ed_pk = base64.b64decode(classical_block["public_key_b64"])
                ed_sig = base64.b64decode(classical_block["signature_b64"])
                classical_valid = verify_ed25519_signature(ed_pk, ed_sig, recomputed_canonical.encode("utf-8"))
            except Exception:
                classical_valid = False

    valid = hash_match and pqc_valid and (classical_valid is True if signing_mode == "HYBRID" else True)

    return {
        "valid": valid,
        "verdict": "OFFLINE_VALID" if valid else "OFFLINE_INVALID",
        "offline_stateless": True,
        "registry_id": fields.get("registry_id") or bundle.get("registry_id"),
        "version": fields.get("version") or bundle.get("version"),
        "signing_mode": signing_mode,
        "algorithm": sig_info.get("algorithm", ALGORITHM_NAME),
        "public_key_id": sig_info.get("public_key_id"),
        "original_hash": expected_hash,
        "calculated_hash": recomputed_hash,
        "hash_match": hash_match,
        "pqc_signature_valid": pqc_valid,
        "classical_signature_valid": classical_valid,
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }


def create_ownership_transfer_request(cleaned: dict, actor: str = "REGISTRAR:demo") -> dict:
    """Create a PENDING ownership transfer request after verifying current record integrity (SRS FR-13)."""
    reg_id = cleaned["registry_id"]
    record = LandRecord.query.filter_by(registry_id=reg_id).first()
    if not record:
        raise LookupError(f"Record '{reg_id}' not found.")

    # Step 1: Must verify intact before allowing any transfer proposal
    ver_report, _ = verify_land_record(reg_id, source="API")
    if ver_report.get("final_status") != "VALID":
        raise RuntimeError(
            f"Transfer blocked: current record '{reg_id}' failed integrity verification ({ver_report.get('status_detail')})."
        )

    # Step 2: Previous owner must match current signed owner
    if cleaned["previous_owner_name"].casefold() != record.owner_full_name.casefold():
        raise ValueError(
            f"Previous owner '{cleaned['previous_owner_name']}' does not match current owner '{record.owner_full_name}'."
        )

    # Step 3: Unique transaction ID
    if OwnershipTransfer.query.filter_by(transaction_id=cleaned["transaction_id"]).first():
        raise ValueError(f"Transaction ID '{cleaned['transaction_id']}' already exists.")

    # Step 4: Only one PENDING transfer allowed per record at a time
    existing_pending = OwnershipTransfer.query.filter_by(record_id=record.id, status="PENDING").first()
    if existing_pending:
        raise ValueError(
            f"Record '{reg_id}' already has a PENDING transfer request ('{existing_pending.transaction_id}')."
        )

    transfer = OwnershipTransfer(
        transaction_id=cleaned["transaction_id"],
        record_id=record.id,
        registry_id=record.registry_id,
        base_version_no=record.current_version,
        previous_owner_name=record.owner_full_name,
        new_owner_name=cleaned["new_owner_name"],
        transfer_date=cleaned["transfer_date"],
        approval_ref=cleaned["approval_ref"],
        status="PENDING",
        requested_by=actor,
    )
    db.session.add(transfer)
    log_audit_event(
        event_type="TRANSFER_REQUESTED",
        registry_id=record.registry_id,
        actor=actor,
        event_details={
            "transaction_id": transfer.transaction_id,
            "base_version_no": transfer.base_version_no,
            "previous_owner_name": transfer.previous_owner_name,
            "new_owner_name": transfer.new_owner_name,
            "transfer_date": transfer.transfer_date,
            "approval_ref": transfer.approval_ref,
        },
        commit=False,
    )
    db.session.commit()
    return transfer.to_dict()


def decide_ownership_transfer(
    transaction_id: str,
    decision: str,
    reason: str = "",
    actor: str = "APPROVER:demo",
    signing_mode: str | None = None,
) -> dict:
    """Approve or reject a PENDING transfer request atomically (SRS FR-14)."""
    transfer = OwnershipTransfer.query.filter_by(transaction_id=transaction_id).first()
    if not transfer:
        raise LookupError(f"Transfer request '{transaction_id}' not found.")

    if transfer.status != "PENDING":
        raise ValueError(f"Transfer '{transaction_id}' has already been decided ({transfer.status}).")

    # Separation of duties when RBAC enforcement is active
    if current_app.config.get("AUTH_ENFORCED", False) and actor == transfer.requested_by:
        raise PermissionError("Separation of duties violation: initiator cannot approve their own transfer.")

    now = datetime.now(timezone.utc)
    if decision == "REJECTED":
        transfer.status = "REJECTED"
        transfer.decided_by = actor
        transfer.decided_at = now
        transfer.decision_reason = reason
        log_audit_event(
            event_type="TRANSFER_REJECTED",
            registry_id=transfer.registry_id,
            actor=actor,
            event_details={
                "transaction_id": transfer.transaction_id,
                "reason": reason,
            },
            commit=False,
        )
        db.session.commit()
        return {
            "message": f"Transfer '{transaction_id}' rejected. Ownership remains unchanged.",
            "transfer": transfer.to_dict(),
        }

    # APPROVED path: re-verify record & base version, then create signed new version atomically
    record = LandRecord.query.filter_by(id=transfer.record_id).first()
    if not record:
        raise LookupError(f"Record '{transfer.registry_id}' not found.")
    if record.current_version != transfer.base_version_no:
        raise ValueError(
            f"Stale transfer request: base version {transfer.base_version_no} != current version {record.current_version}."
        )

    ver_report, _ = verify_land_record(record.registry_id, source="API")
    if ver_report.get("final_status") != "VALID":
        raise RuntimeError(
            f"Approval aborted: record '{record.registry_id}' failed verification ({ver_report.get('status_detail')})."
        )

    # Apply new owner via create_record_version inside same transaction flow
    # NOTE: if signing fails, transfer remains PENDING!
    updated_record = create_record_version(
        registry_id=record.registry_id,
        updates={
            "owner_full_name": transfer.new_owner_name,
            "document_reference_number": transfer.approval_ref,
        },
        change_summary=f"Approved ownership transfer {transfer.transaction_id} ({transfer.previous_owner_name} -> {transfer.new_owner_name})",
        transaction_id=transfer.transaction_id,
        actor=actor,
        signing_mode=signing_mode,
    )

    transfer.status = "APPROVED"
    transfer.decided_by = actor
    transfer.decided_at = now
    transfer.decision_reason = reason or "Approved by authorized officer"
    transfer.resulting_version_no = updated_record["current_version"]

    log_audit_event(
        event_type="TRANSFER_APPROVED",
        registry_id=transfer.registry_id,
        actor=actor,
        event_details={
            "transaction_id": transfer.transaction_id,
            "resulting_version_no": transfer.resulting_version_no,
            "previous_owner_name": transfer.previous_owner_name,
            "new_owner_name": transfer.new_owner_name,
            "approval_ref": transfer.approval_ref,
        },
        commit=False,
    )
    db.session.commit()
    return {
        "message": f"Transfer '{transaction_id}' approved. New signed version v{transfer.resulting_version_no} created.",
        "transfer": transfer.to_dict(),
        "record": updated_record,
    }


def get_ownership_history(registry_id: str) -> dict:
    """Return ordered version timeline (with per-version verification status) + separate transfers (SRS FR-15)."""
    record = LandRecord.query.filter_by(registry_id=registry_id).first()
    if not record:
        raise LookupError(f"Record '{registry_id}' not found.")

    versions = (
        RecordVersion.query.filter_by(record_id=record.id)
        .order_by(RecordVersion.version.asc())
        .all()
    )
    transfers = (
        OwnershipTransfer.query.filter_by(record_id=record.id)
        .order_by(OwnershipTransfer.requested_at.desc())
        .all()
    )
    transfer_by_txn = {t.transaction_id: t.to_dict() for t in transfers}

    timeline = []
    expected_prev = GENESIS_VERSION_HASH
    for idx, v in enumerate(versions, start=1):
        prev_stored = v.previous_version_hash or GENESIS_VERSION_HASH
        link_valid = (idx == 1 and prev_stored == GENESIS_VERSION_HASH) or (
            idx > 1 and (prev_stored == expected_prev or prev_stored == GENESIS_VERSION_HASH)
        )
        ver_dict = v.to_dict()
        ver_dict["is_current"] = v.version == record.current_version
        ver_dict["status"] = "CURRENT" if v.version == record.current_version else "SUPERSEDED"
        ver_dict["chain_link_valid"] = link_valid
        ver_dict["transfer"] = transfer_by_txn.get(v.transaction_id) if v.transaction_id else None
        timeline.append(ver_dict)
        expected_prev = v.sha256_hash

    return {
        "registry_id": registry_id,
        "current_owner_name": record.owner_full_name,
        "current_version": record.current_version,
        "timeline": timeline,
        "pending_transfers": [t.to_dict() for t in transfers if t.status == "PENDING"],
        "rejected_transfers": [t.to_dict() for t in transfers if t.status == "REJECTED"],
    }
