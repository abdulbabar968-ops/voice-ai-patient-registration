"""FastAPI application factory with CORS, body-size guard, and uniform JSON errors."""
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.logging import LOGGER_NAME, configure_logging
from app.core.responses import json_error
from app.db.schema import init_db
from app.db.seed import seed_demo_patients
from app.routers.health import router as health_router
from app.routers.patients import router as patients_router
from app.routers.voice import router as voice_router

MAX_REQUEST_BYTES = 1 * 1024 * 1024  # 1 MB


def create_app(db_path: Path | None = None, *, seed_demo: bool | None = None) -> FastAPI:
    resolved_db = db_path if db_path is not None else settings.database_path
    should_seed = settings.seed_demo_data if seed_demo is None else seed_demo

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        configure_logging(settings.log_file)
        init_db(application.state.db_path)
        if should_seed:
            seed_demo_patients(application.state.db_path)
        yield

    application = FastAPI(
        title="Voice AI Patient Registration API",
        version="1.0.0",
        description="REST API and Voice AI webhook backend for U.S. patient demographic registration.",
        lifespan=lifespan,
    )
    application.state.db_path = resolved_db

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def limit_body_size(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_REQUEST_BYTES:
            return json_error("Request body is too large.", status_code=413)
        return await call_next(request)

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return json_error(detail, status_code=exc.status_code)

    @application.exception_handler(RequestValidationError)
    async def request_validation_handler(_request: Request, exc: RequestValidationError):
        return json_error(exc.errors(), status_code=422)

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception):
        logging.getLogger(LOGGER_NAME).exception("unhandled_server_error")
        return json_error("Internal server error.", status_code=500)

    application.include_router(health_router)
    application.include_router(patients_router)
    application.include_router(voice_router)

    return application


app = create_app()
