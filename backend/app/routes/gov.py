"""Enterprise Multi-Role Government Authentication, Workflow, Reports & Admin APIs.

Every endpoint under /api/gov/* strictly enforces DB-backed server sessions,
RBAC permissions, and jurisdiction isolation (Village / Mandal / District / State).
"""

from __future__ import annotations

import csv
import io
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, Response, current_app, g, jsonify, make_response, request, send_from_directory
from sqlalchemy import or_

from app.extensions import db
from app.models.gov_models import (
    GovApprovalHistory,
    GovAuditLog,
    GovNotification,
    GovPasswordResetToken,
    GovPropertyRegistration,
    GovRole,
    GovSession,
    GovUploadedDocument,
    GovUser,
    GovUserJurisdiction,
    GovVerificationRecord,
    gov_utcnow,
)
from app.services.gov_seed import ensure_gov_roles_and_permissions
from app.services.registry_service import register_land_record
from app.utils.gov_auth import (
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
    apply_jurisdiction_filter,
    attach_session_cookie,
    check_login_rate_limit,
    clear_session_cookie,
    create_server_session,
    enforce_csrf_if_cookie_auth,
    format_jurisdiction_label,
    generate_temp_password,
    generate_unique_officer_id,
    get_uploads_dir,
    gov_require_auth,
    gov_require_permission,
    hash_identity_ref,
    hash_password,
    hash_token,
    log_gov_audit,
    notify_user,
    reset_ip_rate_limit,
    resolve_authenticated_session,
    sanitize_and_validate_upload,
    user_can_access_registration,
    validate_password_strength,
    verify_password,
)
from app.utils.validators import VALID_LAND_CLASSIFICATIONS, VALID_LAND_UNITS, validate_registration_payload

gov_bp = Blueprint("gov", __name__, url_prefix="/api/gov")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _find_duplicate_app(state: str, district: str, mandal: str, village: str, survey_no: str, subdivision_no: str, exclude_id: int | None = None):
    q = GovPropertyRegistration.query.filter(
        db.func.lower(GovPropertyRegistration.state) == state.lower(),
        db.func.lower(GovPropertyRegistration.district) == district.lower(),
        db.func.lower(GovPropertyRegistration.mandal) == mandal.lower(),
        db.func.lower(GovPropertyRegistration.village) == village.lower(),
        db.func.lower(GovPropertyRegistration.survey_number) == survey_no.lower(),
        db.func.lower(GovPropertyRegistration.subdivision_no) == (subdivision_no or "").lower(),
    )
    if exclude_id:
        q = q.filter(GovPropertyRegistration.id != exclude_id)
    return q.first()


def _notify_jurisdiction_role(role_code: str, reg: GovPropertyRegistration, title: str, message: str, severity: str = "INFO") -> None:
    role = GovRole.query.filter_by(code=role_code).first()
    if not role:
        return
    candidates = GovUser.query.filter_by(role_id=role.id, is_active=True).all()
    for cand in candidates:
        if user_can_access_registration(cand, reg):
            notify_user(cand.id, title, message, severity=severity, registration_id=reg.id)


# ─────────────────────────────────────────────────────────────────────────────
# 1. AUTHENTICATION & SESSION MANAGEMENT
# ─────────────────────────────────────────────────────────────────────────────


@gov_bp.post("/auth/login")
def gov_login():
    allowed, retry_after = check_login_rate_limit()
    if not allowed:
        return (
            jsonify(
                {
                    "error_code": "RATE_LIMITED",
                    "error": f"Too many login attempts from this network. Retry after {retry_after} seconds.",
                }
            ),
            429,
        )

    payload = request.get_json(silent=True) or {}
    # Login strictly by unique Officer User ID (employee_code) or legacy username — never by full_name
    identifier = str(
        payload.get("officer_id") or payload.get("user_id") or payload.get("username") or ""
    ).strip()
    password = str(payload.get("password") or "")
    expected_role = str(payload.get("expected_role") or "").strip().upper()
    if not identifier or not password:
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "Officer User ID and password are required.",
                }
            ),
            400,
        )

    user = GovUser.query.filter(
        or_(
            db.func.upper(GovUser.employee_code) == identifier.upper(),
            db.func.lower(GovUser.username) == identifier.lower(),
        )
    ).first()
    now = gov_utcnow()

    if not user:
        log_gov_audit(
            action="LOGIN_FAILED",
            target_type="USER",
            target_id=identifier.upper(),
            outcome="FAILED",
            actor_username=identifier,
            details={"reason": "unknown_officer_id"},
            commit=True,
        )
        return jsonify({"error_code": "INVALID_CREDENTIALS", "error": "Invalid Officer User ID or password."}), 401

    if user.account_status == "PENDING_ACTIVATION":
        log_gov_audit(
            action="LOGIN_BLOCKED_PENDING_ACTIVATION",
            target_type="USER",
            target_id=user.employee_code,
            outcome="DENIED",
            actor=user,
            commit=True,
        )
        return (
            jsonify(
                {
                    "error_code": "ACCOUNT_PENDING_ACTIVATION",
                    "error": "Account is pending administrator activation. Contact State HQ.",
                }
            ),
            403,
        )

    if not user.is_active or user.account_status == "DEACTIVATED":
        log_gov_audit(
            action="LOGIN_BLOCKED_INACTIVE",
            target_type="USER",
            target_id=user.employee_code,
            outcome="DENIED",
            actor=user,
            commit=True,
        )
        return jsonify({"error_code": "ACCOUNT_DISABLED", "error": "This account is deactivated. Contact State HQ administrator."}), 403

    locked_until = _as_utc(user.locked_until)
    if locked_until and locked_until > now:
        remaining = max(1, int((locked_until - now).total_seconds() // 60) + 1)
        return (
            jsonify(
                {
                    "error_code": "ACCOUNT_LOCKED",
                    "error": f"Account temporarily locked after repeated failed attempts. Try again in ~{remaining} min.",
                }
            ),
            423,
        )

    if not verify_password(user.password_hash, password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        db.session.commit()
        log_gov_audit(
            action="LOGIN_FAILED",
            target_type="USER",
            target_id=user.username,
            outcome="FAILED",
            actor=user,
            details={"attempts": user.failed_login_attempts, "locked": bool(user.locked_until)},
            commit=True,
        )
        return jsonify({"error_code": "INVALID_CREDENTIALS", "error": "Invalid Officer User ID or password."}), 401

    # Enforce selected role tab when supplied (without incrementing lockout counter)
    if expected_role and user.role.code != expected_role:
        log_gov_audit(
            action="LOGIN_ROLE_MISMATCH",
            target_type="USER",
            target_id=user.username,
            outcome="DENIED",
            actor=user,
            details={"expected_role": expected_role, "actual_role": user.role.code},
            commit=True,
        )
        return (
            jsonify(
                {
                    "error_code": "ROLE_MISMATCH",
                    "error": f"Account '{user.username}' belongs to {user.role.name}. Please select the matching role tab.",
                }
            ),
            403,
        )

    # Success
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.session.commit()
    reset_ip_rate_limit()

    raw_token, sess = create_server_session(user)
    log_gov_audit(
        action="LOGIN_SUCCESS",
        target_type="SESSION",
        target_id=str(sess.id),
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=format_jurisdiction_label(user),
        details={"expires_at": sess.expires_at.isoformat()},
        commit=True,
    )

    role_redirect = (
        "/gov/change-password"
        if user.must_change_password
        else {
            "VRO": "/gov/vro",
            "MRO": "/gov/mro",
            "DISTRICT_COLLECTOR": "/gov/collector",
            "STATE_HQ": "/gov/state-hq",
        }.get(user.role.code, "/gov/vro")
    )

    resp = make_response(
        jsonify(
            {
                "message": "Password change required on first login."
                if user.must_change_password
                else "Authenticated successfully.",
                "user": user.to_dict(),
                "must_change_password": bool(user.must_change_password),
                "csrf_token": sess.csrf_token,
                "expires_at": _as_utc(sess.expires_at).isoformat(),
                "redirect_to": role_redirect,
            }
        ),
        200,
    )
    return attach_session_cookie(resp, raw_token, sess.expires_at)


@gov_bp.post("/auth/logout")
def gov_logout():
    sess, user = resolve_authenticated_session()
    if sess:
        csrf_err = enforce_csrf_if_cookie_auth(sess, user)
        if csrf_err is not None:
            return csrf_err
        sess.revoked_at = gov_utcnow()
        db.session.commit()
        log_gov_audit(
            action="LOGOUT",
            target_type="SESSION",
            target_id=str(sess.id),
            outcome="SUCCESS",
            actor=user,
            commit=True,
        )
    resp = make_response(jsonify({"message": "Logged out and session revoked."}), 200)
    return clear_session_cookie(resp)


@gov_bp.get("/auth/me")
@gov_require_auth(allow_password_change_pending=True)
def gov_me():
    user: GovUser = g.gov_user
    sess: GovSession = g.gov_session
    unread_count = GovNotification.query.filter_by(user_id=user.id, is_read=False).count()
    return jsonify(
        {
            "user": user.to_dict(),
            "csrf_token": sess.csrf_token,
            "expires_at": _as_utc(sess.expires_at).isoformat(),
            "unread_notifications": unread_count,
        }
    )


@gov_bp.post("/auth/forgot-password")
def gov_forgot_password():
    payload = request.get_json(silent=True) or {}
    identifier = str(
        payload.get("officer_id") or payload.get("employee_code") or payload.get("username") or ""
    ).strip()
    email = str(payload.get("email") or "").strip().lower()
    employee_code = str(payload.get("employee_code") or payload.get("officer_id") or "").strip().upper()
    identity_ref = str(payload.get("identity_ref") or "").strip()

    if not identifier or not email:
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "Officer User ID and official email are required for identity verification.",
                }
            ),
            400,
        )

    q = GovUser.query.filter(
        or_(
            db.func.upper(GovUser.employee_code) == identifier.upper(),
            db.func.lower(GovUser.username) == identifier.lower(),
        ),
        db.func.lower(GovUser.email) == email,
    )
    if employee_code:
        q = q.filter(db.func.upper(GovUser.employee_code) == employee_code)
    user = q.first()

    if user and identity_ref and user.identity_ref_hash:
        try:
            ref_hash, _ = hash_identity_ref(identity_ref)
            if ref_hash != user.identity_ref_hash:
                user = None
        except ValueError:
            user = None

    if not user or not user.is_active or user.account_status != "ACTIVE":
        log_gov_audit(
            action="PASSWORD_RESET_FAILED_IDENTITY",
            target_type="USER",
            target_id=identifier.upper(),
            outcome="FAILED",
            actor_username=identifier,
            commit=True,
        )
        return (
            jsonify(
                {
                    "error_code": "IDENTITY_MISMATCH",
                    "error": "Could not verify account identity with the provided details.",
                }
            ),
            400,
        )

    raw_token = secrets.token_urlsafe(24)
    verification_code = f"{secrets.randbelow(900000) + 100000}"
    expires = gov_utcnow() + timedelta(minutes=15)

    reset = GovPasswordResetToken(
        token_hash=hash_token(raw_token),
        code_hash=hash_token(verification_code),
        user_id=user.id,
        expires_at=expires,
    )
    db.session.add(reset)
    log_gov_audit(
        action="PASSWORD_RESET_REQUESTED",
        target_type="USER",
        target_id=user.username,
        outcome="SUCCESS",
        actor=user,
        commit=False,
    )
    db.session.commit()

    body = {
        "message": "Identity verified. Single-use reset token issued (valid for 15 minutes).",
        "expires_at": expires.isoformat(),
    }
    # Prototype-only preview so evaluators can complete the reset flow without an SMTP server
    if current_app.config.get("PROTOTYPE_MODE", False):
        body["demo_reset_preview"] = {
            "reset_token": raw_token,
            "verification_code": verification_code,
            "notice": "Shown only in PROTOTYPE_MODE (no SMTP email server configured).",
        }
    return jsonify(body), 200


