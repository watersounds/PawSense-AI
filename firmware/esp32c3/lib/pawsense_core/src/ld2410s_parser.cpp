#include "pawsense_core/ld2410s_parser.h"

#include <cmath>
#include <deque>

namespace pawsense {

namespace {

constexpr uint8_t kMinHeader = 0x6E;
constexpr uint8_t kMinTail = 0x62;
constexpr uint8_t kStdHeader[4] = {0xF4, 0xF3, 0xF2, 0xF1};
constexpr uint8_t kStdTail[4] = {0xF8, 0xF7, 0xF6, 0xF5};
constexpr uint8_t kAckHeader[4] = {0xFD, 0xFC, 0xFB, 0xFA};
constexpr uint8_t kAckTail[4] = {0x04, 0x03, 0x02, 0x01};

uint16_t read_le16(const uint8_t* p) {
  return static_cast<uint16_t>(p[0]) | (static_cast<uint16_t>(p[1]) << 8);
}

uint32_t read_le32(const uint8_t* p) {
  return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) |
         (static_cast<uint32_t>(p[2]) << 16) | (static_cast<uint32_t>(p[3]) << 24);
}

std::vector<uint8_t> build_cmd(uint16_t cmd_word, const std::vector<uint8_t>& value) {
  const uint16_t inner_len = static_cast<uint16_t>(2U + value.size());
  std::vector<uint8_t> frame;
  frame.reserve(4U + 2U + inner_len + 4U);
  frame.insert(frame.end(), std::begin(kAckHeader), std::end(kAckHeader));
  frame.push_back(static_cast<uint8_t>(inner_len & 0xFFU));
  frame.push_back(static_cast<uint8_t>((inner_len >> 8) & 0xFFU));
  frame.push_back(static_cast<uint8_t>(cmd_word & 0xFFU));
  frame.push_back(static_cast<uint8_t>((cmd_word >> 8) & 0xFFU));
  frame.insert(frame.end(), value.begin(), value.end());
  frame.insert(frame.end(), std::begin(kAckTail), std::end(kAckTail));
  return frame;
}

}  // namespace

std::string bytes_to_hex(const uint8_t* data, size_t len) {
  static constexpr char kHex[] = "0123456789ABCDEF";
  if (len == 0) {
    return "";
  }
  std::string out;
  out.reserve(len * 3 - 1);
  for (size_t i = 0; i < len; ++i) {
    if (i > 0) {
      out.push_back(' ');
    }
    out.push_back(kHex[(data[i] >> 4) & 0x0FU]);
    out.push_back(kHex[data[i] & 0x0FU]);
  }
  return out;
}

std::vector<uint8_t> build_enable_config_cmd() {
  return build_cmd(0x00FF, {0x01, 0x00});
}

std::vector<uint8_t> build_end_config_cmd() {
  return build_cmd(0x00FE, {});
}

std::vector<uint8_t> build_read_firmware_version_cmd() {
  return build_cmd(0x0000, {});
}

std::vector<uint8_t> build_set_output_mode_cmd(bool standard_mode) {
  return build_cmd(0x007A, {0x00, 0x00, static_cast<uint8_t>(standard_mode ? 0x01 : 0x00), 0x00, 0x00, 0x00});
}

std::vector<uint8_t> build_read_general_params_cmd() {
  // 0x05=max gate, 0x0A=min gate, 0x06=unoccupied delay,
  // 0x02=status freq, 0x0C=dist freq, 0x0B=response speed
  return build_cmd(0x0071, {
                               0x05, 0x00,
                               0x0A, 0x00,
                               0x06, 0x00,
                               0x02, 0x00,
                               0x0C, 0x00,
                               0x0B, 0x00,
                           });
}

std::vector<uint8_t> build_read_thresholds_cmd(bool hold_thresholds) {
  const uint16_t cmd_word = hold_thresholds ? 0x0077 : 0x0073;
  std::vector<uint8_t> value;
  value.reserve(32);
  for (uint8_t gate = 0; gate < 16; ++gate) {
    value.push_back(gate);
    value.push_back(0x00);
  }
  return build_cmd(cmd_word, value);
}

