#pragma once

#include <cstdint>
#include <string>

class TimeSync {
 public:
  void begin(const char* ntp_server_1, const char* ntp_server_2);
  void poll(bool wifi_connected);

  bool is_synced() const;
  // Returns "YYYY-MM-DDTHH:MM:SS.mmmZ" when synced, or "" when unsynced.
  std::string format_utc_iso_ms() const;

 private:
  const char* ntp_server_1_ = "pool.ntp.org";
  const char* ntp_server_2_ = "time.nist.gov";
  bool configured_ = false;
};
