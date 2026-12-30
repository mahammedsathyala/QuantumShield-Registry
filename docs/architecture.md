# Architecture — QuantumShield Registry

**Problem Statement:** ABH26-QNT-G22 (Quantum Security in Governance)  
**Event:** ABHINAVA 2K26 Hackathon — Team NEXORA

## 1. System Overview

QuantumShield Registry separates presentation, API orchestration, cryptographic operations, audit chaining, and persistence into clear layers:

```
React + Vite + TypeScript + Tailwind (frontend/)
            │  REST JSON (/api/*)
            ▼
Flask Application Factory (backend/app/__init__.py)
   ├── Routes (records, audit, dashboard, crypto, benchmarks, system)
   ├── Services (registry_service, benchmark_service, demo_service)
   ├── Crypto Layer (canonicalize.py, mldsa_service.py, key_store.py)
   ├── Audit Layer (audit_service.py — hash-linked + signed checkpoints)
   └── SQLAlchemy ORM (models.py → SQLite prototype DB)
```

## 2. Database Schema (SQLite Prototype)

| Table | Purpose |
|---|---|
| `land_records` | Registered synthetic land parcels, canonical JSON payload, SHA-256 hash, signature/verification status |
| `public_keys` | ML-DSA-65 public verification keys, SHA-256 fingerprints, status, metadata (never private keys) |
| `digital_signatures` | Detached ML-DSA-65 signatures (3,309 bytes) linked to `land_records` and `public_keys` |
| `record_versions` | Immutable per-version snapshots of canonical JSON, hash, and signature references |
| `verification_logs` | Every live, QR, and sandbox tamper verification attempt with original/calculated hashes |
| `audit_logs` | Hash-linked tamper-evident event trail (`previous_event_hash` → `current_event_hash`) |
| `audit_checkpoints` | ML-DSA-65 signed snapshots of the audit chain head for external anchoring |

## 3. Canonicalization & Signing Flow

1. User submits parcel fields via `POST /api/records`.
2. `validators.py` validates every required field, decimal area, unit, classification, and ISO date.
3. `canonicalize.py` normalizes numeric area (e.g., `"300.50"` → `"300.5"`) and serializes fields using sorted-key compact UTF-8 JSON.
4. SHA-256 digest is computed from the canonical UTF-8 bytes.
5. `key_store.py` signs the canonical UTF-8 bytes with **ML-DSA-65 (FIPS 204)** using domain-separated context `b"QuantumShield-Registry-v1"`.
6. Record, signature, version snapshot, `RECORD_REGISTERED`, and `RECORD_SIGNED` audit events commit atomically in a single SQLAlchemy transaction.
