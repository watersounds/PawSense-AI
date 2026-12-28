#pragma once

#include <cstdint>

class WifiManager {
 public:
  explicit WifiManager(uint32_t reconnect_interval_ms = 5000);

  void begin(const char* ssid, const char* password);
  void poll(uint32_t now_ms);

  bool is_connected() const;
  int32_t rssi_dbm() const;
  uint32_t reconnect_count() const { return reconnect_count_; }

 private:
  const char* ssid_ = "";
  const char* password_ = "";
  uint32_t reconnect_interval_ms_;
  uint32_t last_attempt_ms_ = 0;
  uint32_t reconnect_count_ = 0;
  bool was_connected_ = false;
  bool started_ = false;
};
