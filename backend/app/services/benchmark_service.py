"""Real execution-time benchmarking for classical vs. post-quantum signatures.

Every metric returned by this module is measured live on the host machine using
`time.perf_counter()` across multiple iterations. No numbers are hardcoded or
fabricated.
"""

from __future__ import annotations

import os
import platform
import statistics
import time
from datetime import datetime, timezone

from cryptography import __version__ as cryptography_version
from cryptography.hazmat.backends.openssl import backend as openssl_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, mldsa, padding, rsa

SAMPLE_MESSAGE = (
    b'{"district":"Hyderabad","land_area":"240","land_classification":"Residential",'
    b'"land_unit":"Sq. Yards","owner_full_name":"Synthetic Benchmark Record",'
    b'"registry_id":"QS-2026-BENCH01","survey_number":"142/A","version":1}'
)
PQC_CONTEXT = b"QuantumShield-Registry-v1"


def _percentile(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def _summarize(samples_ms: list[float]) -> dict:
    return {
        "mean_ms": round(statistics.mean(samples_ms), 4),
        "median_ms": round(statistics.median(samples_ms), 4),
        "p95_ms": round(_percentile(samples_ms, 95), 4),
        "min_ms": round(min(samples_ms), 4),
        "max_ms": round(max(samples_ms), 4),
    }


def _bench_rsa_2048(iterations: int, warmup: int) -> dict:
    keygen_ms, sign_ms, verify_ms = [], [], []
    # Discarded warm-up runs before timing
    wsk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    wpk = wsk.public_key()
    for _ in range(warmup):
        wsig = wsk.sign(SAMPLE_MESSAGE, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())
        wpk.verify(wsig, SAMPLE_MESSAGE, padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())

    # RSA keygen is slower; cap keygen samples gently while still measuring honestly
    keygen_iters = min(iterations, 5)
    for _ in range(keygen_iters):
        t0 = time.perf_counter()
        sk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        keygen_ms.append((time.perf_counter() - t0) * 1000.0)

    sk = wsk
    pk = sk.public_key()
    for _ in range(iterations):
        t0 = time.perf_counter()
        sig = sk.sign(
            SAMPLE_MESSAGE,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        sign_ms.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        pk.verify(
            sig,
            SAMPLE_MESSAGE,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.MAX_LENGTH),
            hashes.SHA256(),
        )
        verify_ms.append((time.perf_counter() - t0) * 1000.0)

    pub_der = pk.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    priv_der = sk.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())

    return {
        "algorithm": "RSA-2048 (PSS-SHA256)",
        "family": "Integer Factorization",
        "quantum_resistant": False,
        "nist_category": "Classical (~112-bit)",
        "warmup_iterations": warmup,
        "keygen_warmup_iterations": 1,
        "keygen_iterations": keygen_iters,
        "sign_verify_iterations": iterations,
        "keygen": _summarize(keygen_ms),
        "sign": _summarize(sign_ms),
        "verify": _summarize(verify_ms),
        "public_key_bytes": len(pub_der),
        "private_key_bytes": len(priv_der),
        "signature_bytes": len(sig),
    }


def _bench_ecdsa_p256(iterations: int, warmup: int) -> dict:
    keygen_ms, sign_ms, verify_ms = [], [], []
    wsk = ec.generate_private_key(ec.SECP256R1())
    for _ in range(warmup):
        wsk = ec.generate_private_key(ec.SECP256R1())
        wpk = wsk.public_key()
        wsig = wsk.sign(SAMPLE_MESSAGE, ec.ECDSA(hashes.SHA256()))
        wpk.verify(wsig, SAMPLE_MESSAGE, ec.ECDSA(hashes.SHA256()))

    for _ in range(iterations):
        t0 = time.perf_counter()
        sk = ec.generate_private_key(ec.SECP256R1())
        keygen_ms.append((time.perf_counter() - t0) * 1000.0)

    sk = wsk
    pk = sk.public_key()
    for _ in range(iterations):
        t0 = time.perf_counter()
        sig = sk.sign(SAMPLE_MESSAGE, ec.ECDSA(hashes.SHA256()))
        sign_ms.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        pk.verify(sig, SAMPLE_MESSAGE, ec.ECDSA(hashes.SHA256()))
        verify_ms.append((time.perf_counter() - t0) * 1000.0)

    pub_der = pk.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    priv_der = sk.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())

    return {
        "algorithm": "ECDSA (P-256 / SHA-256)",
        "family": "Elliptic Curve (ECDLP)",
        "quantum_resistant": False,
        "nist_category": "Classical (~128-bit)",
        "warmup_iterations": warmup,
        "keygen_iterations": iterations,
        "sign_verify_iterations": iterations,
        "keygen": _summarize(keygen_ms),
        "sign": _summarize(sign_ms),
        "verify": _summarize(verify_ms),
        "public_key_bytes": len(pub_der),
        "private_key_bytes": len(priv_der),
        "signature_bytes": len(sig),
    }


