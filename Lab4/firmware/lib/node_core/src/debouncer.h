#pragma once

#include <cstdint>

namespace loza {

// Turns the bouncing contact of a push button into one clean press event.
class Debouncer {
 public:
  explicit Debouncer(uint32_t settleMs) : settleMs_(settleMs) {}

  // `pressed` is the raw input level; returns true once per press, after the
  // contact has stayed closed for settleMs.
  bool update(bool pressed, uint32_t nowMs);

 private:
  uint32_t settleMs_;
  bool candidate_ = false;
  bool stable_ = false;
  uint32_t changedAtMs_ = 0;
};

}  // namespace loza
