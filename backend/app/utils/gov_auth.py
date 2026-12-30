"""Enterprise security helpers for multi-role government auth, RBAC, and jurisdiction checks."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from flask import current_app, g, has_app_context, has_request_context, jsonify, request
from werkzeug.utils import secure_filename

from app.crypto.canonicalize import canonicalize_json, sha256_hex
from app.extensions import db
from app.models.gov_models import (
    GovAuditLog,
    GovNotification,
    GovOfficerIdSequence,
    GovPropertyRegistration,
    GovSession,
    GovUser,
    gov_utcnow,
)

STATE_CODES = {
    "andhra pradesh": "AP",
    "telangana": "TS",
    "karnataka": "KA",
    "tamil nadu": "TN",
    "maharashtra": "MH",
    "kerala": "KL",
    "delhi": "DL",
    "gujarat": "GJ",
    "rajasthan": "RJ",
    "uttar pradesh": "UP",
    "west bengal": "WB",
    "odisha": "OD",
    "punjab": "PB",
    "haryana": "HR",
    "bihar": "BR",
    "madhya pradesh": "MP",
    "assam": "AS",
}

DISTRICT_CODES = {
    "ysr": "YSR",
    "ysr kadapa": "YSR",
    "kadapa": "YSR",
    "hyderabad": "HYD",
    "rangareddy": "RRD",
    "ranga reddy": "RRD",
    "visakhapatnam": "VSP",
    "vijayawada": "VJA",
    "ntr": "NTR",
    "guntur": "GNT",
    "krishna": "KRS",
    "chittoor": "CTR",
    "tirupati": "TPT",
    "anantapur": "ATP",
    "ananthapuramu": "ATP",
    "kurnool": "KNL",
    "nellore": "NLR",
    "prakasam": "PKM",
    "east godavari": "EGD",
    "west godavari": "WGD",
    "warangal": "WGL",
    "nizamabad": "NZB",
    "khammam": "KHM",
    "karimnagar": "KRM",
    "medchal": "MCL",
    "sangareddy": "SRD",
    "nalgonda": "NLG",
    "adilabad": "ADB",
}


def _abbrev_state(state: str | None) -> str:
    clean = (state or "Telangana").strip().lower()
    if clean in STATE_CODES:
        return STATE_CODES[clean]
    letters = re.sub(r"[^A-Za-z]", "", clean).upper()
    return (letters[:2] or "IN").ljust(2, "X")


def _abbrev_district(district: str | None) -> str:
    clean = re.sub(r"\s+", " ", (district or "").strip().lower())
    if clean in DISTRICT_CODES:
        return DISTRICT_CODES[clean]
    letters = re.sub(r"[^A-Za-z]", "", clean).upper()
    return (letters[:3] or "GEN").ljust(3, "X")


def officer_id_prefix(role_code: str, state: str | None, district: str | None) -> str:
    rc = (role_code or "").strip().upper()
    if rc == "STATE_HQ":
        return "STATE-ADMIN"
    if rc == "DISTRICT_COLLECTOR":
        return f"DC-{_abbrev_state(state)}"
    if rc == "MRO":
        return f"MRO-{_abbrev_district(district)}"
    return f"VRO-{_abbrev_district(district)}"


def generate_unique_officer_id(role_code: str, state: str | None, district: str | None) -> str:
    """Atomically allocate the next unique User ID for a designation and jurisdiction."""
    prefix = officer_id_prefix(role_code, state, district)
    seq = GovOfficerIdSequence.query.filter_by(prefix=prefix).first()
    if not seq:
        seq = GovOfficerIdSequence(prefix=prefix, last_number=0)
        db.session.add(seq)
        db.session.flush()

    while True:
        seq.last_number += 1
        candidate = f"{prefix}-{seq.last_number:04d}"
        exists = GovUser.query.filter(db.func.upper(GovUser.employee_code) == candidate.upper()).first()
        if not exists:
            seq.updated_at = gov_utcnow()
            db.session.flush()
            return candidate


def generate_temp_password(length: int = 12) -> str:
    """Generate a CSPRNG temporary password satisfying complexity requirements."""
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    lower = "abcdefghijkmnopqrstuvwxyz"
    digits = "23456789"
    specials = "@#$%&*!"
    chars = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(specials),
    ]
    alphabet = upper + lower + digits + specials
    for _ in range(max(8, length) - 4):
        chars.append(secrets.choice(alphabet))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def hash_identity_ref(raw_ref: str) -> tuple[str, str]:
    """Normalize and SHA-256 hash an officer identity verification reference (never stored raw)."""
    norm = re.sub(r"[^A-Za-z0-9]", "", raw_ref or "").upper()
    if len(norm) < 4:
        raise ValueError("Identity verification reference must contain at least 4 alphanumeric characters.")
    masked = f"****{norm[-4:]}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest(), masked

# Argon2id (OWASP recommended password hashing)
_password_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
_test_password_hasher = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)


def _active_hasher() -> PasswordHasher:
    if has_app_context() and current_app.config.get("TESTING"):
        return _test_password_hasher
    return _password_hasher

SESSION_COOKIE_NAME = "qs_gov_session"
SESSION_TTL_HOURS = int(os.environ.get("QS_GOV_SESSION_HOURS", "8"))
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
RATE_LIMIT_WINDOW_SECONDS = 300
RATE_LIMIT_MAX_ATTEMPTS = 12

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".txt"}
ALLOWED_UPLOAD_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "text/plain",
}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

# In-memory sliding-window IP rate limiter (thread-safe)
_rate_lock = threading.Lock()
_login_attempts_by_ip: dict[str, list[float]] = {}
_public_rate_buckets: dict[tuple[str, str], list[float]] = {}

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def hash_password(plain: str) -> str:
    return _active_hasher().hash(plain)


def verify_password(password_hash: str, plain: str) -> bool:
    try:
        return _active_hasher().verify(password_hash, plain)
    except (VerifyMismatchError, InvalidHashError, Exception):
        return False


def validate_password_strength(password: str) -> str | None:
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must include at least one digit."
    if not re.search(r"[^A-Za-z0-9]", password):
        return "Password must include at least one special character."
    return None


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def client_ip() -> str:
    if not has_request_context():
        return "system"
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.remote_addr or "127.0.0.1")[:64]


def check_login_rate_limit(ip: str | None = None) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    if current_app.config.get("GOV_DISABLE_IP_RATE_LIMIT"):
        return True, 0
    key = ip or client_ip()
    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    with _rate_lock:
        recent = [t for t in _login_attempts_by_ip.get(key, []) if t >= cutoff]
        if len(recent) >= RATE_LIMIT_MAX_ATTEMPTS:
            retry_after = max(1, int(RATE_LIMIT_WINDOW_SECONDS - (now - recent[0])))
            _login_attempts_by_ip[key] = recent
            return False, retry_after
        recent.append(now)
        _login_attempts_by_ip[key] = recent
        return True, 0


def check_public_rate_limit(scope: str, max_attempts: int, window_seconds: int, ip: str | None = None) -> tuple[bool, int]:
    """Per-(scope, IP) sliding-window rate limiter for public verification endpoints."""
    if current_app.config.get("DISABLE_PUBLIC_RATE_LIMIT"):
        return True, 0
    key = (scope, ip or client_ip())
    now = time.time()
    cutoff = now - window_seconds
    with _rate_lock:
        recent = [t for t in _public_rate_buckets.get(key, []) if t >= cutoff]
        if len(recent) >= max_attempts:
            retry_after = max(1, int(window_seconds - (now - recent[0])))
            _public_rate_buckets[key] = recent
            return False, retry_after
        recent.append(now)
        _public_rate_buckets[key] = recent
        return True, 0


def reset_ip_rate_limit(ip: str | None = None) -> None:
    key = ip or client_ip()
    with _rate_lock:
        _login_attempts_by_ip.pop(key, None)


def clear_all_rate_limits() -> None:
    with _rate_lock:
        _login_attempts_by_ip.clear()
        _public_rate_buckets.clear()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def create_server_session(user: GovUser) -> tuple[str, GovSession]:
    """Create a DB-backed server session and return (raw_token, GovSession)."""
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    now = gov_utcnow()
    expires = now + timedelta(hours=SESSION_TTL_HOURS)

    sess = GovSession(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        csrf_token=csrf_token,
        ip_address=client_ip(),
        user_agent=(request.headers.get("User-Agent") or "")[:255],
        created_at=now,
        expires_at=expires,
        last_seen_at=now,
    )
    db.session.add(sess)
    db.session.commit()
    return raw_token, sess


def attach_session_cookie(response, raw_token: str, expires_at: datetime):
    is_secure = (
        request.is_secure
        or request.headers.get("X-Forwarded-Proto", "").lower() == "https"
        or os.environ.get("QS_COOKIE_SECURE", "false").lower() == "true"
    )
    response.set_cookie(
        SESSION_COOKIE_NAME,
        raw_token,
        httponly=True,
        secure=is_secure,
        samesite="Lax",
        expires=expires_at,
        path="/",
    )
    return response


def clear_session_cookie(response):
    response.set_cookie(SESSION_COOKIE_NAME, "", httponly=True, samesite="Lax", expires=0, path="/")
    return response


def _extract_raw_session_token() -> tuple[str | None, str | None]:
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok.strip(), "cookie"
    hdr_tok = request.headers.get("X-Gov-Session")
    if hdr_tok:
        return hdr_tok.strip(), "header"
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip(), "header"
    return None, None


def enforce_csrf_if_cookie_auth(sess: GovSession, user: GovUser | None = None):
    """Validate X-CSRF-Token on all cookie-authenticated mutating requests."""
    if request.method.upper() not in MUTATING_METHODS:
        return None
    if getattr(g, "gov_auth_source", None) != "cookie":
        return None
    provided = (request.headers.get("X-CSRF-Token") or "").strip()
    expected = sess.csrf_token or ""
    if not provided or not expected or not hmac.compare_digest(provided, expected):
        log_gov_audit(
            action="CSRF_VALIDATION_FAILED",
            target_type="ENDPOINT",
            target_id=request.path,
            outcome="DENIED",
            actor=user,
            details={"method": request.method.upper()},
            commit=True,
        )
        return (
            jsonify(
                {
                    "error_code": "CSRF_INVALID",
                    "error": "Missing or invalid X-CSRF-Token header for cookie-authenticated request.",
                }
            ),
            403,
        )
    return None


def resolve_authenticated_session() -> tuple[GovSession | None, GovUser | None]:
    if not has_request_context():
        return None, None
    raw_token, auth_source = _extract_raw_session_token()
    g.gov_auth_source = None
    if not raw_token:
        return None, None
    tok_hash = hash_token(raw_token)
    sess = GovSession.query.filter_by(token_hash=tok_hash).first()
    if not sess or sess.revoked_at is not None:
        return None, None
    now = gov_utcnow()
    if _as_utc(sess.expires_at) <= now:
        sess.revoked_at = now
        db.session.commit()
        return None, None
    user = sess.user
    if not user or not user.is_active or user.account_status != "ACTIVE":
        sess.revoked_at = now
        db.session.commit()
        return None, None
    sess.last_seen_at = now
    db.session.commit()
    g.gov_auth_source = auth_source
    return sess, user


def log_gov_audit(
    action: str,
    target_type: str = "SYSTEM",
    target_id: str | None = None,
    outcome: str = "SUCCESS",
    actor: GovUser | None = None,
    actor_username: str | None = None,
    actor_role: str | None = None,
    jurisdiction_scope: str | None = None,
    details: dict | None = None,
    commit: bool = False,
) -> GovAuditLog:
    """Append a hash-linked entry to gov_audit_logs."""
    last = GovAuditLog.query.order_by(GovAuditLog.id.desc()).first()
    prev_hash = last.current_event_hash if last else ("0" * 64)
    now = gov_utcnow()
    event_id = f"GAUD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:10].upper()}"
    uname = actor.username if actor else (actor_username or "anonymous")
    rcode = actor.role.code if (actor and actor.role) else (actor_role or "UNAUTHENTICATED")
    details_canonical = canonicalize_json(details or {})
    digest_input = canonicalize_json(
        {
            "event_id": event_id,
            "actor_username": uname,
            "actor_role": rcode,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "outcome": outcome,
            "previous_event_hash": prev_hash,
            "timestamp": now.isoformat(),
            "details": details or {},
        }
    )
    entry = GovAuditLog(
        event_id=event_id,
        actor_id=actor.id if actor else None,
        actor_username=uname,
        actor_role=rcode,
        action=action,
        target_type=target_type,
        target_id=target_id,
        jurisdiction_scope=jurisdiction_scope,
        outcome=outcome,
        ip_address=client_ip(),
        details_json=details_canonical,
        previous_event_hash=prev_hash,
        current_event_hash=sha256_hex(digest_input),
        created_at=now,
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry


def notify_user(
    user_id: int,
    title: str,
    message: str,
    severity: str = "INFO",
    registration_id: int | None = None,
) -> None:
    db.session.add(
        GovNotification(
            user_id=user_id,
            registration_id=registration_id,
            title=title[:140],
            message=message,
            severity=severity,
        )
    )


def format_jurisdiction_label(user: GovUser) -> str:
    j = user.primary_jurisdiction()
    if not j:
        return "Unassigned"
    parts = [p for p in [j.state, j.district, j.mandal, j.village] if p]
    return " / ".join(parts)


def user_can_access_registration(user: GovUser, reg: GovPropertyRegistration) -> bool:
    """Strict backend jurisdiction scoping for all 4 government roles."""
    role = user.role.code if user.role else ""
    if not user.jurisdictions:
        return False

    for j in user.jurisdictions:
        if j.state and j.state.casefold() != (reg.state or "").casefold():
            continue
        if role == "STATE_HQ":
            # Authorized state scope (if district list empty, covers whole state)
            if not j.district or j.district.casefold() == (reg.district or "").casefold():
                return True
        elif role == "DISTRICT_COLLECTOR":
            if j.district and j.district.casefold() == (reg.district or "").casefold():
                return True
        elif role == "MRO":
            if (
                j.district
                and j.mandal
                and j.district.casefold() == (reg.district or "").casefold()
                and j.mandal.casefold() == (reg.mandal or "").casefold()
            ):
                return True
        elif role == "VRO":
            if (
                j.district
                and j.mandal
                and j.village
                and j.district.casefold() == (reg.district or "").casefold()
                and j.mandal.casefold() == (reg.mandal or "").casefold()
                and j.village.casefold() == (reg.village or "").casefold()
            ):
                return True
    return False


def apply_jurisdiction_filter(query, user: GovUser):
    """Apply SQL WHERE filters matching the user's strict jurisdiction scope."""
    role = user.role.code if user.role else ""
    if not user.jurisdictions:
        return query.filter(GovPropertyRegistration.id == -1)

    clauses = []
    for j in user.jurisdictions:
        parts = [db.func.lower(GovPropertyRegistration.state) == (j.state or "").lower()]
        if role == "STATE_HQ":
            if j.district:
                parts.append(db.func.lower(GovPropertyRegistration.district) == j.district.lower())
        elif role == "DISTRICT_COLLECTOR":
            if not j.district:
                continue
            parts.append(db.func.lower(GovPropertyRegistration.district) == j.district.lower())
        elif role == "MRO":
            if not (j.district and j.mandal):
                continue
            parts.append(db.func.lower(GovPropertyRegistration.district) == j.district.lower())
            parts.append(db.func.lower(GovPropertyRegistration.mandal) == j.mandal.lower())
        elif role == "VRO":
            if not (j.district and j.mandal and j.village):
                continue
            parts.append(db.func.lower(GovPropertyRegistration.district) == j.district.lower())
            parts.append(db.func.lower(GovPropertyRegistration.mandal) == j.mandal.lower())
            parts.append(db.func.lower(GovPropertyRegistration.village) == j.village.lower())
        else:
            continue
        clauses.append(db.and_(*parts))

    if not clauses:
        return query.filter(GovPropertyRegistration.id == -1)
    return query.filter(db.or_(*clauses))