@gov_bp.post("/auth/reset-password")
def gov_reset_password():
    payload = request.get_json(silent=True) or {}
    raw_token = str(payload.get("reset_token") or "").strip()
    code = str(payload.get("verification_code") or "").strip()
    new_password = str(payload.get("new_password") or "")

    if not raw_token or not code or not new_password:
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "reset_token, verification_code, and new_password are required.",
                }
            ),
            400,
        )

    pw_err = validate_password_strength(new_password)
    if pw_err:
        return jsonify({"error_code": "WEAK_PASSWORD", "error": pw_err}), 400

    rec = GovPasswordResetToken.query.filter_by(token_hash=hash_token(raw_token)).first()
    now = gov_utcnow()
    if not rec or rec.used_at is not None or _as_utc(rec.expires_at) <= now:
        return jsonify({"error_code": "INVALID_TOKEN", "error": "Reset token is invalid or expired."}), 400
    if rec.code_hash != hash_token(code):
        return jsonify({"error_code": "INVALID_CODE", "error": "Verification code is incorrect."}), 400

    user = rec.user
    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.must_change_password = False
    rec.used_at = now

    # Revoke ALL existing active sessions for this user after password reset
    GovSession.query.filter_by(user_id=user.id, revoked_at=None).update({"revoked_at": now})

    log_gov_audit(
        action="PASSWORD_RESET_COMPLETED",
        target_type="USER",
        target_id=user.username,
        outcome="SUCCESS",
        actor=user,
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": "Password reset successfully. Please sign in with your new password."}), 200


@gov_bp.post("/auth/change-password")
@gov_require_auth(allow_password_change_pending=True)
def gov_change_password():
    user: GovUser = g.gov_user
    payload = request.get_json(silent=True) or {}
    current_pw = str(payload.get("current_password") or "")
    new_pw = str(payload.get("new_password") or "")

    if not verify_password(user.password_hash, current_pw):
        return jsonify({"error_code": "INVALID_CREDENTIALS", "error": "Current password is incorrect."}), 400
    if new_pw == current_pw:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "New password must differ from the temporary password."}), 400
    pw_err = validate_password_strength(new_pw)
    if pw_err:
        return jsonify({"error_code": "WEAK_PASSWORD", "error": pw_err}), 400

    user.password_hash = hash_password(new_pw)
    user.must_change_password = False
    log_gov_audit(
        action="PASSWORD_CHANGED",
        target_type="USER",
        target_id=user.employee_code,
        outcome="SUCCESS",
        actor=user,
        commit=False,
    )
    db.session.commit()
    redirect_to = {
        "VRO": "/gov/vro",
        "MRO": "/gov/mro",
        "DISTRICT_COLLECTOR": "/gov/collector",
        "STATE_HQ": "/gov/state-hq",
    }.get(user.role.code, "/gov/vro")
    return jsonify({"message": "Password updated successfully.", "redirect_to": redirect_to}), 200


# ─────────────────────────────────────────────────────────────────────────────
# 2. DASHBOARD & ANALYTICS (ROLE + JURISDICTION SCOPED)
# ─────────────────────────────────────────────────────────────────────────────


