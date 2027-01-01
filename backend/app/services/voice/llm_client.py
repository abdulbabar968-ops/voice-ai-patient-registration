"""OpenAI LLM adapter for structured speech-turn extraction and conversational replies."""
import json
import os
import ssl
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import log_event
from app.services.voice.prompts import build_twilio_turn_prompt

OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"


class VoiceLLMError(RuntimeError):
    """Raised when the upstream LLM fails or returns an invalid payload."""


def extract_turn_with_openai(patient: dict[str, Any], utterance: str, stage: str) -> dict[str, Any]:
    """Call OpenAI Responses API with JSON mode to extract updates and craft a natural reply."""
    api_key = os.getenv("OPENAI_API_KEY", settings.openai_api_key).strip()
    model = os.getenv("OPENAI_MODEL", settings.openai_model).strip() or "gpt-4o-mini"

    if not api_key:
        return {
            "updates": {},
            "action": "continue",
            "reply": (
                "Voice registration is not configured with an AI key yet. "
                "Please use the web dashboard or call back once configured."
            ),
        }

    system_prompt = build_twilio_turn_prompt(patient, stage)
    body = {
        "model": model,
        "input": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": utterance},
        ],
        "text": {"format": {"type": "json_object"}},
        "max_output_tokens": 400,
    }

    try:
        with httpx.Client(verify=ssl.create_default_context(), timeout=20.0) as client:
            resp = client.post(
                OPENAI_RESPONSES_URL,
                json=body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
            resp.raise_for_status()
            result = resp.json()

        output_text = next(
            item["text"]
            for block in result.get("output", [])
            for item in block.get("content", [])
            if item.get("type") == "output_text"
        )
        parsed = json.loads(output_text)
        if not isinstance(parsed, dict) or not isinstance(parsed.get("reply"), str):
            raise ValueError("LLM response missing required 'reply' string.")
        return parsed
    except (httpx.HTTPError, KeyError, StopIteration, ValueError, json.JSONDecodeError) as exc:
        log_event("voice_llm_error", error=str(exc), stage=stage)
        raise VoiceLLMError("Voice assistant is temporarily unavailable.") from exc
