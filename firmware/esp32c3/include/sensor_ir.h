#pragma once

#include <cstdint>

#include "pawsense_core/sensor_ir_logic.h"

class SensorIr {
 public:
  SensorIr(int8_t pin, uint8_t active_level, uint32_t debounce_ms);

  void begin();
  bool poll(uint32_t now_ms);

  pawsense::IrSnapshot snapshot() const { return logic_.snapshot(); }
  bool is_ok() const { return begun_ && logic_.snapshot().initialized; }

 private:
  int8_t pin_;
  pawsense::IrLogic logic_;
  bool begun_ = false;
};
