"""Lightweight role-based access control (RBAC) for governance demos.

Roles:
- REGISTRAR: Can register land records, create versions, rotate keys, seed demo data.
- AUDITOR:   Can inspect audit trail, create/verify checkpoints, run rewrite simulation.
- CITIZEN:   Read-only public verification, QR checks, and offline proof verification.

By default (`QS_AUTH_ENFORCED=false`), the prototype runs in open evaluation mode
so all hackathon tabs work out of the box without blocking evaluators. When
`QS_AUTH_ENFORCED=true`, protected routes require a valid HMAC-signed role token
issued by `POST /api/auth/session` (via `Authorization: Bearer <token>` or
`X-QS-Role-Token` header).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from functools import wraps

from flask import current_app, g, jsonify, request

VALID_ROLES = {"REGISTRAR", "APPROVER", "AUDITOR", "CITIZEN"}
ROLE_DESCRIPTIONS = {
    "REGISTRAR": "Can register new parcels, initiate ownership transfers, and manage signing keys.",
    "APPROVER": "Can review, approve, or reject pending ownership transfer requests (separation of duties).",
    "AUDITOR": "Can inspect tamper-evident audit logs, create checkpoints, and simulate rewrites.",
    "CITIZEN": "Public read-only access for record lookup, QR verification, and offline proof checks.",
}


def get_actor_label(default: str = "system") -> str:
    """Return authenticated actor label or configured default label for audit logging (SRS NFR-26)."""
    actor = get_current_actor()
    if actor:
        return f"{actor['role']}:{actor['actor']}"
    return default


def issue_role_token(role: str, actor_name: str, ttl_seconds: int = 8 * 3600) -> str:
    """Issue a compact HMAC-SHA256 signed role token."""
    normalized = role.strip().upper()
    if normalized not in VALID_ROLES:
        raise ValueError(f"Unsupported role '{role}'. Must be one of: {', '.join(sorted(VALID_ROLES))}.")

    payload = {
        "role": normalized,
        "actor": (actor_name or normalized.title()).strip()[:80],
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    secret = current_app.config["SECRET_KEY"].encode("utf-8")
    sig = hmac.new(secret, raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_role_token(token: str) -> dict | None:
    """Verify HMAC-SHA256 signature and expiration of a role token."""
    try:
        raw, sig = token.split(".", 1)
        secret = current_app.config["SECRET_KEY"].encode("utf-8")
        expected = hmac.new(secret, raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        if payload.get("role") not in VALID_ROLES:
            return None
        return payload
    except Exception:
        return None


def get_current_actor() -> dict | None:
    auth_header = (request.headers.get("Authorization") or "").strip()
    token = ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif request.headers.get("X-QS-Role-Token"):
        token = request.headers.get("X-QS-Role-Token", "").strip()
    if not token:
        return None
    return verify_role_token(token)


def require_roles(*allowed_roles: str):
    """Decorator enforcing RBAC when `AUTH_ENFORCED=True`."""
    allowed = {r.upper() for r in allowed_roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            actor = get_current_actor()
            g.actor = actor
            if not current_app.config.get("AUTH_ENFORCED", False):
                return fn(*args, **kwargs)
            if not actor:
                return jsonify({"error": "Authentication required. Obtain a role token via POST /api/auth/session."}), 401
            if actor["role"] not in allowed:
                return (
                    jsonify(
                        {
                            "error": f"Forbidden: role '{actor['role']}' lacks permission. Required: {', '.join(sorted(allowed))}."
                        }
                    ),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
