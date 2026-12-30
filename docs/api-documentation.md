# REST API Documentation — QuantumShield Registry

Base URL (local dev): `http://127.0.0.1:5000`

All endpoints return JSON (except `GET /api/records/{registry_id}/qr`, which returns `image/png` by default or JSON metadata with `?format=json`).

## Endpoints

### System, RBAC & Dashboard
- `GET /api/health` — Returns backend status and runtime ML-DSA-65 capability flag.
- `GET /api/settings` — Returns safe runtime settings, key storage metadata, default signing mode, RBAC flag, allowed enums, and prototype limitations.
- `GET /api/dashboard` — Returns live database counts, status distribution, registration activity, recent records/audit events, and crypto summary.
- `POST /api/demo/seed` — Idempotently seeds 6 clearly labeled synthetic demonstration records and signs an audit checkpoint (`REGISTRAR` role when `QS_AUTH_ENFORCED=true`).
- `GET /api/auth/roles` — Lists available governance roles (`REGISTRAR`, `AUDITOR`, `CITIZEN`) and inspects the active role token.
- `POST /api/auth/session` — Body: `{"role": "REGISTRAR" | "AUDITOR" | "CITIZEN", "actor_name": "..."}`. Issues an HMAC-SHA256 signed role token.

### Land Records, Proof Bundles & Verification
- `POST /api/records` — Validate, canonicalize, SHA-256 hash, sign with `ML-DSA-65` (or `Hybrid Ed25519 + ML-DSA-65` via `"signing_mode": "hybrid"`), and store a new record. Returns `201 Created`.
- `GET /api/records` — Query parameters: `search`, `district`, `status`, `date_from` (`YYYY-MM-DD`), `date_to` (`YYYY-MM-DD`), `sort_by`, `sort_dir`, `page`, `per_page`.
- `GET /api/records/{registry_id}` — Fetch full record details, canonical JSON payload, and active signature metadata (including signing mode & key status).
- `POST /api/records/{registry_id}/versions` — Create an authorized new version with fresh SHA-256 digest and signature.
- `POST /api/records/{registry_id}/verify` — Body (optional): `{"source": "API" | "QR"}`. Recomputes canonical SHA-256 from live DB, checks key revocation status, verifies ML-DSA-65 (and Ed25519 for hybrid records). Returns `200` with `VALID` or `FAILED`, or `404` with `NOT_FOUND`.
- `POST /api/records/{registry_id}/tamper-simulation` — Body: `{"field": "land_area", "tampered_value": "99999", "corrupt_signature": false}`. Read-only sandbox test; never modifies `land_records`.
- `GET /api/records/{registry_id}/proof` — Exports a self-contained `quantumshield-proof-v1` JSON bundle containing public verification material only.
- `POST /api/records/verify-proof` — Statelessly verifies an uploaded proof JSON bundle without querying database records.
- `GET /api/records/{registry_id}/history` — Returns `versions` and `verifications`.
- `GET /api/records/{registry_id}/qr` — Returns PNG QR image encoding only `{FRONTEND_BASE_URL}/verify/{registry_id}`. Supports `?origin=` (allowlisted via `CORS_ORIGINS`) and `?format=json`.

### Ownership Transfers (Two-Step Workflow — SRS FR-13/14/15)
- `GET /api/transfers` — Optional query params: `status` (`PENDING` | `APPROVED` | `REJECTED`), `registry_id`.
- `POST /api/transfers` — Creates a `PENDING` ownership transfer request (`REGISTRAR` role when RBAC enforced). Blocks duplicate `transaction_id`, multiple pending requests on the same parcel, or tampered records.
- `POST /api/transfers/{transaction_id}/decision` — Body: `{"decision": "APPROVED" | "REJECTED", "reason": "..."}` (`APPROVER` role when RBAC enforced; reason required on reject). Approval atomically creates a `previous_version_hash`-chained signed version.
- `GET /api/transfers/history/{registry_id}` — Returns ordered ownership timeline with per-version chain-link status plus separate `pending_transfers` and `rejected_transfers`.

### Audit Trail & Checkpoints
- `GET /api/audit` — Query parameters: `registry_id`, `event_type`, `include_integrity` (`true`/`false`), `page`, `per_page`. Returns events, live `chain_integrity` (validating all historical checkpoints and event counts), and `checkpoints`.
- `GET /api/audit/verify` — Runs full hash-chain link, digest, and checkpoint verification.
- `POST /api/audit/checkpoint` — Creates an ML-DSA-65 signed snapshot anchored to the current chain head (`AUDITOR` or `REGISTRAR`).
- `POST /api/audit/checkpoint/verify` — Verifies an independently exported checkpoint JSON (requires explicit `public_key_id`, verifies signature, head hash, and `event_count`).
- `POST /api/audit/simulate-rewrite` — Read-only in-memory simulation demonstrating how an ML-DSA-65 checkpoint catches a full hash-chain rewrite.

### Cryptography, Key Lifecycle & Benchmarks
- `GET /api/crypto/status` — Returns OpenSSL/cryptography backend details, ML-DSA-65 self-test, active key, hybrid Ed25519 companion key metadata, public key list, and counters.
- `POST /api/crypto/keys/rotate` — Rotates the active ML-DSA-65 signing key (archives encrypted old envelope and marks old key `RETIRED`).
- `POST /api/crypto/keys/{key_id}/status` — Transitions a non-active key between `RETIRED` and `REVOKED` (revoked keys reject verification).
- `POST /api/crypto/self-test` — Runs deterministic FIPS 204 ML-DSA-65 self-test checks.
- `POST /api/crypto/demo-sign-verify` — Interactive SHA-256 + ML-DSA-65 sign/verify and tamper comparison on arbitrary demo text.
- `GET /api/benchmarks?iterations=20` — Executes live timings (5–100 iterations) for RSA-2048, ECDSA P-256, Ed25519, ML-DSA-65, and Hybrid (Ed25519 + ML-DSA-65).

## Error Codes
- `400 Bad Request` — Validation error (`field_errors` included), invalid ISO date filter, or malformed request.
- `401 Unauthorized` — Missing/invalid role token when `QS_AUTH_ENFORCED=true`.
- `403 Forbidden` — Authenticated role lacks permission for the requested action.
- `404 Not Found` — Record or Registry ID does not exist.
- `409 Conflict` — Duplicate Registry ID or constraint violation.
- `503 Service Unavailable` — Optional QR PNG generator (`qrcode`) not installed.
