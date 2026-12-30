# QuantumShield Registry

**ABHINAVA 2K26 Hackathon — Team NEXORA**  
**Problem Statement ID:** `ABH26-QNT-G22`  
**Domain:** Quantum Security in Governance

QuantumShield Registry is a quantum-resistant land title registry security prototype built with **React + TypeScript + Tailwind CSS**, **Flask + SQLAlchemy + SQLite**, **SHA-256** canonical hashing, and real **FIPS 204 ML-DSA-65** post-quantum digital signatures via `cryptography 49.0.0` (OpenSSL 4.0.1).

> **Important Disclaimer:** This platform uses synthetic/demo data exclusively. It is **not** connected to any real government land database. Cryptographic verification confirms data integrity since signing time only — not legal land ownership validation — and no algorithm is claimed to be unconditionally "quantum-proof."

---

## Key Capabilities

- **Synthetic Land Registration:** Validates 13 parcel fields, normalizes & canonicalizes payloads, generates unique `QS-YYYY-XXXXXXXX` Registry IDs, computes SHA-256 digests, and signs atomically with **ML-DSA-65 (FIPS 204)**.
- **Live Record Verification:** Recomputes canonical SHA-256 directly from SQLite and verifies the detached 3,309-byte ML-DSA-65 signature (`VALID`, `FAILED`, or `NOT FOUND`).
- **Controlled Tamper-Detection Sandbox:** Demonstrates unauthorized field edits and signature bit flips without altering stored database records.
- **QR Verification:** Generates QR codes embedding only the public `/verify/{registry_id}` URL (no private keys or personal data).
- **Tamper-Evident Audit Trail:** Hash-linked SHA-256 event log protected by exportable **ML-DSA-65 signed chain-head checkpoints** to detect full-database history rewrites.
- **Cryptographic Security Module:** Runtime ML-DSA-65 status, FIPS 204 self-test, public key fingerprint, and interactive hash/sign/tamper lab.
- **Live Performance Benchmark:** Measures real host timings and artifact sizes comparing `RSA-2048`, `ECDSA (P-256)`, `Ed25519`, and `ML-DSA-65 (FIPS 204)`.

---

## Project Structure

```
QuantumShield-Registry/
├── backend/
│   ├── app/
│   │   ├── audit/        # Hash-linked audit log & ML-DSA-65 signed checkpoints
│   │   ├── crypto/       # Canonical JSON, SHA-256, ML-DSA-65, encrypted dev keystore
│   │   ├── models/       # SQLAlchemy ORM models (no private keys in SQLite)
│   │   ├── routes/       # Modular Flask REST API blueprints
│   │   ├── services/     # Registry, live benchmarks, synthetic demo seeding
│   │   └── utils/        # Strict input validation
│   ├── tests/            # 83 automated pytest tests (incl. 63 tamper scenarios)
│   ├── requirements.txt
│   └── run.py
├── frontend/
│   ├── src/
│   │   ├── components/   # Reusable sidebar, header, cards, badges, hash display
│   │   ├── layouts/      # Persistent enterprise console layout
│   │   ├── pages/        # All 10 dedicated tabs + record detail + public QR verify
│   │   ├── services/     # Typed REST API client
│   │   ├── types/        # Shared TypeScript interfaces
│   │   └── utils/        # Formatting & JSON checkpoint export helpers
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   ├── architecture.md
│   ├── api-documentation.md
│   ├── security.md
│   └── testing-report.md
├── .gitignore
└── LICENSE
```

---

## Quick Start

### 1. Backend Setup (Python 3.11+)

```powershell
cd backend
pip install -r requirements.txt
python run.py
```

The Flask API starts at `http://127.0.0.1:5000`.  
Optional environment variables:
- `QS_KEYSTORE_PASSPHRASE` — Passphrase protecting the local AES-256-GCM encrypted ML-DSA-65 keystore (defaults to auto-generated git-ignored `backend/instance/keys/.dev_master_key`).
- `QS_FRONTEND_URL` — Base URL encoded into verification QR codes (default: `http://localhost:5173`).

### 2. Run Automated Tests

```powershell
cd backend
python -m pytest -v
```

Latest verified run: **83 passed in 25.91s** (see [docs/testing-report.md](docs/testing-report.md)).

### 3. Frontend Setup (Node.js LTS 18+)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:5000`.

---

## Documentation

- [Architecture Overview](docs/architecture.md)
- [REST API Documentation](docs/api-documentation.md)
- [Security & Limitations](docs/security.md)
- [Automated Testing & Benchmark Report](docs/testing-report.md)

## License

MIT License — Team NEXORA, ABHINAVA 2K26 Hackathon.
