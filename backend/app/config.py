"""Application configuration for QuantumShield Registry backend."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"
KEYS_DIR = INSTANCE_DIR / "keys"


class Config:
    """Base configuration."""

    APP_NAME = "QuantumShield Registry"
    APP_VERSION = "1.0.0"
    ENVIRONMENT = os.environ.get("QS_ENV", "prototype-development")
    PROTOTYPE_MODE = True

    SECRET_KEY = os.environ.get("QS_SECRET_KEY", "dev-only-change-in-production")

    INSTANCE_DIR = INSTANCE_DIR
    KEYS_DIR = KEYS_DIR
    KEYSTORE_PATH = Path(
        os.environ.get("QS_KEYSTORE_PATH", str(KEYS_DIR / "mldsa65_keystore.json"))
    )
    KEYSTORE_PASSPHRASE = os.environ.get("QS_KEYSTORE_PASSPHRASE")

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "QS_DATABASE_URI", f"sqlite:///{(INSTANCE_DIR / 'quantumshield.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Base URL embedded inside QR verification codes
    FRONTEND_BASE_URL = os.environ.get("QS_FRONTEND_URL", "http://localhost:5173")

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
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # 2 MB request limit


class TestConfig(Config):
    """Isolated testing configuration."""

    TESTING = True
    ENVIRONMENT = "automated-testing"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
