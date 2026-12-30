"""Input validation helpers for land registry endpoints."""

from __future__ import annotations

import re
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

REGISTRY_ID_PATTERN = re.compile(r"^QS-\d{4}-[A-Z0-9]{4,12}$")


class ValidationError(ValueError):
    """Structured validation error carrying per-field messages."""

    def __init__(self, message: str, field_errors: dict[str, str] | None = None):
        super().__init__(message)
        self.field_errors = field_errors or {}


def _clean_text(value: object, max_len: int) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if len(text) > max_len:
        raise ValueError(f"Must not exceed {max_len} characters.")
    return text


def validate_registration_payload(data: dict | None, partial: bool = False) -> dict:
    """Validate and normalize land registration input fields."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a valid JSON object.")

    errors: dict[str, str] = {}
    cleaned: dict[str, str] = {}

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
            cleaned["additional_notes"] = _clean_text(data.get("additional_notes", ""), 1000)
        except ValueError as exc:
            errors["additional_notes"] = str(exc)

    if errors:
        raise ValidationError("Validation failed. Please review the highlighted fields.", errors)

    return cleaned
