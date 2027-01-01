"""Database DDL schema initialization for patients, voice sessions, and transcripts."""
from pathlib import Path

from app.db.connection import get_db_connection

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS patients (
    patient_id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL CHECK(length(first_name) BETWEEN 1 AND 50),
    last_name TEXT NOT NULL CHECK(length(last_name) BETWEEN 1 AND 50),
    date_of_birth TEXT NOT NULL,
    sex TEXT NOT NULL CHECK(sex IN ('Male', 'Female', 'Other', 'Decline to Answer')),
    phone_number TEXT NOT NULL CHECK(length(phone_number) = 10),
    email TEXT,
    address_line_1 TEXT NOT NULL CHECK(length(address_line_1) >= 1),
    address_line_2 TEXT,
    city TEXT NOT NULL CHECK(length(city) BETWEEN 1 AND 100),
    state TEXT NOT NULL CHECK(length(state) = 2),
    zip_code TEXT NOT NULL,
    insurance_provider TEXT,
    insurance_member_id TEXT,
    preferred_language TEXT NOT NULL DEFAULT 'English',
    emergency_contact_name TEXT,
    emergency_contact_phone TEXT CHECK(emergency_contact_phone IS NULL OR length(emergency_contact_phone) = 10),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_patients_last_name ON patients(lower(last_name));
CREATE INDEX IF NOT EXISTS idx_patients_dob ON patients(date_of_birth);
CREATE INDEX IF NOT EXISTS idx_patients_phone ON patients(phone_number);
CREATE INDEX IF NOT EXISTS idx_patients_deleted_at ON patients(deleted_at);

CREATE TABLE IF NOT EXISTS voice_sessions (
    call_sid TEXT PRIMARY KEY,
    patient_json TEXT NOT NULL DEFAULT '{}',
    stage TEXT NOT NULL DEFAULT 'collect',
    transcript_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS call_transcripts (
    transcript_id TEXT PRIMARY KEY,
    call_sid TEXT NOT NULL UNIQUE,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    transcript_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_transcripts_patient ON call_transcripts(patient_id);
"""


def init_db(db_path: Path | None = None) -> None:
    with get_db_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
