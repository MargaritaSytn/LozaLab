#pragma once

#include <cstdint>

namespace loza {

enum class WakeCause { kTimer, kButton, kConsole };

// Light sleep of the ESP32: the processor stops, the memory (and with it the
// measurement buffer) is kept, so the node continues where it stopped.
// The button and the serial console can wake it before the timer.
class LightSleep {
 public:
  void begin();
  WakeCause sleep(uint32_t durationMs);
};

}  // namespace loza
