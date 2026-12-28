#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace pawsense {

enum class Ld2410sReportMode : uint8_t {
  UNKNOWN = 0,
  MINIMAL = 1,
  STANDARD = 2,
};

struct Ld2410sFrame {
  bool valid = false;
  Ld2410sReportMode mode = Ld2410sReportMode::UNKNOWN;
  uint8_t target_status = 0;  // 0/1 = no target, 2/3 = target detected
  bool presence = false;
  uint16_t distance_cm = 0;
  bool has_gate_energies = false;
  std::array<uint32_t, 16> gate_raw_power{};
  std::array<float, 16> gate_energies_db{};
  std::string raw_frame_hex;
};

struct Ld2410sAckFrame {
  bool valid = false;
  uint16_t command_word = 0;
  std::vector<uint8_t> payload;
  std::string raw_frame_hex;
};

// Formats raw bytes as space-separated uppercase hex (e.g. "6E 02 23 00 62").
std::string bytes_to_hex(const uint8_t* data, size_t len);

// HLK-LD2410S protocol V1.00 Little-Endian command frame builders.
std::vector<uint8_t> build_enable_config_cmd();
std::vector<uint8_t> build_end_config_cmd();
std::vector<uint8_t> build_read_firmware_version_cmd();
std::vector<uint8_t> build_set_output_mode_cmd(bool standard_mode);
std::vector<uint8_t> build_read_general_params_cmd();
std::vector<uint8_t> build_read_thresholds_cmd(bool hold_thresholds);

// Strict length-driven byte parser for HLK-LD2410S minimal (5B), standard (80B),
// auto-threshold progress (12B), and command ACK frames.
// Unlike the vendor STM32 Serial.c demo, this never aborts mid-payload when bytes
// happen to equal 0x6E, 0xF4, or 0xFD.
class Ld2410sParser {
 public:
  enum class ParseResult : uint8_t {
    NONE = 0,
    REPORT_FRAME = 1,
    ACK_FRAME = 2,
  };

  Ld2410sParser();

  ParseResult feed(uint8_t byte);

  const Ld2410sFrame& last_report() const { return last_report_; }
  const Ld2410sAckFrame& last_ack() const { return last_ack_; }
  uint32_t frame_count() const { return frame_count_; }
  uint32_t ack_count() const { return ack_count_; }
  uint32_t parse_errors() const { return parse_errors_; }
  void reset();

 private:
  enum class State : uint8_t {
    IDLE = 0,
    MIN_PAYLOAD,
    HDR_STD,
    HDR_ACK,
    LEN_STD,
    LEN_ACK,
    PAYLOAD_STD,
    PAYLOAD_ACK,
    TAIL_STD,
    TAIL_ACK,
  };

  static constexpr uint16_t kMaxFramePayload = 128;

  ParseResult step_byte(uint8_t byte, std::vector<uint8_t>& replay_out);
  void start_replay(const uint8_t* data, size_t len, std::vector<uint8_t>& replay_out);
  ParseResult decode_std_frame();
  ParseResult decode_ack_frame();

  State state_ = State::IDLE;
  std::vector<uint8_t> buf_;
  uint16_t expected_len_ = 0;
  size_t sub_index_ = 0;

  Ld2410sFrame last_report_;
  Ld2410sAckFrame last_ack_;
  uint32_t frame_count_ = 0;
  uint32_t ack_count_ = 0;
  uint32_t parse_errors_ = 0;
};

}  // namespace pawsense
