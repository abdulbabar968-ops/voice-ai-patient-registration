"""SQL repository for patient records (CRUD, filtering, phone lookup, soft delete)."""
from pathlib import Path
import sqlite3
from typing import Any
import uuid

from app.core.constants import PATIENT_ALL_FIELDS, PATIENT_MUTABLE_FIELDS
from app.db.connection import get_db_connection, utc_now

_SELECT_COLS = ", ".join(PATIENT_ALL_FIELDS)


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {col: row[col] for col in PATIENT_ALL_FIELDS}


def list_patients(
    db_path: Path | None = None,
    *,
    last_name: str | None = None,
    date_of_birth: str | None = None,
    phone_number: str | None = None,
) -> list[dict[str, Any]]:
    query = f"SELECT {_SELECT_COLS} FROM patients WHERE deleted_at IS NULL"
    params: list[Any] = []

    if last_name:
        query += " AND lower(last_name) = ?"
        params.append(last_name.strip().lower())
    if date_of_birth:
        query += " AND date_of_birth = ?"
        params.append(date_of_birth)
    if phone_number:
        query += " AND phone_number = ?"
        params.append(phone_number)

    query += " ORDER BY created_at DESC"
    with get_db_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def get_patient_by_id(patient_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            f"SELECT {_SELECT_COLS} FROM patients WHERE patient_id = ? AND deleted_at IS NULL",
            (patient_id,),
        ).fetchone()
    return _row_to_dict(row)


def find_patient_by_phone(phone_number: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            f"SELECT {_SELECT_COLS} FROM patients WHERE phone_number = ? AND deleted_at IS NULL "
            "ORDER BY created_at DESC LIMIT 1",
            (phone_number,),
        ).fetchone()
    return _row_to_dict(row)


def insert_patient(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    now = utc_now()
    record: dict[str, Any] = {field: data.get(field) for field in PATIENT_MUTABLE_FIELDS}
    record["preferred_language"] = record["preferred_language"] or "English"
    record["patient_id"] = str(uuid.uuid4())
    record["created_at"] = now
    record["updated_at"] = now

    placeholders = ", ".join("?" for _ in PATIENT_ALL_FIELDS)
    with get_db_connection(db_path) as conn:
        conn.execute(
            f"INSERT INTO patients ({_SELECT_COLS}) VALUES ({placeholders})",
            tuple(record[col] for col in PATIENT_ALL_FIELDS),
        )
    return record


def update_patient(
    patient_id: str,
    updates: dict[str, Any],
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    allowed = {k: v for k, v in updates.items() if k in PATIENT_MUTABLE_FIELDS}
    if not allowed:
        return get_patient_by_id(patient_id, db_path)

    allowed["updated_at"] = utc_now()
    assignments = ", ".join(f"{col} = ?" for col in allowed)
    with get_db_connection(db_path) as conn:
        conn.execute(
            f"UPDATE patients SET {assignments} WHERE patient_id = ? AND deleted_at IS NULL",
            (*allowed.values(), patient_id),
        )
    return get_patient_by_id(patient_id, db_path)


def soft_delete_patient(patient_id: str, db_path: Path | None = None) -> dict[str, str] | None:
    now = utc_now()
    with get_db_connection(db_path) as conn:
        cursor = conn.execute(
            "UPDATE patients SET deleted_at = ?, updated_at = ? "
            "WHERE patient_id = ? AND deleted_at IS NULL",
            (now, now, patient_id),
        )
    if cursor.rowcount == 0:
        return None
    return {"patient_id": patient_id, "deleted_at": now}