@gov_bp.get("/dashboard")
@gov_require_auth
def gov_dashboard():
    user: GovUser = g.gov_user
    base_q = apply_jurisdiction_filter(GovPropertyRegistration.query, user)
    records = base_q.order_by(GovPropertyRegistration.updated_at.desc()).all()

    status_counts: dict[str, int] = {}
    by_district: dict[str, int] = {}
    by_mandal: dict[str, int] = {}
    duplicate_suspects = 0
    for r in records:
        status_counts[r.workflow_status] = status_counts.get(r.workflow_status, 0) + 1
        by_district[r.district] = by_district.get(r.district, 0) + 1
        by_mandal[r.mandal] = by_mandal.get(r.mandal, 0) + 1
        if r.is_duplicate_suspect:
            duplicate_suspects += 1

    # Recent scoped audit activities
    if user.has_permission("audit.view"):
        audit_q = GovAuditLog.query
        if user.role.code == "DISTRICT_COLLECTOR":
            j = user.primary_jurisdiction()
            if j and j.district:
                audit_q = audit_q.filter(
                    or_(
                        GovAuditLog.jurisdiction_scope.ilike(f"%{j.district}%"),
                        GovAuditLog.actor_id == user.id,
                    )
                )
        recent_audit = [a.to_dict() for a in audit_q.order_by(GovAuditLog.id.desc()).limit(15).all()]
    else:
        recent_audit = [
            a.to_dict()
            for a in GovAuditLog.query.filter_by(actor_id=user.id).order_by(GovAuditLog.id.desc()).limit(10).all()
        ]

    notifications = [
        n.to_dict()
        for n in GovNotification.query.filter_by(user_id=user.id)
        .order_by(GovNotification.id.desc())
        .limit(15)
        .all()
    ]

    by_village: dict[str, int] = {}
    by_date: dict[str, int] = {}
    total_documents = 0
    for r in records:
        by_village[r.village] = by_village.get(r.village, 0) + 1
        dkey = (r.registration_date or "")[:10]
        if dkey:
            by_date[dkey] = by_date.get(dkey, 0) + 1
        total_documents += len(r.documents)

    summary = {
        "total_properties": len(records),
        "draft_vro": status_counts.get("DRAFT_VRO", 0),
        "pending_mro": status_counts.get("SUBMITTED_TO_MRO", 0),
        "pending_district": status_counts.get("MRO_VERIFIED", 0),
        "pending_verification": status_counts.get("DRAFT_VRO", 0)
        + status_counts.get("SUBMITTED_TO_MRO", 0)
        + status_counts.get("MRO_VERIFIED", 0)
        + status_counts.get("ADDITIONAL_INFO_REQUESTED", 0),
        "info_requested": status_counts.get("ADDITIONAL_INFO_REQUESTED", 0),
        "approved": status_counts.get("APPROVED_DISTRICT", 0),
        "rejected": status_counts.get("REJECTED_DISTRICT", 0),
        "duplicate_suspects": duplicate_suspects,
        "total_documents": total_documents,
    }

    extra_monitoring = None
    if user.has_permission("system.monitor"):
        extra_monitoring = {
            "total_users": GovUser.query.count(),
            "active_users": GovUser.query.filter_by(is_active=True).count(),
            "role_counts": {
                r.code: r.users.count() for r in GovRole.query.order_by(GovRole.hierarchy_level.asc()).all()
            },
            "active_sessions": GovSession.query.filter(
                GovSession.revoked_at.is_(None),
                GovSession.expires_at > gov_utcnow(),
            ).count(),
        }

    return jsonify(
        {
            "user": user.to_dict(),
            "jurisdiction_label": format_jurisdiction_label(user),
            "summary": summary,
            "status_breakdown": [{"status": k, "count": v} for k, v in sorted(status_counts.items())],
            "district_breakdown": [{"district": k, "count": v} for k, v in sorted(by_district.items())],
            "mandal_breakdown": [{"mandal": k, "count": v} for k, v in sorted(by_mandal.items())],
            "village_breakdown": [{"village": k, "count": v} for k, v in sorted(by_village.items())],
            "trend_breakdown": [{"date": k, "count": v} for k, v in sorted(by_date.items())],
            "recent_properties": [r.to_dict(include_details=False) for r in records[:10]],
            "recent_activities": recent_audit,
            "notifications": notifications,
            "system_monitoring": extra_monitoring,
            "demo_notice": "All pre-seeded records and accounts are synthetic prototype data only.",
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. PROPERTY REGISTRATIONS & MULTI-STAGE WORKFLOW
# ─────────────────────────────────────────────────────────────────────────────


@gov_bp.get("/properties")
@gov_require_auth
def list_properties():
    user: GovUser = g.gov_user
    q = apply_jurisdiction_filter(GovPropertyRegistration.query, user)

    status = (request.args.get("status") or "").strip().upper()
    if status:
        q = q.filter(GovPropertyRegistration.workflow_status == status)

    district = (request.args.get("district") or "").strip()
    if district:
        # Enforce strict jurisdiction even if caller passes another district param
        q = q.filter(db.func.lower(GovPropertyRegistration.district) == district.lower())

    mandal = (request.args.get("mandal") or "").strip()
    if mandal:
        q = q.filter(db.func.lower(GovPropertyRegistration.mandal) == mandal.lower())

    search = (request.args.get("search") or "").strip()
    if search:
        term = f"%{search}%"
        q = q.filter(
            or_(
                GovPropertyRegistration.application_id.ilike(term),
                GovPropertyRegistration.owner_full_name.ilike(term),
                GovPropertyRegistration.survey_number.ilike(term),
                GovPropertyRegistration.village.ilike(term),
            )
        )

    if request.args.get("duplicates_only", "").lower() == "true":
        q = q.filter(GovPropertyRegistration.is_duplicate_suspect.is_(True))

    items = q.order_by(GovPropertyRegistration.updated_at.desc()).all()
    return jsonify({"properties": [item.to_dict(include_details=False) for item in items], "total": len(items)})


@gov_bp.get("/properties/<int:reg_id>")
@gov_require_auth
def get_property(reg_id: int):
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property registration not found."}), 404
    if not user_can_access_registration(user, reg):
        log_gov_audit(
            action="CROSS_JURISDICTION_READ_DENIED",
            target_type="PROPERTY",
            target_id=reg.application_id,
            outcome="DENIED",
            actor=user,
            jurisdiction_scope=f"{reg.state} / {reg.district} / {reg.mandal} / {reg.village}",
            commit=True,
        )
        return jsonify({"error_code": "FORBIDDEN", "error": "Access denied: record is outside your assigned jurisdiction."}), 403
    return jsonify({"property": reg.to_dict(include_details=True)})


@gov_bp.post("/properties")
@gov_require_permission("property.create")
def create_property():
    user: GovUser = g.gov_user
    payload = request.get_json(silent=True) or {}

    # Validate jurisdiction assignment strictly on backend
    j = user.primary_jurisdiction()
    if not j:
        return jsonify({"error_code": "FORBIDDEN", "error": "No jurisdiction assigned to this account."}), 403

    state = str(payload.get("state") or j.state).strip()
    district = str(payload.get("district") or j.district or "").strip()
    mandal = str(payload.get("mandal") or j.mandal or "").strip()
    village = str(payload.get("village") or j.village or "").strip()

    if user.role.code == "VRO":
        if (
            district.casefold() != (j.district or "").casefold()
            or mandal.casefold() != (j.mandal or "").casefold()
            or village.casefold() != (j.village or "").casefold()
        ):
            log_gov_audit(
                action="CROSS_JURISDICTION_CREATE_DENIED",
                target_type="PROPERTY",
                outcome="DENIED",
                actor=user,
                jurisdiction_scope=f"{state} / {district} / {mandal} / {village}",
                commit=True,
            )
            return jsonify({"error_code": "FORBIDDEN", "error": "VRO can only register records within their assigned village."}), 403
    elif user.role.code == "MRO":
        if (
            district.casefold() != (j.district or "").casefold()
            or mandal.casefold() != (j.mandal or "").casefold()
        ):
            log_gov_audit(
                action="CROSS_JURISDICTION_CREATE_DENIED",
                target_type="PROPERTY",
                outcome="DENIED",
                actor=user,
                jurisdiction_scope=f"{state} / {district} / {mandal} / {village}",
                commit=True,
            )
            return jsonify({"error_code": "FORBIDDEN", "error": "MRO can only register records within their assigned mandal."}), 403

    land_area = str(payload.get("land_area") or "").strip()
    land_unit = str(payload.get("land_unit") or "Sq. Yards").strip()
    land_cls = str(payload.get("land_classification") or "Residential").strip()
    owner_name = str(payload.get("owner_full_name") or "").strip()
    guardian_name = str(payload.get("guardian_name") or "").strip()
    survey_no = str(payload.get("survey_number") or "").strip()
    subdivision_no = str(payload.get("subdivision_no") or "").strip()
    plot_no = str(payload.get("plot_number") or "").strip()
    doc_ref = str(payload.get("document_reference_number") or "").strip()
    reg_date = str(payload.get("registration_date") or datetime.now(timezone.utc).date().isoformat()).strip()
    notes = str(payload.get("notes") or "").strip()

    # Reuse core validator for strict consistency
    cleaned = validate_registration_payload(
        {
            "state": state,
            "district": district,
            "mandal": mandal,
            "village": village,
            "survey_number": survey_no,
            "subdivision_no": subdivision_no,
            "plot_number": plot_no,
            "land_area": land_area,
            "land_unit": land_unit if land_unit in VALID_LAND_UNITS else "",
            "land_classification": land_cls if land_cls in VALID_LAND_CLASSIFICATIONS else "",
            "owner_full_name": owner_name,
            "guardian_name": guardian_name,
            "document_reference_number": doc_ref,
            "registration_date": reg_date,
            "additional_notes": notes,
        }
    )

    dup = _find_duplicate_app(
        cleaned["state"],
        cleaned["district"],
        cleaned["mandal"],
        cleaned["village"],
        cleaned["survey_number"],
        cleaned.get("subdivision_no", ""),
    )

    app_id = f"APP-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}"
    initial_status = "DRAFT_VRO" if user.role.code == "VRO" else "SUBMITTED_TO_MRO"
    reg = GovPropertyRegistration(
        application_id=app_id,
        state=cleaned["state"],
        district=cleaned["district"],
        mandal=cleaned["mandal"],
        village=cleaned["village"],
        survey_number=cleaned["survey_number"],
        subdivision_no=cleaned.get("subdivision_no", ""),
        plot_number=cleaned["plot_number"],
        land_area=cleaned["land_area"],
        land_unit=cleaned["land_unit"],
        land_classification=cleaned["land_classification"],
        owner_full_name=cleaned["owner_full_name"],
        guardian_name=cleaned["guardian_name"],
        document_reference_number=cleaned["document_reference_number"],
        registration_date=cleaned["registration_date"],
        notes=cleaned.get("additional_notes", ""),
        workflow_status=initial_status,
        state_monitoring_flag="FLAGGED_DUPLICATE" if dup else "NORMAL",
        requires_state_approval=bool(payload.get("requires_state_approval", False))
        if user.role.code == "STATE_HQ"
        else False,
        is_duplicate_suspect=dup is not None,
        duplicate_of_application_id=dup.application_id if dup else None,
        submitted_by_id=user.id,
        current_remarks="Duplicate parcel suspect auto-flagged for review." if dup else "New registration entered.",
        is_demo_data=True,
    )
    db.session.add(reg)
    db.session.flush()

    db.session.add(
        GovVerificationRecord(
            registration_id=reg.id,
            stage="VRO_ENTRY" if user.role.code == "VRO" else "MRO_VERIFY",
            status="SUBMITTED",
            reviewer_id=user.id,
            reviewer_role=user.role.code,
            remarks=reg.current_remarks,
        )
    )
    db.session.add(
        GovApprovalHistory(
            registration_id=reg.id,
            action="CREATED",
            from_status=None,
            to_status=initial_status,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role.code,
            remarks=reg.current_remarks,
        )
    )

    if dup:
        _notify_jurisdiction_role(
            "DISTRICT_COLLECTOR",
            reg,
            "Duplicate Parcel Suspect Flagged",
            f"{reg.application_id} matches survey {reg.survey_number} ({dup.application_id}).",
            severity="WARNING",
        )
        _notify_jurisdiction_role(
            "STATE_HQ",
            reg,
            "Statewide Duplicate Alert",
            f"Duplicate suspect {reg.application_id} detected in {reg.district} / {reg.mandal}.",
            severity="WARNING",
        )

    log_gov_audit(
        action="PROPERTY_CREATED",
        target_type="PROPERTY",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district} / {reg.mandal} / {reg.village}",
        details={"workflow_status": initial_status, "duplicate_suspect": bool(dup)},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": "Property registration created.", "property": reg.to_dict(include_details=True)}), 201


@gov_bp.patch("/properties/<int:reg_id>")
@gov_require_permission("property.update_own_scope")
def update_property(reg_id: int):
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property registration not found."}), 404
    if not user_can_access_registration(user, reg):
        return jsonify({"error_code": "FORBIDDEN", "error": "Record is outside your assigned jurisdiction."}), 403
    if reg.workflow_status in {"APPROVED_DISTRICT", "REJECTED_DISTRICT"}:
        return (
            jsonify(
                {
                    "error_code": "STATE_CONFLICT",
                    "error": "Approved or rejected records cannot be modified directly. Submit an auditable correction.",
                }
            ),
            409,
        )

    payload = request.get_json(silent=True) or {}
    editable = ["owner_full_name", "guardian_name", "plot_number", "land_area", "land_unit", "land_classification", "document_reference_number", "notes"]
    changed = []
    for field in editable:
        if field in payload and payload[field] is not None:
            new_val = str(payload[field]).strip()
            if getattr(reg, field) != new_val:
                setattr(reg, field, new_val)
                changed.append(field)

    if not changed:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "No editable field changes supplied."}), 400

    db.session.add(
        GovApprovalHistory(
            registration_id=reg.id,
            action="UPDATED",
            from_status=reg.workflow_status,
            to_status=reg.workflow_status,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role.code,
            remarks=f"Updated fields: {', '.join(changed)}",
        )
    )
    log_gov_audit(
        action="PROPERTY_UPDATED",
        target_type="PROPERTY",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district} / {reg.mandal} / {reg.village}",
        details={"changed_fields": changed},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": "Property updated.", "property": reg.to_dict(include_details=True)}), 200


