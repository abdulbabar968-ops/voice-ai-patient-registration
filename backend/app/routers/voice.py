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
from app.services.voice.vapi_retell import execute_voice_tool, handle_retell_webhook, handle_vapi_webhook

router = APIRouter(tags=["Voice AI & Telephony"])


def _db(request: Request) -> Path | None:
    return getattr(request.app.state, "db_path", None)


def _turn_url(request: Request) -> str:
    base = os.getenv("PUBLIC_BASE_URL", settings.public_base_url).strip().rstrip("/")
    return f"{base}/voice/twilio/turn" if base else str(request.url_for("twilio_voice_turn"))


def _xml(content: str) -> Response:
    return Response(content=content, media_type="text/xml")


async def _parse_webhook(
    request: Request,
    secret_env: str,
    configured: str,
    header_name: str,
) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    expected = os.getenv(secret_env, configured).strip()
    provided = (request.headers.get(header_name) or "").strip()
    if expected and not hmac.compare_digest(expected, provided):
        return None, json_error("Unauthorized webhook secret.", status_code=401)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError):
        return None, json_error("Invalid JSON payload.", status_code=400)
    if not isinstance(payload, dict):
        return None, json_error("Expected JSON object.", status_code=400)
    return payload, None


@router.get("/voice/config")
def get_voice_assistant_config() -> JSONResponse:
    return json_ok({
        "system_prompt": VOICE_AGENT_SYSTEM_PROMPT,
        "tools": VOICE_TOOLS_SPEC,
        "webhooks": {
            "vapi_server_url": "/voice/vapi/webhook",
            "retell_tool_url": "/voice/retell/tools/{tool_name}",
            "retell_events_url": "/voice/retell/webhook",
            "twilio_incoming_url": "/voice/twilio/incoming",
            "twilio_status_url": "/voice/twilio/status",
        },
    })


@router.post("/voice/twilio/incoming", name="twilio_voice_incoming")
@router.post("/voice", include_in_schema=False)
async def twilio_voice_incoming(request: Request) -> Response:
    form = await request.form()
    call_sid = str(form.get("CallSid") or uuid.uuid4())
    greeting, lang = start_call(call_sid, db_path=_db(request))
    return _xml(build_twiml_gather(greeting, _turn_url(request), language=lang))


@router.post("/voice/twilio/turn", name="twilio_voice_turn")
@router.post("/voice/turn", include_in_schema=False)
async def twilio_voice_turn(request: Request) -> Response:
    form = await request.form()
    call_sid = str(form.get("CallSid") or "unknown")
    utterance = str(form.get("SpeechResult") or "").strip()
    try:
        reply, listen, lang = process_turn(call_sid, utterance, db_path=_db(request))
        return _xml(build_twiml_gather(reply, _turn_url(request), language=lang) if listen else build_twiml_hangup(reply, language=lang))
    except Exception as exc:
        log_event("twilio_turn_failed", call_sid=call_sid, error=str(exc))
        return _xml(build_twiml_gather("I'm sorry, I hit a snag processing that. Could you repeat what you said?", _turn_url(request)))


@router.post("/voice/twilio/status")
async def twilio_call_status(request: Request) -> JSONResponse:
    form = await request.form()
    call_sid = str(form.get("CallSid") or "")
    status = str(form.get("CallStatus") or "completed")
    if call_sid:
        handle_call_disconnect(call_sid, status, db_path=_db(request))
    return json_ok({"call_sid": call_sid, "status": status})


@router.post("/voice/vapi/webhook")
async def vapi_webhook(request: Request) -> JSONResponse:
    payload, err = await _parse_webhook(request, "VAPI_WEBHOOK_SECRET", settings.vapi_webhook_secret, "x-vapi-secret")
    if err:
        return err
    return JSONResponse(content=handle_vapi_webhook(payload, db_path=_db(request)), status_code=200)


@router.post("/voice/retell/tools/{tool_name}")
async def retell_tool_webhook(tool_name: str, request: Request) -> JSONResponse:
    payload, err = await _parse_webhook(request, "RETELL_WEBHOOK_SECRET", settings.retell_webhook_secret, "x-retell-secret")
    if err:
        return err
    call_id = str((payload.get("call") or {}).get("call_id") or payload.get("call_id") or "") or None
    return JSONResponse(content=execute_voice_tool(tool_name, payload.get("args", payload), call_id=call_id, db_path=_db(request)), status_code=200)


@router.post("/voice/retell/webhook")
async def retell_events_webhook(request: Request) -> JSONResponse:
    payload, err = await _parse_webhook(request, "RETELL_WEBHOOK_SECRET", settings.retell_webhook_secret, "x-retell-secret")
    if err:
        return err
    return JSONResponse(content=handle_retell_webhook(payload, db_path=_db(request)), status_code=200)
