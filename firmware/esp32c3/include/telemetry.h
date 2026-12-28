#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

#include "pawsense_core/telemetry_buffer.h"

class TelemetryClient {
 public:
  TelemetryClient(const std::string& endpoint_url,
                  const std::string& api_token,
                  size_t buffer_capacity,
                  uint32_t http_timeout_ms,
                  uint32_t retry_backoff_ms,
                  size_t flush_batch_max);

  // Updates destination URL and optional shared token, clearing retry backoff.
  void reconfigure(const std::string& endpoint_url, const std::string& api_token);

  // Assigns monotonically increasing sequence number and pushes record into ring buffer.
  // Returns true if queued without eviction, false if oldest entry was dropped.
  bool enqueue(pawsense::TelemetryRecord& rec);

  // Attempts to POST up to flush_batch_max buffered records when Wi-Fi is connected.
  // Pops a record only after a 2xx HTTP response.
  void flush(bool wifi_connected, uint32_t now_ms);

  uint32_t next_seq() const { return next_seq_; }
  uint32_t buffered_count() const { return static_cast<uint32_t>(buffer_.size()); }
  uint32_t dropped_count() const { return buffer_.dropped_count(); }
  uint32_t send_failures() const { return send_failures_; }
  uint32_t sent_count() const { return sent_count_; }

 private:
  std::string endpoint_url_;
  std::string api_token_;
  pawsense::TelemetryRingBuffer buffer_;
  uint32_t http_timeout_ms_;
  uint32_t retry_backoff_ms_;
  size_t flush_batch_max_;
  uint32_t next_seq_ = 1;
  uint32_t send_failures_ = 0;
  uint32_t sent_count_ = 0;
  uint32_t next_retry_ms_ = 0;
  bool backoff_active_ = false;
};
