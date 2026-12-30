"""Input validation helpers for land registry endpoints."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

from app.crypto.canonicalize import normalize_area

VALID_LAND_UNITS = {"Sq. Yards", "Sq. Feet", "Sq. Meters", "Acres", "Hectares", "Guntas", "Cents"}
VALID_LAND_CLASSIFICATIONS = {
    "Residential",
    "Agricultural",
    "Commercial",
    "Industrial",
    "Government / Public",
    "Mixed Use",
}

REGISTRY_ID_PATTERN = re.compile(r"^QS[R]?-\d{4}-[A-Z0-9]{4,12}$")

ALLOWED_REGISTRATION_FIELDS = {
    "state",
    "owner_full_name",
    "guardian_name",
    "district",
    "mandal",
    "village",
    "survey_number",
    "subdivision_no",
    "plot_number",
    "land_area",
    "land_unit",
    "land_classification",
    "registration_date",
    "document_reference_number",
    "additional_notes",
    "is_demo_data",
    "signing_mode",
    "change_summary",
}

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def mask_owner_name(name: str) -> str:
    """Mask personal owner name for privacy-limited public verification views (SRS NFR-18)."""
    if not name:
        return "—"
    parts = name.strip().split()
    masked = []
    for part in parts:
        if len(part) <= 1:
            masked.append(part)
        elif len(part) == 2:
            masked.append(part[0] + "*")
        else:
            masked.append(part[0] + "*" * min(len(part) - 1, 4))
    return " ".join(masked)


class ValidationError(ValueError):
    """Structured validation error carrying per-field messages."""

    def __init__(self, message: str, field_errors: dict[str, str] | None = None):
        super().__init__(message)
        self.field_errors = field_errors or {}


def _clean_text(value: object, max_len: int, allow_newlines: bool = False) -> str:
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)):
        raise ValueError("Must be a text value.")
    text = unicodedata.normalize("NFC", str(value).strip())
    if _CONTROL_CHAR_RE.search(text) or (not allow_newlines and ("\n" in text or "\r" in text)):
        raise ValueError("Contains unsupported control characters.")
    if len(text) > max_len:
        raise ValueError(f"Must not exceed {max_len} characters.")
    return text


def validate_registration_payload(data: dict | None, partial: bool = False) -> dict:
    """Validate and normalize land registration input fields (SRS FR-03)."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a valid JSON object.")

    errors: dict[str, str] = {}
    cleaned: dict[str, str] = {}

    # Reject unknown fields (SRS FR-03 step 1)
    unknown = sorted(set(data.keys()) - ALLOWED_REGISTRATION_FIELDS)
    if unknown:
        for field_name in unknown:
            errors[field_name] = f"Unknown field '{field_name}' is not allowed."
        raise ValidationError("Validation failed: unknown fields supplied.", errors)

    # Optional SRS fields with clean defaults for backward compatibility
    if not partial or "state" in data:
        try:
            state_val = _clean_text(data.get("state"), 80) if data.get("state") is not None else ""
            cleaned["state"] = state_val or "Telangana"
        except ValueError as exc:
            errors["state"] = str(exc)

    if not partial or "subdivision_no" in data:
        try:
            cleaned["subdivision_no"] = _clean_text(data.get("subdivision_no", ""), 40)
        except ValueError as exc:
            errors["subdivision_no"] = str(exc)

    required_text_fields = {
        "owner_full_name": ("Owner Full Name", 160),
        "guardian_name": ("Father / Guardian Name", 160),
        "district": ("District", 100),
        "mandal": ("Mandal", 100),
        "village": ("Village", 100),
        "survey_number": ("Survey Number", 64),
        "plot_number": ("Plot Number", 64),
        "document_reference_number": ("Document Reference Number", 80),
    }

    for field, (label, max_len) in required_text_fields.items():
        if partial and field not in data:
            continue
        try:
            val = _clean_text(data.get(field), max_len)
        except ValueError as exc:
            errors[field] = str(exc)
            continue
        if not val:
            errors[field] = f"{label} is required."
        elif field == "owner_full_name" and len(val) < 2:
            errors[field] = "Owner Full Name must be at least 2 characters."
        else:
            cleaned[field] = val

    # Land Area
    if not partial or "land_area" in data:
        raw_area = data.get("land_area")
        if raw_area is None or str(raw_area).strip() == "":
            errors["land_area"] = "Land Area is required."
        else:
            try:
                dec = Decimal(str(raw_area).strip())
                if not dec.is_finite() or dec <= 0:
                    errors["land_area"] = "Land Area must be a positive number."
                elif dec > Decimal("1000000"):
                    errors["land_area"] = "Land Area exceeds realistic prototype limit (1,000,000)."
                else:
                    cleaned["land_area"] = normalize_area(dec)
            except (InvalidOperation, ValueError):
                errors["land_area"] = "Land Area must be a valid decimal number."

    # Land Unit
    if not partial or "land_unit" in data:
        unit = _clean_text(data.get("land_unit"), 32) if data.get("land_unit") is not None else ""
        if not unit:
            errors["land_unit"] = "Land Unit is required."
        elif unit not in VALID_LAND_UNITS:
            errors["land_unit"] = f"Land Unit must be one of: {', '.join(sorted(VALID_LAND_UNITS))}."
        else:
            cleaned["land_unit"] = unit

    # Land Classification
    if not partial or "land_classification" in data:
        cls = _clean_text(data.get("land_classification"), 64) if data.get("land_classification") is not None else ""
        if not cls:
            errors["land_classification"] = "Land Classification is required."
        elif cls not in VALID_LAND_CLASSIFICATIONS:
            errors["land_classification"] = (
                f"Land Classification must be one of: {', '.join(sorted(VALID_LAND_CLASSIFICATIONS))}."
            )
        else:
            cleaned["land_classification"] = cls

    # Registration Date (ISO YYYY-MM-DD)
    if not partial or "registration_date" in data:
        raw_date = str(data.get("registration_date") or "").strip()
        if not raw_date:
            errors["registration_date"] = "Registration Date is required."
        else:
            try:
                parsed = date.fromisoformat(raw_date)
                if parsed.year < 1900 or parsed.year > 2100:
                    errors["registration_date"] = "Registration Date year must be between 1900 and 2100."
                else:
                    cleaned["registration_date"] = parsed.isoformat()
            except ValueError:
                errors["registration_date"] = "Registration Date must use YYYY-MM-DD format."

    # Additional Notes (optional)
    if not partial or "additional_notes" in data:
        try:
            cleaned["additional_notes"] = _clean_text(data.get("additional_notes", ""), 1000, allow_newlines=True)
        except ValueError as exc:
            errors["additional_notes"] = str(exc)

    if errors:
        raise ValidationError("Validation failed. Please review the highlighted fields.", errors)

    return cleaned


