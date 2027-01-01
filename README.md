# Voice AI Agent — Patient Registration System

A decoupled, modular **Voice AI Patient Registration System** that collects standard U.S. patient demographics over a real phone call, persists records in SQLite, exposes a validated REST API, and provides an independent React dashboard.

## Live Demo (24/7 Cloud Hosted on Railway)

- **Phone Number to Call**: `+1 (469) 257-3196` (`+14692573196`)
- **API Base URL**: `https://backend-production-f6907fea.up.railway.app`
- **Frontend Dashboard URL**: `https://frontend-production-1382accf.up.railway.app`
- **Swagger / OpenAPI Docs**: `https://backend-production-f6907fea.up.railway.app/docs`
- **Voice Prompt & Tools Config**: `https://backend-production-f6907fea.up.railway.app/voice/config`
- **Vapi Server Webhook**: `https://backend-production-f6907fea.up.railway.app/voice/vapi/webhook`
- **Twilio Incoming Webhook**: `https://backend-production-f6907fea.up.railway.app/voice/twilio/incoming`

---

## System Architecture

```text
Phone Call (Caller)
        │
        ▼
Voice AI / Telephony (Vapi / Retell AI / Twilio TwiML)
        │  tool calls / speech webhooks
        ▼
┌──────────────────────────────────────────────────────────┐
│  backend/ (FastAPI)                                      │
│  routers/       -> HTTP & webhook adapters               │
│  services/      -> shared patient_service + voice engine │
│  schemas/       -> Pydantic v2 validation & sanitization │
│  repositories/  -> pure SQLite CRUD & transcripts        │
└───────────────────────────┬──────────────────────────────┘
                            │
                            ▼
                 SQLite (WAL, persistent)
                            ▲
                            │ REST API ({ data, error })
┌───────────────────────────┴──────────────────────────────┐
│  frontend/ (React + Vite SPA)                            │
│  src/api/        -> patientsApi.js REST client           │
│  src/components/ -> PatientForm, PatientTable, Modal     │
└──────────────────────────────────────────────────────────┘
```

### Folder Structure

```text
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI factory, CORS, uniform JSON error handlers
│   │   ├── core/                       # config.py, constants.py, logging.py, responses.py
│   │   ├── db/                         # connection.py, schema.py, seed.py
│   │   ├── schemas/                    # patient.py (Pydantic v2 validation & normalization)
│   │   ├── repositories/               # patient_repo.py, voice_repo.py
│   │   ├── services/
│   │   │   ├── patient_service.py      # Shared service used by REST API & Voice Agent
│   │   │   └── voice/                  # prompts.py, llm_client.py, flow_engine.py, twilio_adapter.py, vapi_retell.py
│   │   └── routers/                    # health.py, patients.py, voice.py
│   ├── tests/                          # test_db_layer.py, test_validation.py, test_patients_api.py, test_voice_flow.py
│   ├── .env.example
│   ├── requirements.txt
│   └── run.py
│
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js
    ├── .env.example
    └── src/
        ├── App.jsx
        ├── api/patientsApi.js
        ├── components/                 # PatientForm.jsx, PatientTable.jsx, TranscriptModal.jsx
        ├── utils/formatters.js
        └── styles/main.css
```

---

## Tech Stack Justification

- **FastAPI + Pydantic v2 (`backend/`)**: Clean async HTTP/webhook handling, strict server-side input validation shared across both REST endpoints and voice tool calls, and automatic interactive OpenAPI docs at `/docs`.
- **SQLite with WAL Mode**: Zero external DB ops overhead, survives server restarts cleanly, enforces column constraints and foreign keys, and isolates SQL inside `repositories/` so swapping to PostgreSQL is localized.
- **Vapi / Retell AI + Twilio TwiML Adapters**: Supports low-latency conversational Voice AI platforms (natural barge-in, crisp TTS/STT, tool calling) out of the box, plus direct Twilio `<Gather>` + OpenAI support as a self-contained fallback.
- **React + Vite (`frontend/`)**: Completely decoupled SPA communicating strictly over REST + CORS, deployable independently (Vercel/Netlify) or locally alongside the backend.

---

## Local Setup & Run

### 1. Backend (`http://localhost:8000`)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

Optional demo seed data (inserts 2 synthetic patients if DB is empty):

```powershell
python -m app.db.seed
```

### 2. Frontend (`http://localhost:5173`)

In a second terminal:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`. Swagger UI is available at `http://localhost:8000/docs`.

---

## REST API Reference

All REST responses follow `{ "data": ..., "error": null }` on success and `{ "data": null, "error": ... }` on failure, with HTTP status codes `200`, `201`, `400`, `404`, `413`, `422`, and `500`.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `GET` | `/patients` | List active patients. Optional filters: `last_name`, `date_of_birth`, `phone_number` |
| `GET` | `/patients/{id}` | Retrieve a single active patient by UUID |
| `POST` | `/patients` | Create a patient (`201`) |
| `PUT` | `/patients/{id}` | Partial update of an existing patient (`200`) |
| `DELETE` | `/patients/{id}` | Soft-delete a patient (sets `deleted_at`; never hard-deletes) |
| `GET` | `/patients/{id}/transcripts` | Retrieve stored voice call transcripts linked to a patient |
| `GET` | `/voice/config` | View the documented Voice AI system prompt and tool JSON schemas |

### Example `POST /patients` Payload

