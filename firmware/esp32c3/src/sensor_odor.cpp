#include "sensor_odor.h"

SensorOdor::SensorOdor(HardwareSerial& serial, int8_t rx_pin, int8_t tx_pin, uint32_t baudrate)
    : serial_(serial), rx_pin_(rx_pin), tx_pin_(tx_pin), baudrate_(baudrate) {}

void SensorOdor::begin(uint32_t boot_ms) {
  start_ms_ = boot_ms;
  serial_.setRxBufferSize(256);
  // tx_pin_ == -1 keeps passive RX-only mode (safe when only A/TX voltage divider is wired).
  serial_.begin(baudrate_, SERIAL_8N1, rx_pin_, tx_pin_);
  begun_ = true;
}

bool SensorOdor::poll(uint32_t now_ms) {
  if (!begun_) {
    return false;
  }
  bool got_frame = false;
  while (serial_.available() > 0) {
    const uint8_t b = static_cast<uint8_t>(serial_.read());
    if (parser_.feed(b)) {
      last_frame_ms_ = now_ms;
      got_frame = true;
    }
  }
  return got_frame;
}

bool SensorOdor::send_query() {
  if (!begun_ || tx_pin_ < 0) {
    return false;
  }
  const auto cmd = pawsense::build_tw210_query_cmd();
  serial_.write(cmd.data(), cmd.size());
  serial_.flush();
  return true;
}

uint32_t SensorOdor::warmup_elapsed_s(uint32_t now_ms) const {
  return static_cast<uint32_t>(now_ms - start_ms_) / 1000U;
}

bool SensorOdor::is_stale(uint32_t now_ms, uint32_t stale_threshold_ms) const {
  if (parser_.frame_count() == 0) {
    return true;
  }
  return static_cast<uint32_t>(now_ms - last_frame_ms_) > stale_threshold_ms;
}

bool SensorOdor::is_ok(uint32_t now_ms, uint32_t stale_threshold_ms) const {
  return begun_ && !is_stale(now_ms, stale_threshold_ms);
}
