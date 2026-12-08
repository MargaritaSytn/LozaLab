#include "power_plan.h"

namespace loza {

namespace {
// Going to sleep and waking up take a few milliseconds of full power; a
// shorter pause saves nothing.
constexpr uint32_t kMinSleepMs = 50;
}  // namespace

void RadioSchedule::configure(PowerMode mode, uint32_t batchEvery) {
  mode_ = mode;
  batchEvery_ = batchEvery;
}

void RadioSchedule::onMeasurement() {
  ++collected_;
  waitForMeasurement_ = false;
}

void RadioSchedule::requestSession() { requested_ = true; }

bool RadioSchedule::shouldStart() const {
  return requested_ || (!waitForMeasurement_ && collected_ >= batchEvery_);
}

RadioStep RadioSchedule::step(uint32_t nowMs) {
  if (mode_ == PowerMode::kNormal) {
    requested_ = false;  // the radio is on anyway
    return RadioStep::kOn;
  }
  if (sessionActive_) {
    // The running session already serves a request made during it.
    requested_ = false;
    if (nowMs - sessionStartMs_ < sessionTimeoutMs_) {
      return RadioStep::kOn;
    }
    sessionActive_ = false;
    waitForMeasurement_ = true;
    return RadioStep::kTimedOut;
  }
  if (!shouldStart()) {
    return RadioStep::kOff;
  }
  sessionActive_ = true;
  sessionStartMs_ = nowMs;
  requested_ = false;
  return RadioStep::kStarted;
}

void RadioSchedule::finishSession() {
  sessionActive_ = false;
  collected_ = 0;
  waitForMeasurement_ = false;
}

uint32_t plannedSleepMs(const SleepConditions& conditions) {
  if (conditions.mode != PowerMode::kEco || conditions.radioOn || conditions.consoleInUse ||
      conditions.untilNextMeasurementMs < kMinSleepMs) {
    return 0;
  }
  return conditions.untilNextMeasurementMs;
}

}  // namespace loza
