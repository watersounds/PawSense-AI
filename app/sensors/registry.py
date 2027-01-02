"""In-memory live sensor registry, deduplication LRU, and NTP status helpers."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
import shutil
import subprocess
import threading
import time
from typing import Any

from app.schemas.common import parse_utc_iso
from app.schemas.status import DeviceHealthSnapshot, SensorsStatusInfo
from app.schemas.telemetry import TelemetryIn

DedupKey = tuple[Any, ...]


@dataclass
class _DeviceEntry:
    device_id: str
    firmware_version: str | None
    last_seen_utc: str
    last_seen_monotonic: float
    last_seq: int | None
    ntp_synced: bool | None
    estimated_offset_ms: int | None
    wifi_connected: bool | None
    rssi_dbm: int | None
    buffered_count: int | None
    dropped_count: int | None
    send_failures: int | None
    sensors: dict[str, Any]


@dataclass(frozen=True)
class IngestResult:
    duplicate: bool
    cam_received_at_utc: str
    cam_ntp_synced: bool | None
    estimated_offset_ms: int | None


class SensorRegistry:
    """Thread-safe tracker for ESP32-C3 sensor nodes and telemetry idempotency."""

    def __init__(
        self,
        *,
        offline_timeout_seconds: int = 15,
        dedup_cache_size: int = 4096,
        ntp_cache_ttl_seconds: float = 30.0,
    ) -> None:
        self.offline_timeout_seconds = offline_timeout_seconds
        self.dedup_cache_size = max(16, dedup_cache_size)
        self.ntp_cache_ttl_seconds = ntp_cache_ttl_seconds
        self._lock = threading.Lock()
        self._devices: dict[str, _DeviceEntry] = {}
        self._dedup: OrderedDict[DedupKey, None] = OrderedDict()
        self._total_received = 0
        self._duplicate_ignored = 0
        self._ntp_cached_value: bool | None = None
        self._ntp_cached_at: float = -1e9

    @staticmethod
    def build_dedup_key(telemetry: TelemetryIn) -> DedupKey | None:
        """Build an idempotency key without falsely dropping records after ESP32 reboot."""
        if telemetry.seq is not None and telemetry.uptime_ms is not None:
            return (telemetry.device_id, telemetry.seq, telemetry.uptime_ms, telemetry.timestamp_utc)
        if telemetry.seq is not None:
            return (telemetry.device_id, telemetry.seq, telemetry.timestamp_utc)
        if telemetry.timestamp_utc is not None:
            return (telemetry.device_id, telemetry.timestamp_utc, telemetry.uptime_ms)
        return None

    @staticmethod
    def estimate_offset_ms(
        cam_received_dt: datetime, timestamp_utc: str | None
    ) -> int | None:
        """Estimate ``cam_time - esp32_time`` in milliseconds when ESP32 timestamp is valid."""
        if not timestamp_utc:
            return None
        try:
            esp_dt = parse_utc_iso(timestamp_utc)
        except ValueError:
            return None
        delta_ms = (cam_received_dt - esp_dt).total_seconds() * 1000.0
        return int(round(delta_ms))

    def get_cam_ntp_synced(self) -> bool | None:
        """Best-effort cached check via ``timedatectl show -p NTPSynchronized --value``."""
        now_mono = time.monotonic()
        with self._lock:
            if (now_mono - self._ntp_cached_at) < self.ntp_cache_ttl_seconds:
                return self._ntp_cached_value

        synced: bool | None = None
        if shutil.which("timedatectl") is not None:
            try:
                completed = subprocess.run(
                    ["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                    capture_output=True,
                    text=True,
                    timeout=1.5,
                    check=False,
                )
                if completed.returncode == 0:
                    val = completed.stdout.strip().lower()
                    if val == "yes":
                        synced = True
                    elif val == "no":
                        synced = False
                if synced is None:
                    status_cmd = subprocess.run(
                        ["timedatectl", "status"],
                        capture_output=True,
                        text=True,
                        timeout=1.5,
                        check=False,
                    )
                    if status_cmd.returncode == 0:
                        lower_out = status_cmd.stdout.lower()
                        if "system clock synchronized: yes" in lower_out:
                            synced = True
                        elif "system clock synchronized: no" in lower_out:
                            synced = False
            except (OSError, subprocess.SubprocessError):
                synced = None

        with self._lock:
            self._ntp_cached_value = synced
            self._ntp_cached_at = now_mono
        return synced

    def ingest(self, telemetry: TelemetryIn) -> IngestResult:
        """Check idempotency, update live device snapshot, and return timing metadata."""
        received_dt = datetime.now(timezone.utc)
        received_iso = received_dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        offset_ms = self.estimate_offset_ms(received_dt, telemetry.timestamp_utc)
        cam_ntp_synced = self.get_cam_ntp_synced()
        now_mono = time.monotonic()
        dedup_key = self.build_dedup_key(telemetry)

        with self._lock:
            if dedup_key is not None and dedup_key in self._dedup:
                self._dedup.move_to_end(dedup_key)
                self._duplicate_ignored += 1
                # Refresh last_seen slightly? No, preserve original receipt state while still reporting dup.
                return IngestResult(
                    duplicate=True,
                    cam_received_at_utc=received_iso,
                    cam_ntp_synced=cam_ntp_synced,
                    estimated_offset_ms=offset_ms,
                )

            if dedup_key is not None:
                self._dedup[dedup_key] = None
                self._dedup.move_to_end(dedup_key)
                while len(self._dedup) > self.dedup_cache_size:
                    self._dedup.popitem(last=False)

            self._total_received += 1
            network = telemetry.network
            self._devices[telemetry.device_id] = _DeviceEntry(
                device_id=telemetry.device_id,
                firmware_version=telemetry.firmware_version,
                last_seen_utc=received_iso,
                last_seen_monotonic=now_mono,
                last_seq=telemetry.seq,
                ntp_synced=telemetry.ntp_synced,
                estimated_offset_ms=offset_ms,
                wifi_connected=network.wifi_connected if network else None,
                rssi_dbm=network.rssi_dbm if network else None,
                buffered_count=network.buffered_count if network else None,
                dropped_count=network.dropped_count if network else None,
                send_failures=network.send_failures if network else None,
                sensors=telemetry.sensors.model_dump(mode="json", exclude_none=False),
            )

        return IngestResult(
            duplicate=False,
            cam_received_at_utc=received_iso,
            cam_ntp_synced=cam_ntp_synced,
            estimated_offset_ms=offset_ms,
        )

    def get_status_snapshot(self) -> SensorsStatusInfo:
        now_mono = time.monotonic()
        devices: list[DeviceHealthSnapshot] = []
        online_count = 0
        with self._lock:
            for entry in sorted(self._devices.values(), key=lambda e: e.device_id):
                online = (now_mono - entry.last_seen_monotonic) <= self.offline_timeout_seconds
                if online:
                    online_count += 1
                devices.append(
                    DeviceHealthSnapshot(
                        device_id=entry.device_id,
                        firmware_version=entry.firmware_version,
                        online=online,
                        last_seen_utc=entry.last_seen_utc,
                        last_seq=entry.last_seq,
                        ntp_synced=entry.ntp_synced,
                        estimated_offset_ms=entry.estimated_offset_ms,
                        wifi_connected=entry.wifi_connected,
                        rssi_dbm=entry.rssi_dbm,
                        buffered_count=entry.buffered_count,
                        dropped_count=entry.dropped_count,
                        send_failures=entry.send_failures,
                        sensors=entry.sensors,
                    )
                )
            total = self._total_received
            duplicates = self._duplicate_ignored

        return SensorsStatusInfo(
            offline_timeout_seconds=self.offline_timeout_seconds,
            total_telemetry_received=total,
            duplicate_telemetry_ignored=duplicates,
            online_device_count=online_count,
            devices=devices,
        )
