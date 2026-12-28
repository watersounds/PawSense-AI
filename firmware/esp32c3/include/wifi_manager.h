#pragma once

#include <cstdint>
#include <string>

class WifiManager {
 public:
  explicit WifiManager(uint32_t reconnect_interval_ms = 5000);

  // Configures or reconfigures Wi-Fi STA credentials. Empty SSID disconnects cleanly
  // and disables reconnect attempts until reconfigured via Serial CLI / NVS.
  void begin(const std::string& ssid, const std::string& password);
  void poll(uint32_t now_ms);

  bool is_connected() const;
  int32_t rssi_dbm() const;
  uint32_t reconnect_count() const { return reconnect_count_; }

 private:
  std::string ssid_;
  std::string password_;
  uint32_t reconnect_interval_ms_;
  uint32_t last_attempt_ms_ = 0;
  uint32_t reconnect_count_ = 0;
  bool was_connected_ = false;
  bool started_ = false;
};
