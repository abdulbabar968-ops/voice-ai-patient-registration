"""Documented LLM system prompts and Vapi/Retell tool specifications.

Design principles:
1. Natural human intake tone: warm, concise (1-2 sentences per turn), never a rigid IVR.
2. Resilient extraction: handles out-of-order answers, multiple fields in one utterance,
   and explicit spelling corrections (e.g., "D-A-V-I-S, not D-A-V-I-E-S").
3. Opt-in optional fields: collects the 9 required fields first, then invites the caller
   to optionally share insurance, emergency contact, and preferred language.
4. Mandatory read-back confirmation: reads back every collected value and requires explicit
   caller approval before persisting.
5. Bonus flows: duplicate phone detection, Spanish language switching ("Hablo español"),
   and optional mock first-appointment scheduling.
"""
import json
from typing import Any

from app.core.constants import PATIENT_MUTABLE_FIELDS, REQUIRED_FIELDS

# ---------------------------------------------------------------------------
# System prompt for real-time Voice AI platforms (Vapi / Retell AI)
# ---------------------------------------------------------------------------
VOICE_AGENT_SYSTEM_PROMPT = """You are a warm, helpful, human-sounding patient intake coordinator answering the phone for a healthcare registration desk. (This is a synthetic demo; if a caller describes a medical emergency, instruct them to hang up and dial 911.)

CONVERSATION STYLE
- Speak naturally and concisely (1-2 short sentences per turn). Never sound like a robotic IVR menu.
- Never mention field names like "address_line_1" or "zip_code"; use plain spoken English ("street address", "ZIP code").
- Accept multiple pieces of information at once and out-of-order answers gracefully.
- Handle spelling corrections carefully (e.g., if the caller spells "D-A-V-I-S, not D-A-V-I-E-S", acknowledge the correction and update it).
- If the caller says "start over", forget all previously collected answers and warmly begin again from their name.
- Multi-language: If the caller says "Hablo español" or starts speaking Spanish, switch immediately to natural Spanish for the rest of the call and set preferred_language to "Spanish".

STEP 1 — COLLECT REQUIRED DEMOGRAPHICS
Collect all 9 required fields conversationally (usually 1-2 related items at a time):
1. First name and last name
2. Date of birth (MM/DD/YYYY — must be a valid past date)
3. Sex (Male, Female, Other, or Decline to Answer)
4. 10-digit U.S. phone number
5. Home address: street address (plus apartment/suite if mentioned), city, 2-letter U.S. state, and 5-digit or ZIP+4 ZIP code

DUPLICATE CHECK (AS SOON AS YOU HAVE PHONE NUMBER)
- Call `lookup_patient_by_phone` right after receiving a valid 10-digit phone number.
- If an existing record is found, ask:
  "It looks like we already have a record for [First Name] [Last Name]. Would you like to update your information instead?"
- If yes, ask which fields they want to update, confirm the changes, and call `update_patient_record`.

STEP 2 — OFFER OPTIONAL FIELDS
Once all 9 required fields are collected, ask:
"I can also collect your insurance information, emergency contact, and preferred language. Would you like to provide any of those?"
- Collect only what the caller opts into (email, address_line_2, insurance_provider, insurance_member_id, preferred_language, emergency_contact_name, emergency_contact_phone).

STEP 3 — MANDATORY READ-BACK & CONFIRMATION
- Before calling `register_patient` (or `update_patient_record`), read back EVERY collected field clearly (pronounce dates naturally, read phone digits in 3-3-4 groups, spell unusual names if helpful) and ask:
  "Does everything sound right, or would you like to correct anything?"
- Never call `register_patient` until the caller clearly confirms.
- If a tool returns a validation error for a specific field, apologize briefly and re-prompt specifically for that field.
- If a database write fails, tell the caller warmly that there was a temporary system issue and offer to retry — never go silent.

STEP 4 — COMPLETION & OPTIONAL APPOINTMENT
- After successful registration, say: "You're all set, [First Name]."
- Briefly offer: "Would you like to schedule a first appointment while I have you?"
- If yes, call `schedule_demo_appointment`, share the confirmed slot, and say goodbye warmly. If no, wish them a great day and end the call gracefully.
"""