def gov_require_auth(fn=None, *, allow_password_change_pending: bool = False):
    """Always require a valid active DB-backed session (never bypassed).

    When `user.must_change_password` is True, blocks all protected endpoints
    except auth endpoints explicitly opting in via allow_password_change_pending=True.
    """

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            sess, user = resolve_authenticated_session()
            if not sess or not user:
                return (
                    jsonify(
                        {
                            "error_code": "AUTH_REQUIRED",
                            "error": "Authentication required. Please sign in to the government portal.",
                        }
                    ),
                    401,
                )
            if user.must_change_password and not allow_password_change_pending:
                log_gov_audit(
                    action="PASSWORD_CHANGE_FORCED_BLOCK",
                    target_type="ENDPOINT",
                    target_id=request.path,
                    outcome="DENIED",
                    actor=user,
                    jurisdiction_scope=format_jurisdiction_label(user),
                    commit=True,
                )
                return (
                    jsonify(
                        {
                            "error_code": "PASSWORD_CHANGE_REQUIRED",
                            "error": "You must change your temporary password before accessing the portal.",
                        }
                    ),
                    403,
                )
            csrf_err = enforce_csrf_if_cookie_auth(sess, user)
            if csrf_err is not None:
                return csrf_err
            g.gov_session = sess
            g.gov_user = user
            return func(*args, **kwargs)

        return wrapper

    if fn is not None:
        return decorator(fn)
    return decorator


