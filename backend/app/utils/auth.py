"""Unified DB-backed authentication, RBAC, CSRF, and judge-account guards for /api/*.

All non-public `/api/*` endpoints authenticate against `gov_sessions` (Argon2id +
HttpOnly cookie or explicit bearer/session header). Unauthenticated role-token
minting via `POST /api/auth/session` is disabled.

Role matrix on `/api/*`:
- VRO:                Register records, create versions, request ownership transfers (+ read).
- MRO:                Approve or reject pending ownership transfers (+ read).
- DISTRICT_COLLECTOR: Read-only monitoring across `/api/*`.
- STATE_HQ:           Read-only monitoring + exclusive key rotate/revoke, demo data seeding,
                      audit checkpoint creation, and in-memory rewrite simulation.
                      (Judge `STATE_HQ` accounts are blocked from both key rotation and revocation.)
"""

from __future__ import annotations

from functools import wraps

from flask import g, has_request_context, jsonify, request

from app.utils.gov_auth import (
    enforce_csrf_if_cookie_auth,
    format_jurisdiction_label,
    log_gov_audit,
    resolve_authenticated_session,
)

VALID_ROLES = {"VRO", "MRO", "DISTRICT_COLLECTOR", "STATE_HQ"}
ROLE_DESCRIPTIONS = {
    "VRO": "Registers synthetic land records, creates new versions, and requests ownership transfers.",
    "MRO": "Approves or rejects pending ownership transfer requests (separation of duties).",
    "DISTRICT_COLLECTOR": "Read-only monitoring on registry console (district approval workflow remains in /api/gov/*).",
    "STATE_HQ": "Monitoring plus exclusive key lifecycle, checkpoint creation, sample seeding, and rewrite simulation.",
}


def get_current_actor() -> dict | None:
    """Return authenticated officer actor dict from `gov_sessions`, or None."""
    if not has_request_context():
        return None
    user = getattr(g, "gov_user", None)
    if user is None:
        sess, user = resolve_authenticated_session()
        if sess and user:
            g.gov_session = sess
            g.gov_user = user
    if not user or not user.role:
        return None
    return {
        "role": user.role.code,
        "actor": user.username,
        "officer_id": user.employee_code,
        "is_judge_account": bool(user.is_judge_account),
    }


def get_actor_label(default: str = "system") -> str:
    """Return authenticated actor label or configured default label for audit logging."""
    actor = get_current_actor()
    if actor:
        return f"{actor['role']}:{actor['actor']}"
    return default


def issue_role_token(role: str, actor_name: str, ttl_seconds: int = 8 * 3600) -> str:
    """Disabled: direct self-issued role tokens are no longer allowed."""
    raise PermissionError("Direct role-token minting is disabled. Authenticate via POST /api/gov/auth/login.")


def verify_role_token(token: str) -> dict | None:
    """Deprecated compatibility stub; always returns None."""
    return None


def require_roles(*allowed_roles: str, block_judge: bool = False):
    """Always enforce DB-backed `gov_sessions` auth, CSRF (if cookie), role checks, and judge blocks."""
    allowed = {r.upper() for r in allowed_roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            sess, user = resolve_authenticated_session()
            if not sess or not user:
                return (
                    jsonify(
                        {
                            "error_code": "AUTH_REQUIRED",
                            "error": "Authentication required. Please sign in via /login.",
                        }
                    ),
                    401,
                )
            if user.must_change_password:
                return (
                    jsonify(
                        {
                            "error_code": "PASSWORD_CHANGE_REQUIRED",
                            "error": "You must change your temporary password before accessing the API.",
                        }
                    ),
                    403,
                )
            csrf_err = enforce_csrf_if_cookie_auth(sess, user)
            if csrf_err is not None:
                return csrf_err

            role_code = user.role.code if user.role else ""
            if allowed and role_code not in allowed:
                log_gov_audit(
                    action="UNAUTHORIZED_ACCESS_ATTEMPT",
                    target_type="ENDPOINT",
                    target_id=request.path,
                    outcome="DENIED",
                    actor=user,
                    jurisdiction_scope=format_jurisdiction_label(user),
                    details={"allowed_roles": sorted(allowed), "actual_role": role_code},
                    commit=True,
                )
                return (
                    jsonify(
                        {
                            "error_code": "FORBIDDEN",
                            "error": f"Forbidden: role '{role_code}' lacks permission. Required: {', '.join(sorted(allowed))}.",
                        }
                    ),
                    403,
                )

            if block_judge and bool(user.is_judge_account):
                log_gov_audit(
                    action="JUDGE_ACTION_BLOCKED",
                    target_type="ENDPOINT",
                    target_id=request.path,
                    outcome="DENIED",
                    actor=user,
                    jurisdiction_scope=format_jurisdiction_label(user),
                    details={"reason": "judge_account_restricted"},
                    commit=True,
                )
                return (
                    jsonify(
                        {
                            "error_code": "JUDGE_ACTION_FORBIDDEN",
                            "error": "Judge demo accounts are not permitted to rotate or revoke signing keys.",
                        }
                    ),
                    403,
                )

            g.gov_session = sess
            g.gov_user = user
            g.actor = {
                "role": role_code,
                "actor": user.username,
                "officer_id": user.employee_code,
                "is_judge_account": bool(user.is_judge_account),
            }
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_auth(fn):
    """Require any active authenticated `gov_sessions` user (+ CSRF on cookie mutations)."""
    return require_roles()(fn)
