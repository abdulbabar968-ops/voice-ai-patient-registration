"""Deterministic conversation state machine for phone registration.

Stages: collect -> optional -> confirm -> duplicate | appointment
"""
from datetime import date, timedelta
from pathlib import Path
import re
from typing import Any

from app.core.constants import FIELD_LABELS, PATIENT_MUTABLE_FIELDS, REQUIRED_FIELDS
from app.core.logging import log_event
from app.db.connection import utc_now
from app.repositories import voice_repo
from app.schemas.patient import validate_patient_payload
from app.services import patient_service
from app.services.patient_service import PatientValidationError
from app.services.voice.llm_client import extract_turn_with_openai

_YES_RE = re.compile(r"^\s*(yes|yeah|yep|yup|correct|that'?s right|that is right|sounds good|confirm|sí|si|claro|correcto)\b", re.I)
_NO_RE = re.compile(r"^\s*(no|nope|no thanks|not now|no gracias|skip)\b", re.I)
_ES_RE = re.compile(r"\b(hablo espa[nñ]ol|en espa[nñ]ol|speak spanish|spanish please)\b", re.I)


def _lang(patient: dict[str, Any]) -> str:
    pref = str(patient.get("preferred_language") or "").lower()
    return "es-US" if pref.startswith(("span", "espa")) else "en-US"


def _t(en: str, es: str, lang: str) -> str:
    return es if lang.startswith("es") else en


def mock_next_appointment_slot() -> str:
    target = date.today() + timedelta(days=3)
    if target.weekday() >= 5:
        target += timedelta(days=7 - target.weekday())
    return target.strftime("%A, %B %d at 10:00 AM")


def build_confirmation_readback(patient: dict[str, Any], lang: str) -> str:
    summary = "; ".join(f"{FIELD_LABELS.get(f, f)}: {patient[f]}" for f in PATIENT_MUTABLE_FIELDS if patient.get(f))
    return _t(
        f"Let me read that back to confirm: {summary}. Does everything sound right? Say yes to save, or tell me what to correct.",
        f"Permítame confirmar su información: {summary}. ¿Es correcta? Diga sí para guardar o indique qué desea corregir.",
        lang,
    )


def start_call(call_sid: str, db_path: Path | None = None) -> tuple[str, str]:
    greeting = "Thank you for calling patient registration. I'll collect a few details and read everything back before saving. Could I start with your first and last name?"
    voice_repo.upsert_voice_session(call_sid, {}, "collect", [{"role": "assistant", "text": greeting, "at": utc_now()}], db_path=db_path)
    log_event("voice_call_started", call_sid=call_sid)
    return greeting, "en-US"


def handle_call_disconnect(call_sid: str, call_status: str, db_path: Path | None = None) -> None:
    session = voice_repo.get_voice_session(call_sid, db_path=db_path)
    if not session:
        return
    pid = session["patient"].get("_patient_id")
    if pid:
        voice_repo.save_call_transcript(call_sid, pid, session["transcript"], db_path=db_path)
    voice_repo.delete_voice_session(call_sid, db_path=db_path)
    log_event("voice_call_ended", call_sid=call_sid, call_status=call_status, saved_patient_id=pid)


def _finish(call_sid: str, pid: str | None, reply: str, transcript: list[dict], lang: str, db_path: Path | None) -> tuple[str, bool, str]:
    transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
    if pid:
        voice_repo.save_call_transcript(call_sid, pid, transcript, db_path=db_path)
    voice_repo.delete_voice_session(call_sid, db_path=db_path)
    return reply, False, lang


def _handle_appointment(call_sid: str, utterance: str, patient: dict, transcript: list, lang: str, db_path: Path | None) -> tuple[str, bool, str]:
    slot = mock_next_appointment_slot()
    reply = (
        _t(f"Great, your demo appointment is scheduled for {slot}. Thanks for registering, goodbye.", f"Su cita de demostración está programada para {slot}. Gracias y hasta pronto.", lang)
        if _YES_RE.match(utterance)
        else _t("No problem. Thanks for registering, and have a great day.", "Sin problema. Gracias por registrarse y que tenga un buen día.", lang)
    )
    log_event("voice_call_completed", call_sid=call_sid, patient_id=patient.get("_patient_id"))
    return _finish(call_sid, patient.get("_patient_id"), reply, transcript, lang, db_path)


def _handle_duplicate(call_sid: str, utterance: str, patient: dict, transcript: list, lang: str, db_path: Path | None) -> tuple[str, bool, str] | None:
    existing_id = patient.get("_duplicate_patient_id")
    if _YES_RE.match(utterance) and existing_id:
        payload = {k: v for k, v in patient.items() if k in PATIENT_MUTABLE_FIELDS}
        try:
            updated = patient_service.update_patient(existing_id, payload, db_path=db_path)
        except Exception as exc:
            log_event("voice_db_update_failed", call_sid=call_sid, error=str(exc))
            reply = "I ran into a temporary system issue while updating your record. Say yes to try again."
            transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
            voice_repo.upsert_voice_session(call_sid, patient, "duplicate", transcript, db_path=db_path)
            return reply, True, lang
        patient["_patient_id"] = updated["patient_id"]
        reply = _t(
            f"Your information has been updated. You're all set, {updated['first_name']}. Would you like to schedule a first appointment?",
            f"Su información ha sido actualizada. Todo listo, {updated['first_name']}. ¿Le gustaría programar una primera cita?",
            lang,
        )
        transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
        voice_repo.save_call_transcript(call_sid, updated["patient_id"], transcript, db_path=db_path)
        voice_repo.upsert_voice_session(call_sid, patient, "appointment", transcript, db_path=db_path)
        return reply, True, lang
    if _NO_RE.match(utterance):
        reply = _t("Okay, I'll keep your existing record unchanged. Goodbye.", "De acuerdo, mantendremos su registro actual. Hasta pronto.", lang)
        return _finish(call_sid, None, reply, transcript, lang, db_path)
    return None


