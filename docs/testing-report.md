# Automated Testing & Benchmark Report — QuantumShield Registry

## 1. Test Environment
- **OS:** Windows 11 (`AMD64`, 16 logical CPUs)
- **Python:** `3.13.5`
- **pytest:** `9.1.1`
- **cryptography:** `49.0.0`
- **OpenSSL Backend:** `OpenSSL 4.0.1 9 Jun 2026`

## 2. Executed Pytest Results

Command: `python -m pytest -v` (inside `backend/`)

**Result:** `83 passed in 25.91s`

| Test Suite | Coverage | Result |
|---|---|---|
| `tests/test_crypto.py` | ML-DSA-65 FIPS 204 capability, self-test vectors, deterministic key derivation, canonicalization, area normalization, round-trip sign/verify, wrong key/context rejection, no private-key leakage | 8 passed |
| `tests/test_registry_api.py` | Health/settings, register & verify VALID, unique Registry IDs (10x), invalid input rejection, unknown ID (`NOT_FOUND`), QR metadata/PNG check, search/filter/sort/pagination, versioning & history, live dashboard metrics | 9 passed |
| `tests/test_tamper_detection.py` | **51 direct SQLite field mutations** (owner, guardian, district, mandal, village, survey, plot, area incl. non-canonical trailing zeros, unit, classification, date, doc ref, notes), **10 single-bit ML-DSA-65 signature flips**, rehashed-record-without-signature attack, read-only sandbox verification | 63 passed |
| `tests/test_audit_chain.py` | Hash-chain validity after operations, modified audit event detection, ML-DSA-65 signed checkpoint creation & external verification detecting DB history rewrite | 3 passed |

## 3. Live Cryptographic Benchmark Snapshot (10 iterations, 217-byte payload)

Measured live via `app.services.benchmark_service.run_benchmarks(10)`:

| Algorithm | Quantum-Safe | Keygen Mean (ms) | Sign Mean (ms) | Verify Mean (ms) | Public Key (B) | Signature (B) |
|---|---:|---:|---:|---:|---:|---:|
| RSA-2048 (PSS-SHA256) | No | 255.8831 | 3.7750 | 0.2185 | 294 | 256 |
| ECDSA (P-256 / SHA-256) | No | 0.0685 | 0.1200 | 0.6826 | 91 | 70 |
| Ed25519 | No | 0.0988 | 0.0970 | 0.5562 | 32 | 64 |
| **ML-DSA-65 (FIPS 204)** | **Yes** | **0.5736** | **3.3212** | **0.5875** | **1952** | **3309** |

*Note: Experimental prototype benchmark measured on a single host machine; not a universal algorithm ranking. RSA keygen averaged 5 runs.*

## 4. Environment Limitations Noted During Verification
- `qrcode` Python package is not yet installed in the local Python environment (PNG QR endpoint returns HTTP `503` with install instruction until `pip install qrcode==8.2` is run; JSON QR metadata endpoint passed).
- System `node` / `npm` was not found in PATH on this machine; frontend source files are complete and ready to install/build once Node.js LTS is installed (`npm install && npm run build`).