Ld2410sParser::Ld2410sParser() {
  buf_.reserve(140);
}

void Ld2410sParser::reset() {
  state_ = State::IDLE;
  buf_.clear();
  expected_len_ = 0;
  sub_index_ = 0;
  last_report_ = Ld2410sFrame{};
  last_ack_ = Ld2410sAckFrame{};
  frame_count_ = 0;
  ack_count_ = 0;
  parse_errors_ = 0;
}

void Ld2410sParser::start_replay(const uint8_t* data, size_t len, std::vector<uint8_t>& replay_out) {
  replay_out.assign(data, data + len);
  state_ = State::IDLE;
  buf_.clear();
  expected_len_ = 0;
  sub_index_ = 0;
}

Ld2410sParser::ParseResult Ld2410sParser::feed(uint8_t byte) {
  std::deque<uint8_t> queue;
  queue.push_back(byte);

  ParseResult result = ParseResult::NONE;
  std::vector<uint8_t> replay;
  while (!queue.empty()) {
    const uint8_t cur = queue.front();
    queue.pop_front();
    replay.clear();
    const ParseResult step_res = step_byte(cur, replay);
    if (step_res != ParseResult::NONE) {
      result = step_res;
    }
    if (!replay.empty()) {
      for (auto it = replay.rbegin(); it != replay.rend(); ++it) {
        queue.push_front(*it);
      }
    }
  }
  return result;
}

Ld2410sParser::ParseResult Ld2410sParser::step_byte(uint8_t byte, std::vector<uint8_t>& replay_out) {
  switch (state_) {
    case State::IDLE:
      if (byte == kMinHeader) {
        buf_.assign(1, byte);
        state_ = State::MIN_PAYLOAD;
      } else if (byte == kStdHeader[0]) {
        buf_.assign(1, byte);
        state_ = State::HDR_STD;
        sub_index_ = 1;
      } else if (byte == kAckHeader[0]) {
        buf_.assign(1, byte);
        state_ = State::HDR_ACK;
        sub_index_ = 1;
      }
      return ParseResult::NONE;

    case State::MIN_PAYLOAD:
      buf_.push_back(byte);
      if (buf_.size() < 5) {
        return ParseResult::NONE;
      }
      if (buf_[4] == kMinTail) {
        Ld2410sFrame frame;
        frame.valid = true;
        frame.mode = Ld2410sReportMode::MINIMAL;
        frame.target_status = buf_[1];
        frame.presence = (frame.target_status == 0x02 || frame.target_status == 0x03);
        frame.distance_cm = read_le16(&buf_[2]);
        frame.has_gate_energies = false;
        frame.raw_frame_hex = bytes_to_hex(buf_.data(), buf_.size());
        last_report_ = frame;
        frame_count_++;
        state_ = State::IDLE;
        buf_.clear();
        return ParseResult::REPORT_FRAME;
      }
      parse_errors_++;
      start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
      return ParseResult::NONE;

    case State::HDR_STD:
      buf_.push_back(byte);
      if (byte != kStdHeader[sub_index_]) {
        parse_errors_++;
        start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
        return ParseResult::NONE;
      }
      sub_index_++;
      if (sub_index_ == 4) {
        state_ = State::LEN_STD;
        sub_index_ = 0;
      }
      return ParseResult::NONE;

    case State::HDR_ACK:
      buf_.push_back(byte);
      if (byte != kAckHeader[sub_index_]) {
        parse_errors_++;
        start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
        return ParseResult::NONE;
      }
      sub_index_++;
      if (sub_index_ == 4) {
        state_ = State::LEN_ACK;
        sub_index_ = 0;
      }
      return ParseResult::NONE;

    case State::LEN_STD:
      buf_.push_back(byte);
      if (buf_.size() < 6) {
        return ParseResult::NONE;
      }
      expected_len_ = read_le16(&buf_[4]);
      if (expected_len_ < 1 || expected_len_ > kMaxFramePayload) {
        parse_errors_++;
        start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
        return ParseResult::NONE;
      }
      state_ = State::PAYLOAD_STD;
      return ParseResult::NONE;

    case State::LEN_ACK:
      buf_.push_back(byte);
      if (buf_.size() < 6) {
        return ParseResult::NONE;
      }
      expected_len_ = read_le16(&buf_[4]);
      if (expected_len_ < 2 || expected_len_ > kMaxFramePayload) {
        parse_errors_++;
        start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
        return ParseResult::NONE;
      }
      state_ = State::PAYLOAD_ACK;
      return ParseResult::NONE;

    case State::PAYLOAD_STD:
      // Length-driven: never inspect payload bytes for frame headers.
      buf_.push_back(byte);
      if (buf_.size() == static_cast<size_t>(6U + expected_len_)) {
        state_ = State::TAIL_STD;
        sub_index_ = 0;
      }
      return ParseResult::NONE;

    case State::PAYLOAD_ACK:
      buf_.push_back(byte);
      if (buf_.size() == static_cast<size_t>(6U + expected_len_)) {
        state_ = State::TAIL_ACK;
        sub_index_ = 0;
      }
      return ParseResult::NONE;

    case State::TAIL_STD:
      buf_.push_back(byte);
      if (byte != kStdTail[sub_index_]) {
        parse_errors_++;
        start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
        return ParseResult::NONE;
      }
      sub_index_++;
      if (sub_index_ == 4) {
        const ParseResult res = decode_std_frame();
        state_ = State::IDLE;
        buf_.clear();
        expected_len_ = 0;
        sub_index_ = 0;
        return res;
      }
      return ParseResult::NONE;

    case State::TAIL_ACK:
      buf_.push_back(byte);
      if (byte != kAckTail[sub_index_]) {
        parse_errors_++;
        start_replay(buf_.data() + 1, buf_.size() - 1, replay_out);
        return ParseResult::NONE;
      }
      sub_index_++;
      if (sub_index_ == 4) {
        const ParseResult res = decode_ack_frame();
        state_ = State::IDLE;
        buf_.clear();
        expected_len_ = 0;
        sub_index_ = 0;
        return res;
      }
      return ParseResult::NONE;
  }
  return ParseResult::NONE;
}

