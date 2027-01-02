"""Telemetry and sensor-event Pydantic schemas aligned with ESP32-C3 Phase 1 JSON."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DEVICE_ID_PATTERN, EVENT_ID_PATTERN, SCHEMA_VERSION, parse_utc_iso


class NetworkStatus(BaseModel):
    model_config = ConfigDict(extra="allow")

    wifi_connected: bool | None = None
    rssi_dbm: int | None = None
    buffered_count: int | None = Field(default=None, ge=0)
    dropped_count: int | None = Field(default=None, ge=0)
    send_failures: int | None = Field(default=None, ge=0)


class IrSensorPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    enabled: bool | None = None
    ok: bool | None = None
    active_level: int | None = Field(default=None, ge=0, le=1)
    raw_level: int | None = Field(default=None, ge=0, le=1)
    state: int | None = Field(default=None, ge=0, le=1)
    triggered: bool | None = None
    trigger_count: int | None = Field(default=None, ge=0)
    last_update_ms: int | None = Field(default=None, ge=0)


class MmwaveSensorPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    enabled: bool | None = None
    ok: bool | None = None
    stale: bool | None = None
    mode: str | None = None
    presence: bool | None = None
    target_status: int | None = Field(default=None, ge=0)
    distance_cm: int | None = Field(default=None, ge=0)
    ot2_level: int | None = Field(default=None, ge=0, le=1)
    gate_energies_db: list[float] | None = None
    raw_frame_hex: str | None = None
    frame_count: int | None = Field(default=None, ge=0)
    parse_errors: int | None = Field(default=None, ge=0)
    last_frame_ms: int | None = Field(default=None, ge=0)


class OdorSensorPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    enabled: bool | None = None
    ok: bool | None = None
    stale: bool | None = None
    unit: str | None = None
    mode: str | None = None
    level: int | None = Field(default=None, ge=0)
    in_spec_range: bool | None = None
    raw_frame_hex: str | None = None
    frame_count: int | None = Field(default=None, ge=0)
    checksum_errors: int | None = Field(default=None, ge=0)
    last_frame_ms: int | None = Field(default=None, ge=0)
    warmup_elapsed_s: int | None = Field(default=None, ge=0)

    @field_validator("unit")
    @classmethod
    def _reject_ppm_unit(cls, value: str | None) -> str | None:
        if value is not None and "ppm" in value.lower():
            raise ValueError(
                "TW210-D150 odor level is a relative value (1-500), never ppm."
            )
        return value


class SensorsPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    ir: IrSensorPayload | None = None
    mmwave: MmwaveSensorPayload | None = None
    odor: OdorSensorPayload | None = None


class TelemetryIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: str = SCHEMA_VERSION
    event_id: str | None = None
    device_id: str = Field(min_length=1, max_length=64)
    firmware_version: str | None = None
    seq: int | None = Field(default=None, ge=0)
    ntp_synced: bool | None = None
    timestamp_utc: str | None = None
    uptime_ms: int | None = Field(default=None, ge=0)
    network: NetworkStatus | None = None
    sensors: SensorsPayload

    @field_validator("device_id")
    @classmethod
    def _validate_device_id(cls, value: str) -> str:
        if not DEVICE_ID_PATTERN.fullmatch(value):
            raise ValueError(
                "device_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
            )
        return value

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not EVENT_ID_PATTERN.fullmatch(value):
            raise ValueError(
                "event_id must match ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
            )
        return value

    @field_validator("timestamp_utc")
    @classmethod
    def _validate_timestamp_utc(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parse_utc_iso(value)
        return value


class TelemetryAck(BaseModel):
    status: Literal["ok"] = "ok"
    received_seq: int | None = None
    duplicate: bool = False
    event_id: str | None = None
    cam_received_at_utc: str
    estimated_offset_ms: int | None = None


class SensorEventIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: str = SCHEMA_VERSION
    device_id: str = Field(min_length=1, max_length=64)
    sensor: Literal["ir", "mmwave", "odor", "system"]
    trigger_type: str = Field(min_length=1, max_length=64)
    timestamp_utc: str | None = None
    uptime_ms: int | None = Field(default=None, ge=0)
    event_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("device_id")
    @classmethod
    def _validate_device_id(cls, value: str) -> str:
        if not DEVICE_ID_PATTERN.fullmatch(value):
            raise ValueError(
                "device_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
            )
        return value

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not EVENT_ID_PATTERN.fullmatch(value):
            raise ValueError(
                "event_id must match ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
            )
        return value

    @field_validator("timestamp_utc")
    @classmethod
    def _validate_timestamp_utc(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parse_utc_iso(value)
        return value


class SensorEventAck(BaseModel):
    status: Literal["ok"] = "ok"
    accepted: bool = True
    state_machine_active: bool = False
    cam_received_at_utc: str
    message: str
