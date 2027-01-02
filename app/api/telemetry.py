"""Telemetry ingestion and optional sensor-event trigger endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError

from app.api.deps import AppContainer, get_container, verify_api_token
from app.exceptions import BadRequestError, PayloadTooLargeError
from app.logging_setup import bind_event_id
from app.schemas.common import utc_now_iso
from app.schemas.telemetry import (
    SensorEventAck,
    SensorEventIn,
    TelemetryAck,
    TelemetryIn,
)

router = APIRouter(prefix="/api/v1", tags=["telemetry"])


async def _read_json_body(request: Request, max_bytes: int) -> dict[str, Any]:
    content_length_raw = request.headers.get("content-length")
    if content_length_raw is not None:
        try:
            content_length = int(content_length_raw)
        except ValueError as exc:
            raise BadRequestError(
                "Content-Length must be an integer.", code="invalid_content_length"
            ) from exc
        if content_length > max_bytes:
            raise PayloadTooLargeError(
                f"Request body exceeds maximum allowed size of {max_bytes} bytes."
            )

    raw = await request.body()
    if len(raw) == 0:
        raise BadRequestError("Request body must not be empty.", code="empty_body")
    if len(raw) > max_bytes:
        raise PayloadTooLargeError(
            f"Request body exceeds maximum allowed size of {max_bytes} bytes."
        )

    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequestError(f"Malformed JSON payload: {exc}", code="invalid_json") from exc

    if not isinstance(parsed, dict):
        raise BadRequestError("Request payload must be a JSON object.", code="invalid_json")
    return parsed


def _format_pydantic_error(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors()[:5]:
        loc = ".".join(str(item) for item in err.get("loc", ()))
        msg = str(err.get("msg", "invalid value"))
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts) if parts else "Payload validation failed"


@router.post(
    "/telemetry",
    response_model=TelemetryAck,
    dependencies=[Depends(verify_api_token)],
)
async def ingest_telemetry(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> TelemetryAck:
    """Ingest ESP32-C3 telemetry, deduplicate retries, and append JSONL storage."""
    max_bytes = container.settings.storage.max_telemetry_body_bytes
    raw_payload = await _read_json_body(request, max_bytes)
    try:
        telemetry = TelemetryIn.model_validate(raw_payload)
    except ValidationError as exc:
        raise BadRequestError(
            _format_pydantic_error(exc), code="validation_error"
        ) from exc

    target_event_id = telemetry.event_id or container.event_manager.active_event_id
    request.state.event_id = target_event_id or "-"

    with bind_event_id(target_event_id):
        result = container.sensor_registry.ingest(telemetry)
        if not result.duplicate:
            enriched = dict(raw_payload)
            enriched["cam_received_at_utc"] = result.cam_received_at_utc
            enriched["cam_ntp_synced"] = result.cam_ntp_synced
            enriched["estimated_offset_ms"] = result.estimated_offset_ms

            container.telemetry_store.append_daily(enriched, result.cam_received_at_utc)
            if target_event_id is not None:
                attached = container.event_store.record_telemetry_for_event(
                    target_event_id, enriched
                )
                if not attached:
                    container.logger.warning(
                        "Telemetry referenced unknown event_id=%s; stored in daily JSONL only",
                        target_event_id,
                    )

            ir = telemetry.sensors.ir
            mmw = telemetry.sensors.mmwave
            odor = telemetry.sensors.odor
            container.logger.info(
                "Telemetry ingested dev=%s seq=%s ntp=%s offset_ms=%s ir=%s mmw=(%s,%s) odor=%s",
                telemetry.device_id,
                telemetry.seq,
                telemetry.ntp_synced,
                result.estimated_offset_ms,
                ir.state if ir else None,
                mmw.presence if mmw else None,
                mmw.distance_cm if mmw else None,
                odor.level if odor else None,
            )
        else:
            container.logger.info(
                "Duplicate telemetry ignored dev=%s seq=%s",
                telemetry.device_id,
                telemetry.seq,
            )

        return TelemetryAck(
            status="ok",
            received_seq=telemetry.seq,
            duplicate=result.duplicate,
            event_id=target_event_id,
            cam_received_at_utc=result.cam_received_at_utc,
            estimated_offset_ms=result.estimated_offset_ms,
        )


@router.post(
    "/sensor-event",
    response_model=SensorEventAck,
    dependencies=[Depends(verify_api_token)],
)
async def ingest_sensor_event(
    request: Request,
    container: AppContainer = Depends(get_container),
) -> SensorEventAck:
    """Record an optional sensor trigger/state-change event (state machine activates in Phase 3)."""
    max_bytes = container.settings.storage.max_telemetry_body_bytes
    raw_payload = await _read_json_body(request, max_bytes)
    try:
        sensor_event = SensorEventIn.model_validate(raw_payload)
    except ValidationError as exc:
        raise BadRequestError(
            _format_pydantic_error(exc), code="validation_error"
        ) from exc

    received_at = utc_now_iso()
    request.state.event_id = sensor_event.event_id or "-"

    with bind_event_id(sensor_event.event_id):
        container.db.record_sensor_event(
            received_at=received_at,
            device_id=sensor_event.device_id,
            sensor=sensor_event.sensor,
            trigger_type=sensor_event.trigger_type,
            event_id=sensor_event.event_id,
            timestamp_utc=sensor_event.timestamp_utc,
            uptime_ms=sensor_event.uptime_ms,
            payload=sensor_event.payload,
        )
        container.logger.info(
            "Sensor event recorded dev=%s sensor=%s trigger=%s",
            sensor_event.device_id,
            sensor_event.sensor,
            sensor_event.trigger_type,
        )

    return SensorEventAck(
        status="ok",
        accepted=True,
        state_machine_active=container.event_manager.active,
        cam_received_at_utc=received_at,
        message="Recorded in Phase 2 skeleton; automatic event state machine activates in Phase 3.",
    )