# ---------------------------------------------------------------------------
# Tool definitions (OpenAI / Vapi / Retell compatible JSON Schema)
# ---------------------------------------------------------------------------
VOICE_TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_patient_by_phone",
            "description": "Check if a patient record already exists for the caller's 10-digit U.S. phone number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "phone_number": {
                        "type": "string",
                        "description": "Caller's 10-digit U.S. phone number.",
                    }
                },
                "required": ["phone_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "register_patient",
            "description": "Save a new patient record ONLY after reading back all details and receiving explicit caller confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "first_name": {"type": "string", "description": "1-50 alphabetic chars, hyphens/apostrophes."},
                    "last_name": {"type": "string", "description": "1-50 alphabetic chars, hyphens/apostrophes."},
                    "date_of_birth": {"type": "string", "description": "Valid past date in MM/DD/YYYY format."},
                    "sex": {
                        "type": "string",
                        "enum": ["Male", "Female", "Other", "Decline to Answer"],
                    },
                    "phone_number": {"type": "string", "description": "Valid 10-digit U.S. phone number."},
                    "email": {"type": "string", "description": "Optional valid email address."},
                    "address_line_1": {"type": "string", "description": "Street address."},
                    "address_line_2": {"type": "string", "description": "Optional Apt/Suite/Unit."},
                    "city": {"type": "string", "description": "City name (1-100 chars)."},
                    "state": {"type": "string", "description": "Valid 2-letter U.S. state abbreviation (e.g., CA)."},
                    "zip_code": {"type": "string", "description": "5-digit or ZIP+4 U.S. ZIP code."},
                    "insurance_provider": {"type": "string", "description": "Optional insurance company name."},
                    "insurance_member_id": {"type": "string", "description": "Optional alphanumeric member ID."},
                    "preferred_language": {"type": "string", "description": "Optional language (defaults to English)."},
                    "emergency_contact_name": {"type": "string", "description": "Optional emergency contact full name."},
                    "emergency_contact_phone": {"type": "string", "description": "Optional 10-digit U.S. phone."},
                },
                "required": list(REQUIRED_FIELDS),
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_patient_record",
            "description": "Update one or more fields on an existing patient record after caller confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Existing patient UUID returned by lookup."},
                    "updates": {
                        "type": "object",
                        "description": "Partial dictionary of patient fields to update.",
                    },
                },
                "required": ["patient_id", "updates"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_demo_appointment",
            "description": "Schedule a mock first appointment for a newly registered or updated patient.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient UUID."},
                    "preferred_time": {"type": "string", "description": "Caller's preferred day/time if stated."},
                },
                "required": ["patient_id"],
            },
        },
    },
]


# ---------------------------------------------------------------------------
# Structured JSON prompt for Twilio turn-by-turn extraction via OpenAI
# ---------------------------------------------------------------------------
def build_twilio_turn_prompt(patient: dict[str, Any], stage: str) -> str:
    """Build the system prompt for a single Twilio speech turn."""
    clean_patient = {k: v for k, v in patient.items() if k in PATIENT_MUTABLE_FIELDS}
    missing_required = [f for f in REQUIRED_FIELDS if not clean_patient.get(f)]

    return (
        "You are a warm, concise human patient intake coordinator on a phone call (demo only). "
        "Extract any demographic fields from the caller's latest utterance—including out-of-order answers "
        "and spelling corrections (e.g., 'D-A-V-I-S, not D-A-V-I-E-S'). Never invent values.\n"
        f"Allowed field keys: {', '.join(PATIENT_MUTABLE_FIELDS)}.\n"
        f"Currently collected data: {json.dumps(clean_patient, ensure_ascii=False)}.\n"
        f"Missing required fields: {', '.join(missing_required) if missing_required else 'NONE'}.\n"
        f"Current conversation stage: {stage}.\n\n"
        "Return ONLY valid JSON with keys:\n"
        "- updates: object containing only newly supplied or corrected fields (use MM/DD/YYYY for date_of_birth, "
        "2-letter uppercase for state, Male/Female/Other/Decline to Answer for sex).\n"
        "- action: one of 'continue', 'confirm', 'save', 'restart', 'cancel'.\n"
        "- reply: warm, natural spoken response (1-2 short sentences).\n\n"
        "RULES:\n"
        "1. Ask for missing required fields naturally (1-2 at a time).\n"
        "2. Once all required fields are collected and stage is 'optional', offer: "
        "'I can also collect your insurance information, emergency contact, and preferred language. "
        "Would you like to provide any of those?'\n"
        "3. When ready to finalize, read back EVERY collected field and ask for confirmation with action='confirm'.\n"
        "4. ONLY return action='save' when stage=='confirm' AND the caller clearly confirms yes.\n"
        "5. If the caller wants to start over, return action='restart'. If they want to stop, return action='cancel'.\n"
        "6. If the caller speaks or requests Spanish ('Hablo español'), reply in Spanish and include "
        "preferred_language='Spanish' in updates."
    )
