#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>

#include "pawsense_core/ld2410s_parser.h"
#include "pawsense_core/runtime_config.h"
#include "pawsense_core/sensor_ir_logic.h"
#include "pawsense_core/telemetry_buffer.h"
#include "pawsense_core/tw210_parser.h"

namespace {

int g_failures = 0;

void check(bool cond, const char* msg) {
  if (!cond) {
    std::cerr << "[FAIL] " << msg << "\n";
    g_failures++;
  }
}

bool near(float a, float b, float eps = 0.05f) {
  return std::fabs(a - b) <= eps;
}

std::vector<uint8_t> tutorial_standard_frame() {
  // Real 80-byte frame from HLK-LD2410S tutorial V1.0 page 13.
  // Note gate 3 contains 0xF4 (F4 01 00 00), which breaks the vendor Serial.c demo.
  return {
      0xF4, 0xF3, 0xF2, 0xF1, 0x46, 0x00, 0x01, 0x02, 0x69, 0x00, 0x46, 0x00,
      0xBC, 0x1B, 0x00, 0x00,  // gate 0: 7100 -> 38.51 dB
      0x66, 0x3B, 0x00, 0x00,  // gate 1
      0x0E, 0x0D, 0x00, 0x00,  // gate 2
      0xF4, 0x01, 0x00, 0x00,  // gate 3: contains 0xF4!
      0x9C, 0x01, 0x00, 0x00,  // gate 4
      0x64, 0x00, 0x00, 0x00,  // gate 5
      0x64, 0x00, 0x00, 0x00,  // gate 6
      0xDF, 0x00, 0x00, 0x00,  // gate 7
      0x3C, 0x01, 0x00, 0x00,  // gate 8
      0x5C, 0x03, 0x00, 0x00,  // gate 9
      0x9C, 0x01, 0x00, 0x00,  // gate 10
      0xD8, 0x02, 0x00, 0x00,  // gate 11
      0x90, 0x01, 0x00, 0x00,  // gate 12
      0x3C, 0x01, 0x00, 0x00,  // gate 13
      0x58, 0x02, 0x00, 0x00,  // gate 14
      0x84, 0x03, 0x00, 0x00,  // gate 15
      0xF8, 0xF7, 0xF6, 0xF5,
  };
}

void test_ir_logic() {
  // Active-LOW mode check
  pawsense::IrLogic ir_low(0, 50);
  check(ir_low.update(1, 100), "ir_low init returns true");
  check(!ir_low.snapshot().triggered, "ir_low idle at raw=1");
  check(ir_low.snapshot().state == 0, "ir_low state=0 when idle");
  check(ir_low.snapshot().trigger_count == 0, "ir_low count=0 at init");

  // Glitch shorter than 50ms must be rejected
  check(!ir_low.update(0, 110), "ir_low rejects glitch start");
  check(!ir_low.update(0, 149), "ir_low rejects glitch at 39ms");
  check(!ir_low.update(1, 150), "ir_low glitch cleared back to idle");
  check(!ir_low.snapshot().triggered, "ir_low still idle after glitch");

  // Sustained active-LOW transition triggers after >= 50ms
  check(!ir_low.update(0, 200), "ir_low transition start");
  check(ir_low.update(0, 250), "ir_low triggers at 50ms");
  check(ir_low.snapshot().triggered, "ir_low triggered=true");
  check(ir_low.snapshot().state == 1, "ir_low state=1 when triggered");
  check(ir_low.snapshot().trigger_count == 1, "ir_low trigger_count=1");

  // Release after debounce
  check(!ir_low.update(1, 300), "ir_low release start");
  check(ir_low.update(1, 360), "ir_low releases at 60ms");
  check(!ir_low.snapshot().triggered, "ir_low back to idle");
  check(ir_low.snapshot().trigger_count == 1, "ir_low count unchanged on release");

  // Active-HIGH mode (bench-verified JH-2009 M01 default)
  pawsense::IrLogic ir_high;
  check(ir_high.snapshot().active_level == 1, "ir default active_level=1");
  check(ir_high.update(0, 0), "ir_high init");
  check(!ir_high.snapshot().triggered, "ir_high idle at raw=0");
  check(!ir_high.update(1, 10), "ir_high debounce start");
  check(!ir_high.update(1, 59), "ir_high holds debounce before 50ms");
  check(ir_high.update(1, 60), "ir_high triggers at 50ms");
  check(ir_high.snapshot().triggered && ir_high.snapshot().trigger_count == 1, "ir_high triggered");
}

void test_ld2410s_parser_and_commands() {
  pawsense::Ld2410sParser parser;

  // Tutorial minimal frame: target present @ 35 cm
  const std::vector<uint8_t> min_present = {0x6E, 0x02, 0x23, 0x00, 0x62};
  pawsense::Ld2410sParser::ParseResult res = pawsense::Ld2410sParser::ParseResult::NONE;
  for (uint8_t b : min_present) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME, "min_present parsed");
  check(parser.last_report().mode == pawsense::Ld2410sReportMode::MINIMAL, "min_present mode");
  check(parser.last_report().presence, "min_present presence");
  check(parser.last_report().distance_cm == 35, "min_present dist=35");
  check(parser.last_report().raw_frame_hex == "6E 02 23 00 62", "min_present raw hex");

