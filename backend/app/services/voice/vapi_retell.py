"""Vapi & Retell AI tool-call dispatcher and end-of-call transcript handler."""
import json
from pathlib import Path
from typing import Any

from app.core.logging import log_event
from app.repositories import voice_repo
from app.services import patient_service
from app.services.patient_service import (
    EmptyUpdateError,
    PatientNotFoundError,
    PatientValidationError,
)
from app.services.voice.flow_engine import mock_next_appointment_slot


def _parse_args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def execute_voice_tool(
    tool_name: str,
    raw_args: Any,
    *,
    call_id: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Execute a Voice AI platform tool call against the shared patient_service."""
    args = _parse_args(raw_args)
    log_event("voice_tool_invoked", tool=tool_name, call_id=call_id, arg_keys=sorted(args.keys()))

    if tool_name == "lookup_patient_by_phone":
        phone = str(args.get("phone_number") or "")
        existing = patient_service.find_patient_by_phone(phone, db_path=db_path)
        if existing is None:
            return {"found": False, "message": "No existing patient record found for that phone number."}
        return {
            "found": True,
            "patient_id": existing["patient_id"],
            "first_name": existing["first_name"],
            "last_name": existing["last_name"],
            "prompt": (
                f"It looks like we already have a record for {existing['first_name']} {existing['last_name']}. "
                "Would you like to update your information instead?"
            ),
        }

    if tool_name == "register_patient":
        try:
            existing = patient_service.find_patient_by_phone(
                str(args.get("phone_number") or ""), db_path=db_path
            )
            if existing is not None:
                return {
                    "ok": False,
                    "duplicate": True,
                    "patient_id": existing["patient_id"],
                    "message": (
                        f"It looks like we already have a record for {existing['first_name']} {existing['last_name']}. "
                        "Ask the caller if they would like to update their information instead."
                    ),
                }
            created = patient_service.create_patient(args, db_path=db_path)
            if call_id:
                voice_repo.upsert_voice_session(
                    call_id, {"_patient_id": created["patient_id"]}, "completed", [], db_path=db_path
                )
            return {
                "ok": True,
                "patient_id": created["patient_id"],
                "patient": created,
                "message": f"You're all set, {created['first_name']}. Registration saved successfully.",
            }
        except PatientValidationError as exc:
            return {
                "ok": False,
                "validation_errors": exc.errors,
                "message": "Some fields need correction before saving. Re-prompt specifically for the invalid fields.",
            }
        except Exception as exc:
            log_event("voice_tool_db_error", tool=tool_name, call_id=call_id, error=str(exc))
            return {
                "ok": False,
                "message": "A temporary database error occurred while saving. Apologize and offer to retry.",
            }

    if tool_name == "update_patient_record":
        patient_id = str(args.get("patient_id") or "")
        updates = args.get("updates") if isinstance(args.get("updates"), dict) else {
            k: v for k, v in args.items() if k != "patient_id"
        }
        try:
            updated = patient_service.update_patient(patient_id, updates, db_path=db_path)
            if call_id:
                voice_repo.upsert_voice_session(
                    call_id, {"_patient_id": updated["patient_id"]}, "completed", [], db_path=db_path
                )
            return {
                "ok": True,
                "patient_id": updated["patient_id"],
                "patient": updated,
                "message": f"You're all set, {updated['first_name']}. Your patient record has been updated.",
            }
        except PatientNotFoundError:
            return {"ok": False, "message": "Could not locate that patient record to update."}
        except EmptyUpdateError as exc:
            return {"ok": False, "message": str(exc)}
        except PatientValidationError as exc:
            return {
                "ok": False,
                "validation_errors": exc.errors,
                "message": "Please re-prompt specifically for the invalid update fields.",
            }
        except Exception as exc:
            log_event("voice_tool_db_error", tool=tool_name, call_id=call_id, error=str(exc))
            return {"ok": False, "message": "Temporary database error while updating record."}

    if tool_name == "schedule_demo_appointment":
        patient_id = str(args.get("patient_id") or "")
        preferred = str(args.get("preferred_time") or "").strip()
        slot = preferred or mock_next_appointment_slot()
        log_event("demo_appointment_scheduled", call_id=call_id, patient_id=patient_id, slot=slot)
        return {
            "ok": True,
            "appointment_slot": slot,
            "message": f"Demo appointment confirmed for {slot}.",
        }

    return {"ok": False, "message": f"Unknown tool: {tool_name}"}


def handle_vapi_webhook(payload: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Process Vapi Server URL messages (`tool-calls`, `end-of-call-report`, `status-update`)."""
    message = payload.get("message") if isinstance(payload.get("message"), dict) else payload
    msg_type = message.get("type", "")
    call_obj = message.get("call") if isinstance(message.get("call"), dict) else {}
    call_id = str(call_obj.get("id") or payload.get("call_id") or "vapi-call")

    if msg_type == "tool-calls":
        tool_calls = message.get("toolCallList") or message.get("toolCalls") or []
        results = []
        for item in tool_calls:
            fn = item.get("function") or {}
            tool_call_id = item.get("id", "")
            tool_name = fn.get("name") or item.get("name", "")
            raw_args = fn.get("arguments") if "arguments" in fn else item.get("arguments", {})
            outcome = execute_voice_tool(tool_name, raw_args, call_id=call_id, db_path=db_path)
            results.append(
                {
                    "toolCallId": tool_call_id,
                    "result": json.dumps(outcome, ensure_ascii=False),
                }
            )
        return {"results": results}

    if msg_type == "end-of-call-report":
        raw_messages = message.get("messages") or []
        transcript_text = message.get("transcript") or ""
        entries = [
            {"role": m.get("role", "unknown"), "text": m.get("message") or m.get("content") or ""}
            for m in raw_messages
            if isinstance(m, dict) and (m.get("message") or m.get("content"))
        ]
        if not entries and transcript_text:
            entries = [{"role": "transcript", "text": str(transcript_text)}]
        _persist_external_transcript(call_id, entries, db_path)
        return {"status": "recorded"}

    log_event("vapi_event_received", event_type=msg_type, call_id=call_id)
    return {"status": "ok"}


def handle_retell_webhook(payload: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Process Retell AI lifecycle events (e.g., `call_ended` / `call_analyzed`)."""
    event = payload.get("event", "")
    call_data = payload.get("call") if isinstance(payload.get("call"), dict) else {}
    call_id = str(call_data.get("call_id") or payload.get("call_id") or "retell-call")

    if event in ("call_ended", "call_analyzed"):
        raw_obj = call_data.get("transcript_object") or []
        entries = [
            {"role": item.get("role", "unknown"), "text": item.get("content", "")}
            for item in raw_obj
            if isinstance(item, dict) and item.get("content")
        ]
        if not entries and call_data.get("transcript"):
            entries = [{"role": "transcript", "text": str(call_data["transcript"])}]
        _persist_external_transcript(call_id, entries, db_path)
        return {"status": "recorded"}

    log_event("retell_event_received", event=event, call_id=call_id)
    return {"status": "ok"}


def _persist_external_transcript(
    call_id: str,
    entries: list[dict[str, Any]],
    db_path: Path | None,
) -> None:
    session = voice_repo.get_voice_session(call_id, db_path=db_path)
    patient_id = session["patient"].get("_patient_id") if session else None
    log_event(
        "external_call_transcript",
        call_id=call_id,
        patient_id=patient_id,
        turn_count=len(entries),
    )
    if patient_id and entries:
        voice_repo.save_call_transcript(call_id, patient_id, entries, db_path=db_path)
    if session:
        voice_repo.delete_voice_session(call_id, db_path=db_path)
