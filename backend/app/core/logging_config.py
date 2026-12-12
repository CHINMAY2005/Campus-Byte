"""Structured server and client-bridge logging configuration."""

import contextvars
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.config import get_settings

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class RequestContextFilter(logging.Filter):
    """Inject the current HTTP request_id into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        return True


def setup_logging() -> logging.Logger:
    """Configure root and CampusBite loggers for stdout and rotating file output."""
    settings = get_settings()
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

    log_format = (
        "%(asctime)s | %(levelname)-8s | req=%(request_id)s | %(name)s | %(message)s"
    )
    formatter = logging.Formatter(log_format, datefmt="%Y-%m-%dT%H:%M:%SZ")
    req_filter = RequestContextFilter()

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if not root_logger.handlers:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        stream_handler.addFilter(req_filter)
        root_logger.addHandler(stream_handler)

        log_path = Path(settings.LOG_FILE_PATH)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(req_filter)
        root_logger.addHandler(file_handler)

    app_logger = logging.getLogger("campusbite")
    app_logger.setLevel(level)
    return app_logger