  // Tutorial minimal frame: no target
  const std::vector<uint8_t> min_empty = {0x6E, 0x00, 0x00, 0x00, 0x62};
  for (uint8_t b : min_empty) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME, "min_empty parsed");
  check(!parser.last_report().presence, "min_empty no presence");
  check(parser.last_report().distance_cm == 0, "min_empty dist=0");

  // Vendor bug regression: 0x6E inside minimal frame distance payload
  const std::vector<uint8_t> min_0x6e = {0x6E, 0x02, 0x6E, 0x00, 0x62};
  for (uint8_t b : min_0x6e) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME, "min_0x6e parsed");
  check(parser.last_report().presence && parser.last_report().distance_cm == 0x006E, "min_0x6e dist=110");

  // Stray 0x6E right before a valid minimal frame recovers via replay
  const std::vector<uint8_t> stray_then_min = {0x6E, 0x6E, 0x03, 0x2C, 0x01, 0x62};
  for (uint8_t b : stray_then_min) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME, "stray_then_min recovered");
  check(parser.last_report().target_status == 0x03 && parser.last_report().distance_cm == 300,
        "stray_then_min dist=300");

  // Real 80-byte tutorial standard frame (contains 0xF4 in gate 3)
  const auto std_frame = tutorial_standard_frame();
  for (uint8_t b : std_frame) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME, "std_frame parsed");
  check(parser.last_report().mode == pawsense::Ld2410sReportMode::STANDARD, "std_frame mode");
  check(parser.last_report().presence && parser.last_report().distance_cm == 105, "std_frame dist=105");
  check(parser.last_report().has_gate_energies, "std_frame has energies");
  check(parser.last_report().gate_raw_power[0] == 7100, "std_frame gate0 raw=7100");
  check(near(parser.last_report().gate_energies_db[0], 38.51f), "std_frame gate0 dB~38.5");
  check(parser.last_report().gate_raw_power[3] == 0x01F4, "std_frame gate3 raw=0x1F4");

  // Synthetic standard frame containing 0x6E, 0xF4, 0xFD, and 0 (zero-power guard)
  std::vector<uint8_t> tricky = tutorial_standard_frame();
  tricky[12] = 0x00;
  tricky[13] = 0x00;
  tricky[14] = 0x00;
  tricky[15] = 0x00;  // gate 0 = 0
  tricky[16] = 0x6E;
  tricky[17] = 0xF4;
  tricky[18] = 0xFD;
  tricky[19] = 0x00;  // gate 1 has header bytes
  for (uint8_t b : tricky) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME, "tricky std_frame parsed");
  check(parser.last_report().gate_energies_db[0] == 0.0f, "zero-power guard == 0.0 dB");
  check(parser.last_report().gate_raw_power[1] == 0x00FDF46EU, "gate1 header bytes preserved");

  // ACK frame parsing (firmware version ACK)
  const std::vector<uint8_t> ack = {
      0xFD, 0xFC, 0xFB, 0xFA, 0x08, 0x00, 0x00, 0x01,
      0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x04, 0x03, 0x02, 0x01};
  for (uint8_t b : ack) {
    res = parser.feed(b);
  }
  check(res == pawsense::Ld2410sParser::ParseResult::ACK_FRAME, "ack frame parsed");
  check(parser.last_ack().command_word == 0x0100, "ack cmd word 0x0100");
  check(parser.last_ack().payload.size() == 6, "ack payload len 6");

  // Exact byte verification of command builders
  check(pawsense::build_enable_config_cmd() ==
            std::vector<uint8_t>({0xFD, 0xFC, 0xFB, 0xFA, 0x04, 0x00, 0xFF, 0x00, 0x01, 0x00, 0x04, 0x03, 0x02, 0x01}),
        "build_enable_config_cmd bytes");
  check(pawsense::build_end_config_cmd() ==
            std::vector<uint8_t>({0xFD, 0xFC, 0xFB, 0xFA, 0x02, 0x00, 0xFE, 0x00, 0x04, 0x03, 0x02, 0x01}),
        "build_end_config_cmd bytes");
  check(pawsense::build_read_firmware_version_cmd() ==
            std::vector<uint8_t>({0xFD, 0xFC, 0xFB, 0xFA, 0x02, 0x00, 0x00, 0x00, 0x04, 0x03, 0x02, 0x01}),
        "build_read_firmware_version_cmd bytes");
  check(pawsense::build_set_output_mode_cmd(true) ==
            std::vector<uint8_t>({0xFD, 0xFC, 0xFB, 0xFA, 0x08, 0x00, 0x7A, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x04, 0x03, 0x02, 0x01}),
        "build_set_output_mode_cmd(true)");
  check(pawsense::build_set_output_mode_cmd(false) ==
            std::vector<uint8_t>({0xFD, 0xFC, 0xFB, 0xFA, 0x08, 0x00, 0x7A, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04, 0x03, 0x02, 0x01}),
        "build_set_output_mode_cmd(false)");
  check(pawsense::build_read_general_params_cmd() ==
            std::vector<uint8_t>({0xFD, 0xFC, 0xFB, 0xFA, 0x0E, 0x00, 0x71, 0x00,
                                  0x05, 0x00, 0x0A, 0x00, 0x06, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x0B, 0x00,
                                  0x04, 0x03, 0x02, 0x01}),
        "build_read_general_params_cmd");
  const auto trig_cmd = pawsense::build_read_thresholds_cmd(false);
  const auto hold_cmd = pawsense::build_read_thresholds_cmd(true);
  check(trig_cmd.size() == 44 && trig_cmd[4] == 0x22 && trig_cmd[6] == 0x73 && trig_cmd[43] == 0x01,
        "build_read_thresholds_cmd(false)");
  check(hold_cmd.size() == 44 && hold_cmd[4] == 0x22 && hold_cmd[6] == 0x77 && hold_cmd[43] == 0x01,
        "build_read_thresholds_cmd(true)");
}

