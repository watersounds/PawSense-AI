"""Coordinates SQLite event index, event directories, atomic JSON files, and JSONL logs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.exceptions import InvalidEventIdError, NotFoundError, StorageError
from app.schemas.common import (
    SCHEMA_VERSION,
    EventStatus,
    EventType,
    utc_now_iso,
    validate_event_id,
)
from app.schemas.event import (
    AIResult,
    EventDetailResponse,
    EventDeviceInfo,
    EventFilesStatus,
    EventInfo,
    EventListResponse,
    EventMediaInfo,
    EventTimeSyncInfo,
    HumanLabel,
    HumanLabelIn,
)
from app.storage.database import SQLiteEventIndex
from app.storage.telemetry_store import JsonlTelemetryStore


class EventStore:
    """High-level event bundle persistence coordinator."""

    def __init__(
        self,
        db: SQLiteEventIndex,
        telemetry_store: JsonlTelemetryStore,
        events_dir: Path,
    ) -> None:
        self.db = db
        self.telemetry_store = telemetry_store
        self.events_dir = Path(events_dir)

    def resolve_event_dir(self, event_id: str) -> Path:
        validate_event_id(event_id)
        base = self.events_dir.resolve()
        candidate = (base / event_id).resolve()
        if not candidate.is_relative_to(base) or candidate == base:
            raise InvalidEventIdError(f"Unsafe event_id path: {event_id}")
        return candidate

    @staticmethod
    def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            tmp_path.write_text(data, encoding="utf-8")
            os.replace(tmp_path, path)
        except OSError as exc:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise StorageError(f"Failed to write JSON file {path}: {exc}") from exc

    @staticmethod
    def _read_json_if_exists(path: Path) -> dict[str, Any] | None:
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(f"Failed to read JSON file {path}: {exc}") from exc
        return data if isinstance(data, dict) else None

    def create_event(
        self,
        *,
        camera_id: str = "pinecone_cam",
        sensor_device_id: str | None = None,
        status: EventStatus = EventStatus.PENDING_ENTRY,
        event_id: str | None = None,
        time_sync: EventTimeSyncInfo | None = None,
    ) -> EventInfo:
        """Create an event directory, ``event_info.json``, and SQLite index entry."""
        allocated_id = validate_event_id(event_id) if event_id is not None else self.db.next_event_id()
        event_dir = self.resolve_event_dir(allocated_id)
        created_at = utc_now_iso()
        started_at = created_at if status == EventStatus.RECORDING else None

        info = EventInfo(
            event_id=allocated_id,
            schema_version=SCHEMA_VERSION,
            created_at=created_at,
            started_at=started_at,
            ended_at=None,
            status=status,
            error_reason=None,
            device=EventDeviceInfo(camera_id=camera_id, sensor_device_id=sensor_device_id),
            media=EventMediaInfo(),
            sensor_data="sensors.jsonl",
            time_sync=time_sync or EventTimeSyncInfo(),
        )
        self.db.create_event(
            event_id=allocated_id,
            camera_id=camera_id,
            event_dir=str(event_dir),
            status=status,
            sensor_device_id=sensor_device_id,
            created_at=created_at,
            started_at=started_at,
            schema_version=SCHEMA_VERSION,
        )
        self._atomic_write_json(event_dir / "event_info.json", info.model_dump(mode="json"))
        return info

    def record_telemetry_for_event(self, event_id: str, enriched_record: dict[str, Any]) -> bool:
        """Attach telemetry to an existing indexed event; returns False if event does not exist."""
        validate_event_id(event_id)
        if self.db.get_event(event_id) is None:
            return False
        self.telemetry_store.append_event_sensor(event_id, enriched_record)
        self.db.increment_sensor_record_count(event_id, 1)
        return True

    def list_events(
        self,
        *,
        status: EventStatus | None = None,
        event_type: EventType | None = None,
        human_label: EventType | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> EventListResponse:
        total, items = self.db.list_events(
            status=status,
            event_type=event_type,
            human_label=human_label,
            limit=limit,
            offset=offset,
        )
        return EventListResponse(total=total, limit=limit, offset=offset, items=items)

    def get_event_detail(self, event_id: str) -> EventDetailResponse:
        record = self.db.get_event(event_id)
        if record is None:
            raise NotFoundError(f"Event not found: {event_id}")

        event_dir = self.resolve_event_dir(event_id)
        info_raw = self._read_json_if_exists(event_dir / "event_info.json")
        ai_raw = self._read_json_if_exists(event_dir / "ai_result.json")
        label_raw = self._read_json_if_exists(event_dir / "human_label.json")

        event_info = EventInfo.model_validate(info_raw) if info_raw is not None else None
        ai_result = AIResult.model_validate(ai_raw) if ai_raw is not None else None
        human_label = HumanLabel.model_validate(label_raw) if label_raw is not None else None

        sensors_path = event_dir / (event_info.sensor_data if event_info else "sensors.jsonl")
        video_name = event_info.media.video if event_info and event_info.media.video else "event.mp4"
        audio_name = event_info.media.audio if event_info and event_info.media.audio else "event.wav"

        sensor_count = max(
            record.sensor_record_count,
            self.telemetry_store.count_lines(sensors_path) if sensors_path.is_file() else 0,
        )

        files = EventFilesStatus(
            event_info=(event_dir / "event_info.json").is_file(),
            sensors_jsonl=sensors_path.is_file(),
            video=(event_dir / video_name).is_file(),
            audio=(event_dir / audio_name).is_file(),
            ai_result=(event_dir / "ai_result.json").is_file(),
            human_label=(event_dir / "human_label.json").is_file(),
            sensor_record_count=sensor_count,
        )
        return EventDetailResponse(
            event=record,
            event_info=event_info,
            ai_result=ai_result,
            human_label=human_label,
            files=files,
        )

    def save_human_label(self, event_id: str, label_in: HumanLabelIn) -> HumanLabel:
        """Atomically persist ``human_label.json`` and update the SQLite event index."""
        record = self.db.get_event(event_id)
        if record is None:
            raise NotFoundError(f"Event not found: {event_id}")

        event_dir = self.resolve_event_dir(event_id)
        human_label = HumanLabel(
            event_id=event_id,
            label=label_in.label,
            reviewed_at=utc_now_iso(),
            reviewer=label_in.reviewer,
            notes=label_in.notes,
        )
        self._atomic_write_json(
            event_dir / "human_label.json",
            human_label.model_dump(mode="json"),
        )
        self.db.save_human_label(human_label)
        return human_label

    def recover_interrupted_events(self, reason: str = "cam_restarted") -> list[str]:
        """Mark unfinished SQLite rows and matching ``event_info.json`` files as interrupted."""
        interrupted_ids = self.db.mark_unfinished_events_interrupted(reason=reason)
        for event_id in interrupted_ids:
            event_dir = self.resolve_event_dir(event_id)
            info_path = event_dir / "event_info.json"
            info_raw = self._read_json_if_exists(info_path)
            if info_raw is not None:
                info_raw["status"] = EventStatus.INTERRUPTED.value
                info_raw["error_reason"] = reason
                self._atomic_write_json(info_path, info_raw)
        return interrupted_ids
