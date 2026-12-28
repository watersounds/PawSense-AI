"""Unit tests for the Phase 0 read-only hardware probe script."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import probe_cam  # noqa: E402


def test_collect_probe_data_schema() -> None:
    data = probe_cam.collect_probe_data()
    assert data["schema_version"] == "1.0"
    required_keys = {
        "schema_version",
        "probe_timestamp_utc",
        "system",
        "python",
        "tools",
        "video",
        "audio",
        "serial_usb",
        "time_sync",
    }
    assert required_keys.issubset(data.keys())


def test_render_markdown_empty_hardware() -> None:
    data = {
        "schema_version": "1.0",
        "probe_timestamp_utc": "2026-12-27T00:00:00Z",
        "system": {
            "hostname": "test-host",
            "os_pretty_name": "Ubuntu 24.04",
            "kernel_system": "Linux",
            "kernel_release": "6.0",
            "kernel_version": "#1",
            "architecture": "x86_64",
            "cpu_count": 2,
            "cpu_model": None,
            "memory_kb": {
                "mem_total_kb": 1024 * 1024,
                "mem_available_kb": 512 * 1024,
                "swap_total_kb": 0,
            },
            "disk": {
                "root": {"path": "/", "total_bytes": 1000, "used_bytes": 200, "free_bytes": 800, "error": None},
                "cwd": {"path": "/app", "total_bytes": 1000, "used_bytes": 200, "free_bytes": 800, "error": None},
            },
        },
        "python": {
            "version": "3.12.0",
            "executable": "/usr/bin/python3",
            "pip_available": False,
            "pip_path": None,
            "pip_version": None,
        },
        "tools": {
            "ffmpeg": {"installed": False, "path": None},
            "v4l2-ctl": {"installed": False, "path": None},
        },
        "video": {
            "video_nodes": [],
            "v4l2_ctl_available": False,
            "list_devices": None,
            "node_details": {},
        },
        "audio": {
            "snd_dir_exists": False,
            "snd_entries": [],
            "asound_cards": None,
            "arecord_available": False,
            "arecord_list": None,
        },
        "serial_usb": {
            "serial_nodes": [],
            "tty_usb": [],
            "tty_acm": [],
            "serial_by_id": [],
            "lsusb_available": False,
            "lsusb": None,
        },
        "time_sync": {
            "utc_iso": "2026-12-27T00:00:00Z",
            "local_iso": "2026-12-27T08:00:00+08:00",
            "local_tzname": "CST",
            "timedatectl_available": False,
            "timedatectl_status": None,
        },
    }
    md = probe_cam.render_markdown(data)
    assert "未检测到" in md
    assert "未安装" in md
    assert "/dev/video0" not in md
    assert "/dev/ttyUSB0" not in md


def test_render_markdown_populated_hardware() -> None:
    data = {
        "schema_version": "1.0",
        "probe_timestamp_utc": "2026-12-27T00:00:00Z",
        "system": {
            "hostname": "pinecone-cam",
            "os_pretty_name": "Debian GNU/Linux 12",
            "kernel_system": "Linux",
            "kernel_release": "6.1.0",
            "kernel_version": "#1",
            "architecture": "aarch64",
            "cpu_count": 4,
            "cpu_model": "ARMv8",
            "memory_kb": {
                "mem_total_kb": 2048 * 1024,
                "mem_available_kb": 1536 * 1024,
                "swap_total_kb": 0,
            },
            "disk": {
                "root": {"path": "/", "total_bytes": 16 * 1024**3, "used_bytes": 4 * 1024**3, "free_bytes": 12 * 1024**3, "error": None},
                "cwd": {"path": "/home/cam", "total_bytes": 16 * 1024**3, "used_bytes": 4 * 1024**3, "free_bytes": 12 * 1024**3, "error": None},
            },
        },
        "python": {
            "version": "3.11.2",
            "executable": "/usr/bin/python3",
            "pip_available": True,
            "pip_path": "/usr/bin/pip3",
            "pip_version": "pip 23.0.1",
        },
        "tools": {
            "ffmpeg": {"installed": True, "path": "/usr/bin/ffmpeg"},
            "v4l2-ctl": {"installed": True, "path": "/usr/bin/v4l2-ctl"},
        },
        "video": {
            "video_nodes": ["/dev/video0"],
            "v4l2_ctl_available": True,
            "list_devices": {
                "available": True,
                "returncode": 0,
                "stdout": "USB Camera (usb-0000:01:00.0):\n\t/dev/video0",
                "stderr": "",
                "error": None,
            },
            "node_details": {
                "/dev/video0": {
                    "info": {"available": True, "returncode": 0, "stdout": "Card type: USB Camera", "stderr": "", "error": None},
                    "formats": {"available": True, "returncode": 0, "stdout": "[0]: 'MJPG' 1920x1080 30 fps", "stderr": "", "error": None},
                }
            },
        },
        "audio": {
            "snd_dir_exists": True,
            "snd_entries": ["/dev/snd/pcmC1D0c"],
            "asound_cards": " 1 [Mic]: USB-Audio - USB Mic",
            "arecord_available": True,
            "arecord_list": {"available": True, "returncode": 0, "stdout": "card 1: Mic [USB Mic], device 0", "stderr": "", "error": None},
        },
        "serial_usb": {
            "serial_nodes": ["/dev/ttyACM0"],
            "tty_usb": [],
            "tty_acm": ["/dev/ttyACM0"],
            "serial_by_id": ["/dev/serial/by-id/usb-Espressif_ESP32-C3"],
            "lsusb_available": True,
            "lsusb": {"available": True, "returncode": 0, "stdout": "Bus 001 Device 002: ID 303a:1001 Espressif", "stderr": "", "error": None},
        },
        "time_sync": {
            "utc_iso": "2026-12-27T00:00:00Z",
            "local_iso": "2026-12-27T08:00:00+08:00",
            "local_tzname": "CST",
            "timedatectl_available": True,
            "timedatectl_status": {"available": True, "returncode": 0, "stdout": "System clock synchronized: yes", "stderr": "", "error": None},
        },
    }
    md = probe_cam.render_markdown(data)
    assert "pinecone-cam" in md
    assert "/dev/video0" in md
    assert "MJPG" in md
    assert "/dev/snd/pcmC1D0c" in md
    assert "card 1: Mic" in md
    assert "/dev/ttyACM0" in md
    assert "303a:1001 Espressif" in md
    assert "System clock synchronized: yes" in md


def test_run_cmd_missing_binary() -> None:
    result = probe_cam.run_cmd(["nonexistent_binary_pawsense_test_12345"])
    assert result["available"] is False
    assert result["returncode"] is None
    assert result["error"] is not None


def test_main_outputs_json_and_markdown(tmp_path: Path) -> None:
    out_json = tmp_path / "probe.json"
    out_md = tmp_path / "probe.md"

    rc_json = probe_cam.main(["--format", "json", "--output", str(out_json)])
    assert rc_json == 0
    parsed = json.loads(out_json.read_text(encoding="utf-8"))
    assert parsed["schema_version"] == "1.0"
    assert "system" in parsed

    rc_md = probe_cam.main(["--format", "markdown", "--output", str(out_md)])
    assert rc_md == 0
    md_text = out_md.read_text(encoding="utf-8")
    assert "# PawSense AI 硬件与环境实机探测报告" in md_text
    assert "## 1. 系统与资源" in md_text
