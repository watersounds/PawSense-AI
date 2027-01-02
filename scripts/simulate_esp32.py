#!/usr/bin/env python3
"""ESP32-C3 Phase 1 telemetry simulator (Python 3 standard library only).

Generates schema_version "1.0" payloads matching
firmware/esp32c3/lib/pawsense_core/src/telemetry_buffer.cpp so the Phase 2
松果 CAM service can be verified before physical hardware arrives.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import struct
import sys
import time
from typing import Any
import urllib.error
import urllib.request

SCENARIOS = (
    "idle",
    "visit",
    "urination",
    "defecation",
    "ntp_unsynced",
    "duplicate_retry",
)


def tw210_checksum(frame_bytes_1_to_7: bytes) -> int:
    """Compute TW210-D150 checksum: ((~(Byte1 + ... + Byte7)) + 1) & 0xFF."""
    if len(frame_bytes_1_to_7) != 7:
        raise ValueError("Expected exactly 7 bytes (Byte1..Byte7)")
    return ((~(sum(frame_bytes_1_to_7) & 0xFF)) + 1) & 0xFF


def tw210_build_active_frame_hex(level: int) -> str:
    """Build a valid 9-byte TW210-D150 active upload frame in uppercase hex."""
    clamped = max(0, min(65535, int(level)))
    hi = (clamped >> 8) & 0xFF
    lo = clamped & 0xFF
    body = bytes([0x3A, 0x00, 0x00, hi, lo, 0x00, 0x00])
    chk = tw210_checksum(body)
    frame = bytes([0xFF]) + body + bytes([chk])
    return frame.hex().upper()


def ld2410s_build_minimal_frame_hex(status: int, distance_cm: int) -> str:
    """Build a valid 5-byte HLK-LD2410S minimal mode frame in uppercase hex."""
    st = max(0, min(255, int(status)))
    dist = max(0, min(65535, int(distance_cm)))
    frame = bytes([0x6E, st]) + struct.pack("<H", dist) + bytes([0x62])
    return frame.hex().upper()


def ld2410s_build_standard_frame(
    status: int, distance_cm: int, presence: bool
) -> tuple[str, list[float]]:
    """Build a valid 80-byte HLK-LD2410S standard frame and its dB gate energies."""
    st = max(0, min(255, int(status)))
    dist = max(0, min(65535, int(distance_cm)))
    raw_energies: list[int] = []
    energies_db: list[float] = []
    for gate in range(16):
        if presence and gate in (0, 1):
            raw = 6500 if gate == 0 else 4200
        else:
            raw = 150 + gate * 10
        raw_energies.append(raw)
        energies_db.append(round(10.0 * math.log10(raw), 1))

    header = bytes([0xF4, 0xF3, 0xF2, 0xF1, 0x46, 0x00, 0x01, st])
    dist_bytes = struct.pack("<H", dist) + b"\x00\x00"
    energy_bytes = b"".join(struct.pack("<I", val) for val in raw_energies)
    trailer = bytes([0xF8, 0xF7, 0xF6, 0xF5])
    frame = header + dist_bytes + energy_bytes + trailer
    return frame.hex().upper(), energies_db


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def build_telemetry_frame(
    *,
    seq: int,
    device_id: str,
    timestamp_dt: datetime | None,
    uptime_ms: int,
    ir_state: int,
    ir_trigger_count: int,
    mmwave_presence: bool,
    mmwave_distance_cm: int,
    odor_level: int,
    mmwave_mode: str = "minimal",
    ntp_synced: bool = True,
    event_id: str | None = None,
    firmware_version: str = "0.1.2-phase1-sim",
    rssi_dbm: int = -58,
) -> dict[str, Any]:
    """Construct a Phase 1-compatible telemetry JSON dictionary."""
    target_status = 0x02 if mmwave_presence else 0x00
    if mmwave_mode == "standard":
        mmw_hex, gate_energies_db = ld2410s_build_standard_frame(
            target_status, mmwave_distance_cm, mmwave_presence
        )
    else:
        mmw_hex = ld2410s_build_minimal_frame_hex(target_status, mmwave_distance_cm)
        gate_energies_db = None

    odor_val = int(odor_level)
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "device_id": device_id,
        "firmware_version": firmware_version,
        "seq": seq,
        "ntp_synced": ntp_synced,
        "timestamp_utc": _format_utc(timestamp_dt) if (ntp_synced and timestamp_dt) else None,
        "uptime_ms": uptime_ms,
        "network": {
            "wifi_connected": True,
            "rssi_dbm": rssi_dbm,
            "buffered_count": 0,
            "dropped_count": 0,
            "send_failures": 0,
        },
        "sensors": {
            "ir": {
                "enabled": True,
                "ok": True,
                "active_level": 1,
                "raw_level": ir_state,
                "state": ir_state,
                "triggered": bool(ir_state == 1),
                "trigger_count": ir_trigger_count,
                "last_update_ms": uptime_ms,
            },
            "mmwave": {
                "enabled": True,
                "ok": True,
                "stale": False,
                "mode": mmwave_mode,
                "presence": mmwave_presence,
                "target_status": target_status,
                "distance_cm": mmwave_distance_cm,
                "ot2_level": 1 if mmwave_presence else 0,
                "gate_energies_db": gate_energies_db,
                "raw_frame_hex": mmw_hex,
                "frame_count": seq + 1,
                "parse_errors": 0,
                "last_frame_ms": uptime_ms,
            },
            "odor": {
                "enabled": True,
                "ok": True,
                "stale": False,
                "unit": "relative_level_1_500",
                "mode": "active_upload",
                "level": odor_val,
                "in_spec_range": 1 <= odor_val <= 500,
                "raw_frame_hex": tw210_build_active_frame_hex(odor_val),
                "frame_count": seq + 1,
                "checksum_errors": 0,
                "last_frame_ms": uptime_ms,
                "warmup_elapsed_s": 86400 + (uptime_ms // 1000),
            },
        },
    }
    if event_id is not None:
        payload["event_id"] = event_id
    return payload


def generate_scenario_frames(
    scenario: str,
    count: int = 8,
    *,
    device_id: str = "esp32c3_01",
    event_id: str | None = None,
    mmwave_mode: str = "minimal",
    start_seq: int = 1,
    start_uptime_ms: int = 120000,
    step_ms: int = 500,
    start_time: datetime | None = None,
) -> list[dict[str, Any]]:
    """Generate a deterministic sequence of telemetry payloads for a test scenario."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unsupported scenario '{scenario}'; expected one of {SCENARIOS}")
    if count < 1:
        raise ValueError("count must be >= 1")

    base_dt = start_time or datetime.now(timezone.utc)
    frames: list[dict[str, Any]] = []
    ir_triggers = 0
    prev_ir = 0

    for idx in range(count):
        progress = idx / max(1, count - 1) if count > 1 else 0.0
        seq = start_seq + idx
        uptime_ms = start_uptime_ms + idx * step_ms
        ts = base_dt + timedelta(milliseconds=idx * step_ms)
        ntp_synced = True

        if scenario == "idle":
            ir_state = 0
            presence = False
            dist_cm = 0
            odor = 28 + (idx % 5)
        elif scenario == "visit":
            ir_state = 1 if (0.1 <= progress <= 0.25 or 0.7 <= progress <= 0.85) else 0
            presence = 0.1 <= progress <= 0.85
            dist_cm = 42 if presence else 0
            odor = 32 + (idx % 3)
        elif scenario == "urination":
            ir_state = 1 if (0.05 <= progress <= 0.2 or 0.65 <= progress <= 0.8) else 0
            presence = 0.05 <= progress <= 0.8
            dist_cm = 38 if presence else 0
            if progress < 0.3:
                odor = 35 + int(progress * 20)
            elif progress <= 0.8:
                odor = 40 + int((progress - 0.3) * 70)
            else:
                odor = 75 - int((progress - 0.8) * 35)
        elif scenario == "defecation":
            ir_state = 1 if (0.05 <= progress <= 0.2 or 0.55 <= progress <= 0.7) else 0
            presence = 0.05 <= progress <= 0.7
            dist_cm = 35 if presence else 0
            if progress < 0.25:
                odor = 35 + int(progress * 32)
            elif progress <= 0.8:
                odor = 43 + int((progress - 0.25) / 0.55 * 122)
            else:
                odor = 165 - int((progress - 0.8) / 0.2 * 25)
        elif scenario == "ntp_unsynced":
            ntp_synced = False
            ir_state = 0
            presence = False
            dist_cm = 0
            odor = 30 + (idx % 4)
        else:  # duplicate_retry
            ir_state = 1 if idx == 0 else 0
            presence = idx == 0
            dist_cm = 40 if presence else 0
            odor = 45

        if ir_state == 1 and prev_ir == 0:
            ir_triggers += 1
        prev_ir = ir_state

        frame = build_telemetry_frame(
            seq=seq,
            device_id=device_id,
            timestamp_dt=ts if ntp_synced else None,
            uptime_ms=uptime_ms,
            ir_state=ir_state,
            ir_trigger_count=ir_triggers,
            mmwave_presence=presence,
            mmwave_distance_cm=dist_cm,
            odor_level=odor,
            mmwave_mode=mmwave_mode,
            ntp_synced=ntp_synced,
            event_id=event_id,
        )
        frames.append(frame)

    if scenario == "duplicate_retry" and frames:
        # Insert an exact copy of the first frame right after it to exercise CAM deduplication.
        frames.insert(1, json.loads(json.dumps(frames[0])))

    return frames


