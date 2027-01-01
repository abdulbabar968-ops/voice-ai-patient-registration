"""Strict Pydantic v2 schemas, sanitization, and normalization for patient demographics."""
from datetime import date, datetime
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from app.core.constants import REQUIRED_FIELDS, SEX_VALUES, US_STATES

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_NAME_RE = re.compile(r"^[^\W\d_](?:[^\W\d_]|[\s'-])*$", re.UNICODE)
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_ZIP_RE = re.compile(r"^\d{5}(?:-\d{4})?$")
_MEMBER_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")
_SEX_LOOKUP = {value.lower(): value for value in SEX_VALUES}


def sanitize_text(value: Any) -> Any:
    """Strip control characters and collapse surrounding whitespace."""
    if not isinstance(value, str):
        return value
    cleaned = _CONTROL_CHARS_RE.sub("", value).strip()
    return re.sub(r"\s+", " ", cleaned)


def normalize_dob(value: str) -> str:
    """Parse MM/DD/YYYY or YYYY-MM-DD, ensure not in future, return MM/DD/YYYY."""
    cleaned = sanitize_text(value)
    parsed: date | None = None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            break
        except ValueError:
            continue
    if parsed is None or parsed > date.today():
        raise ValueError("Enter a valid date that is not in the future (MM/DD/YYYY).")
    return parsed.strftime("%m/%d/%Y")


def normalize_us_phone(value: str) -> str:
    """Normalize a U.S. phone number to 10 digits (strips formatting and leading +1)."""
    digits = re.sub(r"\D", "", sanitize_text(value))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        raise ValueError("Enter a valid 10-digit U.S. phone number.")
    return digits


def _validate_person_name(value: str, *, max_len: int = 50) -> str:
    cleaned = sanitize_text(value)
    if not cleaned or len(cleaned) > max_len or not _NAME_RE.fullmatch(cleaned):
        raise ValueError(f"Use 1-{max_len} alphabetic characters, spaces, hyphens, or apostrophes.")
    return cleaned


def _validate_sex(value: str) -> str:
    cleaned = sanitize_text(value)
    canonical = _SEX_LOOKUP.get(cleaned.lower())
    if not canonical:
        raise ValueError("Choose Male, Female, Other, or Decline to Answer.")
    return canonical


def _validate_state(value: str) -> str:
    cleaned = sanitize_text(value).upper()
    if cleaned not in US_STATES:
        raise ValueError("Enter a valid 2-letter U.S. state abbreviation.")
    return cleaned


def _validate_zip(value: str) -> str:
    cleaned = sanitize_text(value)
    if not _ZIP_RE.fullmatch(cleaned):
        raise ValueError("Enter a 5-digit ZIP code or ZIP+4 (e.g., 94105 or 94105-1234).")
    return cleaned


def _validate_email(value: str) -> str:
    cleaned = sanitize_text(value).lower()
    if len(cleaned) > 254 or not _EMAIL_RE.fullmatch(cleaned):
        raise ValueError("Enter a valid email address.")
    return cleaned


def _validate_city(value: str) -> str:
    cleaned = sanitize_text(value)
    if not cleaned or len(cleaned) > 100:
        raise ValueError("Use 1-100 characters.")
    return cleaned


def _validate_member_id(value: str) -> str:
    cleaned = sanitize_text(value)
    if not cleaned or len(cleaned) > 100 or not _MEMBER_ID_RE.fullmatch(cleaned):
        raise ValueError("Use alphanumeric characters and hyphens only.")
    return cleaned


def _validate_short_text(value: str, *, max_len: int = 200) -> str:
    cleaned = sanitize_text(value)
    if not cleaned or len(cleaned) > max_len:
        raise ValueError(f"Use 1-{max_len} characters.")
    return cleaned