@gov_bp.post("/properties/<int:reg_id>/submit-to-mro")
@gov_require_permission("property.submit_to_mro")
def vro_submit_to_mro(reg_id: int):
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property not found."}), 404
    if not user_can_access_registration(user, reg):
        return jsonify({"error_code": "FORBIDDEN", "error": "Outside your assigned village jurisdiction."}), 403
    if reg.workflow_status not in {"DRAFT_VRO", "ADDITIONAL_INFO_REQUESTED"}:
        return jsonify({"error_code": "STATE_CONFLICT", "error": f"Cannot submit from status '{reg.workflow_status}'."}), 409

    remarks = str((request.get_json(silent=True) or {}).get("remarks") or "Initial VRO field check completed.").strip()
    old_status = reg.workflow_status
    reg.workflow_status = "SUBMITTED_TO_MRO"
    reg.vro_verified_by_id = user.id
    reg.vro_verified_at = gov_utcnow()
    reg.current_remarks = remarks

    db.session.add(
        GovVerificationRecord(
            registration_id=reg.id,
            stage="VRO_VERIFY",
            status="SUBMITTED",
            reviewer_id=user.id,
            reviewer_role=user.role.code,
            remarks=remarks,
        )
    )
    db.session.add(
        GovApprovalHistory(
            registration_id=reg.id,
            action="SUBMITTED_TO_MRO",
            from_status=old_status,
            to_status="SUBMITTED_TO_MRO",
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role.code,
            remarks=remarks,
        )
    )
    _notify_jurisdiction_role(
        "MRO",
        reg,
        "New VRO Submission",
        f"{reg.application_id} ({reg.village}) submitted by {user.username} for mandal verification.",
        severity="INFO",
    )
    log_gov_audit(
        action="VRO_SUBMITTED_TO_MRO",
        target_type="PROPERTY",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district} / {reg.mandal} / {reg.village}",
        details={"remarks": remarks},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": "Submitted to MRO for verification.", "property": reg.to_dict(include_details=True)}), 200


