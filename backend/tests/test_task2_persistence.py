"""Task 2 Persistence tests: Postgres URL normalization, triggers, env signing keys, and auto-seed."""

from __future__ import annotations

import base64
import json
import logging
import secrets
import tempfile
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from app import create_app, get_postgres_immutability_trigger_sql
from app.config import TestConfig, normalize_database_url
from app.extensions import db
from app.models.gov_models import GovAuditLog
from app.models.models import AuditLog, LandRecord


def _load_creds(app) -> dict[str, dict]:
    path = Path(app.config["KEYS_DIR"]) / ".gov_demo_credentials.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_normalize_database_url_for_postgres_and_sqlite():
    assert normalize_database_url("postgres://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert normalize_database_url("postgresql://user:pass@host:5432/db") == "postgresql+psycopg://user:pass@host:5432/db"
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert normalize_database_url("sqlite:///tmp/test.db") == "sqlite:///tmp/test.db"
    assert normalize_database_url(None).startswith("sqlite:///")
    assert normalize_database_url("").startswith("sqlite:///")


def test_postgres_immutability_trigger_sql_covers_all_append_only_tables():
    enable_sql = "\n".join(get_postgres_immutability_trigger_sql(enabled=True))
    assert "CREATE OR REPLACE FUNCTION qs_block_mutation()" in enable_sql
    assert "RAISE EXCEPTION" in enable_sql
    assert "LANGUAGE plpgsql" in enable_sql
    for table in ("record_versions", "audit_logs", "gov_audit_logs"):
        assert f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table};" in enable_sql
        assert f"CREATE TRIGGER trg_{table}_immutable BEFORE UPDATE OR DELETE ON {table}" in enable_sql

    disable_sql = "\n".join(get_postgres_immutability_trigger_sql(enabled=False))
    for table in ("record_versions", "audit_logs", "gov_audit_logs"):
        assert f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table};" in disable_sql


def test_sqlite_trigger_blocks_gov_audit_logs_update_and_delete(app):
    with app.app_context():
        entry = GovAuditLog.query.first()
        assert entry is not None

        entry.action = "TAMPERED_ACTION"
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        entry = GovAuditLog.query.first()
        db.session.delete(entry)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_env_signing_keys_persist_across_wiped_disk_restarts_and_never_leak(caplog):
    mldsa_seed = secrets.token_bytes(32)
    ed_seed = secrets.token_bytes(32)
    mldsa_b64 = base64.b64encode(mldsa_seed).decode("ascii")
    ed_b64 = base64.b64encode(ed_seed).decode("ascii")

    with tempfile.TemporaryDirectory() as shared_db_dir, tempfile.TemporaryDirectory() as disk1, tempfile.TemporaryDirectory() as disk2:
        db_file = Path(shared_db_dir) / "shared.db"
        db_uri = f"sqlite:///{db_file.as_posix()}"

        class Boot1Config(TestConfig):
            SQLALCHEMY_DATABASE_URI = db_uri
            INSTANCE_DIR = Path(disk1) / "instance"
            KEYS_DIR = Path(disk1) / "instance" / "keys"
            KEYSTORE_PATH = Path(disk1) / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = Path(disk1) / "instance" / "keys" / "ed25519_keystore.json"
            MLDSA65_SEED_B64 = mldsa_b64
            ED25519_SEED_B64 = ed_b64

        with caplog.at_level(logging.DEBUG):
            app1 = create_app(Boot1Config)
        with app1.app_context():
            creds1 = _load_creds(app1)
            c1 = app1.test_client()
            l1 = c1.post("/api/gov/auth/login", json={"username": "vro_gachibowli", "password": creds1["vro_gachibowli"]["password"]})
            csrf1 = l1.get_json()["csrf_token"]

            # Sign both ML-DSA-65 and Hybrid records
            r_pq = c1.post(
                "/api/records",
                headers={"X-CSRF-Token": csrf1},
                json={
                    "owner_full_name": "Restart Persist Owner",
                    "guardian_name": "Persist Guardian",
                    "district": "Hyderabad",
                    "mandal": "Serilingampally",
                    "village": "Gachibowli",
                    "survey_number": "401/P",
                    "plot_number": "P-1",
                    "land_area": "300",
                    "land_unit": "Sq. Yards",
                    "land_classification": "Residential",
                    "registration_date": "2026-12-01",
                    "document_reference_number": "DOC-PERSIST-1",
                    "signing_mode": "hybrid",
                },
            )
            assert r_pq.status_code == 201
            reg_id = r_pq.get_json()["record"]["registry_id"]
            key_id_1 = r_pq.get_json()["record"]["key_id"]

            # Ensure unencrypted seed files are NOT written when loaded from env secrets
            assert not Path(disk1, "instance", "keys", "mldsa65_keystore.json").exists()
            assert not Path(disk1, "instance", "keys", "ed25519_keystore.json").exists()

            status1 = c1.get("/api/crypto/status")
            assert status1.status_code == 200
            status_body = status1.get_json()
            assert status_body["active_key"]["storage_mode"] == "environment_secret (QS_MLDSA65_SEED_B64)"
            assert status_body["active_key"]["stored_in_database"] is False
            assert mldsa_b64 not in json.dumps(status_body)
            assert ed_b64 not in json.dumps(status_body)

            db.session.remove()
            db.engine.dispose()

        # Simulate Render restart with completely fresh ephemeral disk (disk2) + same DB & env seeds
        class Boot2Config(TestConfig):
            SQLALCHEMY_DATABASE_URI = db_uri
            INSTANCE_DIR = Path(disk2) / "instance"
            KEYS_DIR = Path(disk2) / "instance" / "keys"
            KEYSTORE_PATH = Path(disk2) / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = Path(disk2) / "instance" / "keys" / "ed25519_keystore.json"
            MLDSA65_SEED_B64 = mldsa_b64
            ED25519_SEED_B64 = ed_b64

        with caplog.at_level(logging.DEBUG):
            app2 = create_app(Boot2Config)
        with app2.app_context():
            key_id_2, _ = app2.extensions["keystore"].ensure_initialized()
            assert key_id_2 == key_id_1

            c2 = app2.test_client()
            ver = c2.post(f"/api/records/{reg_id}/verify")
            assert ver.status_code == 200
            vbody = ver.get_json()
            assert vbody["final_status"] == "VALID"
            assert vbody["signature_valid"] is True
            assert vbody["classical_signature_valid"] is True
            assert vbody["key_pin_verified"] is True

            # Confirm secrets never appeared in any log message
            for rec in caplog.records:
                assert mldsa_b64 not in rec.getMessage()
                assert ed_b64 not in rec.getMessage()

            db.session.remove()
            db.drop_all()
            db.engine.dispose()


