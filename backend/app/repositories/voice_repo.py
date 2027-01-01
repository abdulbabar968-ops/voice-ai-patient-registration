"""SQL repository for persistent voice call sessions and stored call transcripts."""
import json
from pathlib import Path
from typing import Any
import uuid

from app.db.connection import get_db_connection, utc_now


def get_voice_session(call_sid: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT call_sid, patient_json, stage, transcript_json, updated_at "
            "FROM voice_sessions WHERE call_sid = ?",
            (call_sid,),
        ).fetchone()
    if row is None:
        return None
    return {
        "call_sid": row["call_sid"],
        "patient": json.loads(row["patient_json"] or "{}"),
        "stage": row["stage"],
        "transcript": json.loads(row["transcript_json"] or "[]"),
        "updated_at": row["updated_at"],
    }


def upsert_voice_session(
    call_sid: str,
    patient: dict[str, Any],
    stage: str,
    transcript: list[dict[str, Any]],
    db_path: Path | None = None,
) -> None:
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO voice_sessions (call_sid, patient_json, stage, transcript_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(call_sid) DO UPDATE SET
                patient_json = excluded.patient_json,
                stage = excluded.stage,
                transcript_json = excluded.transcript_json,
                updated_at = excluded.updated_at
            """,
            (
                call_sid,
                json.dumps(patient, ensure_ascii=False),
                stage,
                json.dumps(transcript, ensure_ascii=False),
                utc_now(),
            ),
        )


def delete_voice_session(call_sid: str, db_path: Path | None = None) -> None:
    with get_db_connection(db_path) as conn:
        conn.execute("DELETE FROM voice_sessions WHERE call_sid = ?", (call_sid,))


def save_call_transcript(
    call_sid: str,
    patient_id: str,
    transcript: list[dict[str, Any]],
    db_path: Path | None = None,
) -> str:
    payload = json.dumps(transcript, ensure_ascii=False)
    now = utc_now()
    with get_db_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT transcript_id FROM call_transcripts WHERE call_sid = ?",
            (call_sid,),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE call_transcripts SET patient_id = ?, transcript_json = ?, created_at = ? "
                "WHERE call_sid = ?",
                (patient_id, payload, now, call_sid),
            )
            return existing["transcript_id"]

        transcript_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO call_transcripts (transcript_id, call_sid, patient_id, transcript_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (transcript_id, call_sid, patient_id, payload, now),
        )
        return transcript_id


def list_patient_transcripts(patient_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT transcript_id, call_sid, transcript_json, created_at "
            "FROM call_transcripts WHERE patient_id = ? ORDER BY created_at DESC",
            (patient_id,),
        ).fetchall()
    return [
        {
            "transcript_id": row["transcript_id"],
            "call_sid": row["call_sid"],
            "transcript": json.loads(row["transcript_json"] or "[]"),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