@gov_bp.post("/properties/<int:reg_id>/mro-verify")
@gov_require_permission("property.verify_mro")
def mro_verify_record(reg_id: int):
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property not found."}), 404
    if not user_can_access_registration(user, reg):
        return jsonify({"error_code": "FORBIDDEN", "error": "Outside your assigned mandal jurisdiction."}), 403
    if reg.workflow_status not in {"SUBMITTED_TO_MRO", "ADDITIONAL_INFO_REQUESTED"}:
        return jsonify({"error_code": "STATE_CONFLICT", "error": f"Cannot MRO-verify from status '{reg.workflow_status}'."}), 409

    payload = request.get_json(silent=True) or {}
    decision = str(payload.get("decision") or "VERIFY").strip().upper()
    remarks = str(payload.get("remarks") or "").strip()
    old_status = reg.workflow_status

    if decision == "REQUEST_INFO":
        if not remarks:
            return jsonify({"error_code": "VALIDATION_ERROR", "error": "Remarks are required when requesting additional info."}), 400
        reg.workflow_status = "ADDITIONAL_INFO_REQUESTED"
        reg.current_remarks = remarks
        rec_status = "INFO_REQUESTED"
        action = "MRO_REQUESTED_INFO"
        notify_user(reg.submitted_by_id, "Additional Info Requested", f"{reg.application_id}: {remarks}", "WARNING", reg.id)
    else:
        reg.workflow_status = "MRO_VERIFIED"
        reg.mro_verified_by_id = user.id
        reg.mro_verified_at = gov_utcnow()
        reg.current_remarks = remarks or "Mandal records verified and forwarded to District Collector."
        rec_status = "VERIFIED"
        action = "MRO_VERIFIED"
        _notify_jurisdiction_role(
            "DISTRICT_COLLECTOR",
            reg,
            "Ready for District Review",
            f"{reg.application_id} ({reg.mandal} / {reg.village}) verified by {user.username}.",
            severity="INFO",
        )

    db.session.add(
        GovVerificationRecord(
            registration_id=reg.id,
            stage="MRO_VERIFY",
            status=rec_status,
            reviewer_id=user.id,
            reviewer_role=user.role.code,
            remarks=reg.current_remarks,
        )
    )
    db.session.add(
        GovApprovalHistory(
            registration_id=reg.id,
            action=action,
            from_status=old_status,
            to_status=reg.workflow_status,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role.code,
            remarks=reg.current_remarks,
        )
    )
    log_gov_audit(
        action=action,
        target_type="PROPERTY",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district} / {reg.mandal} / {reg.village}",
        details={"remarks": reg.current_remarks},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": f"Record updated to {reg.workflow_status}.", "property": reg.to_dict(include_details=True)}), 200


@gov_bp.post("/properties/<int:reg_id>/district-decision")
@gov_require_permission("property.review_district")
def district_decision(reg_id: int):
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property not found."}), 404
    if not user_can_access_registration(user, reg):
        log_gov_audit(
            action="CROSS_DISTRICT_DECISION_DENIED",
            target_type="PROPERTY",
            target_id=reg.application_id,
            outcome="DENIED",
            actor=user,
            jurisdiction_scope=f"{reg.state} / {reg.district}",
            commit=True,
        )
        return jsonify({"error_code": "FORBIDDEN", "error": "Outside your assigned district jurisdiction."}), 403
    if reg.workflow_status in {"APPROVED_DISTRICT", "REJECTED_DISTRICT"}:
        return jsonify({"error_code": "STATE_CONFLICT", "error": f"Record already finalized as '{reg.workflow_status}'."}), 409

    payload = request.get_json(silent=True) or {}
    decision = str(payload.get("decision") or "").strip().upper()
    remarks = str(payload.get("remarks") or "").strip()
    reason = str(payload.get("reason") or "").strip()
    old_status = reg.workflow_status
    now = gov_utcnow()

    if decision == "APPROVE":
        if not user.has_permission("property.approve_district"):
            return jsonify({"error_code": "FORBIDDEN", "error": "Lacks approval permission."}), 403

        # Sign approved land record with real FIPS 204 ML-DSA-65 BEFORE mutating workflow status
        # (register_land_record commits the main land_records row internally).
        linked_registry_id = reg.linked_registry_id
        if not linked_registry_id and not reg.is_duplicate_suspect:
            try:
                signed_rec = register_land_record(
                    {
                        "state": reg.state,
                        "district": reg.district,
                        "mandal": reg.mandal,
                        "village": reg.village,
                        "survey_number": reg.survey_number,
                        "subdivision_no": reg.subdivision_no or "",
                        "plot_number": reg.plot_number,
                        "land_area": reg.land_area,
                        "land_unit": reg.land_unit,
                        "land_classification": reg.land_classification,
                        "owner_full_name": reg.owner_full_name,
                        "guardian_name": reg.guardian_name,
                        "document_reference_number": reg.document_reference_number,
                        "registration_date": reg.registration_date,
                        "additional_notes": f"Approved via Gov Workflow ({reg.application_id})",
                    },
                    is_demo_data=reg.is_demo_data,
                )
                linked_registry_id = signed_rec["registry_id"]
            except ValueError:
                # Duplicate parcel already exists in land_records — leave linked_registry_id unset
                pass

        reg = GovPropertyRegistration.query.get(reg_id)
        reg.linked_registry_id = linked_registry_id
        reg.workflow_status = "APPROVED_DISTRICT"
        reg.district_reviewer_id = user.id
        reg.district_reviewed_at = now
        reg.current_remarks = remarks or "Approved by District Collector."
        reg.rejection_reason = None
        action = "DISTRICT_APPROVED"
        rec_status = "APPROVED"

        notify_user(
            reg.submitted_by_id,
            "Registration Approved",
            f"{reg.application_id} approved by {user.username}."
            + (f" Signed Registry ID: {reg.linked_registry_id}" if reg.linked_registry_id else ""),
            severity="SUCCESS",
            registration_id=reg.id,
        )
    elif decision == "REJECT":
        if not user.has_permission("property.reject_district"):
            return jsonify({"error_code": "FORBIDDEN", "error": "Lacks rejection permission."}), 403
        if not reason:
            return jsonify({"error_code": "VALIDATION_ERROR", "error": "Rejection reason is required."}), 400
        reg.workflow_status = "REJECTED_DISTRICT"
        reg.district_reviewer_id = user.id
        reg.district_reviewed_at = now
        reg.current_remarks = remarks or reason
        reg.rejection_reason = reason
        action = "DISTRICT_REJECTED"
        rec_status = "REJECTED"
        notify_user(reg.submitted_by_id, "Registration Rejected", f"{reg.application_id} rejected: {reason}", "DANGER", reg.id)
    elif decision == "REQUEST_INFO":
        if not (remarks or reason):
            return jsonify({"error_code": "VALIDATION_ERROR", "error": "Provide remarks/reason for requesting additional verification."}), 400
        reg.workflow_status = "ADDITIONAL_INFO_REQUESTED"
        reg.district_reviewer_id = user.id
        reg.district_reviewed_at = now
        reg.current_remarks = remarks or reason
        action = "DISTRICT_REQUESTED_INFO"
        rec_status = "INFO_REQUESTED"
        notify_user(reg.submitted_by_id, "District Verification Requested", f"{reg.application_id}: {reg.current_remarks}", "WARNING", reg.id)
    else:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "Decision must be APPROVE, REJECT, or REQUEST_INFO."}), 400

    db.session.add(
        GovVerificationRecord(
            registration_id=reg.id,
            stage="DISTRICT_REVIEW",
            status=rec_status,
            reviewer_id=user.id,
            reviewer_role=user.role.code,
            remarks=reg.current_remarks,
            reason=reason or None,
        )
    )
    db.session.add(
        GovApprovalHistory(
            registration_id=reg.id,
            action=action,
            from_status=old_status,
            to_status=reg.workflow_status,
            actor_id=user.id,
            actor_username=user.username,
            actor_role=user.role.code,
            remarks=reg.current_remarks,
            reason=reason or None,
        )
    )
    log_gov_audit(
        action=action,
        target_type="PROPERTY",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district}",
        details={"remarks": reg.current_remarks, "reason": reason or None, "linked_registry_id": reg.linked_registry_id},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": f"District review saved: {reg.workflow_status}.", "property": reg.to_dict(include_details=True)}), 200


