"""Flask application factory for QuantumShield Registry."""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.exceptions import HTTPException

from app.config import Config
from app.crypto.hybrid_service import LocalEd25519KeyStore
from app.crypto.key_store import LocalMLDSAKeyStore
from app.extensions import db
from app.routes import (
    audit_bp,
    benchmarks_bp,
    crypto_bp,
    dashboard_bp,
    records_bp,
    system_bp,
)
from app.services.registry_service import ensure_active_public_key
from app.utils.validators import ValidationError


def _ensure_sqlite_columns() -> None:
    """Safely add newly introduced nullable columns on existing prototype SQLite DBs."""
    if not str(db.engine.url).startswith("sqlite"):
        return
    with db.engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(digital_signatures)")).fetchall()}
        migrations = {
            "signing_mode": "ALTER TABLE digital_signatures ADD COLUMN signing_mode VARCHAR(20) DEFAULT 'ML-DSA-65'",
            "classical_algorithm": "ALTER TABLE digital_signatures ADD COLUMN classical_algorithm VARCHAR(32)",
            "classical_public_key_b64": "ALTER TABLE digital_signatures ADD COLUMN classical_public_key_b64 TEXT",
            "classical_signature_b64": "ALTER TABLE digital_signatures ADD COLUMN classical_signature_b64 TEXT",
        }
        for col_name, ddl in migrations.items():
            if col_name not in cols:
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

    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    db.init_app(app)

    # Initialize local encrypted ML-DSA-65 keystore & optional Ed25519 hybrid companion keystore
    keystore = LocalMLDSAKeyStore(
        keystore_path=app.config["KEYSTORE_PATH"],
        passphrase=app.config.get("KEYSTORE_PASSPHRASE"),
    )
    app.extensions["keystore"] = keystore

    ed25519_keystore = LocalEd25519KeyStore(
        keystore_path=app.config["ED25519_KEYSTORE_PATH"],
        passphrase=app.config.get("KEYSTORE_PASSPHRASE"),
    )
    app.extensions["ed25519_keystore"] = ed25519_keystore

    # Register blueprints
    app.register_blueprint(system_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(records_bp)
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
      <p class="sub">ABHINAVA 2K26 • Team NEXORA • Problem Statement ABH26-QNT-G22</p>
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

    # Centralized error handlers
    @app.errorhandler(ValidationError)
    def handle_validation_error(exc: ValidationError):
        return jsonify({"error": str(exc), "field_errors": exc.field_errors}), 400

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        return jsonify({"error": exc.description or exc.name, "code": exc.code}), exc.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        app.logger.exception("Unhandled server exception: %s", exc)
        return jsonify({"error": "An unexpected internal server error occurred."}), 500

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
        ensure_active_public_key()

    return app
