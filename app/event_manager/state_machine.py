"""Event lifecycle state machine skeleton (Phase 3 placeholder).

The actual sensor-triggered transitions, pre-record ring buffer coordination,
and post-event odor sampling window will be implemented in Phase 3 after
松果 CAM audio/video capture capabilities are probed.
"""

from __future__ import annotations

from enum import Enum


class EventState(str, Enum):
    """States matching Spec Section 5."""

    IDLE = "IDLE"
    PENDING_ENTRY = "PENDING_ENTRY"
    RECORDING = "RECORDING"
    POST_EVENT_SAMPLING = "POST_EVENT_SAMPLING"
    FINALIZING = "FINALIZING"
    ANALYZING = "ANALYZING"
    COMPLETED = "COMPLETED"
    ERROR = "ERROR"


class EventManagerSkeleton:
    """Read-only Phase 2 placeholder for the event state machine."""

    def __init__(self) -> None:
        self._state: EventState = EventState.IDLE
        self._active_event_id: str | None = None

    @property
    def active(self) -> bool:
        """Returns False in Phase 2 because automatic event triggering is deferred to Phase 3."""
        return False

    @property
    def current_state(self) -> EventState:
        return self._state

    @property
    def active_event_id(self) -> str | None:
        return self._active_event_id
