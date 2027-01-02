"""Integration tests for Phase 2 CAM FastAPI endpoints and Phase 1 C++17 interop."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.common import EventStatus  # noqa: E402

CORE_DIR = REPO_ROOT / "firmware" / "esp32c3" / "lib" / "pawsense_core"
TEST_CPP = REPO_ROOT / "firmware" / "esp32c3" / "test" / "test_pawsense_core" / "test_main.cpp"


def _build_settings(
    tmp_path: Path,
    *,
    require_token: bool = False,
    api_token: str = "",
    minicpm_key: str = "secret-minicpm-key",
    ha_token: str = "secret-ha-token",
    ha_webhook: str = "http://ha.local/api/webhook/secret",
) -> Settings:
    return Settings.model_validate(
        {
            "app": {"host": "127.0.0.1", "port": 8088, "log_level": "INFO"},
            "auth": {"require_token": require_token},
            "storage": {
                "data_dir": str(tmp_path / "data"),
                "events_dir": str(tmp_path / "data" / "events"),
                "telemetry_dir": str(tmp_path / "data" / "telemetry"),
                "sqlite_path": str(tmp_path / "data" / "pawsense.db"),
                "logs_dir": str(tmp_path / "logs"),
                "max_telemetry_body_bytes": 4096,
            },
            "home_assistant": {"enabled": False, "webhook_url": ha_webhook},
            "secrets": {
                "api_token": api_token,
                "minicpm_api_key": minicpm_key,
                "ha_api_token": ha_token,
            },
        }
    )


def _dump_esp32_cpp_sample_json(tmp_path: Path) -> list[dict]:
    out_bin = tmp_path / "test_pawsense_core_interop"
    cpp_sources = sorted((CORE_DIR / "src").glob("*.cpp"))
    compile_cmd = [
        "g++",
        "-std=c++17",
        "-Wall",
        "-Wextra",
        "-Werror",
        f"-I{CORE_DIR / 'include'}",
        *[str(src) for src in cpp_sources],
        str(TEST_CPP),
        "-o",
        str(out_bin),
    ]
    comp = subprocess.run(compile_cmd, capture_output=True, text=True, check=False)
    assert comp.returncode == 0, comp.stderr
    run = subprocess.run([str(out_bin), "--dump-sample-json"], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_health_and_secret_free_status(tmp_path: Path) -> None:
    settings = _build_settings(tmp_path, require_token=True, api_token="top-secret-tok")
    app = create_app(settings, enable_file_logging=False)
    with TestClient(app) as client:
        # /health is unauthenticated
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["service"] == "pawsense-cam"

        # /api/v1/status requires token
        denied = client.get("/api/v1/status")
        assert denied.status_code == 401
        assert denied.json()["error"]["code"] == "unauthorized"

        allowed = client.get("/api/v1/status", headers={"X-PawSense-Token": "top-secret-tok"})
        assert allowed.status_code == 200
        body = allowed.json()
        assert body["cam"]["capture_ready"] is False
        assert isinstance(body["cam"]["maix_available"], bool)
        assert isinstance(body["cam"]["ffmpeg_available"], bool)
        assert isinstance(body["cam"]["pyav_available"], bool)
        assert isinstance(body["cam"]["mem_total_mb"], (int, float))
        assert isinstance(body["cam"]["mem_available_mb"], (int, float))
        assert isinstance(body["cam"]["swap_total_mb"], (int, float))
        assert isinstance(body["cam"]["process_rss_mb"], (int, float))
        assert body["capabilities"]["telemetry_ingest"] is True
        assert body["capabilities"]["media_capture"] is False
        assert body["capabilities"]["minicpm_analyzer"] is False
        assert body["storage"]["sqlite_ok"] is True
        assert isinstance(body["storage"]["storage_on_tmpfs"], bool)

        raw_text = allowed.text
        for secret in ("top-secret-tok", "secret-minicpm-key", "secret-ha-token", "webhook/secret"):
            assert secret not in raw_text


def test_auth_fail_closed_when_token_required_but_missing(tmp_path: Path) -> None:
    settings = _build_settings(tmp_path, require_token=True, api_token="")
    app = create_app(settings, enable_file_logging=False)
    with TestClient(app) as client:
        resp = client.get("/api/v1/status")
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "auth_misconfigured"


def test_telemetry_interop_with_esp32_cpp_and_dedup(tmp_path: Path) -> None:
    samples = _dump_esp32_cpp_sample_json(tmp_path)
    assert len(samples) == 2

    settings = _build_settings(tmp_path)
    app = create_app(settings, enable_file_logging=False)
    with TestClient(app) as client:
        r1 = client.post("/api/v1/telemetry", json=samples[0])
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["duplicate"] is False
        assert isinstance(b1["estimated_offset_ms"], int)
        assert b1["cam_received_at_utc"].endswith("Z")

        # Exact retry -> deduplicated (200 with duplicate=True)
        r1_dup = client.post("/api/v1/telemetry", json=samples[0])
        assert r1_dup.status_code == 200
        assert r1_dup.json()["duplicate"] is True

        # Rebooted device with same seq but different uptime_ms -> accepted
        rebooted = dict(samples[0])
        rebooted["uptime_ms"] = int(samples[0]["uptime_ms"]) + 5000
        r1_reboot = client.post("/api/v1/telemetry", json=rebooted)
        assert r1_reboot.status_code == 200
        assert r1_reboot.json()["duplicate"] is False

        # Second sample (ntp_synced=False, timestamp_utc=None, standard 80B mmWave mode)
        r2 = client.post("/api/v1/telemetry", json=samples[1])
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["duplicate"] is False
        assert b2["estimated_offset_ms"] is None

        daily_files = list((tmp_path / "data" / "telemetry").glob("telemetry_*.jsonl"))
        assert len(daily_files) == 1
        lines = daily_files[0].read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 3

        status = client.get("/api/v1/status").json()
        assert status["sensors"]["total_telemetry_received"] == 3
        assert status["sensors"]["duplicate_telemetry_ignored"] == 1
        assert status["sensors"]["online_device_count"] == 1


def test_telemetry_validation_errors_and_sensor_event(tmp_path: Path) -> None:
    settings = _build_settings(tmp_path)
    app = create_app(settings, enable_file_logging=False)
    with TestClient(app) as client:
        # Malformed JSON
        r_bad = client.post(
            "/api/v1/telemetry",
            content=b"{not-json",
            headers={"Content-Type": "application/json"},
        )
        assert r_bad.status_code == 400
        assert r_bad.json()["error"]["code"] == "invalid_json"

        # Missing device_id
        r_miss = client.post("/api/v1/telemetry", json={"sensors": {"ir": {"state": 1}}})
        assert r_miss.status_code == 400
        assert r_miss.json()["error"]["code"] == "validation_error"

        # Reject ppm unit
        r_ppm = client.post(
            "/api/v1/telemetry",
            json={
                "device_id": "esp32c3_01",
                "sensors": {"odor": {"level": 50, "unit": "ppm"}},
            },
        )
        assert r_ppm.status_code == 400
        assert "ppm" in r_ppm.json()["error"]["message"].lower()

        # Oversized body -> 413
        big_payload = json.dumps(
            {
                "device_id": "esp32c3_01",
                "sensors": {"ir": {"state": 1}, "pad": "x" * 5000},
            }
        ).encode("utf-8")
        r_big = client.post(
            "/api/v1/telemetry",
            content=big_payload,
            headers={"Content-Type": "application/json"},
        )
        assert r_big.status_code == 413
        assert r_big.json()["error"]["code"] == "payload_too_large"

        # Unknown route -> unified 404 JSON
        r_404 = client.get("/api/v1/does-not-exist")
        assert r_404.status_code == 404
        assert r_404.json()["error"]["code"] == "not_found"

        # Sensor trigger event
        r_ev = client.post(
            "/api/v1/sensor-event",
            json={
                "device_id": "esp32c3_01",
                "sensor": "ir",
                "trigger_type": "rising_edge",
                "payload": {"raw_level": 1},
            },
        )
        assert r_ev.status_code == 200
        assert r_ev.json()["state_machine_active"] is False
        assert client.get("/api/v1/status").json()["storage"]["sensor_event_count"] == 1


def test_events_api_attachment_labeling_and_restart_recovery(tmp_path: Path) -> None:
    settings = _build_settings(tmp_path)
    app1 = create_app(settings, enable_file_logging=False)
    with TestClient(app1) as client:
        event_store = app1.state.container.event_store
        created = event_store.create_event(
            sensor_device_id="esp32c3_01",
            status=EventStatus.RECORDING,
        )
        assert created.event_id == "event_000001"

        # Attach telemetry to existing event
        tel = client.post(
            "/api/v1/telemetry",
            json={
                "device_id": "esp32c3_01",
                "event_id": created.event_id,
                "seq": 10,
                "sensors": {"ir": {"state": 1}, "odor": {"level": 60, "unit": "relative_level_1_500"}},
            },
        )
        assert tel.status_code == 200

        # Invalid event_id rejected
        assert client.get("/api/v1/events/bad..id").status_code == 400
        assert client.get("/api/v1/events/event_999999").status_code == 404

        # Analyze placeholder returns 501 for existing event and 404 for missing event
        r_an = client.post(f"/api/v1/events/{created.event_id}/analyze")
        assert r_an.status_code == 501
        assert r_an.json()["error"]["code"] == "not_implemented"
        assert client.post("/api/v1/events/event_999999/analyze").status_code == 404

        # Label valid & invalid enum
        r_bad_label = client.post(
            f"/api/v1/events/{created.event_id}/label",
            json={"label": "sleeping"},
        )
        assert r_bad_label.status_code == 422
        assert r_bad_label.json()["error"]["code"] == "validation_error"

        r_label = client.post(
            f"/api/v1/events/{created.event_id}/label",
            json={"label": "urination", "reviewer": "owner", "notes": "test"},
        )
        assert r_label.status_code == 200
        assert r_label.json()["label"] == "urination"

        # List with filter
        r_list = client.get("/api/v1/events", params={"human_label": "urination"})
        assert r_list.status_code == 200
        assert r_list.json()["total"] == 1
        assert r_list.json()["items"][0]["sensor_record_count"] == 1

    # Simulate restart: unfinished event_000001 must transition to interrupted
    app2 = create_app(settings, enable_file_logging=False)
    with TestClient(app2) as client2:
        detail = client2.get("/api/v1/events/event_000001")
        assert detail.status_code == 200
        assert detail.json()["event"]["status"] == "interrupted"
        assert detail.json()["event"]["error_reason"] == "cam_restarted"
        assert detail.json()["files"]["sensors_jsonl"] is True
        assert detail.json()["files"]["human_label"] is True
