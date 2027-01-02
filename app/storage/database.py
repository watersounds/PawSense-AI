"""Thread-safe SQLite event index and sensor-event log (Python stdlib sqlite3)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import threading
from typing import Any

from app.exceptions import ConflictError, NotFoundError, StorageError
from app.schemas.common import (
    SCHEMA_VERSION,
    UNFINISHED_EVENT_STATUSES,
    EventStatus,
    EventType,
    utc_now_iso,
    validate_event_id,
)
from app.schemas.event import AIResult, EventIndexRecord, HumanLabel

DB_SCHEMA_VERSION = "1"


class SQLiteEventIndex:
    """SQLite-backed index for events and optional sensor trigger logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def initialize(self) -> None:
        """Open the SQLite database (WAL mode) and create tables/indexes if missing."""
        with self._lock:
            try:
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
                conn = sqlite3.connect(
                    str(self.db_path),
                    timeout=5.0,
                    check_same_thread=False,
                )
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
                conn.execute("PRAGMA foreign_keys=ON;")
                conn.execute("PRAGMA busy_timeout=5000;")

                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS schema_meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS events (
                        event_id TEXT PRIMARY KEY,
                        schema_version TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        started_at TEXT,
                        ended_at TEXT,
                        camera_id TEXT NOT NULL,
                        sensor_device_id TEXT,
                        ai_event_type TEXT,
                        ai_confidence REAL,
                        needs_human_review INTEGER,
                        human_label TEXT,
                        human_reviewed_at TEXT,
                        sensor_record_count INTEGER NOT NULL DEFAULT 0,
                        error_reason TEXT,
                        event_dir TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_events_created_at
                        ON events(created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_events_status
                        ON events(status);
                    CREATE INDEX IF NOT EXISTS idx_events_ai_type
                        ON events(ai_event_type);
                    CREATE INDEX IF NOT EXISTS idx_events_human_label
                        ON events(human_label);

                    CREATE TABLE IF NOT EXISTS sensor_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        received_at TEXT NOT NULL,
                        device_id TEXT NOT NULL,
                        sensor TEXT NOT NULL,
                        trigger_type TEXT NOT NULL,
                        event_id TEXT,
                        timestamp_utc TEXT,
                        uptime_ms INTEGER,
                        payload_json TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_sensor_events_received_at
                        ON sensor_events(received_at DESC);
                    """
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('db_schema_version', ?)",
                    (DB_SCHEMA_VERSION,),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('event_seq', '0')"
                )
                conn.commit()
                self._conn = conn
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to initialize SQLite database: {exc}") from exc

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise StorageError("SQLite database is not initialized")
        return self._conn

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> EventIndexRecord:
        needs_review_raw = row["needs_human_review"]
        return EventIndexRecord(
            event_id=row["event_id"],
            schema_version=row["schema_version"],
            status=EventStatus(row["status"]),
            created_at=row["created_at"],
            started_at=row["started_at"],
            ended_at=row["ended_at"],
            camera_id=row["camera_id"],
            sensor_device_id=row["sensor_device_id"],
            ai_event_type=EventType(row["ai_event_type"]) if row["ai_event_type"] else None,
            ai_confidence=row["ai_confidence"],
            needs_human_review=None if needs_review_raw is None else bool(needs_review_raw),
            human_label=EventType(row["human_label"]) if row["human_label"] else None,
            human_reviewed_at=row["human_reviewed_at"],
            sensor_record_count=int(row["sensor_record_count"] or 0),
            error_reason=row["error_reason"],
            event_dir=row["event_dir"],
        )

    def next_event_id(self) -> str:
        """Allocate the next monotonic ``event_XXXXXX`` identifier atomically."""
        with self._lock:
            conn = self._require_conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT value FROM schema_meta WHERE key = 'event_seq'"
                ).fetchone()
                current = int(row["value"]) if row is not None else 0
                next_val = current + 1
                conn.execute(
                    "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('event_seq', ?)",
                    (str(next_val),),
                )
                conn.commit()
                return f"event_{next_val:06d}"
            except (sqlite3.Error, ValueError) as exc:
                conn.rollback()
                raise StorageError(f"Failed to allocate next event_id: {exc}") from exc

    def create_event(
        self,
        *,
        event_id: str,
        camera_id: str,
        event_dir: str,
        status: EventStatus = EventStatus.PENDING_ENTRY,
        sensor_device_id: str | None = None,
        created_at: str | None = None,
        started_at: str | None = None,
        schema_version: str = SCHEMA_VERSION,
    ) -> EventIndexRecord:
        validate_event_id(event_id)
        ts = created_at or utc_now_iso()
        with self._lock:
            conn = self._require_conn()
            try:
                conn.execute(
                    """
                    INSERT INTO events (
                        event_id, schema_version, status, created_at, started_at,
                        camera_id, sensor_device_id, event_dir
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        schema_version,
                        status.value,
                        ts,
                        started_at,
                        camera_id,
                        sensor_device_id,
                        event_dir,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM events WHERE event_id = ?", (event_id,)
                ).fetchone()
                return self._row_to_record(row)
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Event already exists: {event_id}") from exc
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to create event {event_id}: {exc}") from exc

    def update_event_status(
        self,
        event_id: str,
        status: EventStatus,
        *,
        ended_at: str | None = None,
        error_reason: str | None = None,
    ) -> EventIndexRecord:
        validate_event_id(event_id)
        with self._lock:
            conn = self._require_conn()
            try:
                cur = conn.execute(
                    """
                    UPDATE events
                    SET status = ?,
                        ended_at = COALESCE(?, ended_at),
                        error_reason = ?
                    WHERE event_id = ?
                    """,
                    (status.value, ended_at, error_reason, event_id),
                )
                if cur.rowcount == 0:
                    raise NotFoundError(f"Event not found: {event_id}")
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM events WHERE event_id = ?", (event_id,)
                ).fetchone()
                return self._row_to_record(row)
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to update status for {event_id}: {exc}") from exc

    def increment_sensor_record_count(self, event_id: str, delta: int = 1) -> int:
        validate_event_id(event_id)
        with self._lock:
            conn = self._require_conn()
            try:
                cur = conn.execute(
                    """
                    UPDATE events
                    SET sensor_record_count = sensor_record_count + ?
                    WHERE event_id = ?
                    """,
                    (delta, event_id),
                )
                if cur.rowcount == 0:
                    raise NotFoundError(f"Event not found: {event_id}")
                conn.commit()
                row = conn.execute(
                    "SELECT sensor_record_count FROM events WHERE event_id = ?",
                    (event_id,),
                ).fetchone()
                return int(row["sensor_record_count"])
            except sqlite3.Error as exc:
                raise StorageError(
                    f"Failed to increment sensor_record_count for {event_id}: {exc}"
                ) from exc

    def save_ai_result(self, result: AIResult) -> EventIndexRecord:
        validate_event_id(result.event_id)
        with self._lock:
            conn = self._require_conn()
            try:
                cur = conn.execute(
                    """
                    UPDATE events
                    SET ai_event_type = ?,
                        ai_confidence = ?,
                        needs_human_review = ?
                    WHERE event_id = ?
                    """,
                    (
                        result.event_type.value,
                        float(result.confidence),
                        1 if result.needs_human_review else 0,
                        result.event_id,
                    ),
                )
                if cur.rowcount == 0:
                    raise NotFoundError(f"Event not found: {result.event_id}")
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM events WHERE event_id = ?", (result.event_id,)
                ).fetchone()
                return self._row_to_record(row)
            except sqlite3.Error as exc:
                raise StorageError(
                    f"Failed to save AI result for {result.event_id}: {exc}"
                ) from exc

    def save_human_label(self, label: HumanLabel) -> EventIndexRecord:
        validate_event_id(label.event_id)
        with self._lock:
            conn = self._require_conn()
            try:
                cur = conn.execute(
                    """
                    UPDATE events
                    SET human_label = ?,
                        human_reviewed_at = ?
                    WHERE event_id = ?
                    """,
                    (label.label.value, label.reviewed_at, label.event_id),
                )
                if cur.rowcount == 0:
                    raise NotFoundError(f"Event not found: {label.event_id}")
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM events WHERE event_id = ?", (label.event_id,)
                ).fetchone()
                return self._row_to_record(row)
            except sqlite3.Error as exc:
                raise StorageError(
                    f"Failed to save human label for {label.event_id}: {exc}"
                ) from exc

    def get_event(self, event_id: str) -> EventIndexRecord | None:
        validate_event_id(event_id)
        with self._lock:
            conn = self._require_conn()
            try:
                row = conn.execute(
                    "SELECT * FROM events WHERE event_id = ?", (event_id,)
                ).fetchone()
                return self._row_to_record(row) if row is not None else None
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to query event {event_id}: {exc}") from exc

    def list_events(
        self,
        *,
        status: EventStatus | None = None,
        event_type: EventType | None = None,
        human_label: EventType | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[EventIndexRecord]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if event_type is not None:
            clauses.append("ai_event_type = ?")
            params.append(event_type.value)
        if human_label is not None:
            clauses.append("human_label = ?")
            params.append(human_label.value)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            conn = self._require_conn()
            try:
                count_row = conn.execute(
                    f"SELECT COUNT(*) AS cnt FROM events {where_sql}", params
                ).fetchone()
                total = int(count_row["cnt"])
                rows = conn.execute(
                    f"""
                    SELECT * FROM events
                    {where_sql}
                    ORDER BY created_at DESC, event_id DESC
                    LIMIT ? OFFSET ?
                    """,
                    [*params, limit, offset],
                ).fetchall()
                return total, [self._row_to_record(row) for row in rows]
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to list events: {exc}") from exc

    def mark_unfinished_events_interrupted(self, reason: str = "cam_restarted") -> list[str]:
        """Mark all in-progress events as ``interrupted`` and return their event IDs."""
        placeholders = ",".join("?" for _ in UNFINISHED_EVENT_STATUSES)
        status_values = [status.value for status in UNFINISHED_EVENT_STATUSES]
        with self._lock:
            conn = self._require_conn()
            try:
                rows = conn.execute(
                    f"SELECT event_id FROM events WHERE status IN ({placeholders})",
                    status_values,
                ).fetchall()
                interrupted_ids = [str(row["event_id"]) for row in rows]
                if interrupted_ids:
                    conn.execute(
                        f"""
                        UPDATE events
                        SET status = ?, error_reason = ?
                        WHERE status IN ({placeholders})
                        """,
                        [EventStatus.INTERRUPTED.value, reason, *status_values],
                    )
                    conn.commit()
                return interrupted_ids
            except sqlite3.Error as exc:
                conn.rollback()
                raise StorageError(
                    f"Failed to mark unfinished events interrupted: {exc}"
                ) from exc

    def record_sensor_event(
        self,
        *,
        received_at: str,
        device_id: str,
        sensor: str,
        trigger_type: str,
        event_id: str | None,
        timestamp_utc: str | None,
        uptime_ms: int | None,
        payload: dict[str, Any],
    ) -> int:
        with self._lock:
            conn = self._require_conn()
            try:
                cur = conn.execute(
                    """
                    INSERT INTO sensor_events (
                        received_at, device_id, sensor, trigger_type,
                        event_id, timestamp_utc, uptime_ms, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        received_at,
                        device_id,
                        sensor,
                        trigger_type,
                        event_id,
                        timestamp_utc,
                        uptime_ms,
                        json.dumps(payload, ensure_ascii=False),
                    ),
                )
                conn.commit()
                return int(cur.lastrowid)
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to record sensor event: {exc}") from exc

    def get_counts(self) -> tuple[int, dict[str, int], int]:
        """Return ``(total_events, counts_by_status, sensor_event_count)``."""
        with self._lock:
            conn = self._require_conn()
            try:
                rows = conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM events GROUP BY status"
                ).fetchall()
                by_status = {str(row["status"]): int(row["cnt"]) for row in rows}
                total = sum(by_status.values())
                sensor_row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM sensor_events"
                ).fetchone()
                return total, by_status, int(sensor_row["cnt"])
            except sqlite3.Error as exc:
                raise StorageError(f"Failed to fetch SQLite counts: {exc}") from exc

    def ping(self) -> bool:
        with self._lock:
            if self._conn is None:
                return False
            try:
                row = self._conn.execute("SELECT 1").fetchone()
                return row is not None
            except sqlite3.Error:
                return False

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except sqlite3.Error:
                    pass
                self._conn = None
