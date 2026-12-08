#pragma once

#include <cstdint>

#include "led_pattern.h"

namespace loza {

// Drives the status LED; the pin is written only when the level changes.
class StatusLed {
 public:
  void begin();
  void show(LedPattern pattern, uint32_t nowMs);
  void turnOff();

 private:
  bool on_ = false;
};

}  // namespace loza