def _bench_ed25519(iterations: int, warmup: int) -> dict:
    keygen_ms, sign_ms, verify_ms = [], [], []
    wsk = ed25519.Ed25519PrivateKey.generate()
    for _ in range(warmup):
        wsk = ed25519.Ed25519PrivateKey.generate()
        wpk = wsk.public_key()
        wsig = wsk.sign(SAMPLE_MESSAGE)
        wpk.verify(wsig, SAMPLE_MESSAGE)

    for _ in range(iterations):
        t0 = time.perf_counter()
        sk = ed25519.Ed25519PrivateKey.generate()
        keygen_ms.append((time.perf_counter() - t0) * 1000.0)

    sk = wsk
    pk = sk.public_key()
    for _ in range(iterations):
        t0 = time.perf_counter()
        sig = sk.sign(SAMPLE_MESSAGE)
        sign_ms.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        pk.verify(sig, SAMPLE_MESSAGE)
        verify_ms.append((time.perf_counter() - t0) * 1000.0)

    return {
        "algorithm": "Ed25519",
        "family": "Elliptic Curve (EdDSA)",
        "quantum_resistant": False,
        "nist_category": "Classical (~128-bit)",
        "warmup_iterations": warmup,
        "keygen_iterations": iterations,
        "sign_verify_iterations": iterations,
        "keygen": _summarize(keygen_ms),
        "sign": _summarize(sign_ms),
        "verify": _summarize(verify_ms),
        "public_key_bytes": len(pk.public_bytes_raw()),
        "private_key_bytes": len(sk.private_bytes_raw()),
        "signature_bytes": len(sig),
    }


def _bench_mldsa65(iterations: int, warmup: int) -> dict:
    keygen_ms, sign_ms, verify_ms = [], [], []
    wsk = mldsa.MLDSA65PrivateKey.generate()
    for _ in range(warmup):
        wsk = mldsa.MLDSA65PrivateKey.generate()
        wpk = wsk.public_key()
        wsig = wsk.sign(SAMPLE_MESSAGE, context=PQC_CONTEXT)
        wpk.verify(wsig, SAMPLE_MESSAGE, context=PQC_CONTEXT)

    for _ in range(iterations):
        t0 = time.perf_counter()
        sk = mldsa.MLDSA65PrivateKey.generate()
        keygen_ms.append((time.perf_counter() - t0) * 1000.0)

    sk = wsk
    pk = sk.public_key()
    for _ in range(iterations):
        t0 = time.perf_counter()
        sig = sk.sign(SAMPLE_MESSAGE, context=PQC_CONTEXT)
        sign_ms.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        pk.verify(sig, SAMPLE_MESSAGE, context=PQC_CONTEXT)
        verify_ms.append((time.perf_counter() - t0) * 1000.0)

    return {
        "algorithm": "ML-DSA-65 (FIPS 204)",
        "family": "Module-Lattice (Dilithium)",
        "quantum_resistant": True,
        "nist_category": "NIST PQC Level 3",
        "warmup_iterations": warmup,
        "keygen_iterations": iterations,
        "sign_verify_iterations": iterations,
        "keygen": _summarize(keygen_ms),
        "sign": _summarize(sign_ms),
        "verify": _summarize(verify_ms),
        "public_key_bytes": len(pk.public_bytes_raw()),
        "private_key_bytes": len(sk.private_bytes_raw()),
        "signature_bytes": len(sig),
    }


