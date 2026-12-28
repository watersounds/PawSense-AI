#include <Arduino.h>
#include <esp_timer.h>

#include <cstdio>

#include "config.h"
#include "pawsense_core/ld2410s_parser.h"
#include "sensor_ir.h"
#include "sensor_mmwave.h"
#include "sensor_odor.h"
#include "telemetry.h"
#include "time_sync.h"
#include "wifi_manager.h"

#if !defined(ARDUINO_USB_CDC_ON_BOOT) || (ARDUINO_USB_CDC_ON_BOOT == 0)
#error "ARDUINO_USB_CDC_ON_BOOT=1 is required so USB Serial does not collide with UART0 (TW210-D150)."
#endif

#if defined(PAWSENSE_MODE_FULL)
#include "config_store.h"
#include "pawsense_core/runtime_config.h"

static uint64_t uptime_ms_64() {
  return static_cast<uint64_t>(esp_timer_get_time() / 1000LL);
}
#endif

#if defined(PAWSENSE_MODE_TEST_IR)
// ---------------------------------------------------------------------------
// Standalone bench test: JH-2009 (3-5V IO, Active-HIGH in M01)
// ---------------------------------------------------------------------------
static SensorIr g_ir(PIN_IR_OUT, IR_ACTIVE_LEVEL, IR_DEBOUNCE_MS);
static uint32_t g_last_heartbeat_ms = 0;

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("\n=== PawSense AI Phase 1: test_ir (JH-2009 Active-HIGH) ===");
  Serial.printf("PIN_IR_OUT=GPIO%d active_level=%u debounce_ms=%lu\n",
                PIN_IR_OUT, IR_ACTIVE_LEVEL, static_cast<unsigned long>(IR_DEBOUNCE_MS));
  g_ir.begin();
}

void loop() {
  const uint32_t now = millis();
  if (g_ir.poll(now)) {
    const auto s = g_ir.snapshot();
    Serial.printf("[ir] t=%lu raw=%u state=%u triggered=%s count=%lu\n",
                  static_cast<unsigned long>(now),
                  s.raw_level,
                  s.state,
                  s.triggered ? "true" : "false",
                  static_cast<unsigned long>(s.trigger_count));
  }
  if (static_cast<uint32_t>(now - g_last_heartbeat_ms) >= 1000) {
    g_last_heartbeat_ms = now;
    const auto s = g_ir.snapshot();
    Serial.printf("[ir-hb] t=%lu raw=%u state=%u triggered=%s count=%lu\n",
                  static_cast<unsigned long>(now),
                  s.raw_level,
                  s.state,
                  s.triggered ? "true" : "false",
                  static_cast<unsigned long>(s.trigger_count));
  }
  delay(5);
}

#elif defined(PAWSENSE_MODE_TEST_MMWAVE)
// ---------------------------------------------------------------------------
// Standalone bench test: HLK-LD2410S (3.3V UART1 @ 115200)
// ---------------------------------------------------------------------------
static SensorMmwave g_mmwave(Serial1, PIN_MMWAVE_RX, PIN_MMWAVE_TX, PIN_MMWAVE_OT2, MMWAVE_BAUDRATE);
static uint32_t g_last_heartbeat_ms = 0;

static void print_mmwave_help() {
  Serial.println("Commands: v=FW version, p=general params, r=trigger thresholds, h=hold thresholds, m=minimal mode, s=standard mode, ?=help");
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("\n=== PawSense AI Phase 1: test_mmwave (HLK-LD2410S) ===");
  Serial.printf("UART1 RX=GPIO%d TX=GPIO%d OT2=GPIO%d baud=%lu\n",
                PIN_MMWAVE_RX, PIN_MMWAVE_TX, PIN_MMWAVE_OT2, static_cast<unsigned long>(MMWAVE_BAUDRATE));
  print_mmwave_help();
  g_mmwave.begin();
}

