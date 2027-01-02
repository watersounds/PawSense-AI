"""Health and system status response schemas (secret-free)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    service: str = "pawsense-cam"
    version: str
    phase: str
    timestamp_utc: str
    uptime_seconds: float


class DeviceHealthSnapshot(BaseModel):
    device_id: str
    firmware_version: str | None = None
    online: bool
    last_seen_utc: str
    last_seq: int | None = None
    ntp_synced: bool | None = None
    estimated_offset_ms: int | None = None
    wifi_connected: bool | None = None
    rssi_dbm: int | None = None
    buffered_count: int | None = None
    dropped_count: int | None = None
    send_failures: int | None = None
    sensors: dict[str, Any] = Field(default_factory=dict)


class CamStatusInfo(BaseModel):
    camera_id: str
    hostname: str
    timestamp_utc: str
    uptime_seconds: float
    cam_ntp_synced: bool | None = None
    capture_backend: str
    capture_enabled: bool
    capture_ready: bool
    video_device_configured: bool
    audio_device_configured: bool
    maix_available: bool = False
    ffmpeg_available: bool = False
    pyav_available: bool = False
    mem_total_mb: float | None = None
    mem_available_mb: float | None = None
    swap_total_mb: float | None = None
    process_rss_mb: float | None = None
    cmm_total_mb: float | None = None
    cmm_used_mb: float | None = None
    low_memory: bool | None = None


class StorageStatusInfo(BaseModel):
    data_dir: str
    sqlite_ok: bool
    storage_on_tmpfs: bool | None = None
    disk_total_bytes: int | None = None
    disk_used_bytes: int | None = None
    disk_free_bytes: int | None = None
    disk_low: bool | None = None
    event_count_total: int = 0
    event_counts_by_status: dict[str, int] = Field(default_factory=dict)
    sensor_event_count: int = 0


class SensorsStatusInfo(BaseModel):
    offline_timeout_seconds: int
    total_telemetry_received: int = 0
    duplicate_telemetry_ignored: int = 0
    online_device_count: int = 0
    devices: list[DeviceHealthSnapshot] = Field(default_factory=list)


class CapabilitiesInfo(BaseModel):
    telemetry_ingest: bool = True
    sqlite_event_index: bool = True
    jsonl_sensor_storage: bool = True
    human_labeling: bool = True
    event_state_machine: bool = False
    media_capture: bool = False
    minicpm_analyzer: bool = False
    home_assistant_client: bool = False


class SystemStatusResponse(BaseModel):
    status: str
    version: str
    phase: str
    cam: CamStatusInfo
    storage: StorageStatusInfo
    sensors: SensorsStatusInfo
    capabilities: CapabilitiesInfo
    config: dict[str, Any] = Field(default_factory=dict)