@gov_bp.post("/properties/<int:reg_id>/state-monitor")
@gov_require_permission("property.monitor_state")
def state_monitor_property(reg_id: int):
    """State HQ non-mandatory monitoring & flagging (separate from approval authority)."""
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property not found."}), 404
    if not user_can_access_registration(user, reg):
        return jsonify({"error_code": "FORBIDDEN", "error": "Outside authorized state scope."}), 403

    payload = request.get_json(silent=True) or {}
    flag = str(payload.get("flag") or "MONITORED").strip().upper()
    if flag not in {"NORMAL", "MONITORED", "FLAGGED_DUPLICATE", "FLAGGED_REVIEW"}:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": "Invalid monitoring flag."}), 400
    remarks = str(payload.get("remarks") or "Reviewed by State HQ monitoring.").strip()

    reg.state_monitoring_flag = flag
    db.session.add(
        GovVerificationRecord(
            registration_id=reg.id,
            stage="STATE_MONITOR",
            status="FLAGGED" if flag.startswith("FLAGGED") else "MONITORED",
            reviewer_id=user.id,
            reviewer_role=user.role.code,
            remarks=remarks,
        )
    )
    log_gov_audit(
        action="STATE_MONITORING_UPDATED",
        target_type="PROPERTY",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district}",
        details={"flag": flag, "remarks": remarks},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": f"State monitoring flag updated to {flag}.", "property": reg.to_dict(include_details=True)}), 200


# ─────────────────────────────────────────────────────────────────────────────
# 4. SUPPORTING DOCUMENT UPLOADS & DOWNLOADS (SHA-256 + JURISDICTION GUARD)
# ─────────────────────────────────────────────────────────────────────────────


@gov_bp.post("/properties/<int:reg_id>/documents")
@gov_require_permission("document.upload")
def upload_document(reg_id: int):
    user: GovUser = g.gov_user
    reg = GovPropertyRegistration.query.get(reg_id)
    if not reg:
        return jsonify({"error_code": "NOT_FOUND", "error": "Property not found."}), 404
    if not user_can_access_registration(user, reg):
        return jsonify({"error_code": "FORBIDDEN", "error": "Outside your assigned jurisdiction."}), 403
    if reg.workflow_status == "APPROVED_DISTRICT":
        return jsonify({"error_code": "STATE_CONFLICT", "error": "Cannot attach files to already-approved records."}), 409

    file_obj = request.files.get("file")
    doc_type = str(request.form.get("document_type") or "SUPPORTING_DEED").strip()[:64]
    try:
        orig_name, ctype, raw_bytes, file_sha = sanitize_and_validate_upload(file_obj)
    except ValueError as exc:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": str(exc)}), 400

    ext = Path(orig_name).suffix.lower()
    stored_name = f"{uuid.uuid4().hex}{ext}"
    (get_uploads_dir() / stored_name).write_bytes(raw_bytes)

    doc = GovUploadedDocument(
        registration_id=reg.id,
        original_filename=orig_name,
        stored_filename=stored_name,
        content_type=ctype,
        size_bytes=len(raw_bytes),
        sha256_hash=file_sha,
        document_type=doc_type,
        uploaded_by_id=user.id,
    )
    db.session.add(doc)
    log_gov_audit(
        action="DOCUMENT_UPLOADED",
        target_type="DOCUMENT",
        target_id=reg.application_id,
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=f"{reg.state} / {reg.district} / {reg.mandal} / {reg.village}",
        details={"filename": orig_name, "sha256": file_sha, "size_bytes": len(raw_bytes)},
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": "Supporting document uploaded securely.", "document": doc.to_dict()}), 201


@gov_bp.get("/documents")
@gov_require_permission("document.download")
def list_documents():
    """List supporting documents strictly scoped to caller's jurisdiction."""
    user: GovUser = g.gov_user
    allowed_regs = apply_jurisdiction_filter(GovPropertyRegistration.query, user).all()
    reg_map = {r.id: r for r in allowed_regs}
    if not reg_map:
        return jsonify({"documents": [], "total": 0})
    docs = (
        GovUploadedDocument.query.filter(GovUploadedDocument.registration_id.in_(list(reg_map.keys())))
        .order_by(GovUploadedDocument.id.desc())
        .all()
    )
    items = []
    for doc in docs:
        reg = reg_map.get(doc.registration_id)
        d = doc.to_dict()
        d["application_id"] = reg.application_id if reg else None
        d["owner_full_name"] = reg.owner_full_name if reg else None
        d["location"] = f"{reg.district} / {reg.mandal} / {reg.village}" if reg else None
        d["workflow_status"] = reg.workflow_status if reg else None
        items.append(d)
    return jsonify({"documents": items, "total": len(items)})


@gov_bp.get("/documents/<int:doc_id>/download")
@gov_require_permission("document.download")
def download_document(doc_id: int):
    user: GovUser = g.gov_user
    doc = GovUploadedDocument.query.get(doc_id)
    if not doc:
        return jsonify({"error_code": "NOT_FOUND", "error": "Document not found."}), 404
    if not user_can_access_registration(user, doc.registration):
        return jsonify({"error_code": "FORBIDDEN", "error": "Document outside your jurisdiction."}), 403
    uploads = get_uploads_dir()
    resp = send_from_directory(uploads, doc.stored_filename, as_attachment=True, download_name=doc.original_filename)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


# ─────────────────────────────────────────────────────────────────────────────
# 5. REPORTS, NOTIFICATIONS & AUDIT TRAIL
# ─────────────────────────────────────────────────────────────────────────────


@gov_bp.get("/reports/export")
@gov_require_auth
def export_csv_report():
    user: GovUser = g.gov_user
    if not (user.has_permission("reports.district") or user.has_permission("reports.state")):
        return jsonify({"error_code": "FORBIDDEN", "error": "Only District Collector or State HQ can export reports."}), 403

    items = apply_jurisdiction_filter(GovPropertyRegistration.query, user).order_by(GovPropertyRegistration.district.asc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Application ID",
            "State",
            "District",
            "Mandal",
            "Village",
            "Survey No",
            "Area",
            "Unit",
            "Classification",
            "Owner Name",
            "Workflow Status",
            "Duplicate Suspect",
            "Monitoring Flag",
            "Linked ML-DSA-65 Registry ID",
            "Submitted By",
        ]
    )
    for r in items:
        writer.writerow(
            [
                r.application_id,
                r.state,
                r.district,
                r.mandal,
                r.village,
                r.survey_number,
                r.land_area,
                r.land_unit,
                r.land_classification,
                r.owner_full_name,
                r.workflow_status,
                "YES" if r.is_duplicate_suspect else "NO",
                r.state_monitoring_flag,
                r.linked_registry_id or "",
                r.submitted_by.username if r.submitted_by else "",
            ]
        )

    log_gov_audit(
        action="REPORT_EXPORTED",
        target_type="REPORT",
        outcome="SUCCESS",
        actor=user,
        jurisdiction_scope=format_jurisdiction_label(user),
        details={"row_count": len(items)},
        commit=True,
    )
    jur = user.primary_jurisdiction()
    scope_slug = "statewide" if user.role.code == "STATE_HQ" else ((jur.district if jur else None) or "district").lower()
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="quantumshield-{scope_slug}-report.csv"'},
    )