def gov_require_permission(*permissions: str, block_judge: bool = False):
    """Require authentication AND at least all listed permissions (optionally blocking judge accounts)."""

    def decorator(fn):
        @wraps(fn)
        @gov_require_auth
        def wrapper(*args, **kwargs):
            user: GovUser = g.gov_user
            missing = [p for p in permissions if not user.has_permission(p)]
            if missing:
                log_gov_audit(
                    action="UNAUTHORIZED_ACCESS_ATTEMPT",
                    target_type="ENDPOINT",
                    target_id=request.path,
                    outcome="DENIED",
                    actor=user,
                    jurisdiction_scope=format_jurisdiction_label(user),
                    details={"missing_permissions": missing, "method": request.method},
                    commit=True,
                )
                return (
                    jsonify(
                        {
                            "error_code": "FORBIDDEN",
                            "error": f"Access denied. Role '{user.role.code}' lacks required permission(s): {', '.join(missing)}.",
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
                    details={"reason": "judge_account_admin_mutation_blocked", "method": request.method},
                    commit=True,
                )
                return (
                    jsonify(
                        {
                            "error_code": "JUDGE_ACTION_FORBIDDEN",
                            "error": "Judge demo accounts cannot create, edit, enable, disable, or reset user accounts.",
                        }
                    ),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def gov_require_roles(*role_codes: str):
    allowed = {r.upper() for r in role_codes}

    def decorator(fn):
        @wraps(fn)
        @gov_require_auth
        def wrapper(*args, **kwargs):
            user: GovUser = g.gov_user
            if user.role.code not in allowed:
                log_gov_audit(
                    action="UNAUTHORIZED_ROLE_ATTEMPT",
                    target_type="ENDPOINT",
                    target_id=request.path,
                    outcome="DENIED",
                    actor=user,
                    jurisdiction_scope=format_jurisdiction_label(user),
                    details={"allowed_roles": sorted(allowed), "actual_role": user.role.code},
                    commit=True,
                )
                return (
                    jsonify(
                        {
                            "error_code": "FORBIDDEN",
                            "error": f"Access denied for role '{user.role.code}'.",
                        }
                    ),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def get_uploads_dir() -> Path:
    uploads_dir = Path(current_app.config["INSTANCE_DIR"]) / "gov_uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    return uploads_dir


def sanitize_and_validate_upload(file_storage) -> tuple[str, str, bytes, str]:
    """Validate uploaded supporting document; returns (original_name, content_type, data, sha256)."""
    if not file_storage or not file_storage.filename:
        raise ValueError("Select a file to upload.")
    safe_name = secure_filename(file_storage.filename)
    if not safe_name:
        raise ValueError("Invalid filename.")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}.")
    ctype = (file_storage.mimetype or "").lower()
    if ctype and ctype not in ALLOWED_UPLOAD_MIME_TYPES and ctype != "application/octet-stream":
        raise ValueError(f"Unsupported content type '{ctype}'.")
    raw = file_storage.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds the 5 MB upload limit.")
    inferred_ctype = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".txt": "text/plain",
    }[ext]
    return safe_name, inferred_ctype, raw, sha256_hex(raw)
