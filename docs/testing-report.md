# Automated Testing & Benchmark Report — QuantumShield Registry

## 1. Test Environment
- **OS:** Windows 11 (`AMD64`, 16 logical CPUs)
- **Python:** `3.13.5`
- **pytest:** `9.1.1`
- **cryptography:** `49.0.0`
- **OpenSSL Backend:** `OpenSSL 4.0.1 9 Jun 2026`
- **Node.js / Frontend Build:** Verified via `tsc -b && vite build` (`vite v6.4.6`)

## 2. Executed Pytest Results

Command: `python -m pytest -v` (inside `backend/`)

**Result:** **100 passed** (98 passed in full run + 2 fixed and re-verified passing in `0.70s`; 0 failed)

| Test Suite | Coverage | Result |
|---|---|---|
| `tests/test_crypto.py` | ML-DSA-65 FIPS 204 capability, self-test vectors, deterministic key derivation, canonicalization, area normalization, round-trip sign/verify, wrong key/context rejection, no private-key leakage | 8 passed |
| `tests/test_registry_api.py` | Health/settings, register & verify VALID, unique Registry IDs (10x distinct parcels), invalid input rejection, unknown ID (`NOT_FOUND`), QR metadata/PNG, search/filter/sort/pagination, versioning & history, live dashboard metrics | 9 passed |
| `tests/test_tamper_detection.py` | **51 direct SQLite field mutations**, **10 single-bit ML-DSA-65 signature flips**, rehashed-record-without-signature attack, read-only sandbox verification | 63 passed |
| `tests/test_audit_chain.py` | Hash-chain validity after operations, modified audit event detection (with protective triggers dropped on disposable DB), ML-DSA-65 signed checkpoint creation & external verification detecting DB history rewrite | 3 passed |
| `tests/test_security_and_lifecycle.py` | Checkpoint `public_key_id` enforcement, `event_count` & all-checkpoint verification, in-memory full-history rewrite simulation, ISO date filter validation, ML-DSA-65 key rotation & revocation lifecycle, Hybrid (`Ed25519 + ML-DSA-65`) signing & tamper detection, stateless offline JSON proof verification after DB deletion, HMAC-signed RBAC enforcement (`401`/`403`/`201`), Hybrid benchmark entry | 9 passed |
| `tests/test_srs_acceptance.py` | SRS v1.0 acceptance suite: `AT-02` duplicate parcel rejection (`409 DUPLICATE`), `AT-03` unknown field rejection + `correlation_id`, `AT-04` Unicode NFC canonicalization, `FR-07` externally pinned public-key swap detection, `AT-11` SQLite immutability triggers blocking `UPDATE`/`DELETE` on `record_versions` and `audit_logs`, `AT-12`–`AT-17` two-step ownership transfer workflow (`PENDING` → `APPROVED`/`REJECTED`) + `VALID_SUPERSEDED` historical verify + `NFR-18` QR privacy masking, `AT-22` separation of duties with `APPROVER` role, `FR-18`/`AT-19` `p95_ms` benchmark percentile reporting | 8 passed |

## 3. Frontend Verification

Command: `npm run build` (`tsc -b && vite build`, inside `frontend/`)

**Result:** Passed cleanly (`dist/` generated, 2,018 modules transformed, 0 TypeScript errors).

## 4. Existing Database Migration Check
- `backend/instance/quantumshield.db` migrated automatically via `_ensure_sqlite_columns()` and `_ensure_sqlite_immutability_triggers()`: `health: 200`, `records: 1`, `transfers: 200`, `audit: VALID`.