Ld2410sParser::ParseResult Ld2410sParser::decode_std_frame() {
  const uint8_t* payload = buf_.data() + 6;
  const uint8_t data_type = payload[0];

  if (data_type == 0x01 && expected_len_ == 70) {
    Ld2410sFrame frame;
    frame.valid = true;
    frame.mode = Ld2410sReportMode::STANDARD;
    frame.target_status = payload[1];
    frame.presence = (frame.target_status == 0x02 || frame.target_status == 0x03);
    frame.distance_cm = read_le16(&payload[2]);
    frame.has_gate_energies = true;
    for (size_t gate = 0; gate < 16; ++gate) {
      const uint32_t raw = read_le32(&payload[6 + gate * 4]);
      frame.gate_raw_power[gate] = raw;
      frame.gate_energies_db[gate] =
          raw > 0 ? 10.0f * std::log10(static_cast<float>(raw)) : 0.0f;
    }
    frame.raw_frame_hex = bytes_to_hex(buf_.data(), buf_.size());
    last_report_ = frame;
    frame_count_++;
    return ParseResult::REPORT_FRAME;
  }

  // Auto-threshold progress frame (type 0x03): validly framed, ignore for target report.
  if (data_type == 0x03 && expected_len_ == 3) {
    return ParseResult::NONE;
  }

  parse_errors_++;
  return ParseResult::NONE;
}

Ld2410sParser::ParseResult Ld2410sParser::decode_ack_frame() {
  const uint8_t* payload = buf_.data() + 6;
  Ld2410sAckFrame ack;
  ack.valid = true;
  ack.command_word = read_le16(payload);
  if (expected_len_ > 2) {
    ack.payload.assign(payload + 2, payload + expected_len_);
  }
  ack.raw_frame_hex = bytes_to_hex(buf_.data(), buf_.size());
  last_ack_ = ack;
  ack_count_++;
  return ParseResult::ACK_FRAME;
}

}  // namespace pawsense
