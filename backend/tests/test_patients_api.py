"""Module 3 tests: FastAPI REST endpoints, HTTP status codes, CORS, and restart persistence."""
from pathlib import Path
import uuid

from fastapi.testclient import TestClient

from app.main import create_app
from app.repositories import voice_repo

SAMPLE_PATIENT = {
    "first_name": "Jane",
    "last_name": "Doe",
    "date_of_birth": "04/12/1988",
    "sex": "Female",
    "phone_number": "(415) 555-0123",
    "address_line_1": "100 Market Street",
    "city": "San Francisco",
    "state": "ca",
    "zip_code": "94105",
}


def test_health_and_cors_headers(tmp_path: Path):
    app = create_app(db_path=tmp_path / "api.sqlite", seed_demo=False)
    with TestClient(app) as client:
        res = client.get("/health", headers={"Origin": "http://localhost:5173"})
        assert res.status_code == 200
        assert res.json() == {"data": {"status": "ok"}, "error": None}
        assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_patient_crud_filters_status_codes_and_envelope(tmp_path: Path):
    db_file = tmp_path / "api_crud.sqlite"
    app = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app) as client:
        # 400 on malformed JSON
        bad_json = client.post("/patients", content="{broken", headers={"Content-Type": "application/json"})
        assert bad_json.status_code == 400
        assert bad_json.json()["data"] is None
        assert bad_json.json()["error"]

        # 422 on invalid fields (future DOB, 3-digit phone)
        invalid = client.post(
            "/patients",
            json={**SAMPLE_PATIENT, "date_of_birth": "12/31/2099", "phone_number": "123"},
        )
        assert invalid.status_code == 422
        body = invalid.json()
        assert body["data"] is None
        assert "date_of_birth" in body["error"]
        assert "phone_number" in body["error"]

        # 201 create
        created_res = client.post("/patients", json=SAMPLE_PATIENT)
        assert created_res.status_code == 201
        created = created_res.json()
        assert created["error"] is None
        patient = created["data"]
        pid = patient["patient_id"]
        assert patient["state"] == "CA"
        assert patient["phone_number"] == "4155550123"
        assert patient["date_of_birth"] == "04/12/1988"
        assert patient["preferred_language"] == "English"

        # 200 GET by id + 404 on invalid/missing UUID
        assert client.get(f"/patients/{pid}").status_code == 200
        assert client.get("/patients/not-a-uuid").status_code == 404
        assert client.get(f"/patients/{uuid.uuid4()}").status_code == 404

        # 200 GET list with all 3 filters
        filtered = client.get("/patients?last_name=doe&date_of_birth=1988-04-12&phone_number=415-555-0123")
        assert filtered.status_code == 200
        assert len(filtered.json()["data"]) == 1

        # 400 empty PUT, 422 invalid PUT, 200 partial PUT
        assert client.put(f"/patients/{pid}", json={}).status_code == 400
        assert client.put(f"/patients/{pid}", json={"zip_code": "bad"}).status_code == 422
        updated = client.put(f"/patients/{pid}", json={"city": "Oakland", "email": "jane@example.com"})
        assert updated.status_code == 200
        assert updated.json()["data"]["city"] == "Oakland"
        assert updated.json()["data"]["email"] == "jane@example.com"

        # Transcripts endpoint
        voice_repo.save_call_transcript(
            "call-xyz", pid, [{"role": "caller", "text": "Hello"}], db_path=db_file
        )
        t_res = client.get(f"/patients/{pid}/transcripts")
        assert t_res.status_code == 200
        assert len(t_res.json()["data"]) == 1

        # 200 soft delete + excluded from GET + second delete returns 404
        deleted = client.delete(f"/patients/{pid}")
        assert deleted.status_code == 200
        assert deleted.json()["data"]["patient_id"] == pid
        assert deleted.json()["data"]["deleted_at"]
        assert client.get(f"/patients/{pid}").status_code == 404
        assert client.delete(f"/patients/{pid}").status_code == 404
        assert client.get("/patients").json()["data"] == []


def test_data_persists_across_server_restarts(tmp_path: Path):
    db_file = tmp_path / "restart.sqlite"

    app_v1 = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app_v1) as client1:
        res = client1.post("/patients", json=SAMPLE_PATIENT)
        assert res.status_code == 201
        pid = res.json()["data"]["patient_id"]

    # Simulate a fresh process restart pointing to the same database file
    app_v2 = create_app(db_path=db_file, seed_demo=False)
    with TestClient(app_v2) as client2:
        res2 = client2.get(f"/patients/{pid}")
        assert res2.status_code == 200
        assert res2.json()["data"]["first_name"] == "Jane"
        assert client2.get("/openapi.json").status_code == 200