void loop() {
  const uint32_t now = millis();
  if (g_mmwave.poll(now)) {
    const auto& f = g_mmwave.last_frame();
    Serial.printf("[mmwave] mode=%s presence=%s status=0x%02X dist=%ucm ot2=%d hex=[%s]\n",
                  f.mode == pawsense::Ld2410sReportMode::STANDARD ? "standard" : "minimal",
                  f.presence ? "true" : "false",
                  f.target_status,
                  f.distance_cm,
                  g_mmwave.ot2_level(),
                  f.raw_frame_hex.c_str());
    if (f.has_gate_energies) {
      Serial.print("[mmwave-gates-db]");
      for (size_t i = 0; i < 16; ++i) {
        Serial.printf(" G%u:%.1f", static_cast<unsigned int>(i), static_cast<double>(f.gate_energies_db[i]));
      }
      Serial.println();
    }
  }
  if (g_mmwave.ack_updated()) {
    const auto& ack = g_mmwave.last_ack();
    Serial.printf("[mmwave-ack] cmd=0x%04X payload_len=%u hex=[%s]\n",
                  ack.command_word,
                  static_cast<unsigned int>(ack.payload.size()),
                  ack.raw_frame_hex.c_str());
  }
  while (Serial.available() > 0) {
    const char ch = static_cast<char>(Serial.read());
    switch (ch) {
      case 'v':
        Serial.println("[cmd] query firmware version (0x0000)");
        g_mmwave.query_firmware_version();
        break;
      case 'p':
        Serial.println("[cmd] read general params (0x0071)");
        g_mmwave.read_general_params();
        break;
      case 'r':
        Serial.println("[cmd] read trigger thresholds (0x0073)");
        g_mmwave.read_thresholds(false);
        break;
      case 'h':
        Serial.println("[cmd] read hold thresholds (0x0077)");
        g_mmwave.read_thresholds(true);
        break;
      case 'm':
        Serial.println("[cmd] switch to minimal output mode");
        g_mmwave.set_output_mode(false);
        break;
      case 's':
        Serial.println("[cmd] switch to standard output mode");
        g_mmwave.set_output_mode(true);
        break;
      case '?':
        print_mmwave_help();
        break;
      default:
        break;
    }
  }
  if (static_cast<uint32_t>(now - g_last_heartbeat_ms) >= 5000) {
    g_last_heartbeat_ms = now;
    Serial.printf("[mmwave-hb] frames=%lu acks=%lu parse_err=%lu stale=%s ot2=%d\n",
                  static_cast<unsigned long>(g_mmwave.frame_count()),
                  static_cast<unsigned long>(g_mmwave.ack_count()),
                  static_cast<unsigned long>(g_mmwave.parse_errors()),
                  g_mmwave.is_stale(now, SENSOR_STALE_MS) ? "true" : "false",
                  g_mmwave.ot2_level());
  }
  delay(2);
}

#elif defined(PAWSENSE_MODE_TEST_ODOR)
// ---------------------------------------------------------------------------
// Standalone bench test: TW210-D150 (5V supply, 5V->3.3V shifted UART0 @ 9600)
// ---------------------------------------------------------------------------
static SensorOdor g_odor(Serial0, PIN_ODOR_RX, PIN_ODOR_TX, ODOR_BAUDRATE);
static uint32_t g_last_heartbeat_ms = 0;

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("\n=== PawSense AI Phase 1: test_odor (TW210-D150) ===");
  Serial.printf("UART0 RX=GPIO%d TX=GPIO%d baud=%lu (ensure 5V->3.3V divider/shifter!)\n",
                PIN_ODOR_RX, PIN_ODOR_TX, static_cast<unsigned long>(ODOR_BAUDRATE));
  Serial.println("Note: output is relative level 1-500 (NOT ppm). Warmup >=24h (48h/72h after long storage).");
  g_odor.begin(millis());
}