def test_invalid_env_seed_raises_without_leaking_secret():
    from app.crypto.key_store import _decode_env_seed_b64

    bad_secret = "not-valid-base64-$$$-secret-value"
    with pytest.raises(ValueError) as exc_info:
        _decode_env_seed_b64(bad_secret, "QS_MLDSA65_SEED_B64", expected_len=32)
    assert "QS_MLDSA65_SEED_B64" in str(exc_info.value)
    assert bad_secret not in str(exc_info.value)

    short_b64 = base64.b64encode(b"too-short-secret").decode("ascii")
    with pytest.raises(ValueError) as exc_info2:
        _decode_env_seed_b64(short_b64, "QS_MLDSA65_SEED_B64", expected_len=32)
    assert "32 bytes" in str(exc_info2.value)
    assert short_b64 not in str(exc_info2.value)


def test_auto_seed_runs_once_on_empty_db_and_is_idempotent():
    with tempfile.TemporaryDirectory() as shared_db_dir, tempfile.TemporaryDirectory() as disk:
        db_file = Path(shared_db_dir) / "autoseed.db"
        db_uri = f"sqlite:///{db_file.as_posix()}"

        class AutoSeedConfig(TestConfig):
            SQLALCHEMY_DATABASE_URI = db_uri
            INSTANCE_DIR = Path(disk) / "instance"
            KEYS_DIR = Path(disk) / "instance" / "keys"
            KEYSTORE_PATH = Path(disk) / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = Path(disk) / "instance" / "keys" / "ed25519_keystore.json"
            KEYSTORE_PASSPHRASE = "autoseed-test-passphrase"
            AUTO_SEED_DEMO = True

        app1 = create_app(AutoSeedConfig)
        with app1.app_context():
            assert LandRecord.query.count() == 6
            assert AuditLog.query.count() >= 6
            # Wrong role calling manual seed endpoint still receives 403
            creds = _load_creds(app1)
            c = app1.test_client()
            l_vro = c.post("/api/gov/auth/login", json={"username": "vro_gachibowli", "password": creds["vro_gachibowli"]["password"]})
            vro_csrf = l_vro.get_json()["csrf_token"]
            assert c.post("/api/demo/seed", headers={"X-CSRF-Token": vro_csrf}).status_code == 403
            db.session.remove()
            db.engine.dispose()

        # Second startup against the same DB does NOT duplicate seeded records
        app2 = create_app(AutoSeedConfig)
        with app2.app_context():
            assert LandRecord.query.count() == 6
            db.session.remove()
            db.drop_all()
            db.engine.dispose()


def test_prod_warns_when_env_signing_key_missing(caplog):
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)

        class ProdNoKeyConfig(TestConfig):
            TESTING = False
            ENVIRONMENT = "prototype-production"
            FRONTEND_BASE_URL = "https://quantumshield.onrender.com"
            MLDSA65_SEED_B64 = None
            INSTANCE_DIR = tmp_path / "instance"
            KEYS_DIR = tmp_path / "instance" / "keys"
            KEYSTORE_PATH = tmp_path / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = tmp_path / "instance" / "keys" / "ed25519_keystore.json"
            KEYSTORE_PASSPHRASE = "prod-no-key-passphrase"

        with caplog.at_level(logging.WARNING):
            p_app = create_app(ProdNoKeyConfig)
        assert any("QS_MLDSA65_SEED_B64" in rec.message for rec in caplog.records)
        with p_app.app_context():
            db.session.remove()
            db.drop_all()