void test_tw210_parser() {
  const auto qcmd = pawsense::build_tw210_query_cmd();
  const std::array<uint8_t, 9> expected_q = {0xFF, 0x01, 0x86, 0x00, 0x00, 0x00, 0x00, 0x00, 0x79};
  check(qcmd == expected_q, "tw210 query cmd exact bytes");

  pawsense::Tw210Parser parser;

  // Datasheet active-upload example: 120
  const uint8_t active_120[9] = {0xFF, 0x3A, 0x00, 0x00, 0x00, 0x78, 0x00, 0x00, 0x4E};
  bool got = false;
  for (uint8_t b : active_120) got = parser.feed(b);
  check(got, "tw210 active_120 parsed");
  check(parser.last_frame().mode == pawsense::Tw210Mode::ACTIVE_UPLOAD, "tw210 mode active");
  check(parser.last_frame().level == 120 && parser.last_frame().in_spec_range, "tw210 level=120");
  check(parser.last_frame().raw_frame_hex == "FF 3A 00 00 00 78 00 00 4E", "tw210 hex");

  // Datasheet query-response example: 120
  const uint8_t query_120[9] = {0xFF, 0x86, 0x00, 0x78, 0x00, 0x00, 0x00, 0x00, 0x02};
  for (uint8_t b : query_120) got = parser.feed(b);
  check(got, "tw210 query_120 parsed");
  check(parser.last_frame().mode == pawsense::Tw210Mode::QUERY_RESPONSE, "tw210 mode query");
  check(parser.last_frame().level == 120, "tw210 query level=120");

  // Multi-byte level 350 (0x015E)
  uint8_t active_350[9] = {0xFF, 0x3A, 0x00, 0x00, 0x01, 0x5E, 0x00, 0x00, 0x00};
  active_350[8] = pawsense::compute_tw210_checksum(active_350);
  for (uint8_t b : active_350) got = parser.feed(b);
  check(got && parser.last_frame().level == 350 && parser.last_frame().in_spec_range, "tw210 level=350");

  // Out-of-range level 600 (0x0258)
  uint8_t active_600[9] = {0xFF, 0x3A, 0x00, 0x00, 0x02, 0x58, 0x00, 0x00, 0x00};
  active_600[8] = pawsense::compute_tw210_checksum(active_600);
  for (uint8_t b : active_600) got = parser.feed(b);
  check(got && parser.last_frame().level == 600 && !parser.last_frame().in_spec_range, "tw210 out of spec");

  // Bad checksum followed by valid frame embedded with 0xFF noise -> resync succeeds
  const uint8_t bad_then_good[] = {
      0xFF, 0x3A, 0x00, 0xFF, 0x3A, 0x00, 0x00, 0x00, 0x00,
      0xFF, 0x3A, 0x00, 0x00, 0x00, 0x78, 0x00, 0x00, 0x4E,
  };
  bool any_good = false;
  for (uint8_t b : bad_then_good) {
    if (parser.feed(b)) any_good = true;
  }
  check(parser.checksum_errors() >= 1, "tw210 counted checksum error");
  check(any_good && parser.last_frame().level == 120, "tw210 resynced after bad checksum");
}

