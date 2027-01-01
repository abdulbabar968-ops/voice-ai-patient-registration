"""Module 1 tests: core config/constants, SQLite schema constraints, and demo seeding."""
import sqlite3
from pathlib import Path

import pytest

from app.core.constants import OPTIONAL_FIELDS, REQUIRED_FIELDS, SEX_VALUES, US_STATES
from app.core.responses import error_envelope, ok_envelope
from app.db.connection import get_db_connection
from app.db.schema import init_db
from app.db.seed import seed_demo_patients


def test_core_constants_and_envelopes():
    assert len(REQUIRED_FIELDS) == 9
    assert len(OPTIONAL_FIELDS) == 7
    assert len(US_STATES) == 51
    assert SEX_VALUES == {"Male", "Female", "Other", "Decline to Answer"}
    assert ok_envelope({"status": "ok"}) == {"data": {"status": "ok"}, "error": None}
    assert error_envelope("fail") == {"data": None, "error": "fail"}


def test_schema_init_seed_idempotency_and_constraints(tmp_path: Path):
    db_file = tmp_path / "patients.sqlite"
    init_db(db_file)

    assert seed_demo_patients(db_file) == 2
    assert seed_demo_patients(db_file) == 0  # idempotent on second run

    with get_db_connection(db_file) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"patients", "voice_sessions", "call_transcripts"}.issubset(tables)
        assert conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 2

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO patients (
                    patient_id, first_name, last_name, date_of_birth, sex, phone_number,
                    address_line_1, city, state, zip_code, created_at, updated_at
                ) VALUES ('bad-1', 'Jane', 'Doe', '04/12/1988', 'InvalidSex', '4155550123',
                          '100 Main St', 'SF', 'CA', '94105', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
                """
            )
