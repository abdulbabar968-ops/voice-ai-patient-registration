"""Vapi & Retell AI tool-call dispatcher and transcript webhook handler."""
import json
from pathlib import Path
from typing import Any

from app.core.logging import log_event
from app.repositories import voice_repo
from app.services import patient_service
from app.services.patient_service import EmptyUpdateError, PatientNotFoundError, PatientValidationError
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


def _link_call(call_id: str | None, patient_id: str, db_path: Path | None) -> None:
    if call_id:
        voice_repo.upsert_voice_session(call_id, {"_patient_id": patient_id}, "completed", [], db_path=db_path)


def _tool_lookup(args: dict, _call_id: str | None, db_path: Path | None) -> dict[str, Any]:
    existing = patient_service.find_patient_by_phone(str(args.get("phone_number") or ""), db_path=db_path)
    if not existing:
        return {"found": False, "message": "No existing patient record found for that phone number."}
    return {
        "found": True,
        "patient_id": existing["patient_id"],
        "first_name": existing["first_name"],
        "last_name": existing["last_name"],
        "prompt": f"It looks like we already have a record for {existing['first_name']} {existing['last_name']}. Would you like to update your information instead?",
    }


def _tool_register(args: dict, call_id: str | None, db_path: Path | None) -> dict[str, Any]:
    try:
        existing = patient_service.find_patient_by_phone(str(args.get("phone_number") or ""), db_path=db_path)
        if existing:
            return {
                "ok": False,
                "duplicate": True,
                "patient_id": existing["patient_id"],
                "message": f"It looks like we already have a record for {existing['first_name']} {existing['last_name']}. Ask if they want to update instead.",
            }
        created = patient_service.create_patient(args, db_path=db_path)
        _link_call(call_id, created["patient_id"], db_path)
        return {"ok": True, "patient_id": created["patient_id"], "patient": created, "message": f"You're all set, {created['first_name']}. Registration saved."}
    except PatientValidationError as exc:
        return {"ok": False, "validation_errors": exc.errors, "message": "Re-prompt specifically for the invalid fields."}
    except Exception as exc:
        log_event("voice_tool_db_error", tool="register_patient", call_id=call_id, error=str(exc))
        return {"ok": False, "message": "Temporary database error while saving. Apologize and offer to retry."}


def _tool_update(args: dict, call_id: str | None, db_path: Path | None) -> dict[str, Any]:
    pid = str(args.get("patient_id") or "")
    updates = args["updates"] if isinstance(args.get("updates"), dict) else {k: v for k, v in args.items() if k != "patient_id"}
    try:
        updated = patient_service.update_patient(pid, updates, db_path=db_path)
        _link_call(call_id, updated["patient_id"], db_path)
        return {"ok": True, "patient_id": updated["patient_id"], "patient": updated, "message": f"You're all set, {updated['first_name']}. Record updated."}
    except (PatientNotFoundError, EmptyUpdateError) as exc:
        return {"ok": False, "message": str(exc)}
    except PatientValidationError as exc:
        return {"ok": False, "validation_errors": exc.errors, "message": "Re-prompt specifically for the invalid update fields."}
    except Exception as exc:
        log_event("voice_tool_db_error", tool="update_patient_record", call_id=call_id, error=str(exc))
        return {"ok": False, "message": "Temporary database error while updating record."}


def _tool_appointment(args: dict, call_id: str | None, _db_path: Path | None) -> dict[str, Any]:
    slot = str(args.get("preferred_time") or "").strip() or mock_next_appointment_slot()
    log_event("demo_appointment_scheduled", call_id=call_id, patient_id=str(args.get("patient_id") or ""), slot=slot)
    return {"ok": True, "appointment_slot": slot, "message": f"Demo appointment confirmed for {slot}."}


_TOOLS = {
    "lookup_patient_by_phone": _tool_lookup,
    "register_patient": _tool_register,
    "update_patient_record": _tool_update,
    "schedule_demo_appointment": _tool_appointment,
}


def execute_voice_tool(tool_name: str, raw_args: Any, *, call_id: str | None = None, db_path: Path | None = None) -> dict[str, Any]:
    args = _parse_args(raw_args)
    log_event("voice_tool_invoked", tool=tool_name, call_id=call_id, arg_keys=sorted(args.keys()))
    handler = _TOOLS.get(tool_name)
    return handler(args, call_id, db_path) if handler else {"ok": False, "message": f"Unknown tool: {tool_name}"}


def _persist_transcript(call_id: str, entries: list[dict[str, Any]], db_path: Path | None) -> None:
    session = voice_repo.get_voice_session(call_id, db_path=db_path)
    pid = session["patient"].get("_patient_id") if session else None
    log_event("external_call_transcript", call_id=call_id, patient_id=pid, turn_count=len(entries))
    if pid and entries:
        voice_repo.save_call_transcript(call_id, pid, entries, db_path=db_path)
    if session:
        voice_repo.delete_voice_session(call_id, db_path=db_path)


def handle_vapi_webhook(payload: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    msg = payload.get("message") if isinstance(payload.get("message"), dict) else payload
    msg_type = msg.get("type", "")
    call_id = str((msg.get("call") or {}).get("id") or payload.get("call_id") or "vapi-call")

    if msg_type == "tool-calls":
        results = []
        for item in msg.get("toolCallList") or msg.get("toolCalls") or []:
            fn = item.get("function") or {}
            outcome = execute_voice_tool(
                fn.get("name") or item.get("name", ""),
                fn.get("arguments", item.get("arguments", {})),
                call_id=call_id,
                db_path=db_path,
            )
            results.append({"toolCallId": item.get("id", ""), "result": json.dumps(outcome, ensure_ascii=False)})
        return {"results": results}

    if msg_type == "end-of-call-report":
        artifact = msg.get("artifact") if isinstance(msg.get("artifact"), dict) else {}
        raw_msgs = msg.get("messages") or artifact.get("messages") or []
        entries = [
            {"role": m.get("role", "unknown"), "text": m.get("message") or m.get("content") or ""}
            for m in raw_msgs
            if isinstance(m, dict) and (m.get("message") or m.get("content"))
        ]
        fallback_text = msg.get("transcript") or artifact.get("transcript")
        if not entries and fallback_text:
            entries = [{"role": "transcript", "text": str(fallback_text)}]
        _persist_transcript(call_id, entries, db_path)
        return {"status": "recorded"}

    log_event("vapi_event_received", event_type=msg_type, call_id=call_id)
    return {"status": "ok"}


def handle_retell_webhook(payload: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    event = payload.get("event", "")
    call = payload.get("call") if isinstance(payload.get("call"), dict) else {}
    call_id = str(call.get("call_id") or payload.get("call_id") or "retell-call")

    if event in ("call_ended", "call_analyzed"):
        entries = [
            {"role": item.get("role", "unknown"), "text": item.get("content", "")}
            for item in (call.get("transcript_object") or [])
            if isinstance(item, dict) and item.get("content")
        ]
        if not entries and call.get("transcript"):
            entries = [{"role": "transcript", "text": str(call["transcript"])}]
        _persist_transcript(call_id, entries, db_path)
        return {"status": "recorded"}

    log_event("retell_event_received", event=event, call_id=call_id)
    return {"status": "ok"}
