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
    actor: str = "system",
    commit: bool = False,
) -> AuditLog:
    """Append a new hash-linked entry to the audit trail."""
    last_entry = AuditLog.query.order_by(AuditLog.id.desc()).first()
    prev_hash = last_entry.current_event_hash if last_entry else GENESIS_PREV_HASH

    now = datetime.now(timezone.utc)
    timestamp_iso = now.isoformat()
    event_id = f"AUD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:10].upper()}"
    enriched_details = dict(event_details)
    enriched_details.setdefault("actor", actor)
    details_canonical = canonicalize_json(enriched_details)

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
        actor=actor,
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

    all_checkpoints = AuditCheckpoint.query.order_by(AuditCheckpoint.id.asc()).all()
    checkpoint_results = [verify_checkpoint(cp, entries) for cp in all_checkpoints]
    checkpoint_failures = [
        res for res in checkpoint_results if not (res["signature_valid"] and res["head_anchored"] and res["event_count_matches"])
    ]
    checkpoint_result = checkpoint_results[-1] if checkpoint_results else None

    chain_valid = len(broken) == 0 and len(checkpoint_failures) == 0
    return {
        "status": "VALID" if chain_valid else "TAMPERED",
        "chain_valid": chain_valid,
        "total_events": len(entries),
        "broken_events": broken,
        "chain_head_event_id": entries[-1].event_id,
        "chain_head_hash": entries[-1].current_event_hash,
        "checkpoints_checked": len(checkpoint_results),
        "checkpoint_failures": checkpoint_failures,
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
    """Verify ML-DSA-65 signature, chain-head anchoring, and event count of a checkpoint."""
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
        all_entries = AuditLog.query.order_by(AuditLog.id.asc()).all()
    else:
        all_entries = entries

    anchor_index = next(
        (idx for idx, e in enumerate(all_entries) if e.event_id == checkpoint.chain_head_event_id),
        None,
    )
    anchor_entry = all_entries[anchor_index] if anchor_index is not None else None

    head_anchored = (
        anchor_entry is not None
        and anchor_entry.current_event_hash == checkpoint.chain_head_hash
    )
    actual_count_at_anchor = (anchor_index + 1) if anchor_index is not None else None
    event_count_matches = actual_count_at_anchor == checkpoint.event_count

    return {
        "checkpoint_id": checkpoint.checkpoint_id,
        "sequence_number": checkpoint.sequence_number,
        "algorithm": checkpoint.algorithm,
        "public_key_id": pub_key.key_id,
        "public_key_status": pub_key.status,
        "signature_valid": sig_valid,
        "head_anchored": head_anchored,
        "event_count_matches": event_count_matches,
        "actual_event_count_at_anchor": actual_count_at_anchor,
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
        "public_key_id",
        "signature_b64",
        "created_at",
    ]
    missing = [k for k in required if not payload.get(k) and payload.get(k) != 0]
    if missing:
        return {"valid": False, "verdict": "INVALID_PAYLOAD", "error": f"Missing checkpoint fields: {', '.join(missing)}"}

    key_id = str(payload["public_key_id"]).strip()
    pub_key = PublicKey.query.filter_by(key_id=key_id).first()
    if not pub_key:
        return {"valid": False, "verdict": "UNKNOWN_PUBLIC_KEY", "error": f"Referenced public key '{key_id}' not found."}

    try:
        pk_bytes = base64.b64decode(pub_key.public_key_b64)
        sig_bytes = base64.b64decode(payload["signature_b64"])
    except Exception:
        return {"valid": False, "verdict": "INVALID_ENCODING", "error": "Invalid base64 encoding in checkpoint signature."}

    msg_bytes = _checkpoint_message(payload)
    sig_valid = verify_signature(pk_bytes, sig_bytes, msg_bytes, context=CHECKPOINT_CONTEXT)

    all_entries = AuditLog.query.order_by(AuditLog.id.asc()).all()
    anchor_index = next(
        (idx for idx, e in enumerate(all_entries) if e.event_id == payload["chain_head_event_id"]),
        None,
    )
    anchor_entry = all_entries[anchor_index] if anchor_index is not None else None
    head_matches = anchor_entry is not None and anchor_entry.current_event_hash == payload["chain_head_hash"]
    actual_count = (anchor_index + 1) if anchor_index is not None else None
    count_matches = actual_count == payload["event_count"]

    valid = sig_valid and head_matches and count_matches
    if valid:
        verdict = "MATCHED"
    elif not sig_valid:
        verdict = "SIGNATURE_INVALID"
    elif not head_matches:
        verdict = "DATABASE_HISTORY_MISMATCH"
    else:
        verdict = "EVENT_COUNT_MISMATCH"

    return {
        "valid": valid,
        "signature_valid": sig_valid,
        "head_matches_database": head_matches,
        "event_count_matches": count_matches,
        "expected_event_count": payload["event_count"],
        "actual_event_count": actual_count,
        "public_key_id": pub_key.key_id,
        "public_key_status": pub_key.status,
        "checkpoint_id": payload["checkpoint_id"],
        "chain_head_event_id": payload["chain_head_event_id"],
        "chain_head_hash": payload["chain_head_hash"],
        "database_event_hash": anchor_entry.current_event_hash if anchor_entry else None,
        "verdict": verdict,
    }


def simulate_full_history_rewrite(checkpoint_id: str | None = None) -> dict:
    """In-memory simulation proving how signed checkpoints catch full DB rewrites.

    Copies audit events into memory, alters the earliest event, recomputes every
    SHA-256 link in the chain so the hash chain alone looks internally VALID,
    and checks the rewritten head against a real ML-DSA-65 signed checkpoint.
    Does NOT mutate the database.
    """
    entries = AuditLog.query.order_by(AuditLog.id.asc()).all()
    if not entries:
        raise ValueError("Cannot simulate rewrite on an empty audit trail.")

    if checkpoint_id:
        checkpoint = AuditCheckpoint.query.filter_by(checkpoint_id=checkpoint_id).first()
    else:
        checkpoint = AuditCheckpoint.query.order_by(AuditCheckpoint.id.desc()).first()

    if not checkpoint:
        raise ValueError("Create at least one signed ML-DSA-65 checkpoint before running the rewrite simulation.")

    # Clone in memory and mutate the earliest event covered by the checkpoint
    mutated_chain_prev = GENESIS_PREV_HASH
    rewritten_anchor_hash = None
    target_event_id = entries[0].event_id
    for idx, entry in enumerate(entries):
        details = json.loads(entry.event_details)
        if idx == 0:
            details["_simulated_attacker_edit"] = "UNAUTHORIZED_HISTORY_REWRITE"
        details_canonical = canonicalize_json(details)
        recomputed_hash = _compute_event_hash(
            event_id=entry.event_id,
            registry_id=entry.registry_id,
            event_type=entry.event_type,
            timestamp_iso=entry.timestamp_iso,
            previous_event_hash=mutated_chain_prev,
            details_canonical=details_canonical,
        )
        if entry.event_id == checkpoint.chain_head_event_id:
            rewritten_anchor_hash = recomputed_hash
        mutated_chain_prev = recomputed_hash

    chain_links_look_valid = True  # Every hash link was recalculated cleanly
    caught_by_checkpoint = rewritten_anchor_hash != checkpoint.chain_head_hash

    return {
        "sandbox_only": True,
        "database_altered": False,
        "checkpoint_id": checkpoint.checkpoint_id,
        "mutated_event_id": target_event_id,
        "hash_chain_alone_detects_rewrite": not chain_links_look_valid,
        "checkpoint_detects_rewrite": caught_by_checkpoint,
        "original_signed_head_hash": checkpoint.chain_head_hash,
        "rewritten_head_hash": rewritten_anchor_hash,
        "verdict": "CAUGHT_BY_MLDSA65_CHECKPOINT" if caught_by_checkpoint else "NOT_COVERED",
        "explanation": (
            "Attacker modified the earliest audit event and recomputed every SHA-256 link so the "
            "chain looked internally consistent. Comparing the rewritten head hash against the "
            "externally retained ML-DSA-65 signed checkpoint immediately exposes the forgery."
        ),
    }
