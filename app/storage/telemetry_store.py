"""Thread-safe append-only JSONL telemetry storage (daily stream + per-event)."""

from __future__ import annotations

import json
from pathlib import Path
import threading
from typing import Any

from app.exceptions import InvalidEventIdError, StorageError
from app.schemas.common import parse_utc_iso, validate_event_id


class JsonlTelemetryStore:
    """Append-only UTF-8 JSONL writer with safe path resolution."""

    def __init__(self, telemetry_dir: Path, events_dir: Path) -> None:
        self.telemetry_dir = Path(telemetry_dir)
        self.events_dir = Path(events_dir)
        self._lock = threading.Lock()

    def ensure_dirs(self) -> None:
        try:
            self.telemetry_dir.mkdir(parents=True, exist_ok=True)
            self.events_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(f"Failed to create telemetry directories: {exc}") from exc

    def _safe_event_dir(self, event_id: str) -> Path:
        validate_event_id(event_id)
        base = self.events_dir.resolve()
        candidate = (base / event_id).resolve()
        if not candidate.is_relative_to(base) or candidate == base:
            raise InvalidEventIdError(f"Unsafe event_id path: {event_id}")
        return candidate

    def append_daily(self, record: dict[str, Any], cam_received_at_utc: str) -> Path:
        """Append one telemetry record to ``telemetry_YYYY-MM-DD.jsonl`` (UTC date)."""
        try:
            day_str = parse_utc_iso(cam_received_at_utc).strftime("%Y-%m-%d")
        except ValueError as exc:
            raise StorageError(f"Invalid cam_received_at_utc timestamp: {exc}") from exc
        target = self.telemetry_dir / f"telemetry_{day_str}.jsonl"
        return self._append_line(target, record)

    def append_event_sensor(self, event_id: str, record: dict[str, Any]) -> Path:
        """Append one sensor record to ``<events_dir>/<event_id>/sensors.jsonl``."""
        event_dir = self._safe_event_dir(event_id)
        target = event_dir / "sensors.jsonl"
        return self._append_line(target, record)

    def _append_line(self, path: Path, record: dict[str, Any]) -> Path:
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as fh:
                    fh.write(line)
                    fh.flush()
                return path
            except OSError as exc:
                raise StorageError(f"Failed to append JSONL record to {path}: {exc}") from exc

    @staticmethod
    def count_lines(path: Path) -> int:
        if not path.is_file():
            return 0
        try:
            with path.open("r", encoding="utf-8") as fh:
                return sum(1 for line in fh if line.strip())
        except OSError as exc:
            raise StorageError(f"Failed to count JSONL lines in {path}: {exc}") from exc

    @staticmethod
    def read_jsonl(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        records: list[dict[str, Any]] = []
        try:
            with path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    records.append(json.loads(stripped))
                    if limit is not None and len(records) >= limit:
                        break
            return records
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(f"Failed to read JSONL from {path}: {exc}") from exc
