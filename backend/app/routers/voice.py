"""Voice AI & Telephony webhook routers (Vapi, Retell AI, and Twilio TwiML)."""
import hmac
import json
import os
from pathlib import Path
from typing import Any
import uuid

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import log_event
from app.core.responses import json_error, json_ok
from app.services.voice.flow_engine import handle_call_disconnect, process_turn, start_call
from app.services.voice.prompts import VOICE_AGENT_SYSTEM_PROMPT, VOICE_TOOLS_SPEC
from app.services.voice.twilio_adapter import build_twiml_gather, build_twiml_hangup
from app.services.voice.vapi_retell import (
    execute_voice_tool,
    handle_retell_webhook,
    handle_vapi_webhook,
)

router = APIRouter(tags=["Voice AI & Telephony"])


def _get_db_path(request: Request) -> Path | None:
    return getattr(request.app.state, "db_path", None)


def _turn_action_url(request: Request) -> str:
    public_base = os.getenv("PUBLIC_BASE_URL", settings.public_base_url).strip().rstrip("/")
    if public_base:
        return f"{public_base}/voice/twilio/turn"
    return str(request.url_for("twilio_voice_turn"))


def _xml_response(xml: str) -> Response:
    return Response(content=xml, media_type="text/xml")


def _verify_secret(expected_env: str, configured: str, provided: str | None) -> bool:
    secret = os.getenv(expected_env, configured).strip()
    if not secret:
        return True
    if not provided:
        return False
    return hmac.compare_digest(secret, provided.strip())


# ---------------------------------------------------------------------------
# Assistant Prompt & Tool Schema Inspector (for Vapi / Retell setup & review)
# ---------------------------------------------------------------------------
@router.get("/voice/config")
def get_voice_assistant_config() -> JSONResponse:
    return json_ok(
        {
            "system_prompt": VOICE_AGENT_SYSTEM_PROMPT,
            "tools": VOICE_TOOLS_SPEC,
            "webhooks": {
                "vapi_server_url": "/voice/vapi/webhook",
                "retell_tool_url": "/voice/retell/tools/{tool_name}",
                "retell_events_url": "/voice/retell/webhook",
                "twilio_incoming_url": "/voice/twilio/incoming",
                "twilio_status_url": "/voice/twilio/status",
            },
        }
    )


# ---------------------------------------------------------------------------
# Twilio TwiML Webhooks (with /voice and /voice/turn compatibility aliases)
# ---------------------------------------------------------------------------
@router.post("/voice/twilio/incoming", name="twilio_voice_incoming")
@router.post("/voice", include_in_schema=False)
async def twilio_voice_incoming(request: Request) -> Response:
    form = await request.form()
    call_sid = str(form.get("CallSid") or uuid.uuid4())
    greeting, language = start_call(call_sid, db_path=_get_db_path(request))
    xml = build_twiml_gather(greeting, _turn_action_url(request), language=language)
    return _xml_response(xml)


@router.post("/voice/twilio/turn", name="twilio_voice_turn")
@router.post("/voice/turn", include_in_schema=False)
async def twilio_voice_turn(request: Request) -> Response:
    form = await request.form()
    call_sid = str(form.get("CallSid") or "unknown")
    utterance = str(form.get("SpeechResult") or "").strip()
    try:
        reply, keep_listening, language = process_turn(
            call_sid, utterance, db_path=_get_db_path(request)
        )
        if keep_listening:
            return _xml_response(build_twiml_gather(reply, _turn_action_url(request), language=language))
        return _xml_response(build_twiml_hangup(reply, language=language))
    except Exception as exc:
        log_event("twilio_turn_failed", call_sid=call_sid, error=str(exc))
        fallback = (
            "I'm sorry, I hit a quick snag processing that. "
            "Could you repeat what you just said, or call back in a moment?"
        )
        return _xml_response(build_twiml_gather(fallback, _turn_action_url(request)))


@router.post("/voice/twilio/status")
async def twilio_call_status(request: Request) -> JSONResponse:
    form = await request.form()
    call_sid = str(form.get("CallSid") or "")
    call_status = str(form.get("CallStatus") or "completed")
    if call_sid:
        handle_call_disconnect(call_sid, call_status, db_path=_get_db_path(request))
    return json_ok({"call_sid": call_sid, "status": call_status})


# ---------------------------------------------------------------------------
# Vapi Server URL Webhook (tool-calls + end-of-call-report)
# ---------------------------------------------------------------------------
@router.post("/voice/vapi/webhook")
async def vapi_webhook(request: Request) -> JSONResponse:
    if not _verify_secret("VAPI_WEBHOOK_SECRET", settings.vapi_webhook_secret, request.headers.get("x-vapi-secret")):
        return json_error("Unauthorized webhook secret.", status_code=401)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError):
        return json_error("Invalid JSON payload.", status_code=400)
    if not isinstance(payload, dict):
        return json_error("Expected JSON object.", status_code=400)

    result = handle_vapi_webhook(payload, db_path=_get_db_path(request))
    return JSONResponse(content=result, status_code=200)


# ---------------------------------------------------------------------------
# Retell AI Custom Tool & Lifecycle Webhooks
# ---------------------------------------------------------------------------
@router.post("/voice/retell/tools/{tool_name}")
async def retell_tool_webhook(tool_name: str, request: Request) -> JSONResponse:
    if not _verify_secret("RETELL_WEBHOOK_SECRET", settings.retell_webhook_secret, request.headers.get("x-retell-secret")):
        return json_error("Unauthorized webhook secret.", status_code=401)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError):
        return json_error("Invalid JSON payload.", status_code=400)
    if not isinstance(payload, dict):
        return json_error("Expected JSON object.", status_code=400)

    call_obj = payload.get("call") if isinstance(payload.get("call"), dict) else {}
    call_id = str(call_obj.get("call_id") or payload.get("call_id") or "") or None
    raw_args = payload.get("args") if "args" in payload else payload
    result = execute_voice_tool(tool_name, raw_args, call_id=call_id, db_path=_get_db_path(request))
    return JSONResponse(content=result, status_code=200)


@router.post("/voice/retell/webhook")
async def retell_events_webhook(request: Request) -> JSONResponse:
    if not _verify_secret("RETELL_WEBHOOK_SECRET", settings.retell_webhook_secret, request.headers.get("x-retell-secret")):
        return json_error("Unauthorized webhook secret.", status_code=401)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError):
        return json_error("Invalid JSON payload.", status_code=400)
    if not isinstance(payload, dict):
        return json_error("Expected JSON object.", status_code=400)

    result = handle_retell_webhook(payload, db_path=_get_db_path(request))
    return JSONResponse(content=result, status_code=200)
