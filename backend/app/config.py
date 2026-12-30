"""Application configuration for QuantumShield Registry backend."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"
KEYS_DIR = INSTANCE_DIR / "keys"


def is_localhost_url(url: str) -> bool:
    """Return True if url is empty or targets a local loopback host."""
    clean = (url or "").strip()
    if not clean:
        return True
    parsed = urlparse(clean if "://" in clean else f"http://{clean}")
    host = (parsed.hostname or "").lower()
    return host in {"", "localhost", "127.0.0.1", "0.0.0.0", "::1"}


def _load_secret_key() -> str:
    env_key = os.environ.get("QS_SECRET_KEY")
    if env_key:
        return env_key
    env_name = os.environ.get("QS_ENV", "prototype-development").lower()
    if env_name in {"production", "prod"}:
        raise RuntimeError("QS_SECRET_KEY must be set when QS_ENV=production.")
    return secrets.token_hex(32)


class Config:
    """Base configuration."""

    APP_NAME = "QuantumShield Registry"
    APP_VERSION = "1.1.0"
    ENVIRONMENT = os.environ.get("QS_ENV", "prototype-development")
    PROTOTYPE_MODE = True

    SECRET_KEY = _load_secret_key()

    INSTANCE_DIR = INSTANCE_DIR
    KEYS_DIR = KEYS_DIR
    KEYSTORE_PATH = Path(
        os.environ.get("QS_KEYSTORE_PATH", str(KEYS_DIR / "mldsa65_keystore.json"))
    )
    KEYSTORE_PASSPHRASE = os.environ.get("QS_KEYSTORE_PASSPHRASE")
    ED25519_KEYSTORE_PATH = Path(
        os.environ.get("QS_ED25519_KEYSTORE_PATH", str(KEYS_DIR / "ed25519_keystore.json"))
    )

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "QS_DATABASE_URI", f"sqlite:///{(INSTANCE_DIR / 'quantumshield.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Base URL embedded inside QR verification codes (MUST be set to public URL in production)
    FRONTEND_BASE_URL = (os.environ.get("QS_FRONTEND_URL") or "").strip().rstrip("/") or "http://localhost:5173"

    # Optional signing mode: "mldsa65" (default FIPS 204) or "hybrid" (Ed25519 + ML-DSA-65)
    DEFAULT_SIGNING_MODE = os.environ.get("QS_SIGNING_MODE", "mldsa65")

    # Auth enforcement on /api/* (unified DB-backed gov_sessions).
    AUTH_ENFORCED = os.environ.get("QS_AUTH_ENFORCED", "true").lower() == "true"

    # Rate limits for unauthenticated public verification endpoints (per IP).
    PUBLIC_VERIFY_RATE_LIMIT = int(os.environ.get("QS_PUBLIC_VERIFY_RATE_LIMIT", "30"))
    PUBLIC_VERIFY_WINDOW_SECONDS = int(os.environ.get("QS_PUBLIC_VERIFY_WINDOW_SECONDS", "60"))
    PUBLIC_QR_UPLOAD_RATE_LIMIT = int(os.environ.get("QS_PUBLIC_QR_UPLOAD_RATE_LIMIT", "15"))

    # SQLite immutability triggers on record_versions and audit_logs (SRS Section 6.7)
    ENABLE_IMMUTABILITY_TRIGGERS = os.environ.get("QS_IMMUTABILITY_TRIGGERS", "true").lower() == "true"

    # Allowed CORS origins for local React/Vite frontend
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.environ.get(
            "QS_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
        ).split(",")
        if origin.strip()
    ]

    # Cryptographic algorithm constants
    HASH_ALGORITHM = "SHA-256"
    SIGNATURE_ALGORITHM = "ML-DSA-65"
    SIGNATURE_STANDARD = "FIPS 204"
    SIGNATURE_CONTEXT = b"QuantumShield-Registry-v1"

    JSON_SORT_KEYS = False
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024  # 6 MB request limit (supports 5 MB supporting document uploads)


class TestConfig(Config):
    """Isolated testing configuration."""

    TESTING = True
    ENVIRONMENT = "automated-testing"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
