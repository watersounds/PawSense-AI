"""Dependency container and API token verification for FastAPI routes."""

from __future__ import annotations

from dataclasses import dataclass
import hmac
import logging

from fastapi import Depends, Request

from app.analyzer.base import MultimodalAnalyzer
from app.capture.base import MediaCaptureBackend
from app.config import Settings
from app.event_manager.state_machine import EventManagerSkeleton
from app.exceptions import AuthMisconfiguredError, UnauthorizedError
from app.ha_client.base import HomeAssistantClient
from app.sensors.registry import SensorRegistry
from app.storage.database import SQLiteEventIndex
from app.storage.event_store import EventStore
from app.storage.telemetry_store import JsonlTelemetryStore


@dataclass
class AppContainer:
    settings: Settings
    started_monotonic: float
    db: SQLiteEventIndex
    telemetry_store: JsonlTelemetryStore
    event_store: EventStore
    sensor_registry: SensorRegistry
    event_manager: EventManagerSkeleton
    capture_backend: MediaCaptureBackend
    analyzer: MultimodalAnalyzer
    ha_client: HomeAssistantClient
    logger: logging.Logger


def get_container(request: Request) -> AppContainer:
    """Retrieve the initialized AppContainer from ``app.state``."""
    return request.app.state.container


def verify_api_token(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> None:
    """Validate optional/required ``X-PawSense-Token`` header in constant time."""
    configured_token = container.settings.secrets.api_token
    if container.settings.auth.require_token and not configured_token:
        raise AuthMisconfiguredError(
            "API token is required by configuration but PAWSENSE_API_TOKEN is not set."
        )
    if not configured_token:
        return
    provided = request.headers.get("X-PawSense-Token", "")
    if not provided or not hmac.compare_digest(provided, configured_token):
        raise UnauthorizedError("Invalid or missing X-PawSense-Token.")
