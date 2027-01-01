"""Patient REST API router (thin HTTP adapter over patient_service)."""
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from app.core.responses import json_error, json_ok
from app.schemas.patient import PatientCreate, PatientUpdate
from app.services import patient_service
from app.services.patient_service import (
    EmptyUpdateError,
    PatientNotFoundError,
    PatientValidationError,
)

router = APIRouter(prefix="/patients", tags=["Patients"])


def _get_db_path(request: Request) -> Path | None:
    return getattr(request.app.state, "db_path", None)


async def _read_json_object(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError):
        return None, json_error("Invalid JSON request body.", status_code=400)
    if not isinstance(payload, dict):
        return None, json_error("Expected a JSON object.", status_code=400)
    return payload, None


@router.get("")
def list_patients_endpoint(
    request: Request,
    last_name: str | None = Query(default=None, description="Filter by patient last name"),
    date_of_birth: str | None = Query(default=None, description="Filter by DOB (MM/DD/YYYY or YYYY-MM-DD)"),
    phone_number: str | None = Query(default=None, description="Filter by 10-digit U.S. phone number"),
) -> JSONResponse:
    records = patient_service.list_patients(
        last_name=last_name,
        date_of_birth=date_of_birth,
        phone_number=phone_number,
        db_path=_get_db_path(request),
    )
    return json_ok(records, status_code=200)


@router.get("/{patient_id}")
def get_patient_endpoint(patient_id: str, request: Request) -> JSONResponse:
    try:
        record = patient_service.get_patient(patient_id, db_path=_get_db_path(request))
        return json_ok(record, status_code=200)
    except PatientNotFoundError as exc:
        return json_error(str(exc), status_code=404)


@router.post(
    "",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": PatientCreate.model_json_schema()}},
        }
    },
)
async def create_patient_endpoint(request: Request) -> JSONResponse:
    payload, parse_err = await _read_json_object(request)
    if parse_err is not None:
        return parse_err
    try:
        created = patient_service.create_patient(payload, db_path=_get_db_path(request))
        return json_ok(created, status_code=201)
    except PatientValidationError as exc:
        return json_error(exc.errors, status_code=422)


@router.put(
    "/{patient_id}",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": PatientUpdate.model_json_schema()}},
        }
    },
)
async def update_patient_endpoint(patient_id: str, request: Request) -> JSONResponse:
    payload, parse_err = await _read_json_object(request)
    if parse_err is not None:
        return parse_err
    try:
        updated = patient_service.update_patient(patient_id, payload, db_path=_get_db_path(request))
        return json_ok(updated, status_code=200)
    except PatientNotFoundError as exc:
        return json_error(str(exc), status_code=404)
    except EmptyUpdateError as exc:
        return json_error(str(exc), status_code=400)
    except PatientValidationError as exc:
        return json_error(exc.errors, status_code=422)


@router.delete("/{patient_id}")
def delete_patient_endpoint(patient_id: str, request: Request) -> JSONResponse:
    try:
        deleted = patient_service.delete_patient(patient_id, db_path=_get_db_path(request))
        return json_ok(deleted, status_code=200)
    except PatientNotFoundError as exc:
        return json_error(str(exc), status_code=404)


@router.get("/{patient_id}/transcripts")
def list_patient_transcripts_endpoint(patient_id: str, request: Request) -> JSONResponse:
    try:
        transcripts = patient_service.get_patient_transcripts(patient_id, db_path=_get_db_path(request))
        return json_ok(transcripts, status_code=200)
    except PatientNotFoundError as exc:
        return json_error(str(exc), status_code=404)
