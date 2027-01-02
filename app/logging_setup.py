"""Structured UTC logging with ContextVar-based event_id correlation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import time

current_event_id: ContextVar[str] = ContextVar("event_id", default="-")

LOG_FORMAT = "%(asctime)sZ %(levelname)s [%(name)s] [event_id=%(event_id)s] %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S"


@contextmanager
def bind_event_id(event_id: str | None) -> Iterator[None]:
    """Bind an ``event_id`` to the current execution context for log correlation."""
    token = current_event_id.set(event_id if event_id else "-")
    try:
        yield
    finally:
        current_event_id.reset(token)


class EventIdLogFilter(logging.Filter):
    """Inject ``record.event_id`` from ContextVar when not explicitly provided."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "event_id"):
            record.event_id = current_event_id.get()
        return True


def _build_utc_formatter() -> logging.Formatter:
    formatter = logging.Formatter(fmt=LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    formatter.converter = time.gmtime
    return formatter


def close_logger_handlers(logger: logging.Logger) -> None:
    """Close and detach handlers managed by configure_logging."""
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except OSError:
            pass


def configure_logging(
    level: str = "INFO",
    logs_dir: Path | None = None,
    enable_file: bool = True,
    logger_name: str = "pawsense",
) -> logging.Logger:
    """Configure the PawSense logger with UTC timestamps and event_id injection.

    Calling this multiple times safely replaces prior handlers instead of duplicating them.
    """
    logger = logging.getLogger(logger_name)
    close_logger_handlers(logger)

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    formatter = _build_utc_formatter()
    event_filter = EventIdLogFilter()

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(numeric_level)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(event_filter)
    logger.addHandler(stream_handler)

    if enable_file and logs_dir is not None:
        logs_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            logs_dir / "pawsense_cam.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(event_filter)
        logger.addHandler(file_handler)

    return logger
