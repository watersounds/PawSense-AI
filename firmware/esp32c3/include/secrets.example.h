#pragma once

// Copy this file to `secrets.h` (which is gitignored) and fill in your local values.
// Standalone sensor test envs (test_ir, test_mmwave, test_odor) do NOT require secrets.h.

#define PAWSENSE_WIFI_SSID "YOUR_WIFI_SSID"
#define PAWSENSE_WIFI_PASSWORD "YOUR_WIFI_PASSWORD"

// Target CAM HTTP API (or Phase 1 bench scripts/mock_telemetry_server.py)
#define PAWSENSE_CAM_TELEMETRY_URL "http://192.168.1.100:8088/api/v1/telemetry"

// Optional shared secret sent in X-PawSense-Token header (empty string disables header)
#define PAWSENSE_API_TOKEN ""

// NTP servers (UTC epoch synced on device; CAM converts/displays local timezone)
#define PAWSENSE_NTP_SERVER_1 "ntp.aliyun.com"
#define PAWSENSE_NTP_SERVER_2 "pool.ntp.org"