void test_ring_buffer_and_json() {
  pawsense::TelemetryRingBuffer buf(3);
  for (uint32_t seq = 1; seq <= 5; ++seq) {
    pawsense::TelemetryRecord r;
    r.seq = seq;
    const bool ok = buf.push(r);
    check(seq <= 3 ? ok : !ok, "ring buffer eviction return value");
  }
  check(buf.size() == 3, "ring buffer size capped at 3");
  check(buf.dropped_count() == 2, "ring buffer dropped_count == 2");

  pawsense::TelemetryRecord out;
  check(buf.pop(out) && out.seq == 3, "ring buffer FIFO oldest surviving seq=3");
  check(buf.pop(out) && out.seq == 4, "ring buffer FIFO seq=4");
  check(buf.pop(out) && out.seq == 5, "ring buffer FIFO seq=5");
  check(!buf.pop(out), "ring buffer empty after drain");

  buf.clear();
  check(buf.empty() && buf.dropped_count() == 0, "ring buffer cleared");

  // JSON escaping check
  pawsense::TelemetryRecord rec;
  rec.device_id = "esp32\"test\\01";
  rec.firmware_version = "0.1.0";
  rec.ntp_synced = false;
  rec.timestamp_utc = "";
  const std::string json = pawsense::serialize_telemetry_json(rec);
  check(json.find("\"esp32\\\"test\\\\01\"") != std::string::npos, "json string escaping");
  check(json.find("\"timestamp_utc\":null") != std::string::npos, "json unsynced timestamp null");
  check(json.find("\"unit\":\"relative_level_1_500\"") != std::string::npos, "json odor unit");
  check(json.find("ppm") == std::string::npos, "json never mentions ppm");
}

