#include "time_sync.h"

#include <Arduino.h>
#include <sys/time.h>

#include <cstdio>
#include <ctime>

namespace {
// Epoch threshold (~2023-11-14 UTC) to distinguish valid NTP sync from boot epoch.
constexpr time_t kMinValidEpoch = 1700000000;
}  // namespace

void TimeSync::begin(const std::string& ntp_server_1, const std::string& ntp_server_2) {
  ntp_server_1_ = ntp_server_1.empty() ? "pool.ntp.org" : ntp_server_1;
  ntp_server_2_ = ntp_server_2;
  configured_ = false;
}

void TimeSync::poll(bool wifi_connected) {
  if (wifi_connected && !configured_) {
    const char* s2 = ntp_server_2_.empty() ? nullptr : ntp_server_2_.c_str();
    configTime(0, 0, ntp_server_1_.c_str(), s2);
    configured_ = true;
    Serial.printf("[ntp] sync started (UTC: %s%s%s)\n",
                  ntp_server_1_.c_str(),
                  s2 ? ", " : "",
                  s2 ? s2 : "");
  }
}

bool TimeSync::is_synced() const {
  time_t now = 0;
  time(&now);
  return now >= kMinValidEpoch;
}

std::string TimeSync::format_utc_iso_ms() const {
  struct timeval tv{};
  if (gettimeofday(&tv, nullptr) != 0 || tv.tv_sec < kMinValidEpoch) {
    return "";
  }
  struct tm utc_tm{};
  gmtime_r(&tv.tv_sec, &utc_tm);
  char buf[96];
  const int ms = static_cast<int>(tv.tv_usec / 1000);
  std::snprintf(buf,
                sizeof(buf),
                "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                utc_tm.tm_year + 1900,
                utc_tm.tm_mon + 1,
                utc_tm.tm_mday,
                utc_tm.tm_hour,
                utc_tm.tm_min,
                utc_tm.tm_sec,
                ms);
  return std::string(buf);
}
