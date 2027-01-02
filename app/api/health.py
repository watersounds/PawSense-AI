"""Health check and secret-free system status endpoints."""

from __future__ import annotations

from pathlib import Path
import shutil
import socket
import time

from fastapi import APIRouter, Depends

from app import __phase__, __version__
from app.api.deps import AppContainer, get_container, verify_api_token
from app.schemas.common import utc_now_iso
from app.schemas.status import (
    CamStatusInfo,
    CapabilitiesInfo,
    HealthResponse,
    StorageStatusInfo,
    SystemStatusResponse,
)
from app.system_metrics import is_path_on_tmpfs, read_memory_metrics

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health(container: AppContainer = Depends(get_container)) -> HealthResponse:
    """Unauthenticated liveness probe."""
    sqlite_ok = container.db.ping()
    uptime = max(0.0, time.monotonic() - container.started_monotonic)
    return HealthResponse(
        status="ok" if sqlite_ok else "degraded",
        service="pawsense-cam",
        version=__version__,
        phase=__phase__,
        timestamp_utc=utc_now_iso(),
        uptime_seconds=round(uptime, 3),
    )


@router.get(
    "/api/v1/status",
    response_model=SystemStatusResponse,
    dependencies=[Depends(verify_api_token)],
)
async def get_status(
    container: AppContainer = Depends(get_container),
) -> SystemStatusResponse:
    """Return CAM, memory, storage, sensor, and capability status without exposing secrets."""
    settings = container.settings
    sqlite_ok = container.db.ping()
    if sqlite_ok:
        total_events, by_status, sensor_event_count = container.db.get_counts()
    else:
        total_events, by_status, sensor_event_count = 0, {}, 0

    data_dir = settings.storage.data_dir
    disk_total = disk_used = disk_free = None
    disk_low = None
    try:
        usage = shutil.disk_usage(data_dir)
        disk_total = usage.total
        disk_used = usage.used
        disk_free = usage.free
        disk_low = usage.free < settings.storage.min_free_disk_mb * 1024 * 1024
    except OSError:
        pass

    mem = read_memory_metrics()
    low_memory = (
        mem.mem_available_mb < settings.resources.min_free_mem_mb
        if mem.mem_available_mb is not None
        else None
    )
    on_tmpfs = is_path_on_tmpfs(Path(data_dir))

    capture_caps = container.capture_backend.probe()
    uptime = max(0.0, time.monotonic() - container.started_monotonic)
    cam_info = CamStatusInfo(
        camera_id=settings.app.camera_id,
        hostname=socket.gethostname(),
        timestamp_utc=utc_now_iso(),
        uptime_seconds=round(uptime, 3),
        cam_ntp_synced=container.sensor_registry.get_cam_ntp_synced(),
        capture_backend=capture_caps.backend,
        capture_enabled=settings.capture.enabled,
        capture_ready=capture_caps.ready,
        video_device_configured=capture_caps.video_device_configured,
        audio_device_configured=capture_caps.audio_device_configured,
        maix_available=capture_caps.maix_available,
        ffmpeg_available=capture_caps.ffmpeg_path is not None,
        pyav_available=capture_caps.pyav_available,
        mem_total_mb=mem.mem_total_mb,
        mem_available_mb=mem.mem_available_mb,
        swap_total_mb=mem.swap_total_mb,
        process_rss_mb=mem.process_rss_mb,
        cmm_total_mb=mem.cmm_total_mb,
        cmm_used_mb=mem.cmm_used_mb,
        low_memory=low_memory,
    )
    storage_info = StorageStatusInfo(
        data_dir=data_dir,
        sqlite_ok=sqlite_ok,
        storage_on_tmpfs=on_tmpfs,
        disk_total_bytes=disk_total,
        disk_used_bytes=disk_used,
        disk_free_bytes=disk_free,
        disk_low=disk_low,
        event_count_total=total_events,
        event_counts_by_status=by_status,
        sensor_event_count=sensor_event_count,
    )
    sensors_info = container.sensor_registry.get_status_snapshot()
    capabilities = CapabilitiesInfo(
        telemetry_ingest=True,
        sqlite_event_index=True,
        jsonl_sensor_storage=True,
        human_labeling=True,
        event_state_machine=container.event_manager.active,
        media_capture=capture_caps.ready,
        minicpm_analyzer=False,
        home_assistant_client=False,
    )
    return SystemStatusResponse(
        status="ok" if sqlite_ok else "degraded",
        version=__version__,
        phase=__phase__,
        cam=cam_info,
        storage=storage_info,
        sensors=sensors_info,
        capabilities=capabilities,
        config=settings.to_public_dict(),
    )