void test_runtime_config_and_cli() {
  pawsense::RuntimeConfig cfg;
  check(!cfg.has_wifi_credentials(), "default cfg has no wifi ssid");
  check(cfg.device_id == "esp32c3_01", "default device_id");

  // Valid updates (preserving spaces inside ssid and pass)
  auto r = pawsense::apply_cli_command(cfg, "set ssid My Home WiFi");
  check(r.action == pawsense::CliAction::UPDATED && cfg.wifi_ssid == "My Home WiFi", "set ssid preserves spaces");
  r = pawsense::apply_cli_command(cfg, "set pass s3cr3t pass");
  check(r.action == pawsense::CliAction::UPDATED && cfg.wifi_password == "s3cr3t pass", "set pass preserves spaces");
  r = pawsense::apply_cli_command(cfg, "set url http://192.168.1.50:8088/api/v1/telemetry");
  check(r.action == pawsense::CliAction::UPDATED && cfg.cam_url == "http://192.168.1.50:8088/api/v1/telemetry", "set url");
  r = pawsense::apply_cli_command(cfg, "set token tok-123");
  check(r.action == pawsense::CliAction::UPDATED && cfg.api_token == "tok-123", "set token");
  r = pawsense::apply_cli_command(cfg, "set device_id esp32c3_cat");
  check(r.action == pawsense::CliAction::UPDATED && cfg.device_id == "esp32c3_cat", "set device_id");
  r = pawsense::apply_cli_command(cfg, "set ntp1 time.cloudflare.com");
  check(r.action == pawsense::CliAction::UPDATED && cfg.ntp_server_1 == "time.cloudflare.com", "set ntp1");
  r = pawsense::apply_cli_command(cfg, "set ntp2 pool.ntp.org");
  check(r.action == pawsense::CliAction::UPDATED && cfg.ntp_server_2 == "pool.ntp.org", "set ntp2");

  // Masked summary must never leak secrets
  const std::string summary = cfg.format_masked_summary(true);
  check(summary.find("source: NVS") != std::string::npos, "summary shows NVS source");
  check(summary.find("My Home WiFi") != std::string::npos, "summary shows ssid");
  check(summary.find("***") != std::string::npos, "summary masks secrets");
  check(summary.find("s3cr3t pass") == std::string::npos, "summary hides wifi_password");
  check(summary.find("tok-123") == std::string::npos, "summary hides api_token");

  // Echo masking
  const std::string echo_pass = pawsense::mask_cli_echo("set pass secret123");
  check(echo_pass.find("secret123") == std::string::npos && echo_pass.find("***") != std::string::npos, "mask_cli_echo pass");
  const std::string echo_tok = pawsense::mask_cli_echo("set token abc");
  check(echo_tok.find("abc") == std::string::npos && echo_tok.find("***") != std::string::npos, "mask_cli_echo token");
  check(pawsense::mask_cli_echo("set ssid MyNet") == "set ssid MyNet", "mask_cli_echo keeps ssid");

  // Validation rejections
  check(pawsense::apply_cli_command(cfg, "set url ftp://192.168.1.1/x").action == pawsense::CliAction::ERROR, "reject non-http url");
  check(pawsense::apply_cli_command(cfg, "set ssid " + std::string(33, 'a')).action == pawsense::CliAction::ERROR, "reject oversized ssid");
  check(pawsense::apply_cli_command(cfg, "set ssid").action == pawsense::CliAction::ERROR, "reject empty ssid");
  check(pawsense::apply_cli_command(cfg, "set device_id bad id").action == pawsense::CliAction::ERROR, "reject whitespace device_id");
  check(pawsense::apply_cli_command(cfg, "foobar").action == pawsense::CliAction::ERROR, "reject unknown command");

  // Unset
  check(pawsense::apply_cli_command(cfg, "unset token").action == pawsense::CliAction::UPDATED && cfg.api_token.empty(), "unset token");
  check(pawsense::apply_cli_command(cfg, "unset pass").action == pawsense::CliAction::UPDATED && cfg.wifi_password.empty(), "unset pass");

  // Actions
  check(pawsense::apply_cli_command(cfg, "save").action == pawsense::CliAction::SAVE, "action save");
  check(pawsense::apply_cli_command(cfg, "clear").action == pawsense::CliAction::CLEAR, "action clear");
  check(pawsense::apply_cli_command(cfg, "reboot").action == pawsense::CliAction::REBOOT, "action reboot");
  check(pawsense::apply_cli_command(cfg, "status").action == pawsense::CliAction::STATUS, "action status");
  check(pawsense::apply_cli_command(cfg, "show").action == pawsense::CliAction::SHOW, "action show");
  check(pawsense::apply_cli_command(cfg, "help").action == pawsense::CliAction::HELP, "action help");
  check(pawsense::apply_cli_command(cfg, "?").action == pawsense::CliAction::HELP, "action ?");

  // SerialLineBuffer: CRLF dedup, CR, LF, backspace, overflow recovery
  pawsense::SerialLineBuffer lbuf;
  std::string line;
  for (char c : std::string("show\r\n")) {
    const auto st = lbuf.feed(c, line);
    if (c == '\r') {
      check(st == pawsense::SerialLineBuffer::FeedStatus::LINE_READY && line == "show", "lbuf CR triggers show");
    } else if (c == '\n') {
      check(st == pawsense::SerialLineBuffer::FeedStatus::COLLECTING, "lbuf LF after CR ignored");
    }
  }
  for (char c : std::string("abx\b\x7F" "c\n")) {
    const auto st = lbuf.feed(c, line);
    if (c == '\n') {
      check(st == pawsense::SerialLineBuffer::FeedStatus::LINE_READY && line == "ac", "lbuf backspace edits");
    }
  }
  bool saw_overflow = false;
  for (size_t i = 0; i < pawsense::SerialLineBuffer::kMaxLength + 10; ++i) {
    if (lbuf.feed('z', line) == pawsense::SerialLineBuffer::FeedStatus::OVERFLOW_ERROR) {
      saw_overflow = true;
    }
  }
  check(!saw_overflow, "lbuf waits for newline on overflow");
  check(lbuf.feed('\n', line) == pawsense::SerialLineBuffer::FeedStatus::OVERFLOW_ERROR, "lbuf emits overflow on newline");
  for (char c : std::string("ok\r")) {
    const auto st = lbuf.feed(c, line);
    if (c == '\r') {
      check(st == pawsense::SerialLineBuffer::FeedStatus::LINE_READY && line == "ok", "lbuf recovers after overflow");
    }
  }
}