def post_telemetry(
    url: str,
    payload: dict[str, Any],
    *,
    token: str = "",
    timeout: float = 5.0,
) -> tuple[int, dict[str, Any]]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-PawSense-Token"] = token
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"raw": raw}
        return err.code, data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Simulate ESP32-C3 Phase 1 telemetry POSTs against the PawSense CAM service."
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8088/api/v1/telemetry",
        help="Target telemetry endpoint URL.",
    )
    parser.add_argument("--token", default="", help="Optional X-PawSense-Token secret.")
    parser.add_argument("--device-id", default="esp32c3_01", help="Simulated device_id.")
    parser.add_argument(
        "--scenario",
        choices=SCENARIOS,
        default="idle",
        help="Telemetry scenario to emit.",
    )
    parser.add_argument("--count", type=int, default=8, help="Base number of frames to generate.")
    parser.add_argument(
        "--interval",
        type=float,
        default=0.2,
        help="Sleep seconds between HTTP POSTs (ignored with --dry-run).",
    )
    parser.add_argument("--event-id", default=None, help="Optional event_id to attach.")
    parser.add_argument(
        "--mmwave-mode",
        choices=("minimal", "standard"),
        default="minimal",
        help="HLK-LD2410S frame format to simulate.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print generated JSONL payloads to stdout without sending HTTP requests.",
    )
    parser.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds.")
    args = parser.parse_args(argv)

    frames = generate_scenario_frames(
        args.scenario,
        count=args.count,
        device_id=args.device_id,
        event_id=args.event_id,
        mmwave_mode=args.mmwave_mode,
        step_ms=max(100, int(args.interval * 1000)) if args.interval > 0 else 500,
    )

    if args.dry_run:
        for frame in frames:
            sys.stdout.write(json.dumps(frame, ensure_ascii=False) + "\n")
        return 0

    accepted = 0
    duplicates = 0
    failed = 0

    for idx, frame in enumerate(frames):
        try:
            status_code, resp = post_telemetry(
                args.url, frame, token=args.token, timeout=args.timeout
            )
        except urllib.error.URLError as exc:
            failed += 1
            sys.stderr.write(
                f"[{idx + 1}/{len(frames)}] ERROR seq={frame.get('seq')} url_error={exc.reason}\n"
            )
            continue

        if 200 <= status_code < 300:
            is_dup = bool(resp.get("duplicate", False))
            if is_dup:
                duplicates += 1
            else:
                accepted += 1
            sys.stdout.write(
                f"[{idx + 1}/{len(frames)}] HTTP {status_code} seq={frame.get('seq')} "
                f"duplicate={is_dup} offset_ms={resp.get('estimated_offset_ms')}\n"
            )
        else:
            failed += 1
            sys.stderr.write(
                f"[{idx + 1}/{len(frames)}] HTTP {status_code} seq={frame.get('seq')} resp={resp}\n"
            )

        if idx < len(frames) - 1 and args.interval > 0:
            time.sleep(args.interval)

    sys.stdout.write(
        f"Summary scenario={args.scenario} total={len(frames)} "
        f"accepted={accepted} duplicates={duplicates} failed={failed}\n"
    )
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
