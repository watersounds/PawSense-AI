"""Unit tests for SQLite event index, JSONL telemetry store, and EventStore recovery."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.exceptions import InvalidEventIdError, NotFoundError  # noqa: E402
from app.schemas.common import EventStatus, EventType  # noqa: E402
from app.schemas.event import HumanLabelIn  # noqa: E402
from app.storage.database import SQLiteEventIndex  # noqa: E402
from app.storage.event_store import EventStore  # noqa: E402
from app.storage.telemetry_store import JsonlTelemetryStore  # noqa: E402


def _make_store(tmp_path: Path) -> tuple[SQLiteEventIndex, JsonlTelemetryStore, EventStore]:
    db = SQLiteEventIndex(tmp_path / "pawsense.db")
    db.initialize()
    tstore = JsonlTelemetryStore(tmp_path / "telemetry", tmp_path / "events")
    tstore.ensure_dirs()
    estore = EventStore(db=db, telemetry_store=tstore, events_dir=tmp_path / "events")
    return db, tstore, estore


def test_sqlite_wal_and_event_lifecycle(tmp_path: Path) -> None:
    db, _tstore, estore = _make_store(tmp_path)
    try:
        with sqlite3.connect(str(db.db_path)) as conn:
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        e1 = estore.create_event(camera_id="pinecone_cam", sensor_device_id="esp32c3_01")
        e2 = estore.create_event(
            camera_id="pinecone_cam",
            sensor_device_id="esp32c3_01",
            status=EventStatus.RECORDING,
        )
        assert e1.event_id == "event_000001"
        assert e2.event_id == "event_000002"
        assert (tmp_path / "events" / "event_000001" / "event_info.json").is_file()

        attached = estore.record_telemetry_for_event(
            e1.event_id, {"seq": 1, "sensors": {"odor": {"level": 40}}}
        )
        assert attached is True
        assert estore.record_telemetry_for_event("event_999999", {"seq": 1}) is False

        label = estore.save_human_label(
            e1.event_id,
            HumanLabelIn(label=EventType.DEFECATION, reviewer="owner", notes="verified"),
        )
        assert label.label == EventType.DEFECATION
        label_file = tmp_path / "events" / "event_000001" / "human_label.json"
        assert label_file.is_file()
        assert json.loads(label_file.read_text(encoding="utf-8"))["label"] == "defecation"

        detail = estore.get_event_detail(e1.event_id)
        assert detail.files.event_info is True
        assert detail.files.sensors_jsonl is True
        assert detail.files.human_label is True
        assert detail.files.sensor_record_count == 1
        assert detail.event.human_label == EventType.DEFECATION

        listed = estore.list_events(human_label=EventType.DEFECATION, limit=10, offset=0)
        assert listed.total == 1
        assert listed.items[0].event_id == "event_000001"

        with pytest.raises(NotFoundError):
            estore.get_event_detail("event_000999")
    finally:
        db.close()


def test_recover_interrupted_events_leaves_completed_untouched(tmp_path: Path) -> None:
    db, _tstore, estore = _make_store(tmp_path)
    try:
        e_rec = estore.create_event(status=EventStatus.RECORDING)
        e_ana = estore.create_event(status=EventStatus.ANALYZING)
        e_done = estore.create_event(status=EventStatus.COMPLETED)

        interrupted = estore.recover_interrupted_events(reason="cam_restarted")
        assert set(interrupted) == {e_rec.event_id, e_ana.event_id}

        assert estore.get_event_detail(e_rec.event_id).event.status == EventStatus.INTERRUPTED
        assert estore.get_event_detail(e_ana.event_id).event.status == EventStatus.INTERRUPTED
        assert estore.get_event_detail(e_done.event_id).event.status == EventStatus.COMPLETED

        info_json = json.loads(
            (tmp_path / "events" / e_rec.event_id / "event_info.json").read_text(encoding="utf-8")
        )
        assert info_json["status"] == "interrupted"
        assert info_json["error_reason"] == "cam_restarted"
    finally:
        db.close()


def test_jsonl_daily_rotation_and_path_traversal_guard(tmp_path: Path) -> None:
    tstore = JsonlTelemetryStore(tmp_path / "telemetry", tmp_path / "events")
    tstore.ensure_dirs()

    p1 = tstore.append_daily({"seq": 1}, "2026-12-30T23:59:59.100Z")
    p2 = tstore.append_daily({"seq": 2}, "2026-12-31T00:00:01.200Z")
    assert p1.name == "telemetry_2026-12-30.jsonl"
    assert p2.name == "telemetry_2026-12-31.jsonl"
    assert tstore.count_lines(p1) == 1
    assert tstore.read_jsonl(p2)[0]["seq"] == 2

    ev_path = tstore.append_event_sensor("event_000001", {"seq": 9})
    assert ev_path == tmp_path / "events" / "event_000001" / "sensors.jsonl"
    assert tstore.count_lines(ev_path) == 1

    for bad_id in ("../evil", "a/b", "a\\b", ".hidden", ""):
        with pytest.raises(InvalidEventIdError):
            tstore.append_event_sensor(bad_id, {"seq": 0})
