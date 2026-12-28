"""Unit tests for scripts/package_firmware.py."""

from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import package_firmware  # noqa: E402


def _make_fake_esptool(path: Path) -> Path:
    script = """#!/usr/bin/env python3
import pathlib
import sys

args = sys.argv[1:]
if "--help" in args:
    print("Usage: esptool merge-bin [OPTIONS]")
    raise SystemExit(0)

out_idx = args.index("-o") + 1
out_path = pathlib.Path(args[out_idx])
payload = bytearray(b"MERGED:")
for tok in args[out_idx + 1 :]:
    if tok.startswith("0x"):
        payload.extend(tok.encode("ascii") + b"=")
    else:
        payload.extend(pathlib.Path(tok).read_bytes() + b"|")
out_path.write_bytes(bytes(payload))
"""
    path.write_text(script, encoding="utf-8")
    path.chmod(0o755)
    return path


def test_sha256_file(tmp_path: Path) -> None:
    sample = tmp_path / "sample.bin"
    data = b"pawsense-esp32c3-test-data"
    sample.write_bytes(data)
    assert package_firmware.sha256_file(sample) == hashlib.sha256(data).hexdigest()


def test_detect_merge_subcommand_v5_and_v4() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = subprocess.CompletedProcess([], 0, stdout="Commands:\n  merge-bin\n", stderr="")
        assert package_firmware.detect_merge_subcommand(["esptool"]) == "merge-bin"

        mock_run.return_value = subprocess.CompletedProcess([], 0, stdout="Commands:\n  merge_bin\n", stderr="")
        assert package_firmware.detect_merge_subcommand(["esptool.py"]) == "merge_bin"

        mock_run.return_value = subprocess.CompletedProcess([], 0, stdout="no matching cmd", stderr="")
        assert package_firmware.detect_merge_subcommand(["esptool"]) == "merge-bin"


def test_render_flash_guide_and_release_notes_public_safe() -> None:
    artifacts = [
        {
            "env": "esp32c3_supermini",
            "filename": "pawsense-esp32c3_supermini-v0.1.2-phase1-merged-0x0.bin",
            "description": "完整固件",
            "size": 123456,
            "sha256": "deadbeef" * 8,
        },
        {
            "env": "test_ir",
            "filename": "pawsense-test_ir-v0.1.2-phase1-merged-0x0.bin",
            "description": "红外测试",
            "size": 45678,
            "sha256": "cafebabe" * 8,
        },
    ]
    guide = package_firmware.render_flash_guide("v0.1.2-phase1", "abc1234", artifacts)
    notes = package_firmware.render_release_notes("v0.1.2-phase1", "abc1234", artifacts)

    for text in (guide, notes):
        assert "drive.google.com" not in text
        assert "v0.1.2-phase1" in text
        assert "abc1234" in text
        assert "pawsense-esp32c3_supermini-v0.1.2-phase1-merged-0x0.bin" in text
        assert "pawsense-test_ir-v0.1.2-phase1-merged-0x0.bin" in text
        assert "0x0" in text
        assert "3.3V" in text
        assert "5V→3.3V" in text
    assert "deadbeef" * 8 in notes
    assert "cafebabe" * 8 in notes
    assert "set ssid" in guide and "set ssid" in notes


def test_package_all_and_cli_main(tmp_path: Path) -> None:
    fw_dir = tmp_path / "fw"
    out_dir = tmp_path / "out"
    fake_esptool = _make_fake_esptool(tmp_path / "fake_esptool.py")
    boot_app0 = tmp_path / "boot_app0.bin"
    boot_app0.write_bytes(b"BOOT0")

    envs = ("esp32c3_supermini", "test_ir")
    for env in envs:
        bdir = fw_dir / ".pio" / "build" / env
        bdir.mkdir(parents=True)
        (bdir / "bootloader.bin").write_bytes(f"BL-{env}".encode())
        (bdir / "partitions.bin").write_bytes(f"PT-{env}".encode())
        (bdir / "firmware.bin").write_bytes(f"FW-{env}".encode())

    rc = package_firmware.main(
        [
            "--firmware-dir",
            str(fw_dir),
            "--out-dir",
            str(out_dir),
            "--label",
            "v0.9.0-test",
            "--commit",
            "1234567",
            "--envs",
            *envs,
            "--esptool",
            str(fake_esptool),
            "--boot-app0",
            str(boot_app0),
        ]
    )
    assert rc == 0

    for env in envs:
        merged = out_dir / f"pawsense-{env}-v0.9.0-test-merged-0x0.bin"
        assert merged.is_file()
        raw = merged.read_bytes()
        assert raw.startswith(b"MERGED:0x0=")
        assert b"0x8000=" in raw
        assert b"0xe000=BOOT0|" in raw
        assert b"0x10000=" in raw

    sums_text = (out_dir / "SHA256SUMS.txt").read_text(encoding="utf-8").strip().splitlines()
    assert len(sums_text) == 2
    for line in sums_text:
        expected_hash, fname = line.split("  ", 1)
        assert package_firmware.sha256_file(out_dir / fname) == expected_hash

    assert (out_dir / "FLASH_GUIDE.md").is_file()
    notes_text = (out_dir / "RELEASE_NOTES.md").read_text(encoding="utf-8")
    assert "drive.google.com" not in notes_text
    assert "v0.9.0-test" in notes_text
