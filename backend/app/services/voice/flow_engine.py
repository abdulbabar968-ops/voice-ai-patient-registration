"""Deterministic conversation guardrail state machine for phone registration.

Stages:
  collect     -> gathering the 9 required patient fields
  optional    -> offering optional fields (insurance, emergency contact, language)
  confirm     -> read-back completed; awaiting explicit caller yes or correction
  duplicate   -> existing phone record detected; asking whether to update instead
  appointment -> registration saved; offering a mock first appointment slot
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

_YES_RE = re.compile(
    r"^\s*(yes|yeah|yep|yup|correct|that's right|that is right|sounds good|confirm|sí|si|claro|correcto)\b",
    re.I,
)
_NO_RE = re.compile(r"^\s*(no|nope|no thanks|not now|no gracias|skip)\b", re.I)
_SPANISH_TRIGGER_RE = re.compile(
    r"\b(hablo espa[nñ]ol|en espa[nñ]ol|speak spanish|spanish please)\b",
    re.I,
)


def _detect_language(patient: dict[str, Any]) -> str:
    pref = str(patient.get("preferred_language") or "").lower()
    return "es-US" if pref.startswith("span") or pref.startswith("espa") else "en-US"


def build_confirmation_readback(patient: dict[str, Any], language: str) -> str:
    entries = [
        f"{FIELD_LABELS.get(field, field)}: {patient[field]}"
        for field in PATIENT_MUTABLE_FIELDS
        if patient.get(field)
    ]
    summary = "; ".join(entries)
    if language.startswith("es"):
        return (
            f"Permítame confirmar su información: {summary}. "
            "¿Es correcta? Diga sí para guardar o indíqueme qué desea corregir."
        )
    return (
        f"Let me read that back to confirm: {summary}. "
        "Does everything sound right? Say yes to save, or tell me anything you'd like to correct."
    )


def mock_next_appointment_slot(language: str = "en-US") -> str:
    target = date.today() + timedelta(days=3)
    if target.weekday() >= 5:  # move weekend slots to Monday
        target += timedelta(days=7 - target.weekday())
    formatted = target.strftime("%A, %B %d at 10:00 AM")
    return formatted


def start_call(call_sid: str, db_path: Path | None = None) -> tuple[str, str]:
    """Initialize a clean call session and return the warm opening greeting."""
    greeting = (
        "Thank you for calling patient registration. "
        "I'll collect a few details and read everything back before saving. "
        "Could I start with your first and last name?"
    )
    transcript = [{"role": "assistant", "text": greeting, "at": utc_now()}]
    voice_repo.upsert_voice_session(call_sid, {}, "collect", transcript, db_path=db_path)
    log_event("voice_call_started", call_sid=call_sid)
    return greeting, "en-US"


def handle_call_disconnect(call_sid: str, call_status: str, db_path: Path | None = None) -> None:
    """Clean up abandoned mid-call sessions without writing partial patient data."""
    session = voice_repo.get_voice_session(call_sid, db_path=db_path)
    if session is None:
        return
    patient = session["patient"]
    patient_id = patient.get("_patient_id")
    if patient_id:
        voice_repo.save_call_transcript(call_sid, patient_id, session["transcript"], db_path=db_path)
    voice_repo.delete_voice_session(call_sid, db_path=db_path)
    log_event(
        "voice_call_ended",
        call_sid=call_sid,
        call_status=call_status,
        saved_patient_id=patient_id,
        turns=len(session["transcript"]),
    )


def _close_session(
    call_sid: str,
    patient_id: str | None,
    transcript: list[dict[str, Any]],
    db_path: Path | None,
) -> None:
    if patient_id:
        voice_repo.save_call_transcript(call_sid, patient_id, transcript, db_path=db_path)
    voice_repo.delete_voice_session(call_sid, db_path=db_path)


def process_turn(
    call_sid: str,
    utterance: str,
    db_path: Path | None = None,
) -> tuple[str, bool, str]:
    """Process one caller speech turn. Returns (spoken_reply, keep_listening, language)."""
    session = voice_repo.get_voice_session(call_sid, db_path=db_path)
    if session is None:
        patient: dict[str, Any] = {}
        stage = "collect"
        transcript: list[dict[str, Any]] = []
    else:
        patient = session["patient"]
        stage = session["stage"]
        transcript = session["transcript"]

    language = _detect_language(patient)
    if not utterance.strip():
        msg = (
            "No pude escuchar eso. ¿Podría repetirlo por favor?"
            if language.startswith("es")
            else "I didn't quite catch that. Could you say it again?"
        )
        return msg, True, language

    transcript.append({"role": "caller", "text": utterance, "at": utc_now()})

    # Stage: post-registration mock appointment offer
    if stage == "appointment":
        patient_id = patient.get("_patient_id")
        if _YES_RE.match(utterance):
            slot = mock_next_appointment_slot(language)
            reply = (
                f"Su primera cita de demostración está programada para {slot}. Gracias por llamar y que tenga un excelente día."
                if language.startswith("es")
                else f"Great, your demo appointment is scheduled for {slot}. Thanks for registering, and have a wonderful day."
            )
        else:
            reply = (
                "Sin problema. Gracias por registrarse y que tenga un excelente día."
                if language.startswith("es")
                else "No problem at all. Thanks for registering, and have a wonderful day."
            )
        transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
        _close_session(call_sid, patient_id, transcript, db_path)
        log_event("voice_call_completed", call_sid=call_sid, patient_id=patient_id)
        return reply, False, language

    # Stage: duplicate phone detected -> confirm update vs keep existing
    if stage == "duplicate":
        existing_id = patient.get("_duplicate_patient_id")
        if _YES_RE.match(utterance) and existing_id:
            payload = {k: v for k, v in patient.items() if k in PATIENT_MUTABLE_FIELDS}
            try:
                updated = patient_service.update_patient(existing_id, payload, db_path=db_path)
            except Exception as exc:
                log_event("voice_db_update_failed", call_sid=call_sid, error=str(exc))
                reply = (
                    "I ran into a temporary system issue while updating your record. "
                    "Would you like me to try saving your update again?"
                )
                transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
                voice_repo.upsert_voice_session(call_sid, patient, "duplicate", transcript, db_path=db_path)
                return reply, True, language

            patient["_patient_id"] = updated["patient_id"]
            reply = (
                f"Su información ha sido actualizada. Todo listo, {updated['first_name']}. "
                "¿Le gustaría programar una primera cita?"
                if language.startswith("es")
                else f"Your information has been updated. You're all set, {updated['first_name']}. "
                "Would you like to schedule a first appointment?"
            )
            transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
            voice_repo.save_call_transcript(call_sid, updated["patient_id"], transcript, db_path=db_path)
            voice_repo.upsert_voice_session(call_sid, patient, "appointment", transcript, db_path=db_path)
            return reply, True, language

        if _NO_RE.match(utterance):
            reply = (
                "De acuerdo, mantendremos su registro actual sin cambios. Hasta pronto."
                if language.startswith("es")
                else "Okay, I'll keep your existing record unchanged. Thanks for calling, goodbye."
            )
            transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
            _close_session(call_sid, None, transcript, db_path)
            return reply, False, language

    # Spanish language switch trigger
    if _SPANISH_TRIGGER_RE.search(utterance):
        patient["preferred_language"] = "Spanish"
        language = "es-US"

    # LLM extraction & natural reply generation
    llm_result = extract_turn_with_openai(patient, utterance, stage)
    action = str(llm_result.get("action", "continue")).lower()
    reply = str(llm_result.get("reply") or "Could you tell me a little more?")

    if action == "restart":
        patient = {"preferred_language": "Spanish"} if language.startswith("es") else {}
        stage = "collect"
        reply = (
            "Claro, empecemos de nuevo. ¿Cuál es su nombre y apellido?"
            if language.startswith("es")
            else "Of course, let's start fresh. What is your first and last name?"
        )
        transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
        voice_repo.upsert_voice_session(call_sid, patient, stage, transcript, db_path=db_path)
        return reply, True, language

    if action == "cancel":
        reply = reply or "No problem, I haven't saved anything. Goodbye."
        transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
        _close_session(call_sid, None, transcript, db_path)
        return reply, False, language

    # Validate newly extracted updates strictly via Pydantic before mutating session state
    raw_updates = llm_result.get("updates") or {}
    if isinstance(raw_updates, dict) and raw_updates:
        cleaned, errors = validate_patient_payload(raw_updates, partial=True)
        if errors:
            bad_field = next(iter(errors))
            label = FIELD_LABELS.get(bad_field, bad_field)
            reply = (
                f"Necesito verificar su {label}. {errors[bad_field]} ¿Podría repetirlo?"
                if language.startswith("es")
                else f"Let me double-check your {label}. {errors[bad_field]} Could you share that again?"
            )
            action = "continue"
        else:
            patient.update(cleaned)
            language = _detect_language(patient)

    # Guardrail: never allow saving unless caller is in 'confirm' stage AND explicitly said yes
    if action == "save" and (stage != "confirm" or not _YES_RE.match(utterance)):
        missing = next((f for f in REQUIRED_FIELDS if not patient.get(f)), None)
        action = "continue"
        if missing:
            stage = "collect"
            reply = f"I still need your {FIELD_LABELS[missing]}. Could you share that?"
        else:
            stage = "confirm"
            reply = build_confirmation_readback(patient, language)
    elif action == "confirm":
        missing = next((f for f in REQUIRED_FIELDS if not patient.get(f)), None)
        if missing:
            stage = "collect"
            reply = f"Before we confirm, I still need your {FIELD_LABELS[missing]}."
        else:
            stage = "confirm"
    elif stage == "confirm" and not _YES_RE.match(utterance):
        # Caller requested a correction during confirmation -> move back to optional/confirm cycle
        stage = "optional"

    # Persist patient on verified confirmation
    if action == "save" and stage == "confirm":
        candidate = {k: v for k, v in patient.items() if k in PATIENT_MUTABLE_FIELDS}
        try:
            existing = patient_service.find_patient_by_phone(
                str(candidate.get("phone_number", "")), db_path=db_path
            )
            if existing is not None:
                patient["_duplicate_patient_id"] = existing["patient_id"]
                stage = "duplicate"
                reply = (
                    f"Parece que ya tenemos un registro para {existing['first_name']} {existing['last_name']}. "
                    "¿Le gustaría actualizar su información?"
                    if language.startswith("es")
                    else f"It looks like we already have a record for {existing['first_name']} {existing['last_name']}. "
                    "Would you like to update your information instead?"
                )
            else:
                created = patient_service.create_patient(candidate, db_path=db_path)
                patient["_patient_id"] = created["patient_id"]
                stage = "appointment"
                reply = (
                    f"Todo listo, {created['first_name']}. ¿Le gustaría programar una primera cita?"
                    if language.startswith("es")
                    else f"You're all set, {created['first_name']}. Would you like to schedule a first appointment?"
                )
        except PatientValidationError as exc:
            bad_field = next(iter(exc.errors))
            stage = "optional"
            reply = f"Before I save, I need to fix your {FIELD_LABELS.get(bad_field, bad_field)}. {exc.errors[bad_field]}"
        except Exception as exc:
            log_event("voice_db_write_failed", call_sid=call_sid, error=str(exc))
            stage = "confirm"
            reply = (
                "I'm sorry, I ran into a temporary database issue while saving your registration. "
                "Say yes if you'd like me to try again, or you can call back shortly."
            )

    if stage not in ("confirm", "duplicate", "appointment") and all(patient.get(f) for f in REQUIRED_FIELDS):
        stage = "optional"

    transcript.append({"role": "assistant", "text": reply, "at": utc_now()})
    if stage == "appointment" and patient.get("_patient_id"):
        voice_repo.save_call_transcript(call_sid, patient["_patient_id"], transcript, db_path=db_path)
    voice_repo.upsert_voice_session(call_sid, patient, stage, transcript, db_path=db_path)
    return reply, True, language
