"""Constrained Home Assistant client interface matching Spec Section 10."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import EventType


class HAEventPayload(BaseModel):
    """Strictly constrained payload sent to HA (no LLM-generated entity IDs or commands)."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: EventType
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_duration_seconds: int = Field(ge=0)
    needs_human_review: bool


class HomeAssistantClient(ABC):
    """Interface for delivering validated event outcomes to Home Assistant."""

    @abstractmethod
    async def send_event(self, payload: HAEventPayload) -> dict[str, Any]:
        """Deliver a validated event payload to HA and return execution summary."""


class NoopHomeAssistantClient(HomeAssistantClient):
    """Safe Phase 2 placeholder that never triggers physical devices."""

    async def send_event(self, payload: HAEventPayload) -> dict[str, Any]:
        return {
            "delivered": False,
            "reason": "home_assistant_client_not_enabled_in_phase2",
            "event_id": payload.event_id,
        }
