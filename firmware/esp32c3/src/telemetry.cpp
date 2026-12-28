#include "telemetry.h"

#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFiClient.h>

TelemetryClient::TelemetryClient(const std::string& endpoint_url,
                                 const std::string& api_token,
                                 size_t buffer_capacity,
                                 uint32_t http_timeout_ms,
                                 uint32_t retry_backoff_ms,
                                 size_t flush_batch_max)
    : endpoint_url_(endpoint_url),
      api_token_(api_token),
      buffer_(buffer_capacity),
      http_timeout_ms_(http_timeout_ms),
      retry_backoff_ms_(retry_backoff_ms),
      flush_batch_max_(flush_batch_max) {}

void TelemetryClient::reconfigure(const std::string& endpoint_url, const std::string& api_token) {
  endpoint_url_ = endpoint_url;
  api_token_ = api_token;
  backoff_active_ = false;
  next_retry_ms_ = 0;
}

bool TelemetryClient::enqueue(pawsense::TelemetryRecord& rec) {
  rec.seq = next_seq_++;
  rec.buffered_count = static_cast<uint32_t>(buffer_.size());
  rec.dropped_count = buffer_.dropped_count();
  rec.send_failures = send_failures_;
  const bool no_eviction = buffer_.push(rec);
  if (!no_eviction) {
    Serial.printf("[telemetry] WARN ring buffer full, evicted oldest (dropped=%lu)\n",
                  static_cast<unsigned long>(buffer_.dropped_count()));
  }
  return no_eviction;
}

void TelemetryClient::flush(bool wifi_connected, uint32_t now_ms) {
  if (!wifi_connected || endpoint_url_.empty() || buffer_.empty()) {
    return;
  }
  if (backoff_active_ && static_cast<uint32_t>(now_ms - next_retry_ms_) < retry_backoff_ms_) {
    return;
  }
  backoff_active_ = false;

  size_t sent_this_round = 0;
  while (sent_this_round < flush_batch_max_ && !buffer_.empty()) {
    pawsense::TelemetryRecord rec;
    if (!buffer_.peek(rec)) {
      break;
    }
    rec.buffered_count = static_cast<uint32_t>(buffer_.size());
    rec.dropped_count = buffer_.dropped_count();
    rec.send_failures = send_failures_;
    const std::string payload = pawsense::serialize_telemetry_json(rec);

    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(static_cast<int32_t>(http_timeout_ms_));
    http.setTimeout(static_cast<uint16_t>(http_timeout_ms_));

    if (!http.begin(client, endpoint_url_.c_str())) {
      send_failures_++;
      backoff_active_ = true;
      next_retry_ms_ = millis();
      Serial.println("[telemetry] HTTP begin failed");
      break;
    }

    http.addHeader("Content-Type", "application/json");
    if (!api_token_.empty()) {
      http.addHeader("X-PawSense-Token", api_token_.c_str());
    }

    const int status = http.POST(
        reinterpret_cast<uint8_t*>(const_cast<char*>(payload.data())),
        payload.size());
    http.end();

    if (status >= 200 && status < 300) {
      pawsense::TelemetryRecord popped;
      buffer_.pop(popped);
      sent_count_++;
      sent_this_round++;
    } else {
      send_failures_++;
      backoff_active_ = true;
      next_retry_ms_ = millis();
      Serial.printf("[telemetry] POST failed seq=%lu http=%d buffered=%lu\n",
                    static_cast<unsigned long>(rec.seq),
                    status,
                    static_cast<unsigned long>(buffer_.size()));
      break;
    }
  }
}
