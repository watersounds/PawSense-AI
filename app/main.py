"""FastAPI application factory and uvicorn entrypoint for PawSense AI CAM service."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
import time

from fastapi import FastAPI, Request, Response
import uvicorn

from app import __version__
from app.analyzer.base import UnconfiguredAnalyzer
from app.api.deps import AppContainer
from app.api.router import api_router
from app.capture.base import UnconfiguredCaptureBackend
from app.config import Settings, load_settings
from app.event_manager.state_machine import EventManagerSkeleton
from app.exceptions import register_exception_handlers
from app.ha_client.base import NoopHomeAssistantClient
from app.logging_setup import bind_event_id, close_logger_handlers, configure_logging
from app.sensors.registry import SensorRegistry
from app.storage.database import SQLiteEventIndex
from app.storage.event_store import EventStore
from app.storage.telemetry_store import JsonlTelemetryStore
from app.system_metrics import is_path_on_tmpfs, read_memory_metrics


def create_app(
    settings: Settings | None = None,
    *,
    enable_file_logging: bool = True,
) -> FastAPI:
    """Create a configured FastAPI instance without touching disk at import time."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        effective_settings = settings if settings is not None else load_settings()

        data_dir = Path(effective_settings.storage.data_dir)
        events_dir = Path(effective_settings.storage.events_dir)
        telemetry_dir = Path(effective_settings.storage.telemetry_dir)
        sqlite_path = Path(effective_settings.storage.sqlite_path)
        logs_dir = Path(effective_settings.storage.logs_dir)

        data_dir.mkdir(parents=True, exist_ok=True)
        logger = configure_logging(
            level=effective_settings.app.log_level,
            logs_dir=logs_dir,
            enable_file=enable_file_logging,
        )

        db = SQLiteEventIndex(sqlite_path)
        db.initialize()

        telemetry_store = JsonlTelemetryStore(
            telemetry_dir=telemetry_dir,
            events_dir=events_dir,
        )
        telemetry_store.ensure_dirs()

        event_store = EventStore(
            db=db,
            telemetry_store=telemetry_store,
            events_dir=events_dir,
        )
        interrupted_ids = event_store.recover_interrupted_events(reason="cam_restarted")
        for event_id in interrupted_ids:
            with bind_event_id(event_id):
                logger.warning("Marked unfinished event as interrupted after restart")

        sensor_registry = SensorRegistry(
            offline_timeout_seconds=effective_settings.sensors.device_offline_timeout_seconds,
            dedup_cache_size=effective_settings.storage.dedup_cache_size,
        )
        capture_backend = UnconfiguredCaptureBackend(
            backend=effective_settings.capture.backend,
            video_device=effective_settings.capture.video_device,
            audio_device=effective_settings.capture.audio_device,
            ffmpeg_bin=effective_settings.capture.ffmpeg_bin,
        )
        container = AppContainer(
            settings=effective_settings,
            started_monotonic=time.monotonic(),
            db=db,
            telemetry_store=telemetry_store,
            event_store=event_store,
            sensor_registry=sensor_registry,
            event_manager=EventManagerSkeleton(),
            capture_backend=capture_backend,
            analyzer=UnconfiguredAnalyzer(),
            ha_client=NoopHomeAssistantClient(),
            logger=logger,
        )
        app.state.container = container

        mem = read_memory_metrics()
        on_tmpfs = is_path_on_tmpfs(data_dir)
        if on_tmpfs is True:
            logger.warning(
                "data_dir=%s is mounted on tmpfs (RAM disk)! Move storage to persistent eMMC/disk.",
                data_dir,
            )
        if (
            mem.mem_available_mb is not None
            and mem.mem_available_mb < effective_settings.resources.min_free_mem_mb
        ):
            logger.warning(
                "Low available memory at startup: %.1f MiB < threshold %d MiB (swap=%.1f MiB)",
                mem.mem_available_mb,
                effective_settings.resources.min_free_mem_mb,
                mem.swap_total_mb if mem.swap_total_mb is not None else -1.0,
            )

        logger.info(
            "PawSense CAM service started version=%s auth_enabled=%s capture_backend=%s mem_avail_mb=%s",
            __version__,
            effective_settings.auth_enabled,
            effective_settings.capture.backend,
            mem.mem_available_mb,
        )
        try:
            yield
        finally:
            logger.info("PawSense CAM service shutting down")
            db.close()
            close_logger_handlers(logger)

    application = FastAPI(
        title="PawSense AI CAM Service",
        version=__version__,
        description="Phase 2 service skeleton for 松果 CAM (telemetry ingest, SQLite index, JSONL storage).",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next) -> Response:
        start = time.monotonic()
        request.state.event_id = "-"
        response = await call_next(request)
        duration_ms = (time.monotonic() - start) * 1000.0
        container: AppContainer | None = getattr(request.app.state, "container", None)
        if container is not None:
            event_id = getattr(request.state, "event_id", "-")
            with bind_event_id(event_id if event_id != "-" else None):
                container.logger.info(
                    "%s %s -> %d (%.1fms)",
                    request.method,
                    request.url.path,
                    response.status_code,
                    duration_ms,
                )
        return response

    register_exception_handlers(application)
    application.include_router(api_router)
    return application


app = create_app()


def main() -> None:
    """Run the CAM service using uvicorn and loaded settings."""
    settings = load_settings()
    # MaixCAM2 has 447 MiB Linux RAM and 0 B Swap; enforce a single worker process.
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        workers=1,
        log_level=settings.app.log_level.lower(),
    )


if __name__ == "__main__":
    main()
