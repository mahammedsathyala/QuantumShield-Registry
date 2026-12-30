"""Hash-linked tamper-evident audit trail with ML-DSA-65 signed checkpoints.

SECURITY NOTE:
A hash chain detects accidental corruption or isolated row edits. However, a
privileged attacker with full write access to SQLite could rewrite every row
and recompute every hash. Signing chain-head checkpoints with ML-DSA-65 and
retaining exported checkpoints independently (outside this database) lets an
auditor detect full-database history rewrites.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone

from flask import current_app

from app.crypto.canonicalize import canonicalize_json, sha256_hex
from app.crypto.mldsa_service import verify_signature
from app.extensions import db
from app.models.models import AuditCheckpoint, AuditLog, PublicKey

GENESIS_PREV_HASH = "0" * 64
CHECKPOINT_CONTEXT = b"QuantumShield-AuditCheckpoint-v1"


def _compute_event_hash(
    event_id: str,
    registry_id: str | None,
    event_type: str,
    timestamp_iso: str,
    previous_event_hash: str,
    details_canonical: str,
) -> str:
    payload = {
        "event_id": event_id,
        "registry_id": registry_id,
        "event_type": event_type,
        "timestamp": timestamp_iso,
        "previous_event_hash": previous_event_hash,
        "event_details": json.loads(details_canonical),
    }
    return sha256_hex(canonicalize_json(payload))


def log_audit_event(
    event_type: str,
    event_details: dict,
    registry_id: str | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append a new hash-linked entry to the audit trail."""
    last_entry = AuditLog.query.order_by(AuditLog.id.desc()).first()
    prev_hash = last_entry.current_event_hash if last_entry else GENESIS_PREV_HASH

    now = datetime.now(timezone.utc)
    timestamp_iso = now.isoformat()
    event_id = f"AUD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:10].upper()}"
    details_canonical = canonicalize_json(event_details)

    current_hash = _compute_event_hash(
        event_id=event_id,
        registry_id=registry_id,
        event_type=event_type,
        timestamp_iso=timestamp_iso,
        previous_event_hash=prev_hash,
        details_canonical=details_canonical,
    )

    entry = AuditLog(
        event_id=event_id,
        registry_id=registry_id,
        event_type=event_type,
        timestamp=now,
        timestamp_iso=timestamp_iso,
        previous_event_hash=prev_hash,
        current_event_hash=current_hash,
        event_details=details_canonical,
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry


def verify_audit_chain() -> dict:
    """Verify hash links and recompute hashes for every event in chronological order."""
    entries = AuditLog.query.order_by(AuditLog.id.asc()).all()
    if not entries:
        return {
            "status": "EMPTY",
            "chain_valid": True,
            "total_events": 0,
            "broken_events": [],
            "chain_head_hash": None,
            "checkpoint_verification": None,
            "note": "No audit events recorded yet.",
        }

    expected_prev = GENESIS_PREV_HASH
    broken = []
    for entry in entries:
        issues = []
        if entry.previous_event_hash != expected_prev:
            issues.append("previous_event_hash_mismatch")

        recomputed = _compute_event_hash(
            event_id=entry.event_id,
            registry_id=entry.registry_id,
            event_type=entry.event_type,
            timestamp_iso=entry.timestamp_iso,
            previous_event_hash=entry.previous_event_hash,
            details_canonical=entry.event_details,
        )
        if recomputed != entry.current_event_hash:
            issues.append("current_event_hash_mismatch")

        if issues:
            broken.append(
                {
                    "id": entry.id,
                    "event_id": entry.event_id,
                    "issues": issues,
                    "expected_previous_hash": expected_prev,
                    "stored_previous_hash": entry.previous_event_hash,
                    "stored_current_hash": entry.current_event_hash,
                    "recomputed_current_hash": recomputed,
                }
            )
        expected_prev = entry.current_event_hash

    latest_checkpoint = AuditCheckpoint.query.order_by(AuditCheckpoint.id.desc()).first()
    checkpoint_result = None
    if latest_checkpoint:
        checkpoint_result = verify_checkpoint(latest_checkpoint, entries)

    chain_valid = len(broken) == 0 and (
        checkpoint_result is None or checkpoint_result["signature_valid"] and checkpoint_result["head_anchored"]
    )
    return {
        "status": "VALID" if chain_valid else "TAMPERED",
        "chain_valid": chain_valid,
        "total_events": len(entries),
        "broken_events": broken,
        "chain_head_event_id": entries[-1].event_id,
        "chain_head_hash": entries[-1].current_event_hash,
        "checkpoint_verification": checkpoint_result,
        "security_limitation": (
            "A hash chain inside SQLite detects isolated modifications or link breaks, "
            "but cannot alone stop a privileged attacker from rewriting the entire database "
            "and recalculating every hash. Export signed ML-DSA-65 checkpoints to independent "
            "storage (append-only log, external witness, or offline archive) to detect full rewrites."
        ),
    }


def _checkpoint_message(checkpoint_data: dict) -> bytes:
    """Canonical payload signed by ML-DSA-65 for an audit chain-head checkpoint."""
    payload = {
        "checkpoint_id": checkpoint_data["checkpoint_id"],
        "sequence_number": checkpoint_data["sequence_number"],
        "event_count": checkpoint_data["event_count"],
        "chain_head_event_id": checkpoint_data["chain_head_event_id"],
        "chain_head_hash": checkpoint_data["chain_head_hash"],
        "created_at": checkpoint_data["created_at"],
    }
    return canonicalize_json(payload).encode("utf-8")


def create_signed_checkpoint() -> AuditCheckpoint:
    """Create an ML-DSA-65 signed checkpoint anchored to the current audit chain head."""
    latest_event = AuditLog.query.order_by(AuditLog.id.desc()).first()
    if not latest_event:
        raise ValueError("Cannot create an audit checkpoint when the audit trail is empty.")

    total_events = AuditLog.query.count()
    prev_cp = AuditCheckpoint.query.order_by(AuditCheckpoint.id.desc()).first()
    seq = (prev_cp.sequence_number + 1) if prev_cp else 1

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    checkpoint_id = f"CP-{seq:05d}-{uuid.uuid4().hex[:6].upper()}"

    msg_bytes = _checkpoint_message(
        {
            "checkpoint_id": checkpoint_id,
            "sequence_number": seq,
            "event_count": total_events,
            "chain_head_event_id": latest_event.event_id,
            "chain_head_hash": latest_event.current_event_hash,
            "created_at": now_iso,
        }
    )

    keystore = current_app.extensions["keystore"]
    key_id, sig_bytes = keystore.sign(msg_bytes, context=CHECKPOINT_CONTEXT)
    pub_key = PublicKey.query.filter_by(key_id=key_id).first()
    if not pub_key:
        raise RuntimeError(f"Active signing public key {key_id} not registered in database.")

    checkpoint = AuditCheckpoint(
        checkpoint_id=checkpoint_id,
        sequence_number=seq,
        event_count=total_events,
        chain_head_event_id=latest_event.event_id,
        chain_head_hash=latest_event.current_event_hash,
        public_key_id=pub_key.id,
        algorithm=pub_key.algorithm,
        signature_b64=base64.b64encode(sig_bytes).decode("ascii"),
        created_at=now,
        created_at_iso=now_iso,
    )
    db.session.add(checkpoint)
    db.session.commit()
    return checkpoint


def verify_checkpoint(checkpoint: AuditCheckpoint, entries: list[AuditLog] | None = None) -> dict:
    """Verify ML-DSA-65 signature and chain-head anchoring of a checkpoint."""
    pub_key = checkpoint.public_key
    pk_bytes = base64.b64decode(pub_key.public_key_b64)
    sig_bytes = base64.b64decode(checkpoint.signature_b64)
    msg_bytes = _checkpoint_message(
        {
            "checkpoint_id": checkpoint.checkpoint_id,
            "sequence_number": checkpoint.sequence_number,
            "event_count": checkpoint.event_count,
            "chain_head_event_id": checkpoint.chain_head_event_id,
            "chain_head_hash": checkpoint.chain_head_hash,
            "created_at": checkpoint.created_at_iso,
        }
    )
    sig_valid = verify_signature(pk_bytes, sig_bytes, msg_bytes, context=CHECKPOINT_CONTEXT)

    if entries is None:
        anchor_entry = AuditLog.query.filter_by(event_id=checkpoint.chain_head_event_id).first()
    else:
        anchor_entry = next((e for e in entries if e.event_id == checkpoint.chain_head_event_id), None)

    head_anchored = (
        anchor_entry is not None
        and anchor_entry.current_event_hash == checkpoint.chain_head_hash
    )

    return {
        "checkpoint_id": checkpoint.checkpoint_id,
        "sequence_number": checkpoint.sequence_number,
        "algorithm": checkpoint.algorithm,
        "public_key_id": pub_key.key_id,
        "signature_valid": sig_valid,
        "head_anchored": head_anchored,
        "event_count_at_checkpoint": checkpoint.event_count,
        "chain_head_hash": checkpoint.chain_head_hash,
        "created_at": checkpoint.created_at_iso,
    }


def verify_external_checkpoint_payload(payload: dict) -> dict:
    """Verify an independently retained checkpoint JSON against the current DB."""
    required = [
        "checkpoint_id",
        "sequence_number",
        "event_count",
        "chain_head_event_id",
        "chain_head_hash",
        "signature_b64",
        "created_at",
    ]
    missing = [k for k in required if k not in payload]
    if missing:
        return {"valid": False, "error": f"Missing checkpoint fields: {', '.join(missing)}"}

    key_id = payload.get("public_key_id")
    pub_key = PublicKey.query.filter_by(key_id=key_id).first() if key_id else PublicKey.query.filter_by(status="ACTIVE").first()
    if not pub_key:
        return {"valid": False, "error": "Referenced public key not found."}

    try:
        pk_bytes = base64.b64decode(pub_key.public_key_b64)
        sig_bytes = base64.b64decode(payload["signature_b64"])
    except Exception:
        return {"valid": False, "error": "Invalid base64 encoding in checkpoint signature."}

    msg_bytes = _checkpoint_message(payload)
    sig_valid = verify_signature(pk_bytes, sig_bytes, msg_bytes, context=CHECKPOINT_CONTEXT)
    anchor_entry = AuditLog.query.filter_by(event_id=payload["chain_head_event_id"]).first()
    head_matches = anchor_entry is not None and anchor_entry.current_event_hash == payload["chain_head_hash"]

    return {
        "valid": sig_valid and head_matches,
        "signature_valid": sig_valid,
        "head_matches_database": head_matches,
        "checkpoint_id": payload["checkpoint_id"],
        "chain_head_event_id": payload["chain_head_event_id"],
        "chain_head_hash": payload["chain_head_hash"],
        "database_event_hash": anchor_entry.current_event_hash if anchor_entry else None,
        "verdict": (
            "MATCHED"
            if (sig_valid and head_matches)
            else "SIGNATURE_INVALID"
            if not sig_valid
            else "DATABASE_HISTORY_MISMATCH"
        ),
    }