def _bench_hybrid_ed25519_mldsa65(iterations: int, warmup: int) -> dict:
    keygen_ms, sign_ms, verify_ms = [], [], []
    w_ed = ed25519.Ed25519PrivateKey.generate()
    w_pq = mldsa.MLDSA65PrivateKey.generate()
    for _ in range(warmup):
        w_ed = ed25519.Ed25519PrivateKey.generate()
        w_pq = mldsa.MLDSA65PrivateKey.generate()
        wsig_ed = w_ed.sign(SAMPLE_MESSAGE)
        wsig_pq = w_pq.sign(SAMPLE_MESSAGE, context=PQC_CONTEXT)
        w_ed.public_key().verify(wsig_ed, SAMPLE_MESSAGE)
        w_pq.public_key().verify(wsig_pq, SAMPLE_MESSAGE, context=PQC_CONTEXT)

    for _ in range(iterations):
        t0 = time.perf_counter()
        _ = ed25519.Ed25519PrivateKey.generate()
        _ = mldsa.MLDSA65PrivateKey.generate()
        keygen_ms.append((time.perf_counter() - t0) * 1000.0)

    pk_ed = w_ed.public_key()
    pk_pq = w_pq.public_key()
    sig_ed = b""
    sig_pq = b""
    for _ in range(iterations):
        t0 = time.perf_counter()
        sig_ed = w_ed.sign(SAMPLE_MESSAGE)
        sig_pq = w_pq.sign(SAMPLE_MESSAGE, context=PQC_CONTEXT)
        sign_ms.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        pk_ed.verify(sig_ed, SAMPLE_MESSAGE)
        pk_pq.verify(sig_pq, SAMPLE_MESSAGE, context=PQC_CONTEXT)
        verify_ms.append((time.perf_counter() - t0) * 1000.0)

    return {
        "algorithm": "Hybrid (Ed25519 + ML-DSA-65)",
        "family": "Dual Classical + Lattice",
        "quantum_resistant": True,
        "nist_category": "Hybrid Level 3",
        "warmup_iterations": warmup,
        "keygen_iterations": iterations,
        "sign_verify_iterations": iterations,
        "keygen": _summarize(keygen_ms),
        "sign": _summarize(sign_ms),
        "verify": _summarize(verify_ms),
        "public_key_bytes": len(pk_ed.public_bytes_raw()) + len(pk_pq.public_bytes_raw()),
        "private_key_bytes": len(w_ed.private_bytes_raw()) + len(w_pq.private_bytes_raw()),
        "signature_bytes": len(sig_ed) + len(sig_pq),
    }


def run_benchmarks(iterations: int = 100, warmup: int = 5) -> dict:
    """Execute live comparative benchmarks and return measured timings + environment details.

    Discards `warmup` unmeasured runs per algorithm before collecting `iterations` live timings
    via `time.perf_counter()`. Reports mean, median, and p95 latency with zero hardcoded numbers.
    """
    iters = max(5, min(int(iterations), 200))
    warmup_iters = max(1, min(int(warmup), 20))
    started = time.perf_counter()

    results = [
        _bench_rsa_2048(iters, warmup_iters),
        _bench_ecdsa_p256(iters, warmup_iters),
        _bench_ed25519(iters, warmup_iters),
        _bench_mldsa65(iters, warmup_iters),
        _bench_hybrid_ed25519_mldsa65(iters, warmup_iters),
    ]

    total_elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

    return {
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "iterations": iters,
        "warmup_iterations": warmup_iters,
        "total_elapsed_ms": total_elapsed_ms,
        "payload_bytes": len(SAMPLE_MESSAGE),
        "results": results,
        "environment": {
            "python_version": platform.python_version(),
            "cryptography_version": cryptography_version,
            "openssl_backend": openssl_backend.openssl_version_text(),
            "os": f"{platform.system()} {platform.release()}",
            "architecture": platform.machine(),
            "cpu_count": os.cpu_count(),
        },
        "disclaimer": (
            "Experimental prototype benchmark executed live on this single host machine. "
            "Timings depend heavily on CPU architecture, OpenSSL optimizations, Python binding "
            "overhead, and system load, and must not be treated as a universal algorithm ranking."
        ),
    }
