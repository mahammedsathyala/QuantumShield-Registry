"""Local development encrypted keystore for ML-DSA-65 signing keys.

PROTOTYPE KEY STORAGE NOTICE:
- Private signing seeds are NEVER stored in the SQLite database.
- Private signing seeds are NEVER serialized or returned in any HTTP API response.
- In this prototype, the 32-byte ML-DSA-65 seed is encrypted at rest using
  AES-256-GCM with a key derived via scrypt (n=2^14, r=8, p=1) from either:
    1. Environment variable `QS_KEYSTORE_PASSPHRASE` (recommended for demos), OR
    2. A local dev-only key file `backend/instance/keys/.dev_master_key`
       (auto-created on first run, git-ignored).
- Production deployments MUST replace this file-based keystore with a FIPS 140-3
  validated Hardware Security Module (HSM) or cloud KMS supporting ML-DSA-65.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from app.crypto.mldsa_service import (
    ALGORITHM_NAME,
    STANDARD_NAME,
    MLDSAKeyPairInfo,
    generate_keypair,
    public_info_from_seed,
    sign_message,
)


def _derive_aes_key(passphrase: bytes, salt: bytes) -> bytes:
    """Derive a 256-bit AES key from passphrase + salt using scrypt."""
    kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
    return kdf.derive(passphrase)


def _load_or_create_master_passphrase(keys_dir: Path, env_passphrase: str | None) -> tuple[bytes, str]:
    """Return (passphrase_bytes, source_description)."""
    if env_passphrase:
        return env_passphrase.encode("utf-8"), "environment_variable:QS_KEYSTORE_PASSPHRASE"

    keys_dir.mkdir(parents=True, exist_ok=True)
    master_file = keys_dir / ".dev_master_key"
    if master_file.exists():
        secret_hex = master_file.read_text(encoding="utf-8").strip()
        return bytes.fromhex(secret_hex), "local_dev_master_key_file"

    secret_bytes = secrets.token_bytes(32)
    master_file.write_text(secret_bytes.hex(), encoding="utf-8")
    try:
        os.chmod(master_file, 0o600)
    except OSError:
        # Windows ACLs differ from POSIX mode bits; documented in security.md
        pass
    return secret_bytes, "local_dev_master_key_file"


def _decode_env_seed_b64(raw_b64: str, env_name: str, expected_len: int = 32) -> bytes:
    """Strictly decode a base64 private seed from an env var without leaking its value."""
    try:
        seed = base64.b64decode(raw_b64.strip(), validate=True)
    except Exception as exc:
        raise ValueError(f"Environment secret '{env_name}' is not valid base64.") from exc
    if len(seed) != expected_len:
        raise ValueError(
            f"Environment secret '{env_name}' must decode to exactly {expected_len} bytes (got {len(seed)})."
        )
    return seed


class LocalMLDSAKeyStore:
    """Manages ML-DSA-65 signing key material from env secret or encrypted local keystore."""

    def __init__(self, keystore_path: Path, passphrase: str | None = None, env_seed_b64: str | None = None):
        self.keystore_path = Path(keystore_path)
        self.keys_dir = self.keystore_path.parent
        self.pins_path = self.keys_dir / "trusted_public_keys.json"
        self.env_passphrase = passphrase
        self.env_seed_b64 = (env_seed_b64 or "").strip() or None
        self._cached_seed: bytes | None = None
        self._cached_key_id: str | None = None
        self._cached_public_info: MLDSAKeyPairInfo | None = None
        self._passphrase_source: str | None = None
        self._storage_mode: str = "local_encrypted_dev_keystore (AES-256-GCM + scrypt)"

    def _pin_public_key(self, key_id: str, fingerprint_sha256: str) -> None:
        """Pin public-key SHA-256 fingerprint outside SQLite (SRS FR-07 step 2)."""
        self.keys_dir.mkdir(parents=True, exist_ok=True)
        pins: dict[str, str] = {}
        if self.pins_path.exists():
            try:
                pins = json.loads(self.pins_path.read_text(encoding="utf-8"))
            except Exception:
                pins = {}
        if key_id not in pins:
            pins[key_id] = fingerprint_sha256
            self.pins_path.write_text(json.dumps(pins, indent=2, sort_keys=True), encoding="utf-8")

    def get_pinned_fingerprint(self, key_id: str) -> str | None:
        """Return externally pinned SHA-256 fingerprint for a key_id, or None if unknown."""
        if not self.pins_path.exists():
            return None
        try:
            pins = json.loads(self.pins_path.read_text(encoding="utf-8"))
            return pins.get(key_id)
        except Exception:
            return None

    def ensure_initialized(self) -> tuple[str, MLDSAKeyPairInfo]:
        """Load ML-DSA-65 keypair from env secret, encrypted keystore file, or generate a new one."""
        if self._cached_seed and self._cached_key_id and self._cached_public_info:
            return self._cached_key_id, self._cached_public_info

        # Preferred for stateless/ephemeral hosts (e.g. Render): load 32-byte seed from env secret
        if self.env_seed_b64:
            seed = _decode_env_seed_b64(self.env_seed_b64, "QS_MLDSA65_SEED_B64", expected_len=32)
            pub_info = public_info_from_seed(seed)
            key_id = f"QS-MLDSA65-{pub_info.fingerprint_sha256[:12].upper()}"
            self._cached_seed = seed
            self._cached_key_id = key_id
            self._cached_public_info = pub_info
            self._passphrase_source = "environment_variable:QS_MLDSA65_SEED_B64"
            self._storage_mode = "environment_secret (QS_MLDSA65_SEED_B64)"
            self._pin_public_key(key_id, pub_info.fingerprint_sha256)
            return key_id, pub_info

        passphrase, source = _load_or_create_master_passphrase(self.keys_dir, self.env_passphrase)
        self._passphrase_source = source
        self._storage_mode = "local_encrypted_dev_keystore (AES-256-GCM + scrypt)"

        if self.keystore_path.exists():
            data = json.loads(self.keystore_path.read_text(encoding="utf-8"))
            salt = base64.b64decode(data["kdf_salt_b64"])
            nonce = base64.b64decode(data["aes_gcm_nonce_b64"])
            ciphertext = base64.b64decode(data["encrypted_seed_b64"])
            key_id = data["key_id"]
            aad = f"{key_id}|{data['algorithm']}|{data['standard']}".encode("utf-8")

            aes_key = _derive_aes_key(passphrase, salt)
            aesgcm = AESGCM(aes_key)
            seed = aesgcm.decrypt(nonce, ciphertext, aad)
            pub_info = public_info_from_seed(seed)

            self._cached_seed = seed
            self._cached_key_id = key_id
            self._cached_public_info = pub_info
            self._pin_public_key(key_id, pub_info.fingerprint_sha256)
            return key_id, pub_info

        # Generate fresh ML-DSA-65 keypair and encrypt seed at rest
        seed, pub_info = generate_keypair()
        key_id = f"QS-MLDSA65-{pub_info.fingerprint_sha256[:12].upper()}"
        salt = secrets.token_bytes(16)
        nonce = secrets.token_bytes(12)
        aad = f"{key_id}|{ALGORITHM_NAME}|{STANDARD_NAME}".encode("utf-8")

        aes_key = _derive_aes_key(passphrase, salt)
        ciphertext = AESGCM(aes_key).encrypt(nonce, seed, aad)

        envelope = {
            "version": 1,
            "key_id": key_id,
            "algorithm": ALGORITHM_NAME,
            "standard": STANDARD_NAME,
            "public_key_fingerprint_sha256": pub_info.fingerprint_sha256,
            "cipher": "AES-256-GCM",
            "kdf": "scrypt(n=16384,r=8,p=1)",
            "kdf_salt_b64": base64.b64encode(salt).decode("ascii"),
            "aes_gcm_nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "encrypted_seed_b64": base64.b64encode(ciphertext).decode("ascii"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "warning": "Local development keystore only. Never commit or expose private material.",
        }

        self.keys_dir.mkdir(parents=True, exist_ok=True)
        self.keystore_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
        try:
            os.chmod(self.keystore_path, 0o600)
        except OSError:
            pass

        self._cached_seed = seed
        self._cached_key_id = key_id
        self._cached_public_info = pub_info
        self._pin_public_key(key_id, pub_info.fingerprint_sha256)
        return key_id, pub_info

    def get_public_metadata(self) -> dict:
        """Return safe public metadata only (never private seed or key bytes)."""
        key_id, pub_info = self.ensure_initialized()
        return {
            "key_id": key_id,
            "algorithm": pub_info.algorithm,
            "standard": pub_info.standard,
            "fingerprint_sha256": pub_info.fingerprint_sha256,
            "key_size_bytes": pub_info.key_size_bytes,
            "storage_mode": self._storage_mode,
            "passphrase_source": self._passphrase_source,
            "stored_in_sqlite": False,
            "stored_in_database": False,
            "private_key_exposed": False,
        }

    def sign(self, message: bytes, context: bytes) -> tuple[str, bytes]:
        """Sign bytes using the backend-held ML-DSA-65 private seed.

        Returns (key_id, signature_bytes).
        """
        key_id, _ = self.ensure_initialized()
        assert self._cached_seed is not None
        signature = sign_message(self._cached_seed, message, context=context)
        return key_id, signature

    def rotate_key(self) -> tuple[str | None, str, MLDSAKeyPairInfo]:
        """Generate and activate a new ML-DSA-65 keypair, archiving the old envelope.

        Returns (old_key_id, new_key_id, new_public_info).
        """
        old_key_id = None
        passphrase, source = _load_or_create_master_passphrase(self.keys_dir, self.env_passphrase)
        self._passphrase_source = source

        if self.keystore_path.exists():
            try:
                old_key_id, _ = self.ensure_initialized()
            except Exception:
                old_key_id = None
            archive_dir = self.keys_dir / "archive"
            archive_dir.mkdir(parents=True, exist_ok=True)
            archive_name = f"{old_key_id or 'previous'}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}.json"
            (archive_dir / archive_name).write_text(
                self.keystore_path.read_text(encoding="utf-8"), encoding="utf-8"
            )

        seed, pub_info = generate_keypair()
        key_id = f"QS-MLDSA65-{pub_info.fingerprint_sha256[:12].upper()}"
        salt = secrets.token_bytes(16)
        nonce = secrets.token_bytes(12)
        aad = f"{key_id}|{ALGORITHM_NAME}|{STANDARD_NAME}".encode("utf-8")

        aes_key = _derive_aes_key(passphrase, salt)
        ciphertext = AESGCM(aes_key).encrypt(nonce, seed, aad)

        envelope = {
            "version": 1,
            "key_id": key_id,
            "algorithm": ALGORITHM_NAME,
            "standard": STANDARD_NAME,
            "public_key_fingerprint_sha256": pub_info.fingerprint_sha256,
            "cipher": "AES-256-GCM",
            "kdf": "scrypt(n=16384,r=8,p=1)",
            "kdf_salt_b64": base64.b64encode(salt).decode("ascii"),
            "aes_gcm_nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "encrypted_seed_b64": base64.b64encode(ciphertext).decode("ascii"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "rotated_from_key_id": old_key_id,
            "warning": "Local development keystore only. Never commit or expose private material.",
        }

        self.keys_dir.mkdir(parents=True, exist_ok=True)
        self.keystore_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
        try:
            os.chmod(self.keystore_path, 0o600)
        except OSError:
            pass

        self._cached_seed = seed
        self._cached_key_id = key_id
        self._cached_public_info = pub_info
        self._pin_public_key(key_id, pub_info.fingerprint_sha256)
        return old_key_id, key_id, pub_info