@gov_bp.get("/notifications")
@gov_require_auth
def list_notifications():
    user: GovUser = g.gov_user
    items = GovNotification.query.filter_by(user_id=user.id).order_by(GovNotification.id.desc()).limit(30).all()
    return jsonify({"notifications": [n.to_dict() for n in items]})


@gov_bp.post("/notifications/<int:notif_id>/read")
@gov_require_auth
def mark_notification_read(notif_id: int):
    user: GovUser = g.gov_user
    notif = GovNotification.query.filter_by(id=notif_id, user_id=user.id).first()
    if not notif:
        return jsonify({"error_code": "NOT_FOUND", "error": "Notification not found."}), 404
    notif.is_read = True
    db.session.commit()
    return jsonify({"notification": notif.to_dict()})


@gov_bp.post("/notifications/read-all")
@gov_require_auth
def mark_all_notifications_read():
    user: GovUser = g.gov_user
    GovNotification.query.filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify({"message": "All notifications marked as read."})


@gov_bp.get("/audit")
@gov_require_permission("audit.view")
def list_gov_audit():
    user: GovUser = g.gov_user
    q = GovAuditLog.query
    if user.role.code == "DISTRICT_COLLECTOR":
        j = user.primary_jurisdiction()
        if j and j.district:
            q = q.filter(
                or_(
                    GovAuditLog.jurisdiction_scope.ilike(f"%{j.district}%"),
                    GovAuditLog.actor_id == user.id,
                )
            )
    logs = q.order_by(GovAuditLog.id.desc()).limit(100).all()
    return jsonify({"events": [l.to_dict() for l in logs]})


# ─────────────────────────────────────────────────────────────────────────────
# 6. USER & JURISDICTION MANAGEMENT (STATE HQ ADMIN ONLY)
# ─────────────────────────────────────────────────────────────────────────────


@gov_bp.get("/admin/roles")
@gov_require_permission("users.manage")
def admin_list_roles():
    ensure_gov_roles_and_permissions()
    roles = GovRole.query.order_by(GovRole.hierarchy_level.asc()).all()
    return jsonify({"roles": [r.to_dict() for r in roles]})


@gov_bp.get("/admin/users")
@gov_require_permission("users.manage")
def admin_list_users():
    users = GovUser.query.order_by(GovUser.id.asc()).all()
    return jsonify({"users": [u.to_dict() for u in users]})


@gov_bp.post("/admin/users")
@gov_require_permission("users.manage", block_judge=True)
def admin_create_user():
    """Create a government officer with a system-generated unique User ID & temp password.

    - Duplicate officer names across villages/mandals/districts ARE supported.
    - Duplicate official email or identity verification reference is BLOCKED (409).
    - Newly created accounts default to PENDING_ACTIVATION until explicitly activated by admin.
    """
    admin: GovUser = g.gov_user
    payload = request.get_json(silent=True) or {}

    full_name = str(payload.get("full_name") or "").strip()
    email = str(payload.get("email") or "").strip().lower()
    role_code = str(payload.get("role") or payload.get("designation") or "").strip().upper()
    identity_ref_raw = str(payload.get("identity_ref") or payload.get("service_id") or "").strip()
    requested_password = str(payload.get("password") or "")
    jur = payload.get("jurisdiction") or {}
    state = str(jur.get("state") or payload.get("state") or "Telangana").strip()
    district = str(jur.get("district") or payload.get("district") or "").strip() or None
    mandal = str(jur.get("mandal") or payload.get("mandal") or "").strip() or None
    village = str(jur.get("village") or payload.get("village") or "").strip() or None
    activate_immediately = bool(payload.get("activate_immediately", False))

    if not full_name or not email or not role_code:
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "Officer full name, official email, and designation/role are required.",
                }
            ),
            400,
        )
    if role_code in {"VRO", "MRO"} and not district:
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "District is required for VRO and MRO accounts to generate their unique User ID.",
                }
            ),
            400,
        )
    if not identity_ref_raw:
        return (
            jsonify(
                {
                    "error_code": "VALIDATION_ERROR",
                    "error": "Officer identity verification reference (e.g., Govt Service / HRMS ID) is required to prevent duplicate accounts.",
                }
            ),
            400,
        )
    try:
        ref_hash, ref_mask = hash_identity_ref(identity_ref_raw)
    except ValueError as exc:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": str(exc)}), 400

    role = GovRole.query.filter_by(code=role_code).first()
    if not role:
        return jsonify({"error_code": "VALIDATION_ERROR", "error": f"Unknown role '{role_code}'."}), 400
    # Prevent privilege escalation above caller's own hierarchy level
    if role.hierarchy_level > admin.role.hierarchy_level:
        return jsonify({"error_code": "FORBIDDEN", "error": "Cannot assign a role higher than your own authority level."}), 403

    # Duplicate identity verification checks (name itself is intentionally NOT unique!)
    if GovUser.query.filter(db.func.lower(GovUser.email) == email).first():
        log_gov_audit(
            action="OFFICER_DUPLICATE_IDENTITY_BLOCKED",
            target_type="USER",
            target_id=email,
            outcome="DENIED",
            actor=admin,
            details={"reason": "duplicate_official_email", "officer_name": full_name},
            commit=True,
        )
        return jsonify({"error_code": "DUPLICATE_OFFICER_EMAIL", "error": "An officer account with this official email already exists."}), 409

    if GovUser.query.filter_by(identity_ref_hash=ref_hash).first():
        log_gov_audit(
            action="OFFICER_DUPLICATE_IDENTITY_BLOCKED",
            target_type="USER",
            target_id=ref_mask,
            outcome="DENIED",
            actor=admin,
            details={"reason": "duplicate_identity_verification_ref", "officer_name": full_name},
            commit=True,
        )
        return (
            jsonify(
                {
                    "error_code": "DUPLICATE_OFFICER_IDENTITY",
                    "error": "An officer account with this verified service/identity reference already exists.",
                }
            ),
            409,
        )

    # Always generate unique Officer User ID on the server (ignore any manual employee_code)
    officer_id = generate_unique_officer_id(role_code, state, district)
    # Secure CSPRNG temporary password generated server-side unless test explicitly supplies one
    temp_password = requested_password if requested_password else generate_temp_password(12)
    if requested_password:
        pw_err = validate_password_strength(requested_password)
        if pw_err:
            return jsonify({"error_code": "WEAK_PASSWORD", "error": pw_err}), 400

    # Never use officer name as login identifier — bind username to system-generated Officer ID
    username = officer_id.lower()
    now = gov_utcnow()
    initial_status = "ACTIVE" if activate_immediately else "PENDING_ACTIVATION"

    user = GovUser(
        username=username,
        full_name=full_name,
        email=email,
        employee_code=officer_id,
        state=state,
        district=district,
        mandal=mandal,
        village=village,
        password_hash=hash_password(temp_password),
        role_id=role.id,
        account_status=initial_status,
        is_active=activate_immediately,
        must_change_password=True,
        identity_ref_hash=ref_hash,
        identity_ref_last4=ref_mask,
        activated_by_id=admin.id if activate_immediately else None,
        activated_at=now if activate_immediately else None,
        created_by_id=admin.id,
        is_demo_account=False,
    )
    db.session.add(user)
    db.session.flush()

    db.session.add(
        GovUserJurisdiction(
            user_id=user.id,
            state=state,
            district=district,
            mandal=mandal,
            village=village,
            assigned_by_id=admin.id,
        )
    )
    log_gov_audit(
        action="OFFICER_ID_GENERATED",
        target_type="USER",
        target_id=officer_id,
        outcome="SUCCESS",
        actor=admin,
        jurisdiction_scope=f"{state} / {district or 'All'} / {mandal or 'All'} / {village or 'All'}",
        details={"role": role_code, "identity_ref_masked": ref_mask},
        commit=False,
    )
    log_gov_audit(
        action="OFFICER_ACCOUNT_CREATED",
        target_type="USER",
        target_id=officer_id,
        outcome="SUCCESS",
        actor=admin,
        jurisdiction_scope=f"{state} / {district or 'All'} / {mandal or 'All'} / {village or 'All'}",
        details={
            "full_name": full_name,
            "role": role_code,
            "account_status": initial_status,
            "must_change_password": True,
        },
        commit=False,
    )
    db.session.commit()
    return (
        jsonify(
            {
                "message": f"Officer account created with unique ID {officer_id} ({initial_status}).",
                "officer_id": officer_id,
                "temporary_password": temp_password,
                "must_change_password": True,
                "notice": "Share this temporary password securely once — it is hashed with Argon2id and never shown again.",
                "user": user.to_dict(),
            }
        ),
        201,
    )