class _PatientFieldValidators(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("first_name", "last_name", mode="before", check_fields=False)
    @classmethod
    def check_name(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_person_name(v, max_len=50)

    @field_validator("date_of_birth", mode="before", check_fields=False)
    @classmethod
    def check_dob(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a date string (MM/DD/YYYY).")
        return normalize_dob(v)

    @field_validator("sex", mode="before", check_fields=False)
    @classmethod
    def check_sex(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_sex(v)

    @field_validator("phone_number", "emergency_contact_phone", mode="before", check_fields=False)
    @classmethod
    def check_phone(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return normalize_us_phone(v)

    @field_validator("email", mode="before", check_fields=False)
    @classmethod
    def check_email(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_email(v)

    @field_validator("address_line_1", mode="before", check_fields=False)
    @classmethod
    def check_address_line_1(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_short_text(v, max_len=200)

    @field_validator(
        "address_line_2",
        "insurance_provider",
        "preferred_language",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def check_optional_text(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_short_text(v, max_len=200)

    @field_validator("city", mode="before", check_fields=False)
    @classmethod
    def check_city(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_city(v)

    @field_validator("state", mode="before", check_fields=False)
    @classmethod
    def check_state(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_state(v)

    @field_validator("zip_code", mode="before", check_fields=False)
    @classmethod
    def check_zip(cls, v: Any) -> Any:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_zip(v)

    @field_validator("insurance_member_id", mode="before", check_fields=False)
    @classmethod
    def check_member_id(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_member_id(v)

    @field_validator("emergency_contact_name", mode="before", check_fields=False)
    @classmethod
    def check_emergency_name(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if not isinstance(v, str):
            raise ValueError("Expected a string.")
        return _validate_person_name(v, max_len=100)


class PatientCreate(_PatientFieldValidators):
    first_name: str
    last_name: str
    date_of_birth: str
    sex: str
    phone_number: str
    email: str | None = None
    address_line_1: str
    address_line_2: str | None = None
    city: str
    state: str
    zip_code: str
    insurance_provider: str | None = None
    insurance_member_id: str | None = None
    preferred_language: str | None = "English"
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None

    @field_validator("preferred_language", mode="after")
    @classmethod
    def default_language(cls, v: str | None) -> str:
        return v or "English"


class PatientUpdate(_PatientFieldValidators):
    first_name: str | None = None
    last_name: str | None = None
    date_of_birth: str | None = None
    sex: str | None = None
    phone_number: str | None = None
    email: str | None = None
    address_line_1: str | None = None
    address_line_2: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    insurance_provider: str | None = None
    insurance_member_id: str | None = None
    preferred_language: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None


class PatientRecord(BaseModel):
    patient_id: str
    first_name: str
    last_name: str
    date_of_birth: str
    sex: str
    phone_number: str
    email: str | None = None
    address_line_1: str
    address_line_2: str | None = None
    city: str
    state: str
    zip_code: str
    insurance_provider: str | None = None
    insurance_member_id: str | None = None
    preferred_language: str
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    created_at: str
    updated_at: str


def format_validation_errors(exc: ValidationError) -> dict[str, str]:
    """Flatten Pydantic ValidationError into { field_name: clean_message }."""
    errors: dict[str, str] = {}
    for err in exc.errors():
        loc = err.get("loc", ())
        field = str(loc[-1]) if loc else "body"
        if err.get("type") == "missing":
            errors[field] = "This field is required."
        elif err.get("type") == "extra_forbidden":
            errors[field] = "Unknown field."
        else:
            msg = str(err.get("msg", "Invalid value."))
            errors[field] = msg.removeprefix("Value error, ")
    return errors


def validate_patient_payload(
    payload: Any,
    *,
    partial: bool = False,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate a raw dict using PatientCreate or PatientUpdate.

    Used identically by both REST endpoints and the Voice AI flow engine.
    """
    if not isinstance(payload, dict):
        return {}, {"body": "Expected a JSON object."}

    # Reject explicitly null/blank values for required fields on partial updates
    if partial:
        null_required_errors: dict[str, str] = {}
        for field in REQUIRED_FIELDS:
            if field in payload:
                val = payload[field]
                if val is None or (isinstance(val, str) and not val.strip()):
                    null_required_errors[field] = "This field is required."
        if null_required_errors:
            return {}, null_required_errors

    model_cls = PatientUpdate if partial else PatientCreate
    try:
        validated = model_cls.model_validate(payload)
    except ValidationError as exc:
        return {}, format_validation_errors(exc)

    if partial:
        cleaned = validated.model_dump(exclude_unset=True)
        if "preferred_language" in cleaned and not cleaned["preferred_language"]:
            cleaned["preferred_language"] = "English"
        return cleaned, {}

    return validated.model_dump(), {}
