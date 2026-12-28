"""Host-side verification for Phase 1 pure C++17 firmware core and mock telemetry server."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import threading
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = REPO_ROOT / "firmware" / "esp32c3" / "lib" / "pawsense_core"
TEST_CPP = REPO_ROOT / "firmware" / "esp32c3" / "test" / "test_pawsense_core" / "test_main.cpp"
SCRIPTS_DIR = REPO_ROOT / "scripts"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import mock_telemetry_server  # noqa: E402


def _compile_core_tests(out_bin: Path) -> Path:
    cpp_sources = sorted((CORE_DIR / "src").glob("*.cpp"))
    assert cpp_sources, "Expected pure C++17 source files in pawsense_core/src"
    cmd = [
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
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"g++ compilation failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    return out_bin


def test_pawsense_core_cpp_unit_tests(tmp_path: Path) -> None:
    binary = _compile_core_tests(tmp_path / "test_pawsense_core")
    run = subprocess.run([str(binary)], capture_output=True, text=True, check=False)
    assert run.returncode == 0, f"C++ tests failed:\nSTDOUT:\n{run.stdout}\nSTDERR:\n{run.stderr}"
    assert "All pawsense_core C++17 tests passed." in run.stdout


def test_pawsense_core_telemetry_json_schema(tmp_path: Path) -> None:
    binary = _compile_core_tests(tmp_path / "test_pawsense_core")
    run = subprocess.run([str(binary), "--dump-sample-json"], capture_output=True, text=True, check=False)
    assert run.returncode == 0, f"--dump-sample-json failed:\n{run.stderr}"
    assert "ppm" not in run.stdout.lower(), "Odor unit must never mention ppm"

    samples = json.loads(run.stdout)
    assert isinstance(samples, list) and len(samples) == 2

    s1, s2 = samples
    assert s1["schema_version"] == "1.0"
    assert s1["ntp_synced"] is True
    assert isinstance(s1["timestamp_utc"], str) and s1["timestamp_utc"].endswith("Z")
    assert s1["sensors"]["ir"]["active_level"] == 1
    assert s1["sensors"]["ir"]["state"] == 1
    assert s1["sensors"]["mmwave"]["mode"] == "minimal"
    assert s1["sensors"]["mmwave"]["gate_energies_db"] is None
    assert s1["sensors"]["mmwave"]["distance_cm"] == 35
    assert s1["sensors"]["mmwave"]["ot2_level"] == 1
    assert s1["sensors"]["odor"]["unit"] == "relative_level_1_500"
    assert s1["sensors"]["odor"]["level"] == 120

    assert s2["schema_version"] == "1.0"
    assert s2["ntp_synced"] is False
    assert s2["timestamp_utc"] is None
    assert s2["sensors"]["mmwave"]["mode"] == "standard"
    assert s2["sensors"]["mmwave"]["ot2_level"] is None
    energies = s2["sensors"]["mmwave"]["gate_energies_db"]
    assert isinstance(energies, list) and len(energies) == 16
    assert 38.0 <= energies[0] <= 39.0


def _http_request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_mock_telemetry_server(tmp_path: Path) -> None:
    jsonl_path = tmp_path / "telemetry.jsonl"
    server = mock_telemetry_server.create_server(
        host="127.0.0.1",
        port=0,
        token="bench-secret",
        jsonl_out=jsonl_path,
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{port}"

        code, body = _http_request(f"{base_url}/health")
        assert code == 200
        assert body["status"] == "ok"

        valid_payload = json.dumps(
            {
                "schema_version": "1.0",
                "device_id": "esp32c3_01",
                "seq": 7,
                "ntp_synced": True,
                "sensors": {
                    "ir": {"state": 1},
                    "mmwave": {"presence": True, "distance_cm": 35},
                    "odor": {"level": 120, "unit": "relative_level_1_500"},
                },
            }
        ).encode("utf-8")

        # Missing/wrong token -> 401
        code, body = _http_request(
            f"{base_url}/api/v1/telemetry",
            method="POST",
            body=valid_payload,
            headers={"Content-Type": "application/json", "X-PawSense-Token": "wrong"},
        )
        assert code == 401
        assert body["error"]["code"] == "unauthorized"

        # Valid request -> 200 and JSONL written with cam_received_at_utc
        code, body = _http_request(
            f"{base_url}/api/v1/telemetry",
            method="POST",
            body=valid_payload,
            headers={"Content-Type": "application/json", "X-PawSense-Token": "bench-secret"},
        )
        assert code == 200
        assert body == {"status": "ok", "received_seq": 7}

        lines = jsonl_path.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1
        saved = json.loads(lines[0])
        assert saved["seq"] == 7
        assert saved["cam_received_at_utc"].endswith("Z")

        # Malformed JSON -> 400
        code, body = _http_request(
            f"{base_url}/api/v1/telemetry",
            method="POST",
            body=b"{not-json",
            headers={"Content-Type": "application/json", "X-PawSense-Token": "bench-secret"},
        )
        assert code == 400
        assert body["error"]["code"] == "invalid_json"

        # Missing required fields -> 400
        code, body = _http_request(
            f"{base_url}/api/v1/telemetry",
            method="POST",
            body=json.dumps({"hello": "world"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-PawSense-Token": "bench-secret"},
        )
        assert code == 400
        assert body["error"]["code"] == "missing_fields"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