void loop() {
  const uint32_t now = millis();
  if (g_odor.poll(now)) {
    const auto& f = g_odor.last_frame();
    Serial.printf("[odor] mode=%s level=%u in_spec=%s warmup_s=%lu hex=[%s]\n",
                  f.mode == pawsense::Tw210Mode::ACTIVE_UPLOAD ? "active_upload" : "query_response",
                  f.level,
                  f.in_spec_range ? "true" : "false",
                  static_cast<unsigned long>(g_odor.warmup_elapsed_s(now)),
                  f.raw_frame_hex.c_str());
  }
  if (static_cast<uint32_t>(now - g_last_heartbeat_ms) >= 5000) {
    g_last_heartbeat_ms = now;
    Serial.printf("[odor-hb] frames=%lu csum_err=%lu stale=%s warmup_s=%lu\n",
                  static_cast<unsigned long>(g_odor.frame_count()),
                  static_cast<unsigned long>(g_odor.checksum_errors()),
                  g_odor.is_stale(now, SENSOR_STALE_MS) ? "true" : "false",
                  static_cast<unsigned long>(g_odor.warmup_elapsed_s(now)));
  }
  delay(5);
}

#elif defined(PAWSENSE_MODE_FULL)
// ---------------------------------------------------------------------------
// Full Phase 1 telemetry firmware (NVS + USB Serial CLI provisioning)
// ---------------------------------------------------------------------------
static SensorIr g_ir(PIN_IR_OUT, IR_ACTIVE_LEVEL, IR_DEBOUNCE_MS);
static SensorMmwave g_mmwave(Serial1, PIN_MMWAVE_RX, PIN_MMWAVE_TX, PIN_MMWAVE_OT2, MMWAVE_BAUDRATE);
static SensorOdor g_odor(Serial0, PIN_ODOR_RX, PIN_ODOR_TX, ODOR_BAUDRATE);
static WifiManager g_wifi(WIFI_RECONNECT_INTERVAL_MS);
static TimeSync g_time_sync;
static TelemetryClient g_telemetry(PAWSENSE_CAM_TELEMETRY_URL,
                                   PAWSENSE_API_TOKEN,
                                   TELEMETRY_BUFFER_CAPACITY,
                                   HTTP_POST_TIMEOUT_MS,
                                   HTTP_RETRY_BACKOFF_MS,
                                   TELEMETRY_FLUSH_BATCH_MAX);
static pawsense::RuntimeConfig g_cfg;
static ConfigStore g_store;
static pawsense::SerialLineBuffer g_cli_buf;
static bool g_nvs_loaded = false;

static uint32_t g_last_sample_ms = 0;
static uint32_t g_last_heartbeat_ms = 0;
static uint32_t g_last_led_ms = 0;
static bool g_led_on = false;

static void set_led(bool on) {
  if (PIN_STATUS_LED < 0) {
    return;
  }
  g_led_on = on;
  // Onboard blue LED CD2 is active-LOW on ESP32-C3 SuperMini.
  digitalWrite(PIN_STATUS_LED, on ? LOW : HIGH);
}

static void load_default_config() {
  g_cfg = pawsense::RuntimeConfig{};
  g_cfg.device_id = PAWSENSE_DEVICE_ID;
  g_cfg.wifi_ssid = PAWSENSE_WIFI_SSID;
  g_cfg.wifi_password = PAWSENSE_WIFI_PASSWORD;
  g_cfg.cam_url = PAWSENSE_CAM_TELEMETRY_URL;
  g_cfg.api_token = PAWSENSE_API_TOKEN;
  g_cfg.ntp_server_1 = PAWSENSE_NTP_SERVER_1;
  g_cfg.ntp_server_2 = PAWSENSE_NTP_SERVER_2;
}

static void apply_runtime_config() {
  g_time_sync.begin(g_cfg.ntp_server_1, g_cfg.ntp_server_2);
  g_telemetry.reconfigure(g_cfg.cam_url, g_cfg.api_token);
  g_wifi.begin(g_cfg.wifi_ssid, g_cfg.wifi_password);
}

