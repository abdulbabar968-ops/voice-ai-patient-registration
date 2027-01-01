"""Module 4 tests: Voice AI state machine, guardrails, Twilio TwiML, Vapi, and Retell webhooks."""
import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.repositories import voice_repo
from app.services import patient_service

FULL_PATIENT = {
    "first_name": "Jane",
    "last_name": "Davis",
    "date_of_birth": "04/12/1988",
    "sex": "Female",
    "phone_number": "4155550123",
    "address_line_1": "100 Market Street",
    "city": "San Francisco",
    "state": "CA",
    "zip_code": "94105",
}


def test_voice_config_endpoint(tmp_path: Path):
    app = create_app(db_path=tmp_path / "voice_cfg.sqlite", seed_demo=False)
    with TestClient(app) as client:
        res = client.get("/voice/config")
        assert res.status_code == 200
        data = res.json()["data"]
        assert "patient intake coordinator" in data["system_prompt"]
        tool_names = [t["function"]["name"] for t in data["tools"]]
        assert tool_names == [
            "lookup_patient_by_phone",
            "register_patient",
            "update_patient_record",
            "schedule_demo_appointment",
        ]


def test_twilio_happy_path_confirmation_guardrail_and_transcript(tmp_path: Path):
    db_file = tmp_path / "twilio_happy.sqlite"
    app = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app) as client:
        start = client.post("/voice/twilio/incoming", data={"CallSid": "CA-100"})
        assert start.status_code == 200
        assert "<Gather" in start.text

        turns = [
            # Turn 1: LLM tries to jump straight to save -> guardrail must force read-back confirm first
            {"updates": FULL_PATIENT, "action": "save", "reply": "Saving now."},
            # Turn 2: Caller explicitly confirms -> now saves & offers appointment
            {"updates": {}, "action": "save", "reply": "Saved!"},
        ]
        with patch("app.services.voice.flow_engine.extract_turn_with_openai", side_effect=turns):
            t1 = client.post(
                "/voice/twilio/turn",
                data={"CallSid": "CA-100", "SpeechResult": "Jane Davis, 04/12/1988, Female..."},
            )
            assert "read that back" in t1.text.lower()
            assert patient_service.list_patients(db_path=db_file) == []

            t2 = client.post(
                "/voice/twilio/turn",
                data={"CallSid": "CA-100", "SpeechResult": "Yes, that is correct"},
            )
            assert "all set, Jane" in t2.text
            assert "first appointment" in t2.text

        patients = patient_service.list_patients(db_path=db_file)
        assert len(patients) == 1
        pid = patients[0]["patient_id"]

        # Accept mock appointment -> call ends gracefully with <Hangup/>
        t3 = client.post("/voice/twilio/turn", data={"CallSid": "CA-100", "SpeechResult": "Yes please"})
        assert "<Hangup/>" in t3.text
        assert "appointment is scheduled" in t3.text

        transcripts = patient_service.get_patient_transcripts(pid, db_path=db_file)
        assert len(transcripts) == 1
        assert len(transcripts[0]["transcript"]) >= 4


def test_twilio_invalid_dob_reprompt_restart_spanish_and_disconnect(tmp_path: Path):
    db_file = tmp_path / "twilio_edges.sqlite"
    app = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app) as client:
        client.post("/voice/twilio/incoming", data={"CallSid": "CA-200"})
        turns = [
            {"updates": {"date_of_birth": "12/31/2099"}, "action": "continue", "reply": "Got it."},
            {"updates": {}, "action": "restart", "reply": "Restarting."},
            {"updates": {"first_name": "Carlos"}, "action": "continue", "reply": "Gracias Carlos."},
        ]
        with patch("app.services.voice.flow_engine.extract_turn_with_openai", side_effect=turns):
            bad_dob = client.post(
                "/voice/twilio/turn",
                data={"CallSid": "CA-200", "SpeechResult": "December 31st 2099"},
            )
            assert "date of birth" in bad_dob.text.lower()
            assert "not in the future" in bad_dob.text.lower()

            restarted = client.post(
                "/voice/twilio/turn",
                data={"CallSid": "CA-200", "SpeechResult": "Actually let's start over"},
            )
            assert "start fresh" in restarted.text.lower()

            spanish = client.post(
                "/voice/twilio/turn",
                data={"CallSid": "CA-200", "SpeechResult": "Hablo español, soy Carlos"},
            )
            assert 'language="es-US"' in spanish.text

        # Simulate mid-call disconnect -> session cleaned up, zero corrupt patient records
        status = client.post(
            "/voice/twilio/status",
            data={"CallSid": "CA-200", "CallStatus": "completed"},
        )
        assert status.status_code == 200
        assert voice_repo.get_voice_session("CA-200", db_path=db_file) is None
        assert patient_service.list_patients(db_path=db_file) == []


