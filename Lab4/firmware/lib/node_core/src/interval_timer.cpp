#include "interval_timer.h"

namespace loza {

namespace {
// A zero period would divide by zero and make the timer fire on every poll.
constexpr uint32_t kMinPeriodMs = 1;

uint32_t sanitize(uint32_t periodMs) { return periodMs < kMinPeriodMs ? kMinPeriodMs : periodMs; }
}  // namespace

IntervalTimer::IntervalTimer(uint32_t periodMs) : periodMs_(sanitize(periodMs)) {}

void IntervalTimer::expire(uint32_t nowMs) { startMs_ = nowMs - periodMs_; }

void IntervalTimer::restart(uint32_t nowMs) { startMs_ = nowMs; }

bool IntervalTimer::poll(uint32_t nowMs) {
  const uint32_t elapsed = nowMs - startMs_;
  if (elapsed < periodMs_) {
    return false;
  }
  startMs_ += (elapsed / periodMs_) * periodMs_;
  return true;
}

uint32_t IntervalTimer::remainingMs(uint32_t nowMs) const {
  const uint32_t elapsed = nowMs - startMs_;
  return elapsed >= periodMs_ ? 0 : periodMs_ - elapsed;
}

void IntervalTimer::setPeriod(uint32_t periodMs) { periodMs_ = sanitize(periodMs); }

}  // namespace loza
