"""Flask application factory for QuantumShield Registry."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.exceptions import HTTPException

from app.config import Config, is_localhost_url
from app.crypto.hybrid_service import LocalEd25519KeyStore
from app.crypto.key_store import LocalMLDSAKeyStore
from app.extensions import db
from app.models import gov_models as _gov_models  # noqa: F401
from app.models.models import LandRecord
from app.routes import (
    audit_bp,
    benchmarks_bp,
    crypto_bp,
    dashboard_bp,
    gov_bp,
    records_bp,
    system_bp,
    transfers_bp,
)
from app.services.demo_service import seed_demo_data
from app.services.gov_seed import ensure_gov_demo_seed
from app.services.registry_service import ensure_active_public_key
from app.utils.validators import ValidationError


def _ensure_sqlite_columns() -> None:
    """Safely add newly introduced nullable/defaulted columns on existing prototype SQLite DBs."""
    if not str(db.engine.url).startswith("sqlite"):
        return
    table_migrations = {
        "digital_signatures": {
            "signing_mode": "ALTER TABLE digital_signatures ADD COLUMN signing_mode VARCHAR(20) DEFAULT 'ML-DSA-65'",
            "classical_algorithm": "ALTER TABLE digital_signatures ADD COLUMN classical_algorithm VARCHAR(32)",
            "classical_public_key_b64": "ALTER TABLE digital_signatures ADD COLUMN classical_public_key_b64 TEXT",
            "classical_signature_b64": "ALTER TABLE digital_signatures ADD COLUMN classical_signature_b64 TEXT",
        },
        "land_records": {
            "state": "ALTER TABLE land_records ADD COLUMN state VARCHAR(80) DEFAULT 'Telangana'",
            "subdivision_no": "ALTER TABLE land_records ADD COLUMN subdivision_no VARCHAR(40) DEFAULT ''",
        },
        "record_versions": {
            "payload_schema": "ALTER TABLE record_versions ADD COLUMN payload_schema VARCHAR(32) DEFAULT 'qsr-record-v1'",
            "previous_version_hash": "ALTER TABLE record_versions ADD COLUMN previous_version_hash VARCHAR(64) DEFAULT '" + ("0" * 64) + "'",
            "transaction_id": "ALTER TABLE record_versions ADD COLUMN transaction_id VARCHAR(80)",
            "created_by": "ALTER TABLE record_versions ADD COLUMN created_by VARCHAR(80) DEFAULT 'system'",
        },
        "audit_logs": {
            "actor": "ALTER TABLE audit_logs ADD COLUMN actor VARCHAR(80) DEFAULT 'system'",
        },
        "gov_users": {
            "state": "ALTER TABLE gov_users ADD COLUMN state VARCHAR(80) DEFAULT 'Telangana'",
            "district": "ALTER TABLE gov_users ADD COLUMN district VARCHAR(100)",
            "mandal": "ALTER TABLE gov_users ADD COLUMN mandal VARCHAR(100)",
            "village": "ALTER TABLE gov_users ADD COLUMN village VARCHAR(100)",
            "account_status": "ALTER TABLE gov_users ADD COLUMN account_status VARCHAR(32) DEFAULT 'ACTIVE'",
            "identity_ref_hash": "ALTER TABLE gov_users ADD COLUMN identity_ref_hash VARCHAR(64)",
            "identity_ref_last4": "ALTER TABLE gov_users ADD COLUMN identity_ref_last4 VARCHAR(8)",
            "activated_by_id": "ALTER TABLE gov_users ADD COLUMN activated_by_id INTEGER",
            "activated_at": "ALTER TABLE gov_users ADD COLUMN activated_at DATETIME",
            "is_judge_account": "ALTER TABLE gov_users ADD COLUMN is_judge_account BOOLEAN DEFAULT 0",
        },
    }
    with db.engine.begin() as conn:
        for table_name, migrations in table_migrations.items():
            cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()}
            if not cols:
                continue
            for col_name, ddl in migrations.items():
                if col_name not in cols:
                    conn.execute(text(ddl))
        # Ensure DB-level uniqueness for Officer User ID and hashed identity verification ref
        gov_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(gov_users)")).fetchall()}
        if gov_cols:
            conn.execute(
                text("CREATE UNIQUE INDEX IF NOT EXISTS uq_gov_users_employee_code ON gov_users(employee_code)")
            )
            conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_gov_users_identity_ref_hash "
                    "ON gov_users(identity_ref_hash) WHERE identity_ref_hash IS NOT NULL"
                )
            )


IMMUTABLE_TABLES = ("record_versions", "audit_logs", "gov_audit_logs")


def get_postgres_immutability_trigger_sql(enabled: bool = True) -> list[str]:
    """Return idempotent PostgreSQL PL/pgSQL DDL blocking UPDATE/DELETE on append-only tables."""
    if not enabled:
        return [
            f"DROP TRIGGER IF EXISTS trg_{tbl}_immutable ON {tbl};"
            for tbl in IMMUTABLE_TABLES
        ]
    statements = [
        """
        CREATE OR REPLACE FUNCTION qs_block_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only/immutable (% denied)', TG_TABLE_NAME, TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """.strip()
    ]
    for tbl in IMMUTABLE_TABLES:
        statements.append(f"DROP TRIGGER IF EXISTS trg_{tbl}_immutable ON {tbl};")
        statements.append(
            f"CREATE TRIGGER trg_{tbl}_immutable "
            f"BEFORE UPDATE OR DELETE ON {tbl} "
            f"FOR EACH ROW EXECUTE FUNCTION qs_block_mutation();"
        )
    return statements


