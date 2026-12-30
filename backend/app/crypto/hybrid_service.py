"""Classical Ed25519 helper for optional Hybrid (Ed25519 + ML-DSA-65) signing mode.

In enterprise and government post-quantum migrations, hybrid signatures pair a
widely vetted classical algorithm (Ed25519) with a standardized post-quantum
algorithm (FIPS 204 ML-DSA-65). Both signatures must verify for a hybrid record
to be accepted.

Private seeds are encrypted at rest with AES-256-GCM + scrypt and are never
stored in SQLite or exposed via any HTTP API.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.crypto.canonicalize import sha256_hex
from app.crypto.key_store import (
    _decode_env_seed_b64,
    _derive_aes_key,
    _load_or_create_master_passphrase,
)

CLASSICAL_ALGORITHM_NAME = "Ed25519"
EXPECTED_ED25519_PUB_BYTES = 32
EXPECTED_ED25519_SIG_BYTES = 64


def verify_ed25519_signature(public_key_bytes: bytes, signature_bytes: bytes, message: bytes) -> bool:
    """Verify an Ed25519 signature; returns False on any mismatch or malformed input."""
    if len(public_key_bytes) != EXPECTED_ED25519_PUB_BYTES:
        return False
    if len(signature_bytes) != EXPECTED_ED25519_SIG_BYTES:
        return False
    try:
        pk = ed25519.Ed25519PublicKey.from_public_bytes(public_key_bytes)
        pk.verify(signature_bytes, message)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


class LocalEd25519KeyStore:
    """Manages classical Ed25519 companion key from env secret or encrypted local keystore."""

    def __init__(self, keystore_path: Path, passphrase: str | None = None, env_seed_b64: str | None = None):
        self.keystore_path = Path(keystore_path)
        self.keys_dir = self.keystore_path.parent
        self.env_passphrase = passphrase
        self.env_seed_b64 = (env_seed_b64 or "").strip() or None
        self._cached_seed: bytes | None = None
        self._cached_pub_bytes: bytes | None = None
        self._cached_key_id: str | None = None
        self._storage_mode: str = "local_encrypted_dev_keystore (AES-256-GCM + scrypt)"

    def ensure_initialized(self) -> tuple[str, bytes, str]:
        """Return (key_id, public_key_bytes, fingerprint_sha256)."""
        if self._cached_seed and self._cached_pub_bytes and self._cached_key_id:
            return self._cached_key_id, self._cached_pub_bytes, sha256_hex(self._cached_pub_bytes)

        if self.env_seed_b64:
            seed = _decode_env_seed_b64(self.env_seed_b64, "QS_ED25519_SEED_B64", expected_len=32)
            sk = ed25519.Ed25519PrivateKey.from_private_bytes(seed)
            pub_bytes = sk.public_key().public_bytes_raw()
            fingerprint = sha256_hex(pub_bytes)
            key_id = f"QS-ED25519-{fingerprint[:12].upper()}"
            self._cached_seed = seed
            self._cached_pub_bytes = pub_bytes
            self._cached_key_id = key_id
            self._storage_mode = "environment_secret (QS_ED25519_SEED_B64)"
            return key_id, pub_bytes, fingerprint

        passphrase, _ = _load_or_create_master_passphrase(self.keys_dir, self.env_passphrase)
        self._storage_mode = "local_encrypted_dev_keystore (AES-256-GCM + scrypt)"

        if self.keystore_path.exists():
            data = json.loads(self.keystore_path.read_text(encoding="utf-8"))
            salt = base64.b64decode(data["kdf_salt_b64"])
            nonce = base64.b64decode(data["aes_gcm_nonce_b64"])
            ciphertext = base64.b64decode(data["encrypted_seed_b64"])
            key_id = data["key_id"]
            aad = f"{key_id}|{CLASSICAL_ALGORITHM_NAME}|HYBRID".encode("utf-8")

            aes_key = _derive_aes_key(passphrase, salt)
            seed = AESGCM(aes_key).decrypt(nonce, ciphertext, aad)
            sk = ed25519.Ed25519PrivateKey.from_private_bytes(seed)
            pub_bytes = sk.public_key().public_bytes_raw()

            self._cached_seed = seed
            self._cached_pub_bytes = pub_bytes
            self._cached_key_id = key_id
            return key_id, pub_bytes, sha256_hex(pub_bytes)

        sk = ed25519.Ed25519PrivateKey.generate()
        seed = sk.private_bytes_raw()
        pub_bytes = sk.public_key().public_bytes_raw()
        fingerprint = sha256_hex(pub_bytes)
        key_id = f"QS-ED25519-{fingerprint[:12].upper()}"

        salt = secrets.token_bytes(16)
        nonce = secrets.token_bytes(12)
        aad = f"{key_id}|{CLASSICAL_ALGORITHM_NAME}|HYBRID".encode("utf-8")
        aes_key = _derive_aes_key(passphrase, salt)
        ciphertext = AESGCM(aes_key).encrypt(nonce, seed, aad)

        envelope = {
            "version": 1,
            "key_id": key_id,
            "algorithm": CLASSICAL_ALGORITHM_NAME,
            "purpose": "HYBRID_COMPANION_SIGNING",
            "public_key_fingerprint_sha256": fingerprint,
            "cipher": "AES-256-GCM",
            "kdf": "scrypt(n=16384,r=8,p=1)",
            "kdf_salt_b64": base64.b64encode(salt).decode("ascii"),
            "aes_gcm_nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "encrypted_seed_b64": base64.b64encode(ciphertext).decode("ascii"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "warning": "Local development companion keystore only. Never expose private material.",
        }

        self.keys_dir.mkdir(parents=True, exist_ok=True)
        self.keystore_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
        try:
            os.chmod(self.keystore_path, 0o600)
        except OSError:
            pass

        self._cached_seed = seed
        self._cached_pub_bytes = pub_bytes
        self._cached_key_id = key_id
        return key_id, pub_bytes, fingerprint

    def sign(self, message: bytes) -> tuple[str, bytes, bytes]:
        """Sign message bytes with Ed25519. Returns (key_id, pub_bytes, sig_bytes)."""
        key_id, pub_bytes, _ = self.ensure_initialized()
        assert self._cached_seed is not None
        sk = ed25519.Ed25519PrivateKey.from_private_bytes(self._cached_seed)
        return key_id, pub_bytes, sk.sign(message)

    def get_public_metadata(self) -> dict:
        key_id, pub_bytes, fingerprint = self.ensure_initialized()
        return {
            "key_id": key_id,
            "algorithm": CLASSICAL_ALGORITHM_NAME,
            "fingerprint_sha256": fingerprint,
            "key_size_bytes": len(pub_bytes),
            "storage_mode": self._storage_mode,
            "stored_in_sqlite": False,
            "stored_in_database": False,
        }