```json
{
  "first_name": "Jane",
  "last_name": "Davis",
  "date_of_birth": "04/12/1988",
  "sex": "Female",
  "phone_number": "(415) 555-0123",
  "address_line_1": "100 Market Street",
  "city": "San Francisco",
  "state": "CA",
  "zip_code": "94105"
}
```

---

## Telephony & Voice AI Setup

Deploy `backend/` to any HTTPS host (Railway, Render, Fly.io, or `ngrok http 8000`), then connect your chosen provider:

1. **Vapi (Recommended — one-command automated setup)**:
   - Add your Vapi Private API Key (`VAPI_API_KEY=...`) in `backend/.env`.
   - Run the automated provisioning script from `backend/`:
     ```powershell
     .\.venv\Scripts\python.exe scripts\provision_vapi.py --area-code 415
     ```
     This automatically creates the Vapi Assistant (using `VOICE_AGENT_SYSTEM_PROMPT` and all 4 tool definitions), sets the Server URL to `POST <API_BASE_URL>/voice/vapi/webhook`, and provisions a free U.S. phone number linked to it.
   - *(Manual alternative)*: Fetch `system_prompt` and `tools` from `GET <API_BASE_URL>/voice/config`, paste them into https://dashboard.vapi.ai, set Server URL to `POST <API_BASE_URL>/voice/vapi/webhook`, and attach a U.S. phone number.
   - Optionally set `VAPI_WEBHOOK_SECRET` in both `.env` and Vapi's `x-vapi-secret` header.
2. **Retell AI**:
   - Paste `system_prompt` from `GET /voice/config`.
   - Point each custom function tool to `POST <API_BASE_URL>/voice/retell/tools/{tool_name}` (`lookup_patient_by_phone`, `register_patient`, `update_patient_record`, `schedule_demo_appointment`).
   - Point call lifecycle webhooks to `POST <API_BASE_URL>/voice/retell/webhook`.
3. **Twilio TwiML (Direct OpenAI fallback)**:
   - Set `OPENAI_API_KEY` and `PUBLIC_BASE_URL` in `backend/.env`.
   - Set the Twilio phone number's **A Call Comes In** webhook to `POST <PUBLIC_BASE_URL>/voice/twilio/incoming`.
   - Set **Call Status Changes** callback to `POST <PUBLIC_BASE_URL>/voice/twilio/status`.

### Included Bonus Capabilities
- **Duplicate Detection**: Checks `phone_number` and offers to update the existing patient record instead of creating a duplicate.
- **Spanish Switching**: Saying *"Hablo español"* switches the voice conversation to Spanish and sets `preferred_language = "Spanish"`.
- **Call Transcripts**: Persisted and linked to `patient_id`, viewable via `GET /patients/{id}/transcripts` and the React dashboard.
- **Mock Appointment Scheduling**: Offers a sample first appointment slot after registration completes.
- **Decoupled Web Dashboard**: React + Vite UI for creating, filtering, editing, soft-deleting patients, and viewing transcripts.
- **Automated Tests**: Unit and integration tests across DB, validation, REST API, and voice flows.

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `PORT` | No | `8000` | Backend server port |
| `HOST` | No | `0.0.0.0` | Bind address |
| `ENV` | No | `development` | `development` enables Uvicorn auto-reload |
| `DATABASE_PATH` | No | `./data/patients.sqlite` | Persistent SQLite file path |
| `SEED_DEMO_DATA` | No | `false` | Set `true` to auto-seed 2 synthetic patients when DB is empty |
| `CORS_ORIGINS` | No | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins (comma-separated) |
| `LOG_FILE` | No | `./logs/app.log` | Structured conversation/event log file (also logs to stdout) |
| `OPENAI_API_KEY` | For Twilio | — | OpenAI key for Twilio turn extraction |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | OpenAI model name |
| `PUBLIC_BASE_URL` | For Twilio | — | Public HTTPS origin for Twilio `<Gather>` callbacks |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_PHONE_NUMBER` | For Twilio | — | Twilio credentials (never commit secrets) |
| `VAPI_WEBHOOK_SECRET` | Optional | — | Enforces `x-vapi-secret` header verification |
| `RETELL_WEBHOOK_SECRET` | Optional | — | Enforces `x-retell-secret` header verification |

### Frontend (`frontend/.env`)

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `VITE_API_BASE_URL` | No | `http://localhost:8000` | Base URL of the deployed FastAPI backend |

---

## Running Automated Tests

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

Frontend production build check:

```powershell
cd frontend
npm run build
```

---

## Known Limitations, Trade-offs & Next Steps

- **Not HIPAA-compliant**: Built strictly for synthetic demonstration data. Production healthcare deployment requires BAA-covered vendors, encryption at rest/in transit, RBAC/authentication, immutable audit logs, and PHI redaction in logs.
- **SQLite vs. Managed PostgreSQL**: SQLite WAL is ideal for fast single-instance deployment, while horizontal scaling requires PostgreSQL + Alembic migrations (isolated behind `backend/app/repositories/`).
- **Telephony Provisioning**: Live U.S. phone number provisioning requires active Vapi/Retell/Twilio account credentials configured in the deployment environment.
- **Webhook Signature Hardening**: Vapi/Retell shared-secret headers are supported; for public Twilio production traffic, add full `X-Twilio-Signature` HMAC validation and rate limiting.
