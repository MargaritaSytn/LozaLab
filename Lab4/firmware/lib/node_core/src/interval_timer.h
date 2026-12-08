#pragma once

#include <cstdint>

namespace loza {

// Periodic schedule on top of a free-running millisecond counter (millis()).
//
// Deadlines stay on the original grid: a late poll does not shift later
// measurements, and several missed periods produce one event, not a burst.
// Unsigned subtraction keeps the arithmetic correct when the counter wraps
// around after about 49 days.
class IntervalTimer {
 public:
  explicit IntervalTimer(uint32_t periodMs);

  // Makes the timer due immediately, e.g. for the first measurement after boot.
  void expire(uint32_t nowMs);

  // Starts a full period from now.
  void restart(uint32_t nowMs);

  // Returns true once per elapsed period and moves to the next deadline.
  bool poll(uint32_t nowMs);

  uint32_t remainingMs(uint32_t nowMs) const;

  void setPeriod(uint32_t periodMs);
  uint32_t periodMs() const { return periodMs_; }

 private:
  uint32_t periodMs_;
  uint32_t startMs_ = 0;
};

}  // namespace loza