static void print_heartbeat() {
  Serial.printf(
      "[hb] dev=%s wifi=%s rssi=%ld ntp=%s sent=%lu buf=%lu drop=%lu fail=%lu ir=%u mmw_f=%lu odor_f=%lu\n",
      g_cfg.device_id.c_str(),
      g_wifi.is_connected() ? "up" : "down",
      static_cast<long>(g_wifi.rssi_dbm()),
      g_time_sync.is_synced() ? "yes" : "no",
      static_cast<unsigned long>(g_telemetry.sent_count()),
      static_cast<unsigned long>(g_telemetry.buffered_count()),
      static_cast<unsigned long>(g_telemetry.dropped_count()),
      static_cast<unsigned long>(g_telemetry.send_failures()),
      g_ir.snapshot().state,
      static_cast<unsigned long>(g_mmwave.frame_count()),
      static_cast<unsigned long>(g_odor.frame_count()));
}

static void poll_serial_cli() {
  while (Serial.available() > 0) {
    const char ch = static_cast<char>(Serial.read());
    std::string line;
    const auto status = g_cli_buf.feed(ch, line);
    if (status == pawsense::SerialLineBuffer::FeedStatus::OVERFLOW_ERROR) {
      Serial.println("[cli] ERROR line too long (max 256 bytes)");
      continue;
    }
    if (status != pawsense::SerialLineBuffer::FeedStatus::LINE_READY) {
      continue;
    }

    const std::string echo = pawsense::mask_cli_echo(line);
    if (!echo.empty()) {
      Serial.printf("> %s\n", echo.c_str());
    }

    const auto res = pawsense::apply_cli_command(g_cfg, line);
    switch (res.action) {
      case pawsense::CliAction::NONE:
        break;
      case pawsense::CliAction::HELP:
      case pawsense::CliAction::UPDATED:
      case pawsense::CliAction::ERROR:
        Serial.printf("[cli] %s\n", res.message.c_str());
        break;
      case pawsense::CliAction::SHOW:
        Serial.println(g_cfg.format_masked_summary(g_nvs_loaded).c_str());
        break;
      case pawsense::CliAction::STATUS:
        print_heartbeat();
        break;
      case pawsense::CliAction::SAVE:
        if (g_store.save(g_cfg)) {
          g_nvs_loaded = true;
          apply_runtime_config();
          Serial.println("[cli] Saved to NVS and applied.");
        } else {
          Serial.println("[cli] ERROR failed to save config to NVS.");
        }
        break;
      case pawsense::CliAction::CLEAR:
        if (g_store.clear()) {
          g_nvs_loaded = false;
          load_default_config();
          apply_runtime_config();
          Serial.println("[cli] Cleared NVS and reloaded defaults.");
        } else {
          Serial.println("[cli] ERROR failed to clear NVS.");
        }
        break;
      case pawsense::CliAction::REBOOT:
        Serial.println("[cli] Rebooting...");
        Serial.flush();
        delay(100);
        ESP.restart();
        break;
    }
  }
}

