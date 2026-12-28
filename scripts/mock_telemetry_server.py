#!/usr/bin/env python3
"""Minimal Phase 1 bench telemetry receiver (Python 3 stdlib only).

Allows testing ESP32-C3 HTTP POST /api/v1/telemetry before Phase 2 CAM service exists.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
from typing import Any


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def create_server(
    host: str = "0.0.0.0",
    port: int = 8088,
    token: str = "",
    jsonl_out: Path | None = None,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer for Phase 1 telemetry bench testing."""
    write_lock = threading.Lock()
    if jsonl_out is not None:
        jsonl_out.parent.mkdir(parents=True, exist_ok=True)

    class TelemetryHandler(BaseHTTPRequestHandler):
        def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
            body = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_error_json(self, status_code: int, code: str, message: str) -> None:
            self._send_json(status_code, {"error": {"code": code, "message": message}})

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep stdout focused on structured telemetry summaries.
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send_json(200, {"status": "ok", "service": "mock_telemetry_server"})
                return
            self._send_error_json(404, "not_found", f"unknown path: {self.path}")

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/v1/telemetry":
                self._send_error_json(404, "not_found", f"unknown path: {self.path}")
                return

            if token:
                provided = self.headers.get("X-PawSense-Token", "")
                if provided != token:
                    self._send_error_json(401, "unauthorized", "invalid or missing X-PawSense-Token")
                    return

            content_length_raw = self.headers.get("Content-Length", "0")
            try:
                content_length = int(content_length_raw)
            except ValueError:
                self._send_error_json(400, "invalid_content_length", "Content-Length must be an integer")
                return

            if content_length <= 0 or content_length > 65536:
                self._send_error_json(400, "invalid_body_size", "request body must be between 1 and 65536 bytes")
                return

            raw_body = self.rfile.read(content_length)
            try:
                record = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_error_json(400, "invalid_json", f"malformed JSON payload: {exc}")
                return

            if not isinstance(record, dict) or "device_id" not in record or "sensors" not in record:
                self._send_error_json(400, "missing_fields", "payload must be a JSON object with device_id and sensors")
                return
            if not isinstance(record["sensors"], dict):
                self._send_error_json(400, "invalid_sensors", "sensors must be a JSON object")
                return

            received_at = _utc_now_iso()
            enriched = dict(record)
            enriched["cam_received_at_utc"] = received_at

            if jsonl_out is not None:
                line = json.dumps(enriched, ensure_ascii=False) + "\n"
                with write_lock:
                    with jsonl_out.open("a", encoding="utf-8") as fh:
                        fh.write(line)

            sensors = record["sensors"]
            ir_state = (sensors.get("ir") or {}).get("state")
            mmw = sensors.get("mmwave") or {}
            odor = sensors.get("odor") or {}
            sys.stdout.write(
                f"[{received_at}] dev={record.get('device_id')} seq={record.get('seq')} "
                f"ntp={record.get('ntp_synced')} ir={ir_state} "
                f"mmw=({mmw.get('presence')},{mmw.get('distance_cm')}cm) "
                f"odor={odor.get('level')}\n"
            )
            sys.stdout.flush()

            self._send_json(200, {"status": "ok", "received_seq": record.get("seq")})

    return ThreadingHTTPServer((host, port), TelemetryHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Minimal Phase 1 telemetry receiver for ESP32-C3 bench testing."
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8088, help="Bind port (default: 8088)")
    parser.add_argument("--token", default="", help="Optional shared secret for X-PawSense-Token")
    parser.add_argument("--jsonl-out", type=Path, default=None, help="Optional JSONL output file path")
    args = parser.parse_args(argv)

    server = create_server(host=args.host, port=args.port, token=args.token, jsonl_out=args.jsonl_out)
    print(f"PawSense mock telemetry server listening on http://{args.host}:{args.port} (token={'on' if args.token else 'off'})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping mock telemetry server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