@gov_bp.post("/admin/users/<int:user_id>/activate")
@gov_require_permission("users.manage", block_judge=True)
def admin_activate_user(user_id: int):
    admin: GovUser = g.gov_user
    target = db.session.get(GovUser, user_id)
    if not target:
        return jsonify({"error_code": "NOT_FOUND", "error": "Officer account not found."}), 404
    now = gov_utcnow()
    target.is_active = True
    target.account_status = "ACTIVE"
    target.activated_by_id = admin.id
    target.activated_at = now
    target.failed_login_attempts = 0
    target.locked_until = None
    log_gov_audit(
        action="OFFICER_ACCOUNT_ACTIVATED",
        target_type="USER",
        target_id=target.employee_code,
        outcome="SUCCESS",
        actor=admin,
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": f"Officer {target.employee_code} activated.", "user": target.to_dict()}), 200


@gov_bp.post("/admin/users/<int:user_id>/deactivate")
@gov_require_permission("users.manage", block_judge=True)
def admin_deactivate_user(user_id: int):
    admin: GovUser = g.gov_user
    target = db.session.get(GovUser, user_id)
    if not target:
        return jsonify({"error_code": "NOT_FOUND", "error": "Officer account not found."}), 404
    if target.id == admin.id:
        return jsonify({"error_code": "FORBIDDEN", "error": "Administrators cannot deactivate their own account."}), 403
    target.is_active = False
    target.account_status = "DEACTIVATED"
    GovSession.query.filter_by(user_id=target.id, revoked_at=None).update({"revoked_at": gov_utcnow()})
    log_gov_audit(
        action="OFFICER_ACCOUNT_DEACTIVATED",
        target_type="USER",
        target_id=target.employee_code,
        outcome="SUCCESS",
        actor=admin,
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": f"Officer {target.employee_code} deactivated.", "user": target.to_dict()}), 200


@gov_bp.patch("/admin/users/<int:user_id>")
@gov_require_permission("users.manage", block_judge=True)
def admin_update_user(user_id: int):
    admin: GovUser = g.gov_user
    target = db.session.get(GovUser, user_id)
    if not target:
        return jsonify({"error_code": "NOT_FOUND", "error": "User not found."}), 404

    payload = request.get_json(silent=True) or {}
    if "is_active" in payload:
        if target.id == admin.id and not bool(payload["is_active"]):
            return jsonify({"error_code": "FORBIDDEN", "error": "Administrators cannot deactivate their own account."}), 403
        target.is_active = bool(payload["is_active"])
        if target.is_active:
            target.account_status = "ACTIVE"
            target.activated_by_id = admin.id
            target.activated_at = gov_utcnow()
        else:
            target.account_status = "DEACTIVATED"
            GovSession.query.filter_by(user_id=target.id, revoked_at=None).update({"revoked_at": gov_utcnow()})

    if "role" in payload:
        new_role_code = str(payload["role"]).strip().upper()
        if target.id == admin.id and new_role_code != admin.role.code:
            return jsonify({"error_code": "FORBIDDEN", "error": "Cannot modify your own role assignment."}), 403
        new_role = GovRole.query.filter_by(code=new_role_code).first()
        if not new_role:
            return jsonify({"error_code": "VALIDATION_ERROR", "error": "Invalid role code."}), 400
        if new_role.hierarchy_level > admin.role.hierarchy_level:
            return jsonify({"error_code": "FORBIDDEN", "error": "Cannot assign privilege higher than your own."}), 403
        target.role_id = new_role.id

    if "jurisdiction" in payload and isinstance(payload["jurisdiction"], dict):
        jur = payload["jurisdiction"]
        st = str(jur.get("state") or "Telangana").strip()
        dt = str(jur.get("district") or "").strip() or None
        md = str(jur.get("mandal") or "").strip() or None
        vg = str(jur.get("village") or "").strip() or None
        target.state = st
        target.district = dt
        target.mandal = md
        target.village = vg
        GovUserJurisdiction.query.filter_by(user_id=target.id).delete()
        db.session.add(
            GovUserJurisdiction(
                user_id=target.id,
                state=st,
                district=dt,
                mandal=md,
                village=vg,
                assigned_by_id=admin.id,
            )
        )

    log_gov_audit(
        action="USER_UPDATED",
        target_type="USER",
        target_id=target.employee_code,
        outcome="SUCCESS",
        actor=admin,
        details={
            "account_status": target.account_status,
            "is_active": target.is_active,
            "role": target.role.code if target.role else None,
        },
        commit=False,
    )
    db.session.commit()
    return jsonify({"message": "User updated.", "user": target.to_dict()}), 200


@gov_bp.post("/admin/users/<int:user_id>/reset-password")
@gov_require_permission("users.manage", block_judge=True)
def admin_reset_user_password(user_id: int):
    admin: GovUser = g.gov_user
    target = db.session.get(GovUser, user_id)
    if not target:
        return jsonify({"error_code": "NOT_FOUND", "error": "User not found."}), 404
    payload = request.get_json(silent=True) or {}
    supplied = str(payload.get("new_password") or "")
    new_pw = supplied if supplied else generate_temp_password(12)
    if supplied:
        pw_err = validate_password_strength(supplied)
        if pw_err:
            return jsonify({"error_code": "WEAK_PASSWORD", "error": pw_err}), 400

    target.password_hash = hash_password(new_pw)
    target.must_change_password = True
    target.failed_login_attempts = 0
    target.locked_until = None
    GovSession.query.filter_by(user_id=target.id, revoked_at=None).update({"revoked_at": gov_utcnow()})

    log_gov_audit(
        action="ADMIN_RESET_PASSWORD",
        target_type="USER",
        target_id=target.employee_code,
        outcome="SUCCESS",
        actor=admin,
        details={"temp_password_auto_generated": not bool(supplied)},
        commit=False,
    )
    db.session.commit()
    return (
        jsonify(
            {
                "message": f"Temporary password generated for '{target.employee_code}' and active sessions revoked.",
                "officer_id": target.employee_code,
                "temporary_password": new_pw,
                "must_change_password": True,
            }
        ),
        200,
    )
