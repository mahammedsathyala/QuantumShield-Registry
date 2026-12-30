# QuantumShield Registry

**QuantumShield Registry** is a post-quantum secure land-title integrity, multi-role government workflow, and tamper-evident auditing platform built with **React + TypeScript + Tailwind CSS**, **Flask + SQLAlchemy + SQLite**, **Argon2id**, **SHA-256** canonical hashing, and real **FIPS 204 ML-DSA-65** (plus optional **Hybrid Ed25519 + ML-DSA-65**) digital signatures via `cryptography`.

> **Important Disclaimer:** This platform uses synthetic data exclusively. It is **not** connected to any real government land database. Cryptographic verification confirms data integrity since signing time only — not legal land ownership validation — and no algorithm is claimed to be unconditionally "quantum-proof."

---

## Core Capabilities

### 1. Post-Quantum Cryptographic Registry & QR Verification
- **Land Registration & Canonicalization:** Validates parcel fields, blocks unknown fields and duplicate parcels (`409 DUPLICATE`), normalizes Unicode NFC, generates unique `QS-YYYY-XXXXXXXX` Registry IDs, computes SHA-256 digests, and signs atomically with **ML-DSA-65 (FIPS 204)** or **Hybrid Ed25519 + ML-DSA-65**.
- **Ownership Transfers:** Two-step `Pending → Approved / Rejected` workflow chaining immutable signed versions (`VALID` vs `VALID_SUPERSEDED` via `?version=n`).
- **Live & Offline Verification:** Recomputes canonical SHA-256 from SQLite and verifies the detached ML-DSA-65 signature (`VALID`, `FAILED`, or `NOT FOUND`), plus stateless **offline JSON proof bundle** verification.
- **Privacy-Masked QR Verification:** QR codes encode only `/verify/{registry_id}` (no personal data or private keys); public views mask owner names.
- **Tamper-Evident Audit Trail:** Hash-linked SHA-256 audit log protected by SQLite append-only immutability triggers, **ML-DSA-65 signed chain-head checkpoints**, and non-destructive tamper/rewrite simulations.
- **Key Lifecycle & Live Benchmarks:** Encrypted AES-256-GCM local keystore (private keys never stored in SQLite), key pinning/rotation/revocation, and 100-trial live latency (`p95_ms`) comparisons (`RSA-2048`, `ECDSA P-256`, `Ed25519`, `ML-DSA-65`, `Hybrid`).

### 2. Multi-Role Government Authentication & RBAC (`/login` & `/gov/*`)
Always-enforced, database-backed authentication and strict jurisdiction isolation across four roles:

| Role | Scope | Core Capabilities |
| :--- | :--- | :--- |
| **`VRO`** *(Village Revenue Officer)* | Assigned Village | Enter village applications, upload supporting docs, initial verify, submit to MRO, track records. |
| **`MRO`** *(Mandal Revenue Officer)* | Assigned Mandal | Enter mandal records, review VRO submissions, verify & forward to District Collector, or request info. |
| **`DISTRICT_COLLECTOR`** | Assigned District | Monitor mandals/villages, review duplicate alerts, approve (signs clean records with ML-DSA-65), reject (mandatory reason), export District CSV, view district audit logs. |
| **`STATE_HQ`** | Statewide | Consolidated oversight & analytics, non-mandatory monitoring flags (decoupled from approval authority), live system metrics, Statewide CSV export, full audit trail, and officer account management. |

**Security Controls Implemented:**
- **Argon2id** password hashing (`argon2-cffi`; production `time_cost=2, memory_cost=65536, parallelism=2`; faster parameters strictly when `TESTING=True`).
- **DB-backed server sessions** (`gov_sessions`) storing SHA-256 token hashes only (`HttpOnly; SameSite=Lax; Secure` when HTTPS/`QS_COOKIE_SECURE=true`), 8-hour expiry, and session-revoking logout.
- **Role-tab enforcement** (`expected_role` checked server-side), **IP login rate limiting** (`12 / 5 min`), and **account lockout** (`5` failures → `15 min`).
- **Identity-verified password reset** (single-use 15-min token + 6-digit code, revokes all active sessions on reset).
- **Validated supporting document uploads** (`.pdf`, `.png`, `.jpg`, `.jpeg`, `.txt`, max 5 MB, UUID filenames, SHA-256 digest, `X-Content-Type-Options: nosniff`, jurisdiction-checked downloads).
- **Hash-linked `gov_audit_logs`** tracking logins, access denials, workflow transitions, and admin actions.

### 3. Unique Government Officer Identity Management
- System-generated, DB-unique Officer User IDs allocated atomically via `gov_officer_id_sequences`:
  - `VRO-YSR-0001`, `VRO-HYD-0001`
  - `MRO-YSR-0001`, `MRO-RRD-0001`
  - `DC-AP-0001`, `DC-TS-0001`
  - `STATE-ADMIN-0001`
- Duplicate officer names across villages/mandals/districts are supported; officer names are **never** used as unique login identifiers.
- Duplicate `official_email` or normalized SHA-256 `identity_ref_hash` (HRMS/service ref) is blocked with `409`.
- Newly created accounts default to `PENDING_ACTIVATION` until activated by a `STATE_HQ` administrator.
- Server generates CSPRNG temporary passwords (shown once) and forces password change on first login (`/gov/change-password`; protected APIs return `403 PASSWORD_CHANGE_REQUIRED` until updated).

