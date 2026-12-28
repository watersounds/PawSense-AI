#include "sensor_mmwave.h"

SensorMmwave::SensorMmwave(HardwareSerial& serial,
                           int8_t rx_pin,
                           int8_t tx_pin,
                           int8_t ot2_pin,
                           uint32_t baudrate)
    : serial_(serial),
      rx_pin_(rx_pin),
      tx_pin_(tx_pin),
      ot2_pin_(ot2_pin),
      baudrate_(baudrate) {}

void SensorMmwave::begin() {
  serial_.setRxBufferSize(512);
  serial_.begin(baudrate_, SERIAL_8N1, rx_pin_, tx_pin_);
  if (ot2_pin_ >= 0) {
    pinMode(ot2_pin_, INPUT);
  }
  begun_ = true;
}

bool SensorMmwave::poll(uint32_t now_ms) {
  if (!begun_) {
    return false;
  }
  if (ot2_pin_ >= 0) {
    ot2_level_ = (digitalRead(ot2_pin_) == HIGH) ? 1 : 0;
  } else {
    ot2_level_ = -1;
  }

  bool got_report = false;
  while (serial_.available() > 0) {
    const uint8_t b = static_cast<uint8_t>(serial_.read());
    const auto res = parser_.feed(b);
    if (res == pawsense::Ld2410sParser::ParseResult::REPORT_FRAME) {
      last_frame_ms_ = now_ms;
      got_report = true;
    } else if (res == pawsense::Ld2410sParser::ParseResult::ACK_FRAME) {
      ack_updated_ = true;
    }
  }
  return got_report;
}

void SensorMmwave::send_command(const std::vector<uint8_t>& frame) {
  if (!begun_ || frame.empty()) {
    return;
  }
  serial_.write(frame.data(), frame.size());
  serial_.flush();
}

void SensorMmwave::send_config_sequence(const std::vector<uint8_t>& cmd_frame) {
  if (!begun_) {
    return;
  }
  auto wait_and_poll = [this](uint32_t duration_ms) {
    const uint32_t start = millis();
    while (static_cast<uint32_t>(millis() - start) < duration_ms) {
      poll(millis());
      delay(2);
    }
  };

  send_command(pawsense::build_enable_config_cmd());
  wait_and_poll(120);
  send_command(cmd_frame);
  wait_and_poll(150);
  send_command(pawsense::build_end_config_cmd());
  wait_and_poll(120);
}

void SensorMmwave::query_firmware_version() {
  send_config_sequence(pawsense::build_read_firmware_version_cmd());
}

void SensorMmwave::read_general_params() {
  send_config_sequence(pawsense::build_read_general_params_cmd());
}

void SensorMmwave::read_thresholds(bool hold_thresholds) {
  send_config_sequence(pawsense::build_read_thresholds_cmd(hold_thresholds));
}

void SensorMmwave::set_output_mode(bool standard_mode) {
  send_config_sequence(pawsense::build_set_output_mode_cmd(standard_mode));
}

bool SensorMmwave::is_stale(uint32_t now_ms, uint32_t stale_threshold_ms) const {
  if (parser_.frame_count() == 0) {
    return true;
  }
  return static_cast<uint32_t>(now_ms - last_frame_ms_) > stale_threshold_ms;
}

bool SensorMmwave::is_ok(uint32_t now_ms, uint32_t stale_threshold_ms) const {
  return begun_ && !is_stale(now_ms, stale_threshold_ms);
}
