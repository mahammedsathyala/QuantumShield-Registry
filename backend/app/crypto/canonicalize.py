"""Deterministic JSON canonicalization and SHA-256 hashing utilities.

Canonicalization guarantees that logically identical land record payloads
always produce the exact same byte sequence and SHA-256 digest regardless
of JSON key order or insignificant whitespace.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import Any


def normalize_area(value: str | int | float | Decimal) -> str:
    """Normalize numeric land area into a canonical decimal string.

    Examples:
        "2.50" -> "2.5"
        2.0    -> "2"
        "0.750" -> "0.75"
    """
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid land area value: {value!r}") from exc

    if not dec.is_finite() or dec <= 0:
        raise ValueError("Land area must be a positive finite number.")

    normalized = dec.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def canonicalize_json(payload: dict[str, Any]) -> str:
    """Serialize a dictionary into canonical UTF-8 JSON (RFC 8785-inspired).

    - Keys sorted lexicographically
    - Compact separators (no extraneous spaces)
    - UTF-8 characters preserved (ensure_ascii=False)
    """
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(data: bytes | str) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of bytes or UTF-8 string."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def compute_record_integrity_bundle(fields: dict[str, Any]) -> tuple[str, str]:
    """Return (canonical_json_string, sha256_hex_digest) for a record payload."""
    canonical_str = canonicalize_json(fields)
    digest = sha256_hex(canonical_str)
    return canonical_str, digest
