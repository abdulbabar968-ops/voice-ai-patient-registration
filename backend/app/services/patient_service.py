"""Shared patient business service used by both REST API routes and the Voice AI agent."""
from pathlib import Path
from typing import Any
import uuid

from app.core.logging import log_event
from app.repositories import patient_repo, voice_repo
from app.schemas.patient import (
    normalize_dob,
    normalize_us_phone,
    validate_patient_payload,
)


class PatientNotFoundError(Exception):
    """Raised when a patient UUID is malformed, missing, or soft-deleted."""


class PatientValidationError(Exception):
    """Raised when patient input fails server-side validation."""

    def __init__(self, errors: dict[str, str]):
        super().__init__("Patient validation failed.")
        self.errors = errors


class EmptyUpdateError(Exception):
    """Raised when PUT /patients/:id receives an empty update object."""


def _assert_valid_uuid(patient_id: str) -> None:
    try:
        uuid.UUID(patient_id)
    except (ValueError, TypeError) as exc:
        raise PatientNotFoundError("Patient not found.") from exc


def list_patients(
    *,
    last_name: str | None = None,
    date_of_birth: str | None = None,
    phone_number: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    norm_dob = date_of_birth
    if date_of_birth:
        try:
            norm_dob = normalize_dob(date_of_birth)
        except ValueError:
            norm_dob = date_of_birth.strip()

    norm_phone = phone_number
    if phone_number:
        try:
            norm_phone = normalize_us_phone(phone_number)
        except ValueError:
            norm_phone = phone_number.strip()

    return patient_repo.list_patients(
        db_path,
        last_name=last_name,
        date_of_birth=norm_dob,
        phone_number=norm_phone,
    )


def get_patient(patient_id: str, db_path: Path | None = None) -> dict[str, Any]:
    _assert_valid_uuid(patient_id)
    record = patient_repo.get_patient_by_id(patient_id, db_path)
    if record is None:
        raise PatientNotFoundError("Patient not found.")
    return record


def find_patient_by_phone(phone_number: str, db_path: Path | None = None) -> dict[str, Any] | None:
    try:
        normalized = normalize_us_phone(phone_number)
    except ValueError:
        return None
    return patient_repo.find_patient_by_phone(normalized, db_path)


def create_patient(payload: Any, db_path: Path | None = None) -> dict[str, Any]:
    cleaned, errors = validate_patient_payload(payload, partial=False)
    if errors:
        raise PatientValidationError(errors)

    created = patient_repo.insert_patient(cleaned, db_path)
    log_event("patient_registered", patient_id=created["patient_id"], payload=created)
    return created


def update_patient(patient_id: str, payload: Any, db_path: Path | None = None) -> dict[str, Any]:
    get_patient(patient_id, db_path)
    updates, errors = validate_patient_payload(payload, partial=True)
    if errors:
        raise PatientValidationError(errors)
    if not updates:
        raise EmptyUpdateError("Provide at least one field to update.")

    updated = patient_repo.update_patient(patient_id, updates, db_path)
    if updated is None:
        raise PatientNotFoundError("Patient not found.")
    log_event("patient_updated", patient_id=patient_id, updated_fields=sorted(updates.keys()))
    return updated


def delete_patient(patient_id: str, db_path: Path | None = None) -> dict[str, str]:
    _assert_valid_uuid(patient_id)
    deleted = patient_repo.soft_delete_patient(patient_id, db_path)
    if deleted is None:
        raise PatientNotFoundError("Patient not found.")
    log_event("patient_soft_deleted", patient_id=patient_id, deleted_at=deleted["deleted_at"])
    return deleted


def get_patient_transcripts(patient_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    get_patient(patient_id, db_path)
    return voice_repo.list_patient_transcripts(patient_id, db_path)
