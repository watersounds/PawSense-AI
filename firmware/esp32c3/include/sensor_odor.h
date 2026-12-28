#pragma once

#include <Arduino.h>

#include <cstdint>

#include "pawsense_core/tw210_parser.h"

class SensorOdor {
 public:
  SensorOdor(HardwareSerial& serial, int8_t rx_pin, int8_t tx_pin, uint32_t baudrate);

  void begin(uint32_t boot_ms);
  // Continuously drains UART RX bytes. Returns true if a valid 9-byte frame arrived.
  bool poll(uint32_t now_ms);

  // Sends query command only when tx_pin >= 0 (bidirectional 5V<->3.3V shifter required).
  bool send_query();

  const pawsense::Tw210Frame& last_frame() const { return parser_.last_frame(); }
  uint32_t frame_count() const { return parser_.frame_count(); }
  uint32_t checksum_errors() const { return parser_.checksum_errors(); }
  uint32_t last_frame_ms() const { return last_frame_ms_; }
  uint32_t warmup_elapsed_s(uint32_t now_ms) const;

  bool is_stale(uint32_t now_ms, uint32_t stale_threshold_ms) const;
  bool is_ok(uint32_t now_ms, uint32_t stale_threshold_ms) const;

 private:
  HardwareSerial& serial_;
  int8_t rx_pin_;
  int8_t tx_pin_;
  uint32_t baudrate_;
  pawsense::Tw210Parser parser_;
  bool begun_ = false;
  uint32_t start_ms_ = 0;
  uint32_t last_frame_ms_ = 0;
};
