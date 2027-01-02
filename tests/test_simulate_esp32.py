"""Unit and end-to-end tests for scripts/simulate_esp32.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
for _p in (str(REPO_ROOT), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

import simulate_esp32  # noqa: E402


def _verify_tw210_frame_hex(frame_hex: str) -> None:
    raw = bytes.fromhex(frame_hex)
    assert len(raw) == 9
    assert raw[0] == 0xFF and raw[1] == 0x3A
    expected_chk = ((~(sum(raw[1:8]) & 0xFF)) + 1) & 0xFF
    assert raw[8] == expected_chk


def test_tw210_known_example_checksum() -> None:
    # Example from hardware_probe.md Section 3.4: level=120 -> FF 3A 00 00 00 78 00 00 4E
    assert simulate_esp32.tw210_build_active_frame_hex(120) == "FF3A0000007800004E"
    assert simulate_esp32.ld2410s_build_minimal_frame_hex(0x02, 35) == "6E02230062"


def test_all_scenarios_valid_and_ingestible(tmp_path: Path) -> None:
    settings = Settings.model_validate(
        {
            "storage": {
                "data_dir": str(tmp_path / "data"),
                "events_dir": str(tmp_path / "data" / "events"),
                "telemetry_dir": str(tmp_path / "data" / "telemetry"),
                "sqlite_path": str(tmp_path / "data" / "pawsense.db"),
                "logs_dir": str(tmp_path / "logs"),
            }
        }
    )
    app = create_app(settings, enable_file_logging=False)
    with TestClient(app) as client:
        for scenario in simulate_esp32.SCENARIOS:
            mmwave_mode = "standard" if scenario == "defecation" else "minimal"
            frames = simulate_esp32.generate_scenario_frames(
                scenario,
                count=5,
                device_id=f"sim_{scenario}",
                mmwave_mode=mmwave_mode,
            )
            assert frames
            duplicates_seen = 0
            for frame in frames:
                serialized = json.dumps(frame)
                assert "ppm" not in serialized.lower()
                assert frame["sensors"]["odor"]["unit"] == "relative_level_1_500"
                _verify_tw210_frame_hex(frame["sensors"]["odor"]["raw_frame_hex"])
                if scenario == "ntp_unsynced":
                    assert frame["ntp_synced"] is False
                    assert frame["timestamp_utc"] is None
                if mmwave_mode == "standard":
                    assert len(bytes.fromhex(frame["sensors"]["mmwave"]["raw_frame_hex"])) == 80
                    assert len(frame["sensors"]["mmwave"]["gate_energies_db"]) == 16

                resp = client.post("/api/v1/telemetry", json=frame)
                assert resp.status_code == 200, resp.text
                if resp.json()["duplicate"]:
                    duplicates_seen += 1

            if scenario == "duplicate_retry":
                assert duplicates_seen == 1


def test_simulator_cli_dry_run(capsys) -> None:
    rc = simulate_esp32.main(
        ["--dry-run", "--scenario", "defecation", "--count", "3", "--mmwave-mode", "standard"]
    )
    assert rc == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 3
    for line in out:
        parsed = json.loads(line)
        assert parsed["schema_version"] == "1.0"
        assert parsed["sensors"]["odor"]["unit"] == "relative_level_1_500"
