"""Health check endpoint."""
from fastapi import APIRouter

from app.core.responses import ok_envelope

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check() -> dict:
    return ok_envelope({"status": "ok"})