def test_twilio_duplicate_detection_updates_existing_and_handles_db_error(tmp_path: Path):
    db_file = tmp_path / "twilio_dup.sqlite"
    app = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app) as client:
        existing = patient_service.create_patient(FULL_PATIENT, db_path=db_file)
        client.post("/voice/twilio/incoming", data={"CallSid": "CA-300"})

        updated_data = {**FULL_PATIENT, "city": "Oakland"}
        turns = [
            {"updates": updated_data, "action": "confirm", "reply": "Confirm?"},
            {"updates": {}, "action": "save", "reply": "Saving."},
        ]
        with patch("app.services.voice.flow_engine.extract_turn_with_openai", side_effect=turns):
            client.post("/voice/twilio/turn", data={"CallSid": "CA-300", "SpeechResult": "All details"})
            dup_prompt = client.post("/voice/twilio/turn", data={"CallSid": "CA-300", "SpeechResult": "Yes"})
            assert "already have a record for Jane Davis" in dup_prompt.text

        # Simulate DB failure on update -> caller hears graceful error (not silence/500)
        with patch("app.services.voice.flow_engine.patient_service.update_patient", side_effect=RuntimeError("disk full")):
            db_err = client.post("/voice/twilio/turn", data={"CallSid": "CA-300", "SpeechResult": "Yes update"})
            assert db_err.status_code == 200
            assert "temporary system issue" in db_err.text.lower()

        # Retry succeeds -> updates existing record instead of creating duplicate
        retry = client.post("/voice/twilio/turn", data={"CallSid": "CA-300", "SpeechResult": "Yes"})
        assert "information has been updated" in retry.text.lower()
        all_patients = patient_service.list_patients(db_path=db_file)
        assert len(all_patients) == 1
        assert all_patients[0]["patient_id"] == existing["patient_id"]
        assert all_patients[0]["city"] == "Oakland"


def test_vapi_tool_calls_and_end_of_call_transcript(tmp_path: Path):
    db_file = tmp_path / "vapi.sqlite"
    app = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app) as client:
        # 1. lookup_patient_by_phone -> not found
        lookup = client.post(
            "/voice/vapi/webhook",
            json={
                "message": {
                    "type": "tool-calls",
                    "call": {"id": "vapi-call-1"},
                    "toolCallList": [
                        {
                            "id": "tc-1",
                            "function": {
                                "name": "lookup_patient_by_phone",
                                "arguments": {"phone_number": "415-555-0123"},
                            },
                        }
                    ],
                }
            },
        )
        assert lookup.status_code == 200
        res1 = json.loads(lookup.json()["results"][0]["result"])
        assert res1["found"] is False

        # 2. register_patient -> invalid phone returns clear validation errors
        bad_reg = client.post(
            "/voice/vapi/webhook",
            json={
                "message": {
                    "type": "tool-calls",
                    "call": {"id": "vapi-call-1"},
                    "toolCallList": [
                        {
                            "id": "tc-2",
                            "function": {
                                "name": "register_patient",
                                "arguments": {**FULL_PATIENT, "phone_number": "123"},
                            },
                        }
                    ],
                }
            },
        )
        res2 = json.loads(bad_reg.json()["results"][0]["result"])
        assert res2["ok"] is False
        assert "phone_number" in res2["validation_errors"]

        # 3. register_patient -> valid saves patient
        ok_reg = client.post(
            "/voice/vapi/webhook",
            json={
                "message": {
                    "type": "tool-calls",
                    "call": {"id": "vapi-call-1"},
                    "toolCallList": [
                        {
                            "id": "tc-3",
                            "function": {"name": "register_patient", "arguments": FULL_PATIENT},
                        }
                    ],
                }
            },
        )
        res3 = json.loads(ok_reg.json()["results"][0]["result"])
        assert res3["ok"] is True
        pid = res3["patient_id"]

        # 4. end-of-call-report links transcript to saved patient
        report = client.post(
            "/voice/vapi/webhook",
            json={
                "message": {
                    "type": "end-of-call-report",
                    "call": {"id": "vapi-call-1"},
                    "messages": [
                        {"role": "assistant", "message": "Hello, what is your name?"},
                        {"role": "user", "message": "Jane Davis"},
                    ],
                }
            },
        )
        assert report.status_code == 200
        transcripts = patient_service.get_patient_transcripts(pid, db_path=db_file)
        assert len(transcripts) == 1
        assert transcripts[0]["call_sid"] == "vapi-call-1"


def test_retell_tool_and_secret_verification(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "retell.sqlite"
    app = create_app(db_path=db_file, seed_demo=False)
    monkeypatch.setenv("RETELL_WEBHOOK_SECRET", "top-secret")

    with TestClient(app) as client:
        # Missing secret -> 401
        unauth = client.post("/voice/retell/tools/register_patient", json={"args": FULL_PATIENT})
        assert unauth.status_code == 401

        # Valid secret -> creates patient
        headers = {"x-retell-secret": "top-secret"}
        created = client.post(
            "/voice/retell/tools/register_patient",
            headers=headers,
            json={"call": {"call_id": "retell-1"}, "args": FULL_PATIENT},
        )
        assert created.status_code == 200
        pid = created.json()["patient_id"]

        # Lookup finds existing patient with duplicate prompt
        found = client.post(
            "/voice/retell/tools/lookup_patient_by_phone",
            headers=headers,
            json={"args": {"phone_number": "4155550123"}},
        )
        assert found.json()["found"] is True
        assert "Jane Davis" in found.json()["prompt"]

        # Partial update via Retell tool
        updated = client.post(
            "/voice/retell/tools/update_patient_record",
            headers=headers,
            json={"args": {"patient_id": pid, "updates": {"city": "San Jose"}}},
        )
        assert updated.json()["ok"] is True
        assert updated.json()["patient"]["city"] == "San Jose"

        # call_ended saves transcript
        ended = client.post(
            "/voice/retell/webhook",
            headers=headers,
            json={
                "event": "call_ended",
                "call": {
                    "call_id": "retell-1",
                    "transcript_object": [{"role": "user", "content": "Hi, I'm Jane"}],
                },
            },
        )
        assert ended.status_code == 200
        assert len(patient_service.get_patient_transcripts(pid, db_path=db_file)) == 1
