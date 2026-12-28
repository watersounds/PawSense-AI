#include "sensor_ir.h"

#include <Arduino.h>

SensorIr::SensorIr(int8_t pin, uint8_t active_level, uint32_t debounce_ms)
    : pin_(pin), logic_(active_level, debounce_ms) {}

void SensorIr::begin() {
  if (pin_ < 0) {
    return;
  }
  // JH-2009 is confirmed 3-5V IO type powered from 3.3V, so plain INPUT avoids fighting its driver.
  pinMode(pin_, INPUT);
  begun_ = true;
}

bool SensorIr::poll(uint32_t now_ms) {
  if (!begun_) {
    return false;
  }
  const uint8_t raw = (digitalRead(pin_) == HIGH) ? 1U : 0U;
  return logic_.update(raw, now_ms);
}
