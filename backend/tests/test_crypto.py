"""Cryptographic unit tests for SHA-256 canonicalization and FIPS 204 ML-DSA-65."""

from __future__ import annotations

import json

import pytest

from app.crypto.canonicalize import (
    canonicalize_json,
    compute_record_integrity_bundle,
    normalize_area,
    sha256_hex,
)
from app.crypto.mldsa_service import (
    EXPECTED_PUBLIC_KEY_BYTES,
    EXPECTED_SEED_BYTES,
    EXPECTED_SIGNATURE_BYTES,
    generate_keypair,
    get_backend_capabilities,
    run_self_test,
    sign_message,
    verify_signature,
)


def test_backend_supports_real_mldsa65():
    caps = get_backend_capabilities()
    assert caps["algorithm"] == "ML-DSA-65"
    assert caps["standard"] == "FIPS 204"
    assert caps["mldsa65_supported"] is True
    assert caps["public_key_size_bytes"] == EXPECTED_PUBLIC_KEY_BYTES
    assert caps["private_seed_size_bytes"] == EXPECTED_SEED_BYTES
    assert caps["signature_size_bytes"] == EXPECTED_SIGNATURE_BYTES
    assert caps["self_test"]["passed"] is True


def test_mldsa65_self_test_vector_checks():
    res = run_self_test()
    assert res["passed"] is True
    assert res["seed_deterministic"] is True
    assert res["valid_verification"] is True
    assert res["tampered_message_rejected"] is True
    assert res["wrong_context_rejected"] is True
    assert res["tampered_signature_rejected"] is True


def test_canonicalization_key_order_independent():
    a = {"b": "2", "a": "1", "c": "Hyderabad"}
    b = {"c": "Hyderabad", "a": "1", "b": "2"}
    assert canonicalize_json(a) == canonicalize_json(b)
    assert sha256_hex(canonicalize_json(a)) == sha256_hex(canonicalize_json(b))


def test_normalize_area():
    assert normalize_area("2.50") == "2.5"
    assert normalize_area("300.000") == "300"
    assert normalize_area(12) == "12"
    with pytest.raises(ValueError):
        normalize_area("0")
    with pytest.raises(ValueError):
        normalize_area("-5.2")
    with pytest.raises(ValueError):
        normalize_area("not-a-number")


def test_mldsa65_keygen_sign_verify_roundtrip():
    seed, pub_info = generate_keypair()
    assert len(seed) == 32
    assert len(pub_info.public_key_bytes) == 1952
    assert pub_info.algorithm == "ML-DSA-65"

    ctx = b"QuantumShield-Registry-v1"
    msg = b'{"owner":"Test","area":"100"}'
    sig = sign_message(seed, msg, context=ctx)
    assert len(sig) == 3309
    assert verify_signature(pub_info.public_key_bytes, sig, msg, context=ctx) is True


def test_mldsa65_rejects_wrong_key_and_corrupted_inputs():
    seed1, pub1 = generate_keypair()
    _, pub2 = generate_keypair()
    ctx = b"QuantumShield-Registry-v1"
    msg = b"authentic-land-record"
    sig = sign_message(seed1, msg, context=ctx)

    assert verify_signature(pub2.public_key_bytes, sig, msg, context=ctx) is False
    assert verify_signature(pub1.public_key_bytes, sig, msg + b" ", context=ctx) is False
    assert verify_signature(pub1.public_key_bytes, sig, msg, context=b"wrong-ctx") is False
    assert verify_signature(pub1.public_key_bytes, sig[:-1], msg, context=ctx) is False
    assert verify_signature(b"short", sig, msg, context=ctx) is False


def test_no_private_key_in_public_key_database_table(app, vro_client, sample_record_payload):
    resp = vro_client.post("/api/records", json=sample_record_payload)
    assert resp.status_code == 201
    text = json.dumps(resp.get_json()).lower()
    assert "private_key" not in text
    assert "encrypted_seed" not in text
    assert "seed_b64" not in text

    # Also verify /api/crypto/status never leaks seed
    status_resp = vro_client.get("/api/crypto/status")
    assert status_resp.status_code == 200
    status_text = json.dumps(status_resp.get_json()).lower()
    assert "encrypted_seed" not in status_text
    assert "private_bytes" not in status_text


def test_integrity_bundle_changes_on_single_character_edit():
    base = {"owner": "Asha", "area": "100", "survey": "12/A"}
    altered = {"owner": "Ashb", "area": "100", "survey": "12/A"}
    _, h1 = compute_record_integrity_bundle(base)
    _, h2 = compute_record_integrity_bundle(altered)
    assert h1 != h2
