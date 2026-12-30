"""Shared pytest fixtures for QuantumShield Registry backend tests."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.utils.gov_auth import clear_all_rate_limits


class CsrfTestClient:
    """Thin wrapper around Flask test_client attaching X-CSRF-Token on cookie mutations."""

    def __init__(self, inner, csrf_token: str | None = None):
        self._inner = inner
        self.csrf_token = csrf_token

    def _inject(self, method: str, kwargs: dict) -> dict:
        if method in {"POST", "PUT", "PATCH", "DELETE"} and self.csrf_token:
            headers = dict(kwargs.get("headers") or {})
            headers.setdefault("X-CSRF-Token", self.csrf_token)
            kwargs = dict(kwargs, headers=headers)
        return kwargs

    def get(self, *args, **kwargs):
        return self._inner.get(*args, **kwargs)

    def post(self, *args, **kwargs):
        return self._inner.post(*args, **self._inject("POST", kwargs))

    def put(self, *args, **kwargs):
        return self._inner.put(*args, **self._inject("PUT", kwargs))

    def patch(self, *args, **kwargs):
        return self._inner.patch(*args, **self._inject("PATCH", kwargs))

    def delete(self, *args, **kwargs):
        return self._inner.delete(*args, **self._inject("DELETE", kwargs))

    def set_cookie(self, *args, **kwargs):
        return self._inner.set_cookie(*args, **kwargs)

    def delete_cookie(self, *args, **kwargs):
        return self._inner.delete_cookie(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def load_seeded_creds(app, filename: str = ".gov_demo_credentials.json") -> dict[str, dict]:
    path = Path(app.config["KEYS_DIR"]) / filename
    return json.loads(path.read_text(encoding="utf-8"))


def login_client(app, username: str, *, creds_file: str = ".gov_demo_credentials.json") -> CsrfTestClient:
    creds = load_seeded_creds(app, creds_file)
    c = app.test_client()
    resp = c.post(
        "/api/gov/auth/login",
        json={"username": username, "password": creds[username]["password"]},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.get_json()}"
    return CsrfTestClient(c, csrf_token=resp.get_json()["csrf_token"])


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
def vro_client(app):
    return login_client(app, "vro_gachibowli")


@pytest.fixture()
def mro_client(app):
    return login_client(app, "mro_serilingampally")


@pytest.fixture()
def collector_client(app):
    return login_client(app, "collector_hyderabad")


@pytest.fixture()
def state_hq_client(app):
    return login_client(app, "state_hq_admin")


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