void dump_sample_json() {
  // Sample 1: NTP-synced minimal mmWave, triggered IR Active-HIGH, odor active upload
  pawsense::TelemetryRecord r1;
  r1.device_id = "esp32c3_01";
  r1.firmware_version = "0.1.2-phase1";
  r1.seq = 1;
  r1.ntp_synced = true;
  r1.timestamp_utc = "2026-12-28T01:30:00.123Z";
  r1.uptime_ms = 12345;
  r1.wifi_connected = true;
  r1.rssi_dbm = -58;
  r1.buffered_count = 1;
  r1.dropped_count = 0;
  r1.send_failures = 0;
  r1.ir_enabled = true;
  r1.ir_ok = true;
  r1.ir_last_update_ms = 12340;
  r1.ir.initialized = true;
  r1.ir.active_level = 1;
  r1.ir.raw_level = 1;
  r1.ir.state = 1;
  r1.ir.triggered = true;
  r1.ir.trigger_count = 2;

  pawsense::Ld2410sParser mmw_parser;
  for (uint8_t b : std::vector<uint8_t>{0x6E, 0x02, 0x23, 0x00, 0x62}) mmw_parser.feed(b);
  r1.mmwave_enabled = true;
  r1.mmwave_ok = true;
  r1.mmwave_stale = false;
  r1.mmwave_frame_count = mmw_parser.frame_count();
  r1.mmwave_last_frame_ms = 12300;
  r1.mmwave_ot2_level = 1;
  r1.mmwave = mmw_parser.last_report();

  pawsense::Tw210Parser odor_parser;
  for (uint8_t b : std::vector<uint8_t>{0xFF, 0x3A, 0x00, 0x00, 0x00, 0x78, 0x00, 0x00, 0x4E}) odor_parser.feed(b);
  r1.odor_enabled = true;
  r1.odor_ok = true;
  r1.odor_stale = false;
  r1.odor_frame_count = odor_parser.frame_count();
  r1.odor_last_frame_ms = 12000;
  r1.odor_warmup_elapsed_s = 12;
  r1.odor = odor_parser.last_frame();

  // Sample 2: Unsynced, standard mmWave with 16 gate energies
  pawsense::TelemetryRecord r2 = r1;
  r2.seq = 2;
  r2.ntp_synced = false;
  r2.timestamp_utc = "";
  r2.mmwave_ot2_level = -1;
  pawsense::Ld2410sParser mmw_std;
  for (uint8_t b : tutorial_standard_frame()) mmw_std.feed(b);
  r2.mmwave = mmw_std.last_report();
  r2.mmwave_frame_count = mmw_std.frame_count();

  std::cout << "[" << pawsense::serialize_telemetry_json(r1) << ","
            << pawsense::serialize_telemetry_json(r2) << "]\n";
}

}  // namespace

int main(int argc, char** argv) {
  if (argc > 1 && std::strcmp(argv[1], "--dump-sample-json") == 0) {
    dump_sample_json();
    return 0;
  }

  test_ir_logic();
  test_ld2410s_parser_and_commands();
  test_tw210_parser();
  test_ring_buffer_and_json();
  test_runtime_config_and_cli();

  if (g_failures > 0) {
    std::cerr << g_failures << " check(s) failed.\n";
    return 1;
  }
  std::cout << "All pawsense_core C++17 tests passed.\n";
  return 0;
}