def validate_transfer_request_payload(data: dict | None) -> dict:
    """Validate an ownership transfer request payload (SRS FR-13)."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a valid JSON object.")

    allowed = {
        "registry_id",
        "previous_owner_name",
        "new_owner_name",
        "transaction_id",
        "transfer_date",
        "approval_ref",
    }
    errors: dict[str, str] = {}
    unknown = sorted(set(data.keys()) - allowed)
    if unknown:
        for k in unknown:
            errors[k] = f"Unknown field '{k}' is not allowed."
        raise ValidationError("Validation failed: unknown fields supplied.", errors)

    cleaned: dict[str, str] = {}
    for field, label, max_len in [
        ("registry_id", "Registry ID", 40),
        ("previous_owner_name", "Previous Owner Name", 160),
        ("new_owner_name", "Proposed New Owner Name", 160),
        ("transaction_id", "Transaction ID", 80),
        ("approval_ref", "Approval Reference", 80),
    ]:
        try:
            val = _clean_text(data.get(field), max_len)
        except ValueError as exc:
            errors[field] = str(exc)
            continue
        if not val:
            errors[field] = f"{label} is required."
        else:
            cleaned[field] = val

    raw_date = str(data.get("transfer_date") or "").strip()
    if not raw_date:
        errors["transfer_date"] = "Transfer Date is required."
    else:
        try:
            parsed = date.fromisoformat(raw_date)
            if parsed > date.today():
                errors["transfer_date"] = "Transfer Date cannot be in the future."
            elif parsed.year < 1900:
                errors["transfer_date"] = "Transfer Date year must be 1900 or later."
            else:
                cleaned["transfer_date"] = parsed.isoformat()
        except ValueError:
            errors["transfer_date"] = "Transfer Date must use YYYY-MM-DD format."

    if "previous_owner_name" in cleaned and "new_owner_name" in cleaned:
        if cleaned["previous_owner_name"].casefold() == cleaned["new_owner_name"].casefold():
            errors["new_owner_name"] = "Proposed new owner must differ from the previous owner."

    if errors:
        raise ValidationError("Transfer request validation failed.", errors)
    return cleaned


def validate_transfer_decision_payload(data: dict | None) -> dict:
    """Validate an approving officer's transfer decision (SRS FR-14)."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a valid JSON object.")

    allowed = {"decision", "reason", "signing_mode"}
    errors: dict[str, str] = {}
    unknown = sorted(set(data.keys()) - allowed)
    if unknown:
        for k in unknown:
            errors[k] = f"Unknown field '{k}' is not allowed."
        raise ValidationError("Validation failed: unknown fields supplied.", errors)

    decision = str(data.get("decision") or "").strip().upper()
    if decision not in {"APPROVED", "REJECTED"}:
        errors["decision"] = "Decision must be either 'APPROVED' or 'REJECTED'."

    try:
        reason = _clean_text(data.get("reason", ""), 400, allow_newlines=True)
    except ValueError as exc:
        errors["reason"] = str(exc)
        reason = ""

    if decision == "REJECTED" and not reason:
        errors["reason"] = "A reason is required when rejecting an ownership transfer."

    if errors:
        raise ValidationError("Transfer decision validation failed.", errors)

    out = {"decision": decision, "reason": reason}
    if data.get("signing_mode"):
        out["signing_mode"] = str(data["signing_mode"]).strip()
    return out