def _commit_registration(call_sid: str, patient: dict, lang: str, db_path: Path | None) -> tuple[str, str]:
    candidate = {k: v for k, v in patient.items() if k in PATIENT_MUTABLE_FIELDS}
    try:
        existing = patient_service.find_patient_by_phone(str(candidate.get("phone_number", "")), db_path=db_path)
        if existing:
            patient["_duplicate_patient_id"] = existing["patient_id"]
            return "duplicate", _t(
                f"It looks like we already have a record for {existing['first_name']} {existing['last_name']}. Would you like to update your information instead?",
                f"Parece que ya tenemos un registro para {existing['first_name']} {existing['last_name']}. ¿Le gustaría actualizar su información?",
                lang,
            )
        created = patient_service.create_patient(candidate, db_path=db_path)
        patient["_patient_id"] = created["patient_id"]
        return "appointment", _t(
            f"You're all set, {created['first_name']}. Would you like to schedule a first appointment?",
            f"Todo listo, {created['first_name']}. ¿Le gustaría programar una primera cita?",
            lang,
        )
    except PatientValidationError as exc:
        bad = next(iter(exc.errors))
        return "optional", f"Before I save, I need to fix your {FIELD_LABELS.get(bad, bad)}. {exc.errors[bad]}"
    except Exception as exc:
        log_event("voice_db_write_failed", call_sid=call_sid, error=str(exc))
        return "confirm", "I'm sorry, I ran into a temporary database issue while saving. Say yes if you'd like me to try again."


def process_turn(call_sid: str, utterance: str, db_path: Path | None = None) -> tuple[str, bool, str]:
    session = voice_repo.get_voice_session(call_sid, db_path=db_path)
    patient = session["patient"] if session else {}
    stage = session["stage"] if session else "collect"
    transcript = session["transcript"] if session else []
    lang = _lang(patient)

    if not utterance.strip():
        return _t("I didn't catch that. Could you say it again?", "No pude escuchar eso. ¿Podría repetirlo?", lang), True, lang

    transcript.append({"role": "caller", "text": utterance, "at": utc_now()})

    if stage == "appointment":
        return _handle_appointment(call_sid, utterance, patient, transcript, lang, db_path)
    if stage == "duplicate":
        dup_out = _handle_duplicate(call_sid, utterance, patient, transcript, lang, db_path)
        if dup_out:
            return dup_out

    if _ES_RE.search(utterance):
        patient["preferred_language"] = "Spanish"
        lang = "es-US"

    llm = extract_turn_with_openai(patient, utterance, stage)
    action = str(llm.get("action", "continue")).lower()
    reply = str(llm.get("reply") or "Could you tell me a little more?")

    if action == "restart":
        patient = {"preferred_language": "Spanish"} if lang.startswith("es") else {}
        stage = "collect"
        reply = _t("Of course, let's start fresh. What is your first and last name?", "Claro, empecemos de nuevo. ¿Cuál es su nombre y apellido?", lang)
        transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
        voice_repo.upsert_voice_session(call_sid, patient, stage, transcript, db_path=db_path)
        return reply, True, lang

    if action == "cancel":
        return _finish(call_sid, None, reply or "No problem, I haven't saved anything. Goodbye.", transcript, lang, db_path)

    raw_updates = llm.get("updates")
    if isinstance(raw_updates, dict) and raw_updates:
        cleaned, errors = validate_patient_payload(raw_updates, partial=True)
        if errors:
            bad = next(iter(errors))
            reply = _t(
                f"Let me double-check your {FIELD_LABELS.get(bad, bad)}. {errors[bad]} Could you share that again?",
                f"Necesito verificar su {FIELD_LABELS.get(bad, bad)}. {errors[bad]} ¿Podría repetirlo?",
                lang,
            )
            action = "continue"
        else:
            patient.update(cleaned)
            lang = _lang(patient)

    missing = next((f for f in REQUIRED_FIELDS if not patient.get(f)), None)
    if action == "save" and (stage != "confirm" or not _YES_RE.match(utterance)):
        action = "continue"
        stage, reply = ("collect", f"I still need your {FIELD_LABELS[missing]}.") if missing else ("confirm", build_confirmation_readback(patient, lang))
    elif action == "confirm":
        stage, reply = ("collect", f"Before we confirm, I still need your {FIELD_LABELS[missing]}.") if missing else ("confirm", reply)
    elif stage == "confirm" and not _YES_RE.match(utterance):
        stage = "optional"

    if action == "save" and stage == "confirm":
        stage, reply = _commit_registration(call_sid, patient, lang, db_path)

    if stage not in ("confirm", "duplicate", "appointment") and not missing:
        stage = "optional"

    transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
    if stage == "appointment" and patient.get("_patient_id"):
        voice_repo.save_call_transcript(call_sid, patient["_patient_id"], transcript, db_path=db_path)
    voice_repo.upsert_voice_session(call_sid, patient, stage, transcript, db_path=db_path)
    return reply, True, lang
