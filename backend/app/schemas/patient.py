"""Pydantic v2 validation, sanitization, and normalization for patient demographics."""
from datetime import date, datetime
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from app.core.constants import REQUIRED_FIELDS, SEX_VALUES, US_STATES

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_NAME_RE = re.compile(r"^[^\W\d_](?:[^\W\d_]|[\s'-])*$", re.UNICODE)
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_ZIP_RE = re.compile(r"^\d{5}(?:-\d{4})?$")
_MEMBER_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")
_SEX_MAP = {v.lower(): v for v in SEX_VALUES}


def sanitize_text(value: str) -> str:
    return re.sub(r"\s+", " ", _CTRL_RE.sub("", value).strip())


def _require_str(v: Any, *, optional: bool = False) -> str | None:
    if v is None or (optional and isinstance(v, str) and not v.strip()):
        return None
    if not isinstance(v, str):
        raise ValueError("Expected a string.")
    return sanitize_text(v)


def normalize_dob(value: str) -> str:
    cleaned = sanitize_text(value)
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            if parsed <= date.today():
                return parsed.strftime("%m/%d/%Y")
            break
        except ValueError:
            continue
    raise ValueError("Enter a valid date that is not in the future (MM/DD/YYYY).")


def normalize_us_phone(value: str) -> str:
    digits = re.sub(r"\D", "", sanitize_text(value))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        raise ValueError("Enter a valid 10-digit U.S. phone number.")
    return digits


class _PatientValidators(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("first_name", "last_name", mode="before", check_fields=False)
    @classmethod
    def _v_name(cls, v: Any) -> str | None:
        s = _require_str(v)
        if s is None:
            return None
        if not s or len(s) > 50 or not _NAME_RE.fullmatch(s):
            raise ValueError("Use 1-50 alphabetic characters, spaces, hyphens, or apostrophes.")
        return s

    @field_validator("date_of_birth", mode="before", check_fields=False)
    @classmethod
    def _v_dob(cls, v: Any) -> str | None:
        s = _require_str(v)
        return None if s is None else normalize_dob(s)

    @field_validator("sex", mode="before", check_fields=False)
    @classmethod
    def _v_sex(cls, v: Any) -> str | None:
        s = _require_str(v)
        if s is None:
            return None
        if s.lower() not in _SEX_MAP:
            raise ValueError("Choose Male, Female, Other, or Decline to Answer.")
        return _SEX_MAP[s.lower()]

    @field_validator("phone_number", "emergency_contact_phone", mode="before", check_fields=False)
    @classmethod
    def _v_phone(cls, v: Any) -> str | None:
        s = _require_str(v, optional=True)
        return None if s is None else normalize_us_phone(s)

    @field_validator("email", mode="before", check_fields=False)
    @classmethod
    def _v_email(cls, v: Any) -> str | None:
        s = _require_str(v, optional=True)
        if s is None:
            return None
        s = s.lower()
        if len(s) > 254 or not _EMAIL_RE.fullmatch(s):
            raise ValueError("Enter a valid email address.")
        return s

    @field_validator("address_line_1", mode="before", check_fields=False)
    @classmethod
    def _v_addr1(cls, v: Any) -> str | None:
        s = _require_str(v)
        if s is None:
            return None
        if not s or len(s) > 200:
            raise ValueError("Use 1-200 characters.")
        return s

    @field_validator("address_line_2", "insurance_provider", "preferred_language", mode="before", check_fields=False)
    @classmethod
    def _v_opt_text(cls, v: Any) -> str | None:
        s = _require_str(v, optional=True)
        if s is not None and len(s) > 200:
            raise ValueError("Use 1-200 characters.")
        return s

    @field_validator("city", mode="before", check_fields=False)
    @classmethod
    def _v_city(cls, v: Any) -> str | None:
        s = _require_str(v)
        if s is None:
            return None
        if not s or len(s) > 100:
            raise ValueError("Use 1-100 characters.")
        return s

    @field_validator("state", mode="before", check_fields=False)
    @classmethod
    def _v_state(cls, v: Any) -> str | None:
        s = _require_str(v)
        if s is None:
            return None
        s = s.upper()
        if s not in US_STATES:
            raise ValueError("Enter a valid 2-letter U.S. state abbreviation.")
        return s

    @field_validator("zip_code", mode="before", check_fields=False)
    @classmethod
    def _v_zip(cls, v: Any) -> str | None:
        s = _require_str(v)
        if s is None:
            return None
        if not _ZIP_RE.fullmatch(s):
            raise ValueError("Enter a 5-digit ZIP code or ZIP+4 (e.g., 94105 or 94105-1234).")
        return s

    @field_validator("insurance_member_id", mode="before", check_fields=False)
    @classmethod
    def _v_member_id(cls, v: Any) -> str | None:
        s = _require_str(v, optional=True)
        if s is not None and (len(s) > 100 or not _MEMBER_ID_RE.fullmatch(s)):
            raise ValueError("Use alphanumeric characters and hyphens only.")
        return s

    @field_validator("emergency_contact_name", mode="before", check_fields=False)
    @classmethod
    def _v_emerg_name(cls, v: Any) -> str | None:
        s = _require_str(v, optional=True)
        if s is not None and (len(s) > 100 or not _NAME_RE.fullmatch(s)):
            raise ValueError("Use 1-100 alphabetic characters, spaces, hyphens, or apostrophes.")
        return s


class PatientCreate(_PatientValidators):
    first_name: str
    last_name: str
    date_of_birth: str
    sex: str
    phone_number: str
    address_line_1: str
    city: str
    state: str
    zip_code: str
    email: str | None = None
    address_line_2: str | None = None
    insurance_provider: str | None = None
    insurance_member_id: str | None = None
    preferred_language: str | None = "English"
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None

    @field_validator("preferred_language", mode="after")
    @classmethod
    def _default_lang(cls, v: str | None) -> str:
        return v or "English"


class PatientUpdate(_PatientValidators):
    first_name: str | None = None
    last_name: str | None = None
    date_of_birth: str | None = None
    sex: str | None = None
    phone_number: str | None = None
    address_line_1: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    email: str | None = None
    address_line_2: str | None = None
    insurance_provider: str | None = None
    insurance_member_id: str | None = None
    preferred_language: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None


def format_validation_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for err in exc.errors():
        field = str(err["loc"][-1]) if err.get("loc") else "body"
        if err.get("type") == "missing":
            errors[field] = "This field is required."
        elif err.get("type") == "extra_forbidden":
            errors[field] = "Unknown field."
        else:
            errors[field] = str(err.get("msg", "Invalid value.")).removeprefix("Value error, ")
    return errors


def validate_patient_payload(payload: Any, *, partial: bool = False) -> tuple[dict[str, Any], dict[str, str]]:
    if not isinstance(payload, dict):
        return {}, {"body": "Expected a JSON object."}

    if partial:
        blank_req = {
            f: "This field is required."
            for f in REQUIRED_FIELDS
            if f in payload and (payload[f] is None or (isinstance(payload[f], str) and not payload[f].strip()))
        }
        if blank_req:
            return {}, blank_req

    try:
        model = (PatientUpdate if partial else PatientCreate).model_validate(payload)
    except ValidationError as exc:
        return {}, format_validation_errors(exc)

    data = model.model_dump(exclude_unset=partial)
    if partial and "preferred_language" in data and not data["preferred_language"]:
        data["preferred_language"] = "English"
    return data, {}
