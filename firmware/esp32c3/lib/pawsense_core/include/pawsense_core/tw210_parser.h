#pragma once

#include <array>
#include <cstdint>
#include <string>

namespace pawsense {

enum class Tw210Mode : uint8_t {
  UNKNOWN = 0,
  ACTIVE_UPLOAD = 1,
  QUERY_RESPONSE = 2,
};

struct Tw210Frame {
  bool valid = false;
  Tw210Mode mode = Tw210Mode::UNKNOWN;
  uint16_t level = 0;          // Relative odor level (1-500 spec), NEVER ppm
  bool in_spec_range = false;  // True when 1 <= level <= 500
  std::string raw_frame_hex;
};

// Computes TW210-D150 checksum: (~(Byte1 + Byte2 + ... + Byte7)) + 1.
uint8_t compute_tw210_checksum(const uint8_t frame[9]);

// Builds TW210-D150 query command: FF 01 86 00 00 00 00 00 79.
std::array<uint8_t, 9> build_tw210_query_cmd();

// Sliding 9-byte frame parser for TW210-D150 active-upload (0xFF 0x3A)
// and query-response (0xFF 0x86) frames at 9600 bps 8N1.
class Tw210Parser {
 public:
  Tw210Parser() = default;

  // Returns true when a checksum-verified 9-byte frame is completed.
  bool feed(uint8_t byte);

  const Tw210Frame& last_frame() const { return last_frame_; }
  uint32_t frame_count() const { return frame_count_; }
  uint32_t checksum_errors() const { return checksum_errors_; }
  void reset();

 private:
  void resync_from(size_t start_idx);

  std::array<uint8_t, 9> buf_{};
  size_t len_ = 0;
  Tw210Frame last_frame_;
  uint32_t frame_count_ = 0;
  uint32_t checksum_errors_ = 0;
};

}  // namespace pawsense
