"""FIPS 204 ML-DSA-65 digital signature service.

Uses native ML-DSA-65 implementation provided by Python `cryptography` >= 49.0
backed by OpenSSL 4.0+. No fallback to RSA, ECDSA, or simulated signatures is
ever performed silently.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass

from cryptography import __version__ as cryptography_version
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.backends.openssl import backend as openssl_backend
from cryptography.hazmat.primitives.asymmetric import mldsa

from app.crypto.canonicalize import sha256_hex

# Exact FIPS 204 Table 1 / Table 2 sizes for ML-DSA-65 (Security Category 3)
EXPECTED_PUBLIC_KEY_BYTES = 1952
EXPECTED_SEED_BYTES = 32
EXPECTED_SIGNATURE_BYTES = 3309

ALGORITHM_NAME = "ML-DSA-65"
STANDARD_NAME = "FIPS 204"
NIST_SECURITY_LEVEL = 3


class CryptoBackendError(RuntimeError):
    """Raised when the required post-quantum backend is unavailable."""


@dataclass(frozen=True)
class MLDSAKeyPairInfo:
    """Non-sensitive metadata describing an ML-DSA-65 public verification key."""

    algorithm: str
    standard: str
    public_key_bytes: bytes
    public_key_b64: str
    fingerprint_sha256: str
    key_size_bytes: int


def get_backend_capabilities() -> dict:
    """Inspect and report actual ML-DSA-65 backend support."""
    openssl_ver = openssl_backend.openssl_version_text()
    try:
        available = hasattr(mldsa, "MLDSA65PrivateKey") and hasattr(mldsa, "MLDSA65PublicKey")
        if available:
            # Verify runtime self-test vector round-trip
            self_test = run_self_test()
        else:
            self_test = {"passed": False, "error": "MLDSA65 classes not found in cryptography.hazmat.primitives.asymmetric.mldsa"}
    except Exception as exc:  # pragma: no cover - defensive runtime check
        available = False
        self_test = {"passed": False, "error": str(exc)}

    return {
        "algorithm": ALGORITHM_NAME,
        "standard": STANDARD_NAME,
        "nist_security_level": NIST_SECURITY_LEVEL,
        "library": f"cryptography=={cryptography_version}",
        "openssl_backend": openssl_ver,
        "mldsa65_supported": available and self_test.get("passed", False),
        "public_key_size_bytes": EXPECTED_PUBLIC_KEY_BYTES,
        "private_seed_size_bytes": EXPECTED_SEED_BYTES,
        "signature_size_bytes": EXPECTED_SIGNATURE_BYTES,
        "self_test": self_test,
    }


def generate_keypair() -> tuple[bytes, MLDSAKeyPairInfo]:
    """Generate a fresh FIPS 204 ML-DSA-65 keypair.

    Returns:
        (private_seed_bytes_32, public_key_info)
    """
    sk = mldsa.MLDSA65PrivateKey.generate()
    seed = sk.private_bytes_raw()
    pk = sk.public_key()
    pk_bytes = pk.public_bytes_raw()

    if len(seed) != EXPECTED_SEED_BYTES:
        raise CryptoBackendError(f"Unexpected ML-DSA-65 seed size: {len(seed)}")
    if len(pk_bytes) != EXPECTED_PUBLIC_KEY_BYTES:
        raise CryptoBackendError(f"Unexpected ML-DSA-65 public key size: {len(pk_bytes)}")

    return seed, _build_public_info(pk_bytes)


def public_info_from_seed(seed_bytes: bytes) -> MLDSAKeyPairInfo:
    """Derive ML-DSA-65 public key metadata from a 32-byte private seed."""
    sk = mldsa.MLDSA65PrivateKey.from_seed_bytes(seed_bytes)
    pk_bytes = sk.public_key().public_bytes_raw()
    return _build_public_info(pk_bytes)


def _build_public_info(pk_bytes: bytes) -> MLDSAKeyPairInfo:
    return MLDSAKeyPairInfo(
        algorithm=ALGORITHM_NAME,
        standard=STANDARD_NAME,
        public_key_bytes=pk_bytes,
        public_key_b64=base64.b64encode(pk_bytes).decode("ascii"),
        fingerprint_sha256=sha256_hex(pk_bytes),
        key_size_bytes=len(pk_bytes),
    )


def sign_message(seed_bytes: bytes, message: bytes, context: bytes) -> bytes:
    """Sign message bytes with ML-DSA-65 using FIPS 204 domain-separated context."""
    sk = mldsa.MLDSA65PrivateKey.from_seed_bytes(seed_bytes)
    signature = sk.sign(message, context=context)
    if len(signature) != EXPECTED_SIGNATURE_BYTES:
        raise CryptoBackendError(f"Unexpected ML-DSA-65 signature size: {len(signature)}")
    return signature


def verify_signature(
    public_key_bytes: bytes,
    signature_bytes: bytes,
    message: bytes,
    context: bytes,
) -> bool:
    """Verify an ML-DSA-65 signature against a public key, message, and context.

    Returns True only when cryptographic verification succeeds; returns False for
    any invalid key length, corrupted signature length, context mismatch, or
    failed lattice signature verification.
    """
    if len(public_key_bytes) != EXPECTED_PUBLIC_KEY_BYTES:
        return False
    if len(signature_bytes) != EXPECTED_SIGNATURE_BYTES:
        return False

    try:
        pk = mldsa.MLDSA65PublicKey.from_public_bytes(public_key_bytes)
        pk.verify(signature_bytes, message, context=context)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def run_self_test() -> dict:
    """Run deterministic ML-DSA-65 FIPS 204 functional self-test.

    Verifies:
    1. Seed-based key derivation reproducibility (FIPS 204 KeyGen_internal).
    2. Valid message + matching context passes verification.
    3. Single-bit message modification fails verification.
    4. Wrong context label fails verification.
    5. Single-bit signature flip fails verification.
    """
    test_seed = bytes.fromhex("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
    ctx = b"QuantumShield-SelfTest-v1"
    msg = b"FIPS 204 ML-DSA-65 integrity check"

    sk1 = mldsa.MLDSA65PrivateKey.from_seed_bytes(test_seed)
    sk2 = mldsa.MLDSA65PrivateKey.from_seed_bytes(test_seed)
    pk1 = sk1.public_key().public_bytes_raw()
    pk2 = sk2.public_key().public_bytes_raw()

    seed_deterministic = pk1 == pk2 and len(pk1) == EXPECTED_PUBLIC_KEY_BYTES
    sig = sign_message(test_seed, msg, context=ctx)
    valid_ok = verify_signature(pk1, sig, msg, context=ctx)

    tampered_msg_rejected = not verify_signature(pk1, sig, msg + b"!", context=ctx)
    wrong_ctx_rejected = not verify_signature(pk1, sig, msg, context=b"WrongContext")

    bad_sig = bytearray(sig)
    bad_sig[0] ^= 0x01
    tampered_sig_rejected = not verify_signature(pk1, bytes(bad_sig), msg, context=ctx)

    passed = all(
        [seed_deterministic, valid_ok, tampered_msg_rejected, wrong_ctx_rejected, tampered_sig_rejected]
    )
    return {
        "passed": passed,
        "seed_deterministic": seed_deterministic,
        "valid_verification": valid_ok,
        "tampered_message_rejected": tampered_msg_rejected,
        "wrong_context_rejected": wrong_ctx_rejected,
        "tampered_signature_rejected": tampered_sig_rejected,
        "public_key_bytes": len(pk1),
        "signature_bytes": len(sig),
        "test_public_key_fingerprint": sha256_hex(pk1)[:16],
    }