### 4. Post-Login Enterprise Workspace Routes
- Role Dashboards: `/gov/vro`, `/gov/mro`, `/gov/collector`, `/gov/state-hq`
- Property Registry: `/gov/registry` (search, advanced filters, sort, pagination, slide-over preview, CSV export)
- Property Details: `/gov/properties/:id` (8 structured tabs, workflow stepper, checklist/confirmation modals)
- New Registration: `/gov/register` *(VRO/MRO)*
- Verification Workspace: `/gov/verification` (split-pane queue, checklist, remarks, confirmation dialogs)
- Document Vault: `/gov/documents`
- Reports & Analytics: `/gov/reports` (Bar, Donut, and Line charts computed strictly from live DB data)
- Notifications & Activity Center: `/gov/notifications` (filter, mark read, mark all read)
- Audit Logs: `/gov/audit` *(District Collector / State HQ)*
- Profile & Account Settings: `/gov/settings`
- Officer Identity & User Management: `/gov/admin/users` *(State HQ)*

### 5. VRO & Village Land Excel Report
Generate a formatted, formula-driven `.xlsx` workbook (`COUNTIFS` / `SUMIFS`, unit conversion to Sq. Yards & Acres, embedded Bar Chart) directly from SQLite:

```powershell
cd backend
python scripts/export_vro_village_excel.py
```

Outputs `reports/QuantumShield_VRO_Village_Land_Report.xlsx` with 4 sheets: `VRO Village Summary`, `Landowner Summary`, `All Gov Applications`, and `Signed PQC Land Records`.

---

## Project Structure

```
QuantumShield-Registry/
├── backend/
│   ├── app/
│   │   ├── audit/        # Hash-linked audit log & ML-DSA-65 signed checkpoints
│   │   ├── crypto/       # Canonical JSON, SHA-256, ML-DSA-65, Hybrid Ed25519, encrypted keystore
│   │   ├── models/       # Core registry models + 14 gov_* RBAC & officer identity tables
│   │   ├── routes/       # Modular Flask blueprints (incl. /api/gov/*)
│   │   ├── services/     # Registry, benchmarks, demo seeding, gov RBAC seeding
│   │   └── utils/        # Input validation, Argon2id auth, Officer ID generator
│   ├── scripts/          # export_vro_village_excel.py
│   ├── tests/            # Automated pytest suites (crypto, tamper, SRS, gov RBAC & Officer IDs)
│   ├── requirements.txt
│   └── run.py
├── frontend/
│   ├── public/           # Workflow overview video & generated visual assets
│   └── src/
│       ├── components/   # Reusable UI components & gov/ enterprise kit
│       ├── context/      # GovAuthContext (session management)
│       ├── layouts/      # Public console layout & collapsible GovLayout shell
│       ├── pages/        # HomePage, GovLoginPage, QR/Verify, and gov/ enterprise pages
│       └── services/     # Typed REST clients (api.ts, govApi.ts)
├── reports/              # Generated VRO & Village Excel snapshot (synthetic data)
├── Dockerfile
├── render.yaml           # Render Docker Blueprint
└── .gitignore
```

---

## Quick Start

### 1. Backend Setup (Python 3.11+)

```powershell
cd backend
pip install -r requirements.txt
python run.py
```

Starts Flask at `http://127.0.0.1:5000` (auto-migrates SQLite tables/indexes and serves `frontend/dist` when built).

- **Local Sample Officer Credentials:** On first startup, random passwords are generated **outside source code** into the git-ignored file `backend/instance/keys/.gov_demo_credentials.json` (never committed).
- **Optional Environment Variables:**
  - `QS_SECRET_KEY` — Required when `QS_ENV=production`.
  - `QS_KEYSTORE_PASSPHRASE` — Protects local AES-256-GCM encrypted keystores.
  - `QS_COOKIE_SECURE` — Set `true` behind HTTPS.
  - `QS_DEMO_USER_PASSWORD` — Override randomly generated seeded account passwords.
  - `QS_FRONTEND_URL` — Base URL encoded in verification QR codes (default: `http://localhost:5173`).
  - `QS_AUTH_ENFORCED` — Legacy `/api/*` RBAC toggle (defaults to `false` for console exploration; `/api/gov/*` **always** enforces DB-backed auth).

### 2. Frontend Setup (Node.js 18+)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api/*` to `http://127.0.0.1:5000`), or build for production:

```powershell
cd frontend
npm run typecheck
npm run build
```

When built, open `http://127.0.0.1:5000/login` directly from Flask.

### 3. Run Automated Tests

```powershell
cd backend
python -m pytest -v
```

Verified suites:
- Core registry, crypto, tamper detection, audit chain, lifecycle, and SRS acceptance tests (`100 / 100` passing).
- Government auth, RBAC, jurisdiction isolation, ML-DSA-65 approval flow, and Unique Officer Identity tests in `tests/test_gov_auth_rbac.py` (`11 / 11` passing).

### 4. Deployment (Docker / Render)
Use the included `Dockerfile` and `render.yaml` Blueprint (select **Runtime: Docker**, not Python).

---

## Prototype Limitations
- Password-reset previews (`demo_reset_preview`) are exposed only when `PROTOTYPE_MODE=True` because no SMTP server is configured.
- `csrf_token` is issued on login and `/api/gov/auth/me`, while mutating `/api/gov/*` requests currently rely on `SameSite=Lax` cookies and CORS origin restrictions rather than enforcing an `X-CSRF-Token` header check.
- Synthetic records and accounts are non-production; real government deployment would require Aadhaar/DigiLocker eKYC, HSM-backed key storage, PostgreSQL, and official revenue/sub-registrar integrations.

## License

MIT License
