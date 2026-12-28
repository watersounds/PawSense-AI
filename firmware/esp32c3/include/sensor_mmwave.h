#pragma once

#include <Arduino.h>

#include <cstdint>
#include <vector>

#include "pawsense_core/ld2410s_parser.h"

class SensorMmwave {
 public:
  SensorMmwave(HardwareSerial& serial, int8_t rx_pin, int8_t tx_pin, int8_t ot2_pin, uint32_t baudrate);

  void begin();
  // Continuously drains UART RX bytes and updates OT2 snapshot.
  // Returns true if at least one valid report frame was parsed during this call.
  bool poll(uint32_t now_ms);

  void send_command(const std::vector<uint8_t>& frame);
  // Sends enable-config, waits briefly, sends payload cmd, waits briefly, then sends end-config.
  // Keeps sequence well within HLK-LD2410S 3-second configuration timeout.
  void send_config_sequence(const std::vector<uint8_t>& cmd_frame);

  void query_firmware_version();
  void read_general_params();
  void read_thresholds(bool hold_thresholds);
  void set_output_mode(bool standard_mode);

  const pawsense::Ld2410sFrame& last_frame() const { return parser_.last_report(); }
  const pawsense::Ld2410sAckFrame& last_ack() const { return parser_.last_ack(); }
  uint32_t frame_count() const { return parser_.frame_count(); }
  uint32_t ack_count() const { return parser_.ack_count(); }
  uint32_t parse_errors() const { return parser_.parse_errors(); }
  uint32_t last_frame_ms() const { return last_frame_ms_; }
  int8_t ot2_level() const { return ot2_level_; }
  bool ack_updated() {
    const bool updated = ack_updated_;
    ack_updated_ = false;
    return updated;
  }

  bool is_stale(uint32_t now_ms, uint32_t stale_threshold_ms) const;
  bool is_ok(uint32_t now_ms, uint32_t stale_threshold_ms) const;

 private:
  HardwareSerial& serial_;
  int8_t rx_pin_;
  int8_t tx_pin_;
  int8_t ot2_pin_;
  uint32_t baudrate_;
  pawsense::Ld2410sParser parser_;
  bool begun_ = false;
  uint32_t last_frame_ms_ = 0;
  int8_t ot2_level_ = -1;
  bool ack_updated_ = false;
};
