"""Structured application and voice-conversation logging."""
import json
import logging
from pathlib import Path
from typing import Any

LOGGER_NAME = "patient_registration"


def configure_logging(log_file: Path | None = None) -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger.propagate = False
    return logger


def log_event(event: str, **payload: Any) -> None:
    logger = logging.getLogger(LOGGER_NAME)
    logger.info("%s %s", event, json.dumps(payload, ensure_ascii=False, default=str))
