# REST API Documentation — QuantumShield Registry

Base URL (local dev): `http://127.0.0.1:5000`

All endpoints return JSON (except `GET /api/records/{registry_id}/qr`, which returns `image/png` by default or JSON metadata with `?format=json`).

## Endpoints

### System & Dashboard
- `GET /api/health` — Returns backend status and runtime ML-DSA-65 capability flag.
- `GET /api/settings` — Returns safe runtime settings, key storage metadata, allowed enums, and prototype limitations.
- `GET /api/dashboard` — Returns live database counts, status distribution, registration activity, recent records/audit events, and crypto summary.
- `POST /api/demo/seed` — Idempotently seeds 6 clearly labeled synthetic demonstration records and signs an audit checkpoint.

### Land Records & Verification
- `POST /api/records` — Validate, canonicalize, SHA-256 hash, ML-DSA-65 sign, and store a new record. Returns `201 Created`.
- `GET /api/records` — Query parameters: `search`, `district`, `status`, `date_from`, `date_to`, `sort_by`, `sort_dir`, `page`, `per_page`.
- `GET /api/records/{registry_id}` — Fetch full record details, canonical JSON payload, and active signature metadata.
- `POST /api/records/{registry_id}/versions` — Create an authorized new version with fresh SHA-256 digest and ML-DSA-65 signature.
- `POST /api/records/{registry_id}/verify` — Body (optional): `{"source": "API" | "QR"}`. Recomputes canonical SHA-256 from live DB and verifies ML-DSA-65 signature. Returns `200` with `VALID` or `FAILED`, or `404` with `NOT_FOUND`.
- `POST /api/records/{registry_id}/tamper-simulation` — Body: `{"field": "land_area", "tampered_value": "99999", "corrupt_signature": false}`. Read-only sandbox test; never modifies `land_records`.
- `GET /api/records/{registry_id}/history` — Returns `versions` and `verifications`.
- `GET /api/records/{registry_id}/qr` — Returns PNG QR image encoding only `{FRONTEND_BASE_URL}/verify/{registry_id}`. Use `?format=json` for metadata.

### Audit Trail & Checkpoints
- `GET /api/audit` — Query parameters: `registry_id`, `event_type`, `page`, `per_page`. Returns events, live `chain_integrity`, and `checkpoints`.
- `GET /api/audit/verify` — Runs full hash-chain link and digest verification.
- `POST /api/audit/checkpoint` — Creates an ML-DSA-65 signed snapshot anchored to the current chain head.
- `POST /api/audit/checkpoint/verify` — Verifies an independently exported checkpoint JSON against the live database.

### Cryptography & Benchmarks
- `GET /api/crypto/status` — Returns OpenSSL/cryptography backend details, ML-DSA-65 self-test, active public key metadata, and counters.
- `POST /api/crypto/self-test` — Runs deterministic FIPS 204 ML-DSA-65 self-test checks.
- `POST /api/crypto/demo-sign-verify` — Interactive SHA-256 + ML-DSA-65 sign/verify and tamper comparison on arbitrary demo text.
- `GET /api/benchmarks?iterations=20` — Executes live timings (5–100 iterations) for RSA-2048, ECDSA P-256, Ed25519, and ML-DSA-65.

## Error Codes
- `400 Bad Request` — Validation error (`field_errors` included) or malformed request.
- `404 Not Found` — Record or Registry ID does not exist.
- `409 Conflict` — Duplicate Registry ID or constraint violation.
- `503 Service Unavailable` — Optional QR PNG generator (`qrcode`) not installed.
