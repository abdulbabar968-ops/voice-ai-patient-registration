r"""One-command Vapi.ai Assistant + U.S. Phone Number provisioning script.

Usage:
    1. Put your Vapi Private API Key in backend/.env as VAPI_API_KEY=...
    2. Ensure PUBLIC_BASE_URL in backend/.env points to your live HTTPS host (e.g. ngrok/Railway).
    3. Run from backend/:
         .\.venv\Scripts\python.exe scripts\provision_vapi.py
       Optional area code:
         .\.venv\Scripts\python.exe scripts\provision_vapi.py --area-code 415
"""
import argparse
import os
from pathlib import Path
import ssl
import sys

import httpx

# Allow importing `app.*` when executed as `python scripts/provision_vapi.py`
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.services.voice.prompts import VOICE_AGENT_SYSTEM_PROMPT, VOICE_TOOLS_SPEC  # noqa: E402

VAPI_API_BASE = "https://api.vapi.ai"


def build_assistant_payload(webhook_url: str, webhook_secret: str) -> dict:
    server_cfg: dict = {
        "url": webhook_url,
        "headers": {"ngrok-skip-browser-warning": "true"},
    }
    if webhook_secret:
        server_cfg["secret"] = webhook_secret

    tools = []
    for spec in VOICE_TOOLS_SPEC:
        tools.append(
            {
                "type": "function",
                "function": spec["function"],
                "server": server_cfg,
            }
        )

    payload: dict = {
        "name": "Patient Registration Intake Coordinator",
        "firstMessage": (
            "Hello! Thank you for calling the patient registration desk. "
            "I can help get you registered today—could I start with your first and last name?"
        ),
        "server": server_cfg,
        "serverMessages": ["tool-calls", "end-of-call-report", "status-update"],
        "transcriber": {
            "provider": "deepgram",
            "model": "nova-2",
            "language": "multi",
        },
        "model": {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "temperature": 0.3,
            "messages": [{"role": "system", "content": VOICE_AGENT_SYSTEM_PROMPT}],
            "tools": tools,
        },
        "voice": {
            "provider": "deepgram",
            "voiceId": "luna",
        },
        "endCallMessage": "Thank you for calling patient registration. Have a wonderful day!",
    }
    return payload


def provision(area_code: str | None = None) -> None:
    api_key = os.getenv("VAPI_API_KEY", "").strip()
    if not api_key:
        sys.exit(
            "ERROR: VAPI_API_KEY is missing.\n"
            "1. Sign in at https://dashboard.vapi.ai -> API Keys -> copy your Private API Key.\n"
            "2. Add `VAPI_API_KEY=<your-key>` to backend/.env and re-run this script."
        )

    public_base = os.getenv("PUBLIC_BASE_URL", settings.public_base_url).strip().rstrip("/")
    if not public_base.startswith("https://") or public_base.endswith(".example"):
        sys.exit(
            f"ERROR: PUBLIC_BASE_URL must be a live public HTTPS URL (currently: '{public_base}').\n"
            "Set PUBLIC_BASE_URL in backend/.env to your ngrok/Railway/Render HTTPS URL."
        )

    webhook_url = f"{public_base}/voice/vapi/webhook"
    webhook_secret = os.getenv("VAPI_WEBHOOK_SECRET", settings.vapi_webhook_secret).strip()
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    ssl_ctx = ssl.create_default_context()
    with httpx.Client(base_url=VAPI_API_BASE, headers=headers, verify=ssl_ctx, timeout=30.0) as client:
        # Step 1: Create Vapi Assistant
        print(f"Creating Vapi assistant pointed at {webhook_url} ...")
        asst_payload = build_assistant_payload(webhook_url, webhook_secret)
        asst_resp = client.post("/assistant", json=asst_payload)
        if asst_resp.status_code >= 400:
            sys.exit(f"Failed to create assistant ({asst_resp.status_code}): {asst_resp.text}")
        assistant = asst_resp.json()
        assistant_id = assistant["id"]
        print(f"  Assistant created: {assistant_id}")

        # Step 2: Provision a free U.S. Vapi phone number attached to this assistant
        fallback_codes = [area_code] if area_code else []
        fallback_codes.extend(["469", "832", "404", "312", "702", "206", "617", "213"])

        print("Provisioning free Vapi U.S. phone number ...")
        phone_resp = None
        for code in fallback_codes:
            phone_payload: dict = {
                "provider": "vapi",
                "name": "Patient Registration Line",
                "numberDesiredAreaCode": code,
                "assistantId": assistant_id,
            }
            phone_resp = client.post("/phone-number", json=phone_payload)
            if phone_resp.status_code < 400:
                break
            print(f"  Area code {code} unavailable; trying next available U.S. area code ...")

        if phone_resp is None or phone_resp.status_code >= 400:
            sys.exit(
                f"Assistant {assistant_id} was created, but phone provisioning failed "
                f"({phone_resp.status_code if phone_resp else 'N/A'}): "
                f"{phone_resp.text if phone_resp else ''}\n"
                "You can attach a free Vapi phone number manually in https://dashboard.vapi.ai -> Phone Numbers."
            )

        phone = phone_resp.json()
        number = phone.get("number") or phone.get("sipUri") or "(check Vapi dashboard)"
        print("\n=== VAPI PROVISIONING COMPLETE ===")
        print(f"Phone Number : {number}")
        print(f"Phone ID     : {phone.get('id')}")
        print(f"Assistant ID : {assistant_id}")
        print(f"Webhook URL  : {webhook_url}")
        print("\nNext: Call this number to test, and paste it into README.md!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Provision Vapi assistant & U.S. phone number.")
    parser.add_argument("--area-code", default=None, help="Optional 3-digit U.S. area code (e.g. 415)")
    args = parser.parse_args()
    provision(area_code=args.area_code)
