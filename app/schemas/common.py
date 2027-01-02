"""Shared schema constants, enums, timestamp helpers, and identifier validators."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import re

from pydantic import BaseModel

from app.exceptions import InvalidEventIdError

SCHEMA_VERSION = "1.0"
EVENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_event_id(value: str) -> str:
    """Validate an event_id against strict safe path characters."""
    if not isinstance(value, str) or not EVENT_ID_PATTERN.fullmatch(value):
        raise InvalidEventIdError(
            "event_id must be 1-64 characters matching ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
        )
    return value


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted with millisecond precision and trailing Z."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_utc_iso(value: str) -> datetime:
    """Parse an ISO-8601 timestamp with explicit timezone and normalize to UTC."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        raise ValueError("timestamp must include an explicit timezone offset or 'Z'")
    return dt.astimezone(timezone.utc)


class EventType(str, Enum):
    URINATION = "urination"
    DEFECATION = "defecation"
    VISIT_ONLY = "visit_only"
    PASS_BY = "pass_by"
    UNCERTAIN = "uncertain"


class EventStatus(str, Enum):
    PENDING_ENTRY = "pending_entry"
    RECORDING = "recording"
    POST_EVENT_SAMPLING = "post_event_sampling"
    FINALIZING = "finalizing"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    ERROR = "error"


UNFINISHED_EVENT_STATUSES: frozenset[EventStatus] = frozenset(
    {
        EventStatus.PENDING_ENTRY,
        EventStatus.RECORDING,
        EventStatus.POST_EVENT_SAMPLING,
        EventStatus.FINALIZING,
        EventStatus.ANALYZING,
    }
)


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
