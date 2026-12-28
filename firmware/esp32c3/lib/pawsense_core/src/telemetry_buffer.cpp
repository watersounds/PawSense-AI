#include "pawsense_core/telemetry_buffer.h"

#include <cinttypes>
#include <cstdio>

namespace pawsense {

namespace {

void append_json_string(std::string& out, const std::string& s) {
  out.push_back('"');
  for (unsigned char c : s) {
    switch (c) {
      case '"':
        out += "\\\"";
        break;
      case '\\':
        out += "\\\\";
        break;
      case '\b':
        out += "\\b";
        break;
      case '\f':
        out += "\\f";
        break;
      case '\n':
        out += "\\n";
        break;
      case '\r':
        out += "\\r";
        break;
      case '\t':
        out += "\\t";
        break;
      default:
        if (c < 0x20U) {
          char esc[8];
          std::snprintf(esc, sizeof(esc), "\\u%04x", static_cast<unsigned int>(c));
          out += esc;
        } else {
          out.push_back(static_cast<char>(c));
        }
        break;
    }
  }
  out.push_back('"');
}

void append_bool(std::string& out, bool v) {
  out += (v ? "true" : "false");
}

void append_u32(std::string& out, uint32_t v) {
  char buf[16];
  std::snprintf(buf, sizeof(buf), "%" PRIu32, v);
  out += buf;
}

void append_u64(std::string& out, uint64_t v) {
  char buf[32];
  std::snprintf(buf, sizeof(buf), "%" PRIu64, v);
  out += buf;
}

void append_i32(std::string& out, int32_t v) {
  char buf[16];
  std::snprintf(buf, sizeof(buf), "%" PRId32, v);
  out += buf;
}

void append_f1(std::string& out, float v) {
  char buf[32];
  std::snprintf(buf, sizeof(buf), "%.1f", static_cast<double>(v));
  out += buf;
}

const char* mmwave_mode_str(Ld2410sReportMode mode) {
  switch (mode) {
    case Ld2410sReportMode::MINIMAL:
      return "minimal";
    case Ld2410sReportMode::STANDARD:
      return "standard";
    default:
      return "unknown";
  }
}

const char* tw210_mode_str(Tw210Mode mode) {
  switch (mode) {
    case Tw210Mode::ACTIVE_UPLOAD:
      return "active_upload";
    case Tw210Mode::QUERY_RESPONSE:
      return "query_response";
    default:
      return "unknown";
  }
}

}  // namespace

TelemetryRingBuffer::TelemetryRingBuffer(size_t capacity) {
  if (capacity == 0) {
    capacity_ = 1;
  } else if (capacity > kMaxCapacity) {
    capacity_ = kMaxCapacity;
  } else {
    capacity_ = capacity;
  }
  storage_.resize(capacity_);
}

bool TelemetryRingBuffer::push(const TelemetryRecord& rec) {
  bool no_eviction = true;
  if (count_ == capacity_) {
    // Buffer full: evict oldest entry explicitly and track dropped count.
    head_ = (head_ + 1) % capacity_;
    count_--;
    dropped_count_++;
    no_eviction = false;
  }
  storage_[tail_] = rec;
  tail_ = (tail_ + 1) % capacity_;
  count_++;
  return no_eviction;
}

bool TelemetryRingBuffer::peek(TelemetryRecord& out) const {
  if (count_ == 0) {
    return false;
  }
  out = storage_[head_];
  return true;
}

bool TelemetryRingBuffer::pop(TelemetryRecord& out) {
  if (count_ == 0) {
    return false;
  }
  out = storage_[head_];
  head_ = (head_ + 1) % capacity_;
  count_--;
  return true;
}

void TelemetryRingBuffer::clear() {
  head_ = 0;
  tail_ = 0;
  count_ = 0;
  dropped_count_ = 0;
}

std::string serialize_telemetry_json(const TelemetryRecord& rec) {
  std::string out;
  out.reserve(768);

  out += "{\"schema_version\":\"1.0\",\"device_id\":";
  append_json_string(out, rec.device_id);
  out += ",\"firmware_version\":";
  append_json_string(out, rec.firmware_version);
  out += ",\"seq\":";
  append_u32(out, rec.seq);
  out += ",\"ntp_synced\":";
  append_bool(out, rec.ntp_synced);
  out += ",\"timestamp_utc\":";
  if (rec.ntp_synced && !rec.timestamp_utc.empty()) {
    append_json_string(out, rec.timestamp_utc);
  } else {
    out += "null";
  }
  out += ",\"uptime_ms\":";
  append_u64(out, rec.uptime_ms);

  // Network & buffer status
  out += ",\"network\":{\"wifi_connected\":";
  append_bool(out, rec.wifi_connected);
  out += ",\"rssi_dbm\":";
  if (rec.wifi_connected) {
    append_i32(out, rec.rssi_dbm);
  } else {
    out += "null";
  }
  out += ",\"buffered_count\":";
  append_u32(out, rec.buffered_count);
  out += ",\"dropped_count\":";
  append_u32(out, rec.dropped_count);
  out += ",\"send_failures\":";
  append_u32(out, rec.send_failures);
  out += "}";

  // Sensors object
  out += ",\"sensors\":{";

  // IR
  out += "\"ir\":{\"enabled\":";
  append_bool(out, rec.ir_enabled);
  out += ",\"ok\":";
  append_bool(out, rec.ir_ok);
  out += ",\"active_level\":";
  append_u32(out, rec.ir.active_level);
  out += ",\"raw_level\":";
  if (rec.ir.initialized) {
    append_u32(out, rec.ir.raw_level);
  } else {
    out += "null";
  }
  out += ",\"state\":";
  if (rec.ir.initialized) {
    append_u32(out, rec.ir.state);
  } else {
    out += "null";
  }
  out += ",\"triggered\":";
  if (rec.ir.initialized) {
    append_bool(out, rec.ir.triggered);
  } else {
    out += "null";
  }
  out += ",\"trigger_count\":";
  append_u32(out, rec.ir.trigger_count);
  out += ",\"last_update_ms\":";
  append_u32(out, rec.ir_last_update_ms);
  out += "}";

  // mmWave (HLK-LD2410S)
  out += ",\"mmwave\":{\"enabled\":";
  append_bool(out, rec.mmwave_enabled);
  out += ",\"ok\":";
  append_bool(out, rec.mmwave_ok);
  out += ",\"stale\":";
  append_bool(out, rec.mmwave_stale);
  out += ",\"mode\":";
  append_json_string(out, mmwave_mode_str(rec.mmwave.mode));
  out += ",\"presence\":";
  if (rec.mmwave.valid) {
    append_bool(out, rec.mmwave.presence);
  } else {
    out += "null";
  }
  out += ",\"target_status\":";
  if (rec.mmwave.valid) {
    append_u32(out, rec.mmwave.target_status);
  } else {
    out += "null";
  }
  out += ",\"distance_cm\":";
  if (rec.mmwave.valid) {
    append_u32(out, rec.mmwave.distance_cm);
  } else {
    out += "null";
  }
  out += ",\"ot2_level\":";
  if (rec.mmwave_ot2_level >= 0) {
    append_u32(out, static_cast<uint32_t>(rec.mmwave_ot2_level));
  } else {
    out += "null";
  }
  out += ",\"gate_energies_db\":";
  if (rec.mmwave.valid && rec.mmwave.has_gate_energies) {
    out.push_back('[');
    for (size_t i = 0; i < 16; ++i) {
      if (i > 0) {
        out.push_back(',');
      }
      append_f1(out, rec.mmwave.gate_energies_db[i]);
    }
    out.push_back(']');
  } else {
    out += "null";
  }
  out += ",\"raw_frame_hex\":";
  if (rec.mmwave.valid) {
    append_json_string(out, rec.mmwave.raw_frame_hex);
  } else {
    out += "null";
  }
  out += ",\"frame_count\":";
  append_u32(out, rec.mmwave_frame_count);
  out += ",\"parse_errors\":";
  append_u32(out, rec.mmwave_parse_errors);
  out += ",\"last_frame_ms\":";
  append_u32(out, rec.mmwave_last_frame_ms);
  out += "}";

  // Odor (TW210-D150) — unit is ALWAYS relative level 1-500, never ppm
  out += ",\"odor\":{\"enabled\":";
  append_bool(out, rec.odor_enabled);
  out += ",\"ok\":";
  append_bool(out, rec.odor_ok);
  out += ",\"stale\":";
  append_bool(out, rec.odor_stale);
  out += ",\"unit\":\"relative_level_1_500\"";
  out += ",\"mode\":";
  append_json_string(out, tw210_mode_str(rec.odor.mode));
  out += ",\"level\":";
  if (rec.odor.valid) {
    append_u32(out, rec.odor.level);
  } else {
    out += "null";
  }
  out += ",\"in_spec_range\":";
  if (rec.odor.valid) {
    append_bool(out, rec.odor.in_spec_range);
  } else {
    out += "null";
  }
  out += ",\"raw_frame_hex\":";
  if (rec.odor.valid) {
    append_json_string(out, rec.odor.raw_frame_hex);
  } else {
    out += "null";
  }
  out += ",\"frame_count\":";
  append_u32(out, rec.odor_frame_count);
  out += ",\"checksum_errors\":";
  append_u32(out, rec.odor_checksum_errors);
  out += ",\"last_frame_ms\":";
  append_u32(out, rec.odor_last_frame_ms);
  out += ",\"warmup_elapsed_s\":";
  append_u32(out, rec.odor_warmup_elapsed_s);
  out += "}}}";

  return out;
}

}  // namespace pawsense
