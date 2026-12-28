#pragma once

#include <cstddef>
#include <cstdint>

// ---------------------------------------------------------------------------
// Identity & versioning
// ---------------------------------------------------------------------------
#define PAWSENSE_FIRMWARE_VERSION "0.1.0-phase1"
#define PAWSENSE_DEVICE_ID "esp32c3_01"

// ---------------------------------------------------------------------------
// Pin assignments — draft from hardware_probe.md Section 3.6
// Avoid strapping/onboard pins GPIO2, GPIO8 (LED), GPIO9 (BOOT) and USB GPIO18/19.
// ---------------------------------------------------------------------------
// JH-2009 (confirmed 3-5V IO version, power from 3.3V ONLY, Active-LOW)
constexpr int8_t PIN_IR_OUT = 3;
constexpr uint8_t IR_ACTIVE_LEVEL = 0;  // 0 = Active-LOW (感应输出低电平)
constexpr uint32_t IR_DEBOUNCE_MS = 50;

// HLK-LD2410S (3.3V power, 0-3.3V TTL UART1 direct connection)
constexpr int8_t PIN_MMWAVE_TX = 6;     // ESP32 TX -> LD2410S RX
constexpr int8_t PIN_MMWAVE_RX = 7;     // ESP32 RX <- LD2410S OT1 (TX)
constexpr int8_t PIN_MMWAVE_OT2 = 10;   // Optional fast IO (HIGH=presence); set -1 to disable
constexpr uint32_t MMWAVE_BAUDRATE = 115200;

// TW210-D150 (5V power, NO reverse protection; A/TX MUST go through 5V->3.3V divider/shifter!)
// Mapped onto UART0 so GPIO20/21 boot ROM logs cannot interfere.
constexpr int8_t PIN_ODOR_RX = 5;       // ESP32 RX <- divider/shifter <- TW210 A (TX)
constexpr int8_t PIN_ODOR_TX = -1;      // Passive active-upload by default; set 4 ONLY with bidirectional shifter
constexpr uint32_t ODOR_BAUDRATE = 9600;

// Onboard blue status LED (active-LOW on ESP32-C3 SuperMini schematic)
constexpr int8_t PIN_STATUS_LED = 8;

// ---------------------------------------------------------------------------
// Sensor enable flags
// ---------------------------------------------------------------------------
constexpr bool ENABLE_SENSOR_IR = true;
constexpr bool ENABLE_SENSOR_MMWAVE = true;
constexpr bool ENABLE_SENSOR_ODOR = true;

// ---------------------------------------------------------------------------
// Timing & buffering
// ---------------------------------------------------------------------------
constexpr uint32_t TELEMETRY_INTERVAL_MS = 500;
constexpr uint32_t SENSOR_STALE_MS = 5000;
constexpr uint32_t WIFI_RECONNECT_INTERVAL_MS = 5000;
constexpr uint32_t HTTP_POST_TIMEOUT_MS = 3000;
constexpr uint32_t HTTP_RETRY_BACKOFF_MS = 2000;
constexpr uint32_t HEARTBEAT_INTERVAL_MS = 5000;
constexpr size_t TELEMETRY_BUFFER_CAPACITY = 64;
constexpr size_t TELEMETRY_FLUSH_BATCH_MAX = 4;

// ESP32-C3 SuperMini ceramic antennas often suffer stability issues at default max TX power.
#ifndef PAWSENSE_WIFI_TX_POWER
#define PAWSENSE_WIFI_TX_POWER WIFI_POWER_11dBm
#endif

// ---------------------------------------------------------------------------
// Secrets (required ONLY for PAWSENSE_MODE_FULL)
// ---------------------------------------------------------------------------
#if defined(PAWSENSE_MODE_FULL)
#if __has_include("secrets.h")
#include "secrets.h"
#else
#error "Copy include/secrets.example.h to include/secrets.h and fill in your local Wi-Fi/CAM settings."
#endif
#endif
