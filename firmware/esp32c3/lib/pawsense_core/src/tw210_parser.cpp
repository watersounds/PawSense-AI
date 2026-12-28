#include "pawsense_core/tw210_parser.h"

#include "pawsense_core/ld2410s_parser.h"

namespace pawsense {

uint8_t compute_tw210_checksum(const uint8_t frame[9]) {
  uint8_t sum = 0;
  for (size_t i = 1; i <= 7; ++i) {
    sum = static_cast<uint8_t>(sum + frame[i]);
  }
  return static_cast<uint8_t>(static_cast<uint8_t>(~sum) + 1U);
}

std::array<uint8_t, 9> build_tw210_query_cmd() {
  std::array<uint8_t, 9> cmd = {0xFF, 0x01, 0x86, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
  cmd[8] = compute_tw210_checksum(cmd.data());
  return cmd;
}

void Tw210Parser::reset() {
  buf_.fill(0);
  len_ = 0;
  last_frame_ = Tw210Frame{};
  frame_count_ = 0;
  checksum_errors_ = 0;
}

void Tw210Parser::resync_from(size_t start_idx) {
  for (size_t i = start_idx; i < len_; ++i) {
    if (buf_[i] != 0xFF) {
      continue;
    }
    const bool valid_second = (i + 1 == len_) || (buf_[i + 1] == 0x3A) || (buf_[i + 1] == 0x86);
    if (!valid_second) {
      continue;
    }
    const size_t remaining = len_ - i;
    for (size_t j = 0; j < remaining; ++j) {
      buf_[j] = buf_[i + j];
    }
    len_ = remaining;
    return;
  }
  len_ = 0;
}

bool Tw210Parser::feed(uint8_t byte) {
  if (len_ == 0) {
    if (byte == 0xFF) {
      buf_[0] = byte;
      len_ = 1;
    }
    return false;
  }

  if (len_ == 1) {
    if (byte == 0x3A || byte == 0x86) {
      buf_[1] = byte;
      len_ = 2;
    } else if (byte == 0xFF) {
      buf_[0] = 0xFF;
      len_ = 1;
    } else {
      len_ = 0;
    }
    return false;
  }

  buf_[len_++] = byte;
  if (len_ < 9) {
    return false;
  }

  const uint8_t expected = compute_tw210_checksum(buf_.data());
  if (buf_[8] != expected) {
    checksum_errors_++;
    resync_from(1);
    return false;
  }

  Tw210Frame frame;
  frame.valid = true;
  if (buf_[1] == 0x3A) {
    frame.mode = Tw210Mode::ACTIVE_UPLOAD;
    frame.level = static_cast<uint16_t>((static_cast<uint16_t>(buf_[4]) << 8) | buf_[5]);
  } else {
    frame.mode = Tw210Mode::QUERY_RESPONSE;
    frame.level = static_cast<uint16_t>((static_cast<uint16_t>(buf_[2]) << 8) | buf_[3]);
  }
  frame.in_spec_range = (frame.level >= 1 && frame.level <= 500);
  frame.raw_frame_hex = bytes_to_hex(buf_.data(), buf_.size());

  last_frame_ = frame;
  frame_count_++;
  len_ = 0;
  return true;
}

}  // namespace pawsense
