#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "pawsense_core/ld2410s_parser.h"
#include "pawsense_core/sensor_ir_logic.h"
#include "pawsense_core/tw210_parser.h"

namespace pawsense {

struct TelemetryRecord {
  std::string device_id;
  std::string firmware_version;
  uint32_t seq = 0;
  bool ntp_synced = false;
  std::string timestamp_utc;  // Empty when !ntp_synced -> serialized as JSON null
  uint64_t uptime_ms = 0;

  // Network & buffer status
  bool wifi_connected = false;
  int32_t rssi_dbm = 0;
  uint32_t buffered_count = 0;
  uint32_t dropped_count = 0;
  uint32_t send_failures = 0;

  // IR sensor (JH-2009 3-5V IO, bench-verified Active-HIGH in M01)
  bool ir_enabled = false;
  bool ir_ok = false;
  uint32_t ir_last_update_ms = 0;
  IrSnapshot ir;

  // mmWave sensor (HLK-LD2410S)
  bool mmwave_enabled = false;
  bool mmwave_ok = false;
  bool mmwave_stale = true;
  uint32_t mmwave_frame_count = 0;
  uint32_t mmwave_parse_errors = 0;
  uint32_t mmwave_last_frame_ms = 0;
  int8_t mmwave_ot2_level = -1;  // -1 when unused, otherwise 0/1
  Ld2410sFrame mmwave;

  // Odor sensor (TW210-D150)
  bool odor_enabled = false;
  bool odor_ok = false;
  bool odor_stale = true;
  uint32_t odor_frame_count = 0;
  uint32_t odor_checksum_errors = 0;
  uint32_t odor_last_frame_ms = 0;
  uint32_t odor_warmup_elapsed_s = 0;
  Tw210Frame odor;
};

// Fixed-capacity FIFO ring buffer for offline telemetry caching.
// When full, push() evicts the oldest record, increments dropped_count_,
// and returns false so callers can track/log packet loss explicitly.
class TelemetryRingBuffer {
 public:
  static constexpr size_t kDefaultCapacity = 64;
  static constexpr size_t kMaxCapacity = 128;

  explicit TelemetryRingBuffer(size_t capacity = kDefaultCapacity);

  // Returns true if inserted without eviction, false if oldest entry was evicted.
  bool push(const TelemetryRecord& rec);
  bool peek(TelemetryRecord& out) const;
  bool pop(TelemetryRecord& out);

  size_t size() const { return count_; }
  size_t capacity() const { return capacity_; }
  bool empty() const { return count_ == 0; }
  uint32_t dropped_count() const { return dropped_count_; }
  void clear();

 private:
  size_t capacity_;
  std::vector<TelemetryRecord> storage_;
  size_t head_ = 0;
  size_t tail_ = 0;
  size_t count_ = 0;
  uint32_t dropped_count_ = 0;
};

// Serializes a TelemetryRecord into schema_version "1.0" JSON for POST /api/v1/telemetry.
std::string serialize_telemetry_json(const TelemetryRecord& rec);

}  // namespace pawsense
