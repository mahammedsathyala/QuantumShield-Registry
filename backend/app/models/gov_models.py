"""Enterprise multi-role government RBAC, jurisdiction, workflow, and auth models.

All passwords are stored strictly as Argon2id hashes. Raw session tokens and
password-reset tokens are never persisted in plaintext (SHA-256 hashes only).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from app.extensions import db


class _TypedModelInitMixin:
    """Lets static type checkers (Pyrefly/Pyright) accept Flask-SQLAlchemy column kwargs."""

    if TYPE_CHECKING:
        def __init__(self, **kwargs: Any) -> None: ...


def gov_utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def _as_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class GovRole(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_roles"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    # VRO | MRO | DISTRICT_COLLECTOR | STATE_HQ
    name = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(255), nullable=False)
    hierarchy_level = db.Column(db.Integer, nullable=False, default=1)

    permissions = db.relationship("GovRolePermission", back_populates="role", cascade="all, delete-orphan")
    users = db.relationship("GovUser", back_populates="role", lazy="dynamic")

    def permission_codes(self) -> list[str]:
        return sorted({rp.permission.code for rp in self.permissions if rp.permission})

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "hierarchy_level": self.hierarchy_level,
            "permissions": self.permission_codes(),
        }


class GovPermission(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_permissions"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=False)

    def to_dict(self) -> dict:
        return {"id": self.id, "code": self.code, "description": self.description}


class GovRolePermission(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_role_permissions"

    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("gov_roles.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = db.Column(db.Integer, db.ForeignKey("gov_permissions.id", ondelete="CASCADE"), nullable=False, index=True)

    role = db.relationship("GovRole", back_populates="permissions")
    permission = db.relationship("GovPermission")

    __table_args__ = (db.UniqueConstraint("role_id", "permission_id", name="uq_gov_role_perm"),)


class GovOfficerIdSequence(_TypedModelInitMixin, db.Model):
    """Atomic sequence counter for generating unique designation/jurisdiction Officer IDs."""

    __tablename__ = "gov_officer_id_sequences"

    prefix = db.Column(db.String(32), primary_key=True)
    last_number = db.Column(db.Integer, nullable=False, default=0)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow, onupdate=gov_utcnow)


class GovUser(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(140), nullable=False, index=True)  # Non-unique: duplicate officer names allowed
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    # System-generated unique Officer User ID (e.g., VRO-YSR-0001, MRO-YSR-0001, DC-AP-0001, STATE-ADMIN-0001)
    employee_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    state = db.Column(db.String(80), nullable=False, default="Telangana", index=True)
    district = db.Column(db.String(100), nullable=True, index=True)
    mandal = db.Column(db.String(100), nullable=True, index=True)
    village = db.Column(db.String(100), nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("gov_roles.id"), nullable=False, index=True)
    # PENDING_ACTIVATION | ACTIVE | DEACTIVATED
    account_status = db.Column(db.String(32), nullable=False, default="ACTIVE", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    must_change_password = db.Column(db.Boolean, nullable=False, default=False)
    # SHA-256 hash of official service/appointment ID for duplicate-identity prevention (never raw)
    identity_ref_hash = db.Column(db.String(64), unique=True, nullable=True, index=True)
    identity_ref_last4 = db.Column(db.String(8), nullable=True)
    activated_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=True)
    activated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    failed_login_attempts = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime(timezone=True), nullable=True)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=True)
    is_demo_account = db.Column(db.Boolean, nullable=False, default=False)
    is_judge_account = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow, onupdate=gov_utcnow)

    role = db.relationship("GovRole", back_populates="users")
    jurisdictions = db.relationship(
        "GovUserJurisdiction",
        foreign_keys="GovUserJurisdiction.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def primary_jurisdiction(self) -> GovUserJurisdiction | None:
        return self.jurisdictions[0] if self.jurisdictions else None

    def permission_codes(self) -> list[str]:
        return self.role.permission_codes() if self.role else []

    def has_permission(self, code: str) -> bool:
        return code in self.permission_codes()

    def to_dict(self) -> dict:
        jur = self.primary_jurisdiction()
        return {
            "id": self.id,
            "officer_id": self.employee_code,
            "employee_code": self.employee_code,
            "username": self.username,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role.code if self.role else None,
            "role_name": self.role.name if self.role else None,
            "hierarchy_level": self.role.hierarchy_level if self.role else 0,
            "state": self.state or (jur.state if jur else "Telangana"),
            "district": self.district if self.district is not None else (jur.district if jur else None),
            "mandal": self.mandal if self.mandal is not None else (jur.mandal if jur else None),
            "village": self.village if self.village is not None else (jur.village if jur else None),
            "permissions": self.permission_codes(),
            "jurisdictions": [j.to_dict() for j in self.jurisdictions],
            "account_status": self.account_status or ("ACTIVE" if self.is_active else "DEACTIVATED"),
            "is_active": self.is_active,
            "must_change_password": self.must_change_password,
            "identity_ref_masked": self.identity_ref_last4,
            "activated_at": _as_iso(self.activated_at),
            "is_demo_account": self.is_demo_account,
            "is_judge_account": bool(self.is_judge_account),
            "locked_until": _as_iso(self.locked_until),
            "last_login_at": _as_iso(self.last_login_at),
            "created_at": _as_iso(self.created_at),
        }


class GovUserJurisdiction(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_user_jurisdictions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("gov_users.id", ondelete="CASCADE"), nullable=False, index=True)
    state = db.Column(db.String(80), nullable=False, default="Telangana")
    district = db.Column(db.String(100), nullable=True, index=True)
    mandal = db.Column(db.String(100), nullable=True, index=True)
    village = db.Column(db.String(100), nullable=True, index=True)
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=True)
    assigned_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)

    user = db.relationship("GovUser", foreign_keys=[user_id], back_populates="jurisdictions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "state": self.state,
            "district": self.district,
            "mandal": self.mandal,
            "village": self.village,
            "assigned_at": _as_iso(self.assigned_at),
        }


class GovSession(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_sessions"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("gov_users.id", ondelete="CASCADE"), nullable=False, index=True)
    csrf_token = db.Column(db.String(64), nullable=False)
    ip_address = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    last_seen_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True)

    user = db.relationship("GovUser")


class GovPasswordResetToken(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_password_reset_tokens"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    code_hash = db.Column(db.String(64), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("gov_users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    used_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)

    user = db.relationship("GovUser")


class GovPropertyRegistration(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_property_registrations"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.String(40), unique=True, nullable=False, index=True)
    linked_registry_id = db.Column(db.String(40), nullable=True, index=True)

    state = db.Column(db.String(80), nullable=False, default="Telangana", index=True)
    district = db.Column(db.String(100), nullable=False, index=True)
    mandal = db.Column(db.String(100), nullable=False, index=True)
    village = db.Column(db.String(100), nullable=False, index=True)
    survey_number = db.Column(db.String(64), nullable=False, index=True)
    subdivision_no = db.Column(db.String(40), nullable=False, default="")
    plot_number = db.Column(db.String(64), nullable=False)
    land_area = db.Column(db.String(32), nullable=False)
    land_unit = db.Column(db.String(32), nullable=False)
    land_classification = db.Column(db.String(64), nullable=False)
    owner_full_name = db.Column(db.String(160), nullable=False, index=True)
    guardian_name = db.Column(db.String(160), nullable=False)
    document_reference_number = db.Column(db.String(80), nullable=False)
    registration_date = db.Column(db.String(10), nullable=False)
    notes = db.Column(db.Text, nullable=False, default="")

    # Workflow: DRAFT_VRO | SUBMITTED_TO_MRO | MRO_VERIFIED | ADDITIONAL_INFO_REQUESTED | APPROVED_DISTRICT | REJECTED_DISTRICT
    workflow_status = db.Column(db.String(32), nullable=False, default="DRAFT_VRO", index=True)
    # State monitoring is deliberately decoupled from mandatory approval authority
    state_monitoring_flag = db.Column(db.String(32), nullable=False, default="NORMAL")
    # NORMAL | FLAGGED_DUPLICATE | FLAGGED_REVIEW | MONITORED
    requires_state_approval = db.Column(db.Boolean, nullable=False, default=False)
    is_duplicate_suspect = db.Column(db.Boolean, nullable=False, default=False)
    duplicate_of_application_id = db.Column(db.String(40), nullable=True)

    submitted_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=False, index=True)
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)
    vro_verified_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=True)
    vro_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    mro_verified_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=True)
    mro_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    district_reviewer_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=True)
    district_reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    current_remarks = db.Column(db.Text, nullable=False, default="")
    rejection_reason = db.Column(db.Text, nullable=True)
    is_demo_data = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow, onupdate=gov_utcnow)

    submitted_by = db.relationship("GovUser", foreign_keys=[submitted_by_id])
    vro_verified_by = db.relationship("GovUser", foreign_keys=[vro_verified_by_id])
    mro_verified_by = db.relationship("GovUser", foreign_keys=[mro_verified_by_id])
    district_reviewer = db.relationship("GovUser", foreign_keys=[district_reviewer_id])
    documents = db.relationship("GovUploadedDocument", back_populates="registration", cascade="all, delete-orphan")
    verifications = db.relationship("GovVerificationRecord", back_populates="registration", cascade="all, delete-orphan")
    history = db.relationship("GovApprovalHistory", back_populates="registration", cascade="all, delete-orphan")

    def to_dict(self, include_details: bool = False) -> dict:
        data = {
            "id": self.id,
            "application_id": self.application_id,
            "linked_registry_id": self.linked_registry_id,
            "state": self.state,
            "district": self.district,
            "mandal": self.mandal,
            "village": self.village,
            "survey_number": self.survey_number,
            "subdivision_no": self.subdivision_no,
            "plot_number": self.plot_number,
            "land_area": self.land_area,
            "land_unit": self.land_unit,
            "land_classification": self.land_classification,
            "owner_full_name": self.owner_full_name,
            "guardian_name": self.guardian_name,
            "document_reference_number": self.document_reference_number,
            "registration_date": self.registration_date,
            "notes": self.notes,
            "workflow_status": self.workflow_status,
            "state_monitoring_flag": self.state_monitoring_flag,
            "requires_state_approval": self.requires_state_approval,
            "is_duplicate_suspect": self.is_duplicate_suspect,
            "duplicate_of_application_id": self.duplicate_of_application_id,
            "submitted_by": self.submitted_by.username if self.submitted_by else None,
            "submitted_by_role": self.submitted_by.role.code if self.submitted_by and self.submitted_by.role else None,
            "submitted_at": _as_iso(self.submitted_at),
            "vro_verified_by": self.vro_verified_by.username if self.vro_verified_by else None,
            "vro_verified_at": _as_iso(self.vro_verified_at),
            "mro_verified_by": self.mro_verified_by.username if self.mro_verified_by else None,
            "mro_verified_at": _as_iso(self.mro_verified_at),
            "district_reviewer": self.district_reviewer.username if self.district_reviewer else None,
            "district_reviewed_at": _as_iso(self.district_reviewed_at),
            "current_remarks": self.current_remarks,
            "rejection_reason": self.rejection_reason,
            "is_demo_data": self.is_demo_data,
            "document_count": len(self.documents),
            "created_at": _as_iso(self.created_at),
            "updated_at": _as_iso(self.updated_at),
        }
        if include_details:
            data["documents"] = [doc.to_dict() for doc in sorted(self.documents, key=lambda d: d.id, reverse=True)]
            data["verifications"] = [v.to_dict() for v in sorted(self.verifications, key=lambda x: x.id, reverse=True)]
            data["history"] = [h.to_dict() for h in sorted(self.history, key=lambda x: x.id, reverse=True)]
        return data


class GovUploadedDocument(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_uploaded_documents"

    id = db.Column(db.Integer, primary_key=True)
    registration_id = db.Column(
        db.Integer, db.ForeignKey("gov_property_registrations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(120), unique=True, nullable=False)
    content_type = db.Column(db.String(80), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    sha256_hash = db.Column(db.String(64), nullable=False)
    document_type = db.Column(db.String(64), nullable=False, default="SUPPORTING_DEED")
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=False)
    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)

    registration = db.relationship("GovPropertyRegistration", back_populates="documents")
    uploaded_by = db.relationship("GovUser")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "registration_id": self.registration_id,
            "original_filename": self.original_filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "sha256_hash": self.sha256_hash,
            "document_type": self.document_type,
            "uploaded_by": self.uploaded_by.username if self.uploaded_by else None,
            "uploaded_at": _as_iso(self.uploaded_at),
            "download_url": f"/api/gov/documents/{self.id}/download",
        }


class GovVerificationRecord(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_verification_records"

    id = db.Column(db.Integer, primary_key=True)
    registration_id = db.Column(
        db.Integer, db.ForeignKey("gov_property_registrations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stage = db.Column(db.String(32), nullable=False)
    status = db.Column(db.String(32), nullable=False)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=False)
    reviewer_role = db.Column(db.String(32), nullable=False)
    remarks = db.Column(db.Text, nullable=False, default="")
    reason = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)

    registration = db.relationship("GovPropertyRegistration", back_populates="verifications")
    reviewer = db.relationship("GovUser")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "stage": self.stage,
            "status": self.status,
            "reviewer": self.reviewer.username if self.reviewer else None,
            "reviewer_name": self.reviewer.full_name if self.reviewer else None,
            "reviewer_role": self.reviewer_role,
            "remarks": self.remarks,
            "reason": self.reason,
            "timestamp": _as_iso(self.timestamp),
        }


class GovApprovalHistory(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_approval_history"

    id = db.Column(db.Integer, primary_key=True)
    registration_id = db.Column(
        db.Integer, db.ForeignKey("gov_property_registrations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action = db.Column(db.String(48), nullable=False)
    from_status = db.Column(db.String(32), nullable=True)
    to_status = db.Column(db.String(32), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey("gov_users.id"), nullable=False)
    actor_username = db.Column(db.String(64), nullable=False)
    actor_role = db.Column(db.String(32), nullable=False)
    remarks = db.Column(db.Text, nullable=False, default="")
    reason = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow)

    registration = db.relationship("GovPropertyRegistration", back_populates="history")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "action": self.action,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "actor_username": self.actor_username,
            "actor_role": self.actor_role,
            "remarks": self.remarks,
            "reason": self.reason,
            "created_at": _as_iso(self.created_at),
        }


class GovNotification(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("gov_users.id", ondelete="CASCADE"), nullable=False, index=True)
    registration_id = db.Column(
        db.Integer, db.ForeignKey("gov_property_registrations.id", ondelete="SET NULL"), nullable=True
    )
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.Text, nullable=False)
    severity = db.Column(db.String(20), nullable=False, default="INFO")  # INFO | SUCCESS | WARNING | DANGER
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "registration_id": self.registration_id,
            "title": self.title,
            "message": self.message,
            "severity": self.severity,
            "is_read": self.is_read,
            "created_at": _as_iso(self.created_at),
        }


class GovAuditLog(_TypedModelInitMixin, db.Model):
    __tablename__ = "gov_audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.String(48), unique=True, nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("gov_users.id", ondelete="SET NULL"), nullable=True)
    actor_username = db.Column(db.String(64), nullable=False, default="anonymous")
    actor_role = db.Column(db.String(32), nullable=False, default="UNAUTHENTICATED")
    action = db.Column(db.String(64), nullable=False, index=True)
    target_type = db.Column(db.String(48), nullable=False, default="SYSTEM")
    target_id = db.Column(db.String(80), nullable=True)
    jurisdiction_scope = db.Column(db.String(160), nullable=True)
    outcome = db.Column(db.String(20), nullable=False, default="SUCCESS")  # SUCCESS | DENIED | FAILED
    ip_address = db.Column(db.String(64), nullable=True)
    details_json = db.Column(db.Text, nullable=False, default="{}")
    previous_event_hash = db.Column(db.String(64), nullable=False)
    current_event_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=gov_utcnow, index=True)

    def to_dict(self) -> dict:
        try:
            details = json.loads(self.details_json)
        except Exception:
            details = {}
        return {
            "id": self.id,
            "event_id": self.event_id,
            "actor_username": self.actor_username,
            "actor_role": self.actor_role,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "jurisdiction_scope": self.jurisdiction_scope,
            "outcome": self.outcome,
            "ip_address": self.ip_address,
            "details": details,
            "previous_event_hash": self.previous_event_hash,
            "current_event_hash": self.current_event_hash,
            "created_at": _as_iso(self.created_at),
        }
