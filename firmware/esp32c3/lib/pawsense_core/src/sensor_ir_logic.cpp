#include "pawsense_core/sensor_ir_logic.h"

namespace pawsense {

IrLogic::IrLogic(uint8_t active_level, uint32_t debounce_ms)
    : active_level_(active_level != 0 ? 1U : 0U), debounce_ms_(debounce_ms) {
  snap_.active_level = active_level_;
}

bool IrLogic::update(uint8_t raw_level, uint32_t now_ms) {
  const uint8_t normalized = raw_level != 0 ? 1U : 0U;
  snap_.raw_level = normalized;
  snap_.last_update_ms = now_ms;

  if (!snap_.initialized) {
    snap_.initialized = true;
    snap_.triggered = (normalized == active_level_);
    snap_.state = snap_.triggered ? 1U : 0U;
    snap_.last_change_ms = now_ms;
    candidate_active_ = false;
    return true;
  }

  const uint8_t current_debounced_raw =
      snap_.triggered ? active_level_ : static_cast<uint8_t>(1U - active_level_);

  if (normalized == current_debounced_raw) {
    candidate_active_ = false;
    return false;
  }

  if (!candidate_active_ || candidate_raw_ != normalized) {
    candidate_active_ = true;
    candidate_raw_ = normalized;
    candidate_since_ms_ = now_ms;
  }

  const uint32_t elapsed = static_cast<uint32_t>(now_ms - candidate_since_ms_);
  if (elapsed < debounce_ms_) {
    return false;
  }

  const bool prev_triggered = snap_.triggered;
  snap_.triggered = (normalized == active_level_);
  snap_.state = snap_.triggered ? 1U : 0U;
  snap_.last_change_ms = now_ms;
  candidate_active_ = false;

  if (!prev_triggered && snap_.triggered) {
    snap_.trigger_count++;
  }
  return true;
}

IrSnapshot IrLogic::snapshot() const {
  return snap_;
}

void IrLogic::reset() {
  snap_ = IrSnapshot{};
  snap_.active_level = active_level_;
  candidate_active_ = false;
  candidate_raw_ = 0;
  candidate_since_ms_ = 0;
}

}  // namespace pawsense
