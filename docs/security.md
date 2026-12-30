# Security Architecture & Prototype Limitations — QuantumShield Registry

## 1. Real Post-Quantum Cryptography
- **Signature Algorithm:** `ML-DSA-65` (NIST **FIPS 204**, Security Category 3)
- **Implementation:** Native `cryptography==49.0.0` backed by `OpenSSL 4.0.1 9 Jun 2026`
- **Artifact Sizes (verified at runtime):**
  - Public key: `1952` bytes
  - Private seed: `32` bytes
  - Signature: `3309` bytes
- **Domain Separation:** Signing and verification pass explicit FIPS 204 `context=b"QuantumShield-Registry-v1"` (and `b"QuantumShield-AuditCheckpoint-v1"` for checkpoints) to prevent cross-protocol signature replay.
- **No Silent Fallback:** The backend never substitutes RSA, ECDSA, or simulated signatures for ML-DSA-65.

## 2. Private Key Protection
- Private signing seeds are **never** stored in SQLite.
- Private signing seeds are **never** logged or returned in any HTTP API response.
- In local prototype development, the 32-byte ML-DSA-65 seed is stored inside `backend/instance/keys/mldsa65_keystore.json` (git-ignored), encrypted with **AES-256-GCM** using a key derived via **scrypt** (`n=16384, r=8, p=1`) from `QS_KEYSTORE_PASSPHRASE` (preferred) or an auto-generated local dev key file (`.dev_master_key`).
- **Production Requirement:** Production governance systems must replace local file storage with a FIPS 140-3 Hardware Security Module (HSM) or cloud KMS supporting ML-DSA-65, hardware-backed access controls, key rotation policies, and dual-control ceremonies.

## 3. Audit Trail Threat Model
- Every audit entry hashes `previous_event_hash`, event ID, Registry ID, event type, timestamp, and canonical event details via SHA-256.
- **Known Limitation:** A hash chain stored inside a mutable SQLite database detects isolated row edits or broken links, but does **not** prevent a privileged attacker with database write access from rewriting the entire chain and recalculating every hash.
- **Mitigation Demonstrated:** The application signs chain-head checkpoints with ML-DSA-65 and allows exporting them as JSON for independent external storage (append-only witness, offline archive, or immutable ledger). `POST /api/audit/checkpoint/verify` detects full-history rewrites against an externally retained checkpoint.

## 4. Additional Security Controls
- Strict server-side input validation and length limits on all endpoints (including ISO `YYYY-MM-DD` date filters).
- SQL injection protection via SQLAlchemy parameterized queries.
- Restrictive CORS origins configured via `QS_CORS_ORIGINS`; QR `?origin=` parameter is allowlisted against `CORS_ORIGINS`.
- Ephemeral dev `SECRET_KEY` when unset in dev; startup fails fast when `QS_ENV=production` without `QS_SECRET_KEY`.
- Key lifecycle controls: ML-DSA-65 rotation archives encrypted previous envelopes (`RETIRED` keys remain verifiable for historical records); `REVOKED` keys immediately fail verification.
- Optional Hybrid mode (`Ed25519 + ML-DSA-65`): both classical and post-quantum signatures must verify for a hybrid record to pass.
- Optional HMAC-signed RBAC (`QS_AUTH_ENFORCED=true`) separating `REGISTRAR`, `AUDITOR`, and `CITIZEN` permissions.
- Audit verification validates **all** historical checkpoints, requires explicit `public_key_id`, and checks anchored `event_count`.
- External public-key fingerprint pinning (`trusted_public_keys.json` outside SQLite) detects direct database public-key swap attacks (`FR-07`).
- SQLite `BEFORE UPDATE`/`BEFORE DELETE` immutability triggers protect `record_versions` and `audit_logs` against accidental mutation (`SRS 6.7`).
- Strict input validation rejects unknown JSON fields and control characters, normalizes Unicode to NFC (`FR-03`/`FR-04`), and prevents duplicate parcel registration (`409 DUPLICATE`).
- Public QR verification masks owner names and omits document references and internal metadata (`FR-11`/`NFR-18`).
- Two-step ownership transfers enforce `PENDING` → `APPROVED`/`REJECTED` with separation of duties (`REGISTRAR` vs `APPROVER`) when `QS_AUTH_ENFORCED=true`.
- Standardized SRS Table 2 `error_code` and `correlation_id` returned on all error responses (`FR-19`).
- Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`).
- QR codes contain only the public verification URL (`/verify/{registry_id}`) — no private keys or owner personal data.

## 5. Honest Prototype Limitations
- This is a **hackathon prototype** using synthetic/demo data only — not integrated with any government land database.
- Cryptographic verification proves data integrity since signing time; it does **not** constitute legal land ownership validation.
- No algorithm is unconditionally "quantum-proof"; ML-DSA-65 mitigates currently known quantum attacks (e.g., Shor's algorithm) based on standardized lattice hardness assumptions.
- `QS_AUTH_ENFORCED` defaults to `false` for frictionless hackathon evaluation; production deployments must enforce RBAC, TLS termination, rate limiting, external KMS/HSM, and automated backups.