static pawsense::TelemetryRecord build_record(uint32_t now_ms) {
  pawsense::TelemetryRecord rec;
  rec.device_id = g_cfg.device_id;
  rec.firmware_version = PAWSENSE_FIRMWARE_VERSION;
  rec.ntp_synced = g_time_sync.is_synced();
  rec.timestamp_utc = rec.ntp_synced ? g_time_sync.format_utc_iso_ms() : "";
  rec.uptime_ms = uptime_ms_64();

  rec.wifi_connected = g_wifi.is_connected();
  rec.rssi_dbm = g_wifi.rssi_dbm();

  rec.ir_enabled = ENABLE_SENSOR_IR;
  rec.ir_ok = ENABLE_SENSOR_IR && g_ir.is_ok();
  rec.ir = g_ir.snapshot();
  rec.ir_last_update_ms = rec.ir.last_update_ms;

  rec.mmwave_enabled = ENABLE_SENSOR_MMWAVE;
  rec.mmwave_ok = ENABLE_SENSOR_MMWAVE && g_mmwave.is_ok(now_ms, SENSOR_STALE_MS);
  rec.mmwave_stale = !ENABLE_SENSOR_MMWAVE || g_mmwave.is_stale(now_ms, SENSOR_STALE_MS);
  rec.mmwave_frame_count = g_mmwave.frame_count();
  rec.mmwave_parse_errors = g_mmwave.parse_errors();
  rec.mmwave_last_frame_ms = g_mmwave.last_frame_ms();
  rec.mmwave_ot2_level = g_mmwave.ot2_level();
  rec.mmwave = g_mmwave.last_frame();

  rec.odor_enabled = ENABLE_SENSOR_ODOR;
  rec.odor_ok = ENABLE_SENSOR_ODOR && g_odor.is_ok(now_ms, SENSOR_STALE_MS);
  rec.odor_stale = !ENABLE_SENSOR_ODOR || g_odor.is_stale(now_ms, SENSOR_STALE_MS);
  rec.odor_frame_count = g_odor.frame_count();
  rec.odor_checksum_errors = g_odor.checksum_errors();
  rec.odor_last_frame_ms = g_odor.last_frame_ms();
  rec.odor_warmup_elapsed_s = g_odor.warmup_elapsed_s(now_ms);
  rec.odor = g_odor.last_frame();
  return rec;
}

void setup() {
  Serial.begin(115200);
  delay(400);

  load_default_config();
  g_nvs_loaded = g_store.load(g_cfg);

  Serial.printf("\n=== PawSense AI ESP32-C3 Firmware %s (%s) ===\n",
                PAWSENSE_FIRMWARE_VERSION, g_cfg.device_id.c_str());
  Serial.println(g_cfg.format_masked_summary(g_nvs_loaded).c_str());
  Serial.println("[cli] Type 'help' for serial provisioning commands.");

  if (PIN_STATUS_LED >= 0) {
    pinMode(PIN_STATUS_LED, OUTPUT);
    set_led(false);
  }
  if (ENABLE_SENSOR_IR) {
    g_ir.begin();
  }
  if (ENABLE_SENSOR_MMWAVE) {
    g_mmwave.begin();
  }
  if (ENABLE_SENSOR_ODOR) {
    g_odor.begin(millis());
  }

  apply_runtime_config();
}

void loop() {
  const uint32_t now = millis();

  poll_serial_cli();

  if (ENABLE_SENSOR_IR) {
    g_ir.poll(now);
  }
  if (ENABLE_SENSOR_MMWAVE) {
    g_mmwave.poll(now);
  }
  if (ENABLE_SENSOR_ODOR) {
    g_odor.poll(now);
  }

  g_wifi.poll(now);
  const bool wifi_up = g_wifi.is_connected();
  g_time_sync.poll(wifi_up);

  if (static_cast<uint32_t>(now - g_last_sample_ms) >= TELEMETRY_INTERVAL_MS) {
    g_last_sample_ms = now;
    pawsense::TelemetryRecord rec = build_record(now);
    g_telemetry.enqueue(rec);
  }

  g_telemetry.flush(wifi_up, now);

  // Status LED: slow blink when Wi-Fi up, fast blink when disconnected.
  const uint32_t led_period = wifi_up ? 1000 : 200;
  if (static_cast<uint32_t>(now - g_last_led_ms) >= led_period) {
    g_last_led_ms = now;
    set_led(!g_led_on);
  }

  if (static_cast<uint32_t>(now - g_last_heartbeat_ms) >= HEARTBEAT_INTERVAL_MS) {
    g_last_heartbeat_ms = now;
    print_heartbeat();
  }

  delay(2);
}

#else
#error "Define one of PAWSENSE_MODE_FULL, PAWSENSE_MODE_TEST_IR, PAWSENSE_MODE_TEST_MMWAVE, or PAWSENSE_MODE_TEST_ODOR."
#endif
