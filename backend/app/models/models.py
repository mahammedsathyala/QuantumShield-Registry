"""SQLAlchemy database models for QuantumShield Registry.

Private cryptographic signing keys are NEVER stored in this database.
Only public keys, fingerprints, hashes, digital signatures, and metadata
are persisted in SQLite.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from app.extensions import db


class _TypedModelInitMixin:
    """Lets static type checkers (Pyrefly/Pyright) accept Flask-SQLAlchemy column kwargs."""

    if TYPE_CHECKING:
        def __init__(self, **kwargs: Any) -> None: ...


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class PublicKey(_TypedModelInitMixin, db.Model):
    """Stores public verification keys and metadata (never private keys)."""

    __tablename__ = "public_keys"

    id = db.Column(db.Integer, primary_key=True)
    key_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    algorithm = db.Column(db.String(32), nullable=False, default="ML-DSA-65")
    standard = db.Column(db.String(32), nullable=False, default="FIPS 204")
    public_key_b64 = db.Column(db.Text, nullable=False)
    fingerprint_sha256 = db.Column(db.String(64), unique=True, nullable=False, index=True)
    key_size_bytes = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="ACTIVE")  # ACTIVE | RETIRED
    purpose = db.Column(db.String(64), nullable=False, default="LAND_RECORD_SIGNING")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    signatures = db.relationship("DigitalSignature", back_populates="public_key", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "key_id": self.key_id,
            "algorithm": self.algorithm,
            "standard": self.standard,
            "fingerprint_sha256": self.fingerprint_sha256,
            "key_size_bytes": self.key_size_bytes,
            "status": self.status,
            "purpose": self.purpose,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class LandRecord(_TypedModelInitMixin, db.Model):
    """Registered synthetic land ownership record."""

    __tablename__ = "land_records"

    id = db.Column(db.Integer, primary_key=True)
    registry_id = db.Column(db.String(40), unique=True, nullable=False, index=True)

    # Core ownership and parcel attributes (included in canonical hash payload)
    state = db.Column(db.String(80), nullable=False, default="Telangana")
    owner_full_name = db.Column(db.String(160), nullable=False, index=True)
    guardian_name = db.Column(db.String(160), nullable=False)
    district = db.Column(db.String(100), nullable=False, index=True)
    mandal = db.Column(db.String(100), nullable=False)
    village = db.Column(db.String(100), nullable=False)
    survey_number = db.Column(db.String(64), nullable=False, index=True)
    subdivision_no = db.Column(db.String(40), nullable=False, default="")
    plot_number = db.Column(db.String(64), nullable=False)
    land_area = db.Column(db.String(32), nullable=False)  # Exact decimal string for canonical stability
    land_unit = db.Column(db.String(32), nullable=False)
    land_classification = db.Column(db.String(64), nullable=False)
    registration_date = db.Column(db.String(10), nullable=False, index=True)  # ISO YYYY-MM-DD
    document_reference_number = db.Column(db.String(80), nullable=False)
    additional_notes = db.Column(db.Text, nullable=False, default="")

    # Cryptographic integrity & workflow state
    current_version = db.Column(db.Integer, nullable=False, default=1)
    canonical_payload = db.Column(db.Text, nullable=False)
    sha256_hash = db.Column(db.String(64), nullable=False, index=True)
    signature_status = db.Column(db.String(20), nullable=False, default="PENDING")  # SIGNED | PENDING | FAILED
    verification_status = db.Column(db.String(20), nullable=False, default="SIGNED", index=True)
    # States: SIGNED | VERIFIED | FAILED | MODIFIED | PENDING
    last_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    is_demo_data = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    signatures = db.relationship(
        "DigitalSignature", back_populates="record", cascade="all, delete-orphan", lazy="dynamic"
    )
    versions = db.relationship(
        "RecordVersion", back_populates="record", cascade="all, delete-orphan", lazy="dynamic"
    )
    verifications = db.relationship(
        "VerificationLog", back_populates="record", cascade="all, delete-orphan", lazy="dynamic"
    )
    transfers = db.relationship(
        "OwnershipTransfer", back_populates="record", cascade="all, delete-orphan", lazy="dynamic"
    )

    def canonical_fields(self) -> dict:
        """Return exact dictionary used for canonicalization and SHA-256 hashing."""
        return {
            "registry_id": self.registry_id,
            "version": self.current_version,
            "state": self.state or "Telangana",
            "owner_full_name": self.owner_full_name,
            "guardian_name": self.guardian_name,
            "district": self.district,
            "mandal": self.mandal,
            "village": self.village,
            "survey_number": self.survey_number,
            "subdivision_no": self.subdivision_no or "",
            "plot_number": self.plot_number,
            "land_area": self.land_area,
            "land_unit": self.land_unit,
            "land_classification": self.land_classification,
            "registration_date": self.registration_date,
            "document_reference_number": self.document_reference_number,
            "additional_notes": self.additional_notes or "",
        }

    def to_dict(self, include_details: bool = False) -> dict:
        active_sig = (
            self.signatures.filter_by(version=self.current_version)
            .order_by(DigitalSignature.id.desc())
            .first()
        )
        data = {
            "registry_id": self.registry_id,
            "state": self.state or "Telangana",
            "owner_full_name": self.owner_full_name,
            "guardian_name": self.guardian_name,
            "district": self.district,
            "mandal": self.mandal,
            "village": self.village,
            "survey_number": self.survey_number,
            "subdivision_no": self.subdivision_no or "",
            "plot_number": self.plot_number,
            "land_area": self.land_area,
            "land_unit": self.land_unit,
            "land_classification": self.land_classification,
            "registration_date": self.registration_date,
            "document_reference_number": self.document_reference_number,
            "additional_notes": self.additional_notes,
            "current_version": self.current_version,
            "sha256_hash": self.sha256_hash,
            "signature_status": self.signature_status,
            "verification_status": self.verification_status,
            "last_verified_at": self.last_verified_at.isoformat() if self.last_verified_at else None,
            "is_demo_data": self.is_demo_data,
            "algorithm": active_sig.algorithm if active_sig else "ML-DSA-65",
            "key_id": active_sig.public_key.key_id if active_sig and active_sig.public_key else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_details:
            data["canonical_payload"] = self.canonical_payload
            data["signature"] = active_sig.to_dict() if active_sig else None
        return data


class DigitalSignature(_TypedModelInitMixin, db.Model):
    """Stores ML-DSA-65 detached signatures linked to a land record and public key."""

    __tablename__ = "digital_signatures"

    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("land_records.id", ondelete="CASCADE"), nullable=False, index=True)
    public_key_id = db.Column(db.Integer, db.ForeignKey("public_keys.id"), nullable=False, index=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    algorithm = db.Column(db.String(32), nullable=False, default="ML-DSA-65")
    standard = db.Column(db.String(32), nullable=False, default="FIPS 204")
    signed_hash_sha256 = db.Column(db.String(64), nullable=False)
    signature_b64 = db.Column(db.Text, nullable=False)
    signature_size_bytes = db.Column(db.Integer, nullable=False)
    context_label = db.Column(db.String(64), nullable=False)
    signing_mode = db.Column(db.String(20), nullable=True, default="ML-DSA-65")  # ML-DSA-65 | HYBRID
    classical_algorithm = db.Column(db.String(32), nullable=True)  # Ed25519 when HYBRID
    classical_public_key_b64 = db.Column(db.Text, nullable=True)
    classical_signature_b64 = db.Column(db.Text, nullable=True)
    signed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    record = db.relationship("LandRecord", back_populates="signatures")
    public_key = db.relationship("PublicKey", back_populates="signatures")

    def to_dict(self) -> dict:
        mode = self.signing_mode or "ML-DSA-65"
        classical_sig_bytes = None
        if self.classical_signature_b64:
            import base64

            classical_sig_bytes = len(base64.b64decode(self.classical_signature_b64))
        return {
            "id": self.id,
            "version": self.version,
            "algorithm": self.algorithm,
            "standard": self.standard,
            "signing_mode": mode,
            "signed_hash_sha256": self.signed_hash_sha256,
            "signature_preview": f"{self.signature_b64[:48]}...{self.signature_b64[-24:]}",
            "signature_size_bytes": self.signature_size_bytes,
            "context_label": self.context_label,
            "public_key_id": self.public_key.key_id if self.public_key else None,
            "public_key_status": self.public_key.status if self.public_key else None,
            "public_key_fingerprint": self.public_key.fingerprint_sha256 if self.public_key else None,
            "classical_algorithm": self.classical_algorithm,
            "classical_signature_size_bytes": classical_sig_bytes,
            "signed_at": self.signed_at.isoformat() if self.signed_at else None,
        }


class RecordVersion(_TypedModelInitMixin, db.Model):
    """Immutable snapshot of each version of a land record."""

    __tablename__ = "record_versions"

    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("land_records.id", ondelete="CASCADE"), nullable=False, index=True)
    registry_id = db.Column(db.String(40), nullable=False, index=True)
    version = db.Column(db.Integer, nullable=False)
    payload_schema = db.Column(db.String(32), nullable=True, default="qsr-record-v1")
    previous_version_hash = db.Column(db.String(64), nullable=True, default="0" * 64)
    canonical_payload = db.Column(db.Text, nullable=False)
    sha256_hash = db.Column(db.String(64), nullable=False)
    signature_id = db.Column(db.Integer, db.ForeignKey("digital_signatures.id"), nullable=True)
    transaction_id = db.Column(db.String(80), nullable=True, index=True)
    created_by = db.Column(db.String(80), nullable=True, default="system")
    change_summary = db.Column(db.String(255), nullable=False, default="Initial registration")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    record = db.relationship("LandRecord", back_populates="versions")
    signature = db.relationship("DigitalSignature")

    __table_args__ = (db.UniqueConstraint("record_id", "version", name="uq_record_version"),)

    def to_dict(self) -> dict:
        import json

        owner_name = None
        try:
            parsed = json.loads(self.canonical_payload)
            owner_name = parsed.get("owner_full_name")
        except Exception:
            pass
        return {
            "version": self.version,
            "registry_id": self.registry_id,
            "owner_full_name": owner_name,
            "payload_schema": self.payload_schema or "qsr-record-v1",
            "previous_version_hash": self.previous_version_hash or ("0" * 64),
            "sha256_hash": self.sha256_hash,
            "transaction_id": self.transaction_id,
            "created_by": self.created_by or "system",
            "change_summary": self.change_summary,
            "signature_algorithm": self.signature.algorithm if self.signature else None,
            "public_key_id": self.signature.public_key.key_id if self.signature and self.signature.public_key else None,
            "signed_at": self.signature.signed_at.isoformat() if self.signature and self.signature.signed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class OwnershipTransfer(_TypedModelInitMixin, db.Model):
    """Two-step ownership transfer workflow: PENDING -> APPROVED | REJECTED (SRS FR-13/FR-14)."""

    __tablename__ = "ownership_transfers"

    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.String(80), unique=True, nullable=False, index=True)
    record_id = db.Column(db.Integer, db.ForeignKey("land_records.id", ondelete="CASCADE"), nullable=False, index=True)
    registry_id = db.Column(db.String(40), nullable=False, index=True)
    base_version_no = db.Column(db.Integer, nullable=False)
    previous_owner_name = db.Column(db.String(160), nullable=False)
    new_owner_name = db.Column(db.String(160), nullable=False)
    transfer_date = db.Column(db.String(10), nullable=False)
    approval_ref = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDING", index=True)  # PENDING | APPROVED | REJECTED
    requested_by = db.Column(db.String(80), nullable=False, default="REGISTRAR")
    requested_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    decided_by = db.Column(db.String(80), nullable=True)
    decided_at = db.Column(db.DateTime(timezone=True), nullable=True)
    decision_reason = db.Column(db.String(400), nullable=True)
    resulting_version_no = db.Column(db.Integer, nullable=True)

    record = db.relationship("LandRecord", back_populates="transfers")

    def to_dict(self) -> dict:
        return {
            "transaction_id": self.transaction_id,
            "registry_id": self.registry_id,
            "base_version_no": self.base_version_no,
            "previous_owner_name": self.previous_owner_name,
            "new_owner_name": self.new_owner_name,
            "transfer_date": self.transfer_date,
            "approval_ref": self.approval_ref,
            "status": self.status,
            "requested_by": self.requested_by,
            "requested_at": self.requested_at.isoformat() if self.requested_at else None,
            "decided_by": self.decided_by,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
            "decision_reason": self.decision_reason,
            "resulting_version_no": self.resulting_version_no,
        }


class VerificationLog(_TypedModelInitMixin, db.Model):
    """Records every verification attempt (including failed and unknown lookups)."""

    __tablename__ = "verification_logs"

    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("land_records.id", ondelete="SET NULL"), nullable=True, index=True)
    registry_id = db.Column(db.String(40), nullable=False, index=True)
    source = db.Column(db.String(32), nullable=False, default="API")  # API | QR | TAMPER_SIMULATION
    original_hash = db.Column(db.String(64), nullable=True)
    calculated_hash = db.Column(db.String(64), nullable=True)
    hash_match = db.Column(db.Boolean, nullable=False, default=False)
    signature_valid = db.Column(db.Boolean, nullable=False, default=False)
    final_status = db.Column(db.String(20), nullable=False, index=True)  # VALID | FAILED | NOT_FOUND
    failure_reason = db.Column(db.String(255), nullable=True)
    verified_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    record = db.relationship("LandRecord", back_populates="verifications")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "registry_id": self.registry_id,
            "source": self.source,
            "original_hash": self.original_hash,
            "calculated_hash": self.calculated_hash,
            "hash_match": self.hash_match,
            "signature_valid": self.signature_valid,
            "final_status": self.final_status,
            "failure_reason": self.failure_reason,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }


class AuditLog(_TypedModelInitMixin, db.Model):
    """Hash-linked tamper-evident audit trail."""

    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.String(48), unique=True, nullable=False, index=True)
    registry_id = db.Column(db.String(40), nullable=True, index=True)
    actor = db.Column(db.String(80), nullable=True, default="system")
    event_type = db.Column(db.String(48), nullable=False, index=True)
    timestamp = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    timestamp_iso = db.Column(db.String(40), nullable=False)
    previous_event_hash = db.Column(db.String(64), nullable=False)
    current_event_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    event_details = db.Column(db.Text, nullable=False)  # Canonical JSON string

    def to_dict(self) -> dict:
        import json

        try:
            details = json.loads(self.event_details)
        except Exception:
            details = {"raw": self.event_details}
        return {
            "id": self.id,
            "event_id": self.event_id,
            "registry_id": self.registry_id,
            "actor": self.actor or "system",
            "event_type": self.event_type,
            "timestamp": self.timestamp_iso,
            "previous_event_hash": self.previous_event_hash,
            "current_event_hash": self.current_event_hash,
            "event_details": details,
        }


class AuditCheckpoint(_TypedModelInitMixin, db.Model):
    """ML-DSA-65 signed checkpoint of the audit trail chain head.

    Checkpoints can be exported and stored independently to detect
    privileged database-level rewriting of the entire hash chain.
    """

    __tablename__ = "audit_checkpoints"

    id = db.Column(db.Integer, primary_key=True)
    checkpoint_id = db.Column(db.String(48), unique=True, nullable=False, index=True)
    sequence_number = db.Column(db.Integer, nullable=False)
    event_count = db.Column(db.Integer, nullable=False)
    chain_head_event_id = db.Column(db.String(48), nullable=False)
    chain_head_hash = db.Column(db.String(64), nullable=False)
    public_key_id = db.Column(db.Integer, db.ForeignKey("public_keys.id"), nullable=False)
    algorithm = db.Column(db.String(32), nullable=False, default="ML-DSA-65")
    signature_b64 = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    created_at_iso = db.Column(db.String(40), nullable=False)

    public_key = db.relationship("PublicKey")

    def to_dict(self) -> dict:
        return {
            "checkpoint_id": self.checkpoint_id,
            "sequence_number": self.sequence_number,
            "event_count": self.event_count,
            "chain_head_event_id": self.chain_head_event_id,
            "chain_head_hash": self.chain_head_hash,
            "algorithm": self.algorithm,
            "public_key_id": self.public_key.key_id if self.public_key else None,
            "public_key_fingerprint": self.public_key.fingerprint_sha256 if self.public_key else None,
            "signature_b64": self.signature_b64,
            "created_at": self.created_at_iso,
        }
