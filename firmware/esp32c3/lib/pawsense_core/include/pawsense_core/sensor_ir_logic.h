#pragma once

#include <cstdint>

namespace pawsense {

struct IrSnapshot {
  uint8_t state = 0;           // 1 = triggered (active), 0 = idle
  uint8_t raw_level = 0;       // Latest raw GPIO level (0 or 1)
  uint8_t active_level = 1;    // 1 for bench-verified JH-2009 Active-HIGH (M01)
  bool triggered = false;
  uint32_t trigger_count = 0;  // Count of debounced idle -> triggered edges
  uint32_t last_change_ms = 0;
  uint32_t last_update_ms = 0;
  bool initialized = false;
};

// Pure debounced edge/state tracker for digital IR proximity sensors.
class IrLogic {
 public:
  explicit IrLogic(uint8_t active_level = 1, uint32_t debounce_ms = 50);

  // Updates state with raw GPIO level (0/1) at timestamp now_ms.
  // Returns true only when the debounced logical state changes.
  bool update(uint8_t raw_level, uint32_t now_ms);

  IrSnapshot snapshot() const;
  void reset();

 private:
  uint8_t active_level_;
  uint32_t debounce_ms_;
  IrSnapshot snap_;
  bool candidate_active_ = false;
  uint8_t candidate_raw_ = 0;
  uint32_t candidate_since_ms_ = 0;
};

}  // namespace pawsense
