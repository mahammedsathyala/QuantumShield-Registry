"""Shared pytest fixtures for QuantumShield Registry backend tests."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.utils.gov_auth import clear_all_rate_limits


@pytest.fixture()
def app():
    clear_all_rate_limits()
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)

        class IsolatedTestConfig(TestConfig):
            INSTANCE_DIR = tmp_path / "instance"
            KEYS_DIR = tmp_path / "instance" / "keys"
            KEYSTORE_PATH = tmp_path / "instance" / "keys" / "mldsa65_keystore.json"
            ED25519_KEYSTORE_PATH = tmp_path / "instance" / "keys" / "ed25519_keystore.json"
            KEYSTORE_PASSPHRASE = "pytest-isolated-passphrase"

        flask_app = create_app(IsolatedTestConfig)
        with flask_app.app_context():
            yield flask_app
            db.session.remove()
            db.drop_all()
    clear_all_rate_limits()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def sample_record_payload():
    return {
        "owner_full_name": "Arjun Mehta",
        "guardian_name": "Ramesh Mehta",
        "district": "Hyderabad",
        "mandal": "Serilingampally",
        "village": "Madhapur",
        "survey_number": "104/A",
        "plot_number": "P-42",
        "land_area": "300.50",
        "land_unit": "Sq. Yards",
        "land_classification": "Residential",
        "registration_date": "2026-11-15",
        "document_reference_number": "DOC-2026-TEST-001",
        "additional_notes": "Unit test synthetic parcel.",
    }
