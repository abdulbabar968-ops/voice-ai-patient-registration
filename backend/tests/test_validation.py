"""Module 2 tests: Pydantic validation, sanitization, repository, and patient_service."""
from pathlib import Path

import pytest

from app.db.connection import get_db_connection
from app.db.schema import init_db
from app.repositories import voice_repo
from app.schemas.patient import validate_patient_payload
from app.services import patient_service
from app.services.patient_service import (
    EmptyUpdateError,
    PatientNotFoundError,
    PatientValidationError,
)

VALID_PATIENT = {
    "first_name": "Mary-Jane",
    "last_name": "O'Connor",
    "date_of_birth": "1988-04-12",
    "sex": "female",
    "phone_number": "+1 (415) 555-0123",
    "email": "Mary.Jane@Example.COM",
    "address_line_1": "100 Market Street",
    "address_line_2": "Suite 200",
    "city": "San Francisco",
    "state": "ca",
    "zip_code": "94105-1234",
    "insurance_provider": "Aetna Demo",
    "insurance_member_id": "AET-98765",
    "emergency_contact_name": "Peter O'Connor",
    "emergency_contact_phone": "415-555-0199",
}


def test_valid_patient_normalization_and_defaults():
    cleaned, errors = validate_patient_payload(VALID_PATIENT)
    assert errors == {}
    assert cleaned["date_of_birth"] == "04/12/1988"
    assert cleaned["sex"] == "Female"
    assert cleaned["phone_number"] == "4155550123"
    assert cleaned["email"] == "mary.jane@example.com"
    assert cleaned["state"] == "CA"
    assert cleaned["preferred_language"] == "English"
    assert cleaned["emergency_contact_phone"] == "4155550199"


@pytest.mark.parametrize(
    ("overrides", "expected_field"),
    [
        ({"first_name": "Jane123"}, "first_name"),
        ({"date_of_birth": "12/31/2099"}, "date_of_birth"),
        ({"date_of_birth": "02/30/1990"}, "date_of_birth"),
        ({"sex": "Unknown"}, "sex"),
        ({"phone_number": "555"}, "phone_number"),
        ({"email": "not-an-email"}, "email"),
        ({"state": "XX"}, "state"),
        ({"zip_code": "9410"}, "zip_code"),
        ({"insurance_member_id": "ID#123!"}, "insurance_member_id"),
        ({"unknown_col": "value"}, "unknown_col"),
    ],
)
def test_validation_rejects_invalid_fields(overrides, expected_field):
    payload = {**VALID_PATIENT, **overrides}
    _, errors = validate_patient_payload(payload)
    assert expected_field in errors


def test_partial_validation_blocks_clearing_required_fields():
    _, errors = validate_patient_payload({"first_name": ""}, partial=True)
    assert "first_name" in errors

    cleaned, errors = validate_patient_payload({"city": "Oakland", "email": ""}, partial=True)
    assert errors == {}
    assert cleaned == {"city": "Oakland", "email": None}


def test_patient_service_crud_filters_duplicate_soft_delete_and_transcripts(tmp_path: Path):
    db_file = tmp_path / "service_test.sqlite"
    init_db(db_file)

    created = patient_service.create_patient(VALID_PATIENT, db_path=db_file)
    pid = created["patient_id"]
    assert created["state"] == "CA"
    assert created["date_of_birth"] == "04/12/1988"

    # Lookup by UUID and duplicate phone lookup
    fetched = patient_service.get_patient(pid, db_path=db_file)
    assert fetched["first_name"] == "Mary-Jane"
    dup = patient_service.find_patient_by_phone("(415) 555-0123", db_path=db_file)
    assert dup is not None and dup["patient_id"] == pid

    # Query filters (case-insensitive last name, ISO or MM/DD/YYYY DOB, formatted phone)
    by_filters = patient_service.list_patients(
        last_name="o'connor",
        date_of_birth="1988-04-12",
        phone_number="(415) 555-0123",
        db_path=db_file,
    )
    assert len(by_filters) == 1

    # Partial update & empty update error
    updated = patient_service.update_patient(pid, {"city": "Oakland"}, db_path=db_file)
    assert updated["city"] == "Oakland"
    assert updated["first_name"] == "Mary-Jane"

    with pytest.raises(EmptyUpdateError):
        patient_service.update_patient(pid, {}, db_path=db_file)

    with pytest.raises(PatientValidationError):
        patient_service.update_patient(pid, {"state": "ZZ"}, db_path=db_file)

    # Transcript linked to patient
    voice_repo.save_call_transcript(
        "call-001", pid, [{"role": "caller", "text": "Hi"}], db_path=db_file
    )
    transcripts = patient_service.get_patient_transcripts(pid, db_path=db_file)
    assert len(transcripts) == 1 and transcripts[0]["call_sid"] == "call-001"

    # Soft delete keeps row in DB with deleted_at set, hides from active API queries
    deleted = patient_service.delete_patient(pid, db_path=db_file)
    assert deleted["patient_id"] == pid and deleted["deleted_at"]
    assert patient_service.list_patients(db_path=db_file) == []
    with pytest.raises(PatientNotFoundError):
        patient_service.get_patient(pid, db_path=db_file)

    with get_db_connection(db_file) as conn:
        raw = conn.execute("SELECT deleted_at FROM patients WHERE patient_id = ?", (pid,)).fetchone()
        assert raw is not None and raw["deleted_at"] is not None