def _ensure_postgres_indexes() -> None:
    """Create partial unique indexes on PostgreSQL matching SQLite protections."""
    if not str(db.engine.url).startswith("postgresql"):
        return
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_gov_users_identity_ref_hash "
                "ON gov_users(identity_ref_hash) WHERE identity_ref_hash IS NOT NULL"
            )
        )


def _ensure_immutability_triggers(enabled: bool) -> None:
    """Install append-only triggers blocking UPDATE/DELETE on versions and audit logs (SQLite & Postgres)."""
    url = str(db.engine.url)
    if url.startswith("sqlite"):
        trigger_ddls = [
            "CREATE TRIGGER IF NOT EXISTS trg_record_versions_no_update BEFORE UPDATE ON record_versions BEGIN SELECT RAISE(ABORT, 'record_versions is immutable'); END;",
            "CREATE TRIGGER IF NOT EXISTS trg_record_versions_no_delete BEFORE DELETE ON record_versions BEGIN SELECT RAISE(ABORT, 'record_versions is immutable'); END;",
            "CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_update BEFORE UPDATE ON audit_logs BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END;",
            "CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_delete BEFORE DELETE ON audit_logs BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END;",
            "CREATE TRIGGER IF NOT EXISTS trg_gov_audit_logs_no_update BEFORE UPDATE ON gov_audit_logs BEGIN SELECT RAISE(ABORT, 'gov_audit_logs is append-only'); END;",
            "CREATE TRIGGER IF NOT EXISTS trg_gov_audit_logs_no_delete BEFORE DELETE ON gov_audit_logs BEGIN SELECT RAISE(ABORT, 'gov_audit_logs is append-only'); END;",
        ]
        drop_ddls = [
            "DROP TRIGGER IF EXISTS trg_record_versions_no_update;",
            "DROP TRIGGER IF EXISTS trg_record_versions_no_delete;",
            "DROP TRIGGER IF EXISTS trg_audit_logs_no_update;",
            "DROP TRIGGER IF EXISTS trg_audit_logs_no_delete;",
            "DROP TRIGGER IF EXISTS trg_gov_audit_logs_no_update;",
            "DROP TRIGGER IF EXISTS trg_gov_audit_logs_no_delete;",
        ]
        with db.engine.begin() as conn:
            for ddl in (trigger_ddls if enabled else drop_ddls):
                conn.execute(text(ddl))
    elif url.startswith("postgresql"):
        with db.engine.begin() as conn:
            for ddl in get_postgres_immutability_trigger_sql(enabled=enabled):
                conn.execute(text(ddl))


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure instance & key directories exist
    app.config["INSTANCE_DIR"].mkdir(parents=True, exist_ok=True)
    app.config["KEYS_DIR"].mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    env_name = str(app.config.get("ENVIRONMENT", "")).lower()
    frontend_base = str(app.config.get("FRONTEND_BASE_URL") or "").strip()
    if env_name in {"production", "prod"} and not app.config.get("TESTING"):
        if is_localhost_url(frontend_base):
            raise RuntimeError(
                "QS_FRONTEND_URL must be set to a non-localhost public URL when QS_ENV=production."
            )
    elif env_name == "prototype-production" and not app.config.get("TESTING"):
        if is_localhost_url(frontend_base):
            app.logger.warning(
                "QS_FRONTEND_URL is unset or points to localhost (%s). "
                "QR verification codes scanned on phones will NOT work until QS_FRONTEND_URL "
                "is set to your live Render URL (e.g. https://<your-app>.onrender.com).",
                frontend_base,
            )

    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}}, supports_credentials=True)
    db.init_app(app)

    # Initialize ML-DSA-65 keystore & optional Ed25519 companion keystore (env secrets preferred in prod)
    if env_name in {"production", "prod", "prototype-production"} and not app.config.get("TESTING"):
        if not app.config.get("MLDSA65_SEED_B64"):
            app.logger.warning(
                "QS_MLDSA65_SEED_B64 is not set. Signing keys will be stored on local disk "
                "and lost on Render restarts/redeploys. Set QS_MLDSA65_SEED_B64 (base64 of 32 bytes)."
            )

    keystore = LocalMLDSAKeyStore(
        keystore_path=app.config["KEYSTORE_PATH"],
        passphrase=app.config.get("KEYSTORE_PASSPHRASE"),
        env_seed_b64=app.config.get("MLDSA65_SEED_B64"),
    )
    app.extensions["keystore"] = keystore

    ed25519_keystore = LocalEd25519KeyStore(
        keystore_path=app.config["ED25519_KEYSTORE_PATH"],
        passphrase=app.config.get("KEYSTORE_PASSPHRASE"),
        env_seed_b64=app.config.get("ED25519_SEED_B64"),
    )
    app.extensions["ed25519_keystore"] = ed25519_keystore

    # Register blueprints
    app.register_blueprint(system_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(records_bp)
    app.register_blueprint(transfers_bp)
    app.register_blueprint(gov_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(crypto_bp)
    app.register_blueprint(benchmarks_bp)

    frontend_dist = Path(app.root_path).resolve().parent.parent / "frontend" / "dist"

    @app.route("/")
    @app.route("/<path:path>")
    def serve_root_or_spa(path: str = ""):
        # Never intercept missing /api/* endpoints — return structured JSON 404
        if path.startswith("api/"):
            return jsonify({"code": 404, "error": f"API endpoint '/{path}' not found."}), 404

        # If the React frontend has been built into frontend/dist, serve it directly
        index_file = frontend_dist / "index.html"
        if index_file.exists():
            if path:
                candidate = (frontend_dist / path).resolve()
                if candidate.is_file() and frontend_dist in candidate.parents:
                    return send_from_directory(frontend_dist, path)
            return send_from_directory(frontend_dist, "index.html")

        # Otherwise return a helpful root status response instead of a 404
        if path:
            return jsonify({"code": 404, "error": f"Path '/{path}' not found. Frontend is not built yet."}), 404

        frontend_url = app.config["FRONTEND_BASE_URL"]
        endpoints = [
            ("/api/health", "Backend & ML-DSA-65 runtime health check"),
            ("/api/dashboard", "Live dashboard statistics from SQLite"),
            ("/api/records", "List registered synthetic land records"),
            ("/api/crypto/status", "Active ML-DSA-65 public key & self-test status"),
            ("/api/audit", "Tamper-evident hash-linked audit trail"),
            ("/api/benchmarks?iterations=10", "Live RSA-2048 vs ECDSA vs Ed25519 vs ML-DSA-65 benchmark"),
            ("/api/settings", "Runtime configuration & prototype limitations"),
        ]

        if "text/html" not in (request.headers.get("Accept") or ""):
            return jsonify(
                {
                    "app": app.config["APP_NAME"],
                    "status": "running",
                    "version": app.config["APP_VERSION"],
                    "signature_algorithm": app.config["SIGNATURE_ALGORITHM"],
                    "hash_algorithm": app.config["HASH_ALGORITHM"],
                    "frontend_dev_url": frontend_url,
                    "endpoints": [e[0] for e in endpoints],
                    "note": "API server is running. Start the React UI via 'cd frontend && npm install && npm run dev' or build it with 'npm run build'.",
                }
            )

        links_html = "".join(
            f'<li><a href="{href}"><code>{href}</code></a><span>{desc}</span></li>'
            for href, desc in endpoints
        )
        html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>QuantumShield Registry — Backend API Running</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0B1220; color: #E2E8F0; min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px; }}
    .card {{ width: 100%; max-width: 720px; background: #FFFFFF; color: #0F172A; border-radius: 10px; overflow: hidden; box-shadow: 0 20px 50px rgba(0,0,0,0.4); }}
    .head {{ background: #0F172A; color: #FFFFFF; padding: 24px 28px; border-bottom: 3px solid #2563EB; }}
    .badge {{ display: inline-block; font-size: 11px; font-weight: 600; background: #1D4ED8; color: #DBEAFE; padding: 3px 10px; border-radius: 999px; letter-spacing: 0.04em; text-transform: uppercase; margin-bottom: 10px; }}
    h1 {{ margin: 0; font-size: 22px; }}
    .sub {{ margin: 6px 0 0; font-size: 13px; color: #94A3B8; }}
    .body {{ padding: 24px 28px; }}
    .ok {{ background: #ECFDF5; border: 1px solid #A7F3D0; color: #065F46; padding: 12px 14px; border-radius: 6px; font-size: 13px; margin-bottom: 18px; }}
    .info {{ background: #EFF6FF; border: 1px solid #BFDBFE; color: #1E3A8A; padding: 12px 14px; border-radius: 6px; font-size: 13px; margin-bottom: 20px; line-height: 1.5; }}
    h2 {{ font-size: 13px; text-transform: uppercase; letter-spacing: 0.05em; color: #475569; margin: 0 0 10px; }}
    ul {{ list-style: none; padding: 0; margin: 0; border: 1px solid #E2E8F0; border-radius: 6px; overflow: hidden; }}
    li {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 14px; border-bottom: 1px solid #F1F5F9; font-size: 13px; flex-wrap: wrap; }}
    li:last-child {{ border-bottom: none; }}
    a {{ color: #1D4ED8; text-decoration: none; font-weight: 600; }}
    a:hover {{ text-decoration: underline; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; }}
    li span {{ color: #64748B; font-size: 12px; }}
    pre {{ background: #0F172A; color: #E2E8F0; padding: 10px 12px; border-radius: 6px; font-size: 12px; overflow-x: auto; margin: 8px 0 0; }}
    .foot {{ padding: 12px 28px; background: #F8FAFC; border-top: 1px solid #E2E8F0; font-size: 11px; color: #64748B; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="head">
      <div class="badge">ML-DSA-65 (FIPS 204) • SHA-256</div>
      <h1>QuantumShield Registry — API Server</h1>
      <p class="sub">ML-DSA-65 • Post-Quantum Land-Title Integrity Registry</p>
    </div>
    <div class="body">
      <div class="ok"><strong>Backend is running properly.</strong> Flask REST API is live on this port (<code>127.0.0.1:5000</code>).</div>
      <div class="info">
        <strong>To open the full React Dashboard UI:</strong><br/>
        Run the frontend dev server in a second terminal and open <a href="{frontend_url}"><code>{frontend_url}</code></a>:
        <pre>cd frontend
npm install
npm run dev</pre>
      </div>
      <h2>Live REST API Endpoints</h2>
      <ul>{links_html}</ul>
    </div>
    <div class="foot">Synthetic prototype only • No real government land database integration.</div>
  </div>
</body>
</html>"""
        return html, 200, {"Content-Type": "text/html; charset=utf-8"}

    # Centralized error handlers with SRS Table 2 error_code + correlation_id (FR-19)
    def _error_response(error_code: str, message: str, status: int, extra: dict | None = None):
        corr_id = f"ERR-{uuid.uuid4().hex[:10].upper()}"
        body = {"error_code": error_code, "error": message, "correlation_id": corr_id}
        if extra:
            body.update(extra)
        return jsonify(body), status

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc: ValidationError):
        return _error_response("VALIDATION_ERROR", str(exc), 400, {"field_errors": exc.field_errors})

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        code_map = {
            400: "VALIDATION_ERROR",
            401: "AUTH_REQUIRED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "STATE_CONFLICT",
            503: "CRYPTO_UNAVAILABLE",
        }
        return _error_response(
            code_map.get(exc.code or 500, "INTERNAL_ERROR"),
            exc.description or exc.name,
            exc.code or 500,
            {"code": exc.code},
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        app.logger.exception("Unhandled server exception: %s", exc)
        return _error_response("INTERNAL_ERROR", "An unexpected internal server error occurred.", 500)

    # Security headers on every API response
    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    with app.app_context():
        db.create_all()
        _ensure_sqlite_columns()
        _ensure_postgres_indexes()
        _ensure_immutability_triggers(bool(app.config.get("ENABLE_IMMUTABILITY_TRIGGERS", True)))
        ensure_active_public_key()
        ensure_gov_demo_seed()
        if app.config.get("AUTO_SEED_DEMO", False) and LandRecord.query.count() == 0:
            seed_demo_data()

    return app
