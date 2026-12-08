#include "signal_checks.h"

#include <cmath>

namespace loza {

namespace {
constexpr float kMsPerMinute = 60000.0F;
// Two readings taken within the same second are compared as if one second apart,
// otherwise any change would look infinitely fast.
constexpr float kMinStepMinutes = 1.0F / 60.0F;
}  // namespace

StepCheck::StepCheck(float maxChangePerMinute) : maxChangePerMinute_(maxChangePerMinute) {}

bool StepCheck::isTooFast(float value, uint32_t nowMs) {
  bool tooFast = false;
  if (hasPrevious_) {
    const float minutes = std::fmax((nowMs - previousMs_) / kMsPerMinute, kMinStepMinutes);
    tooFast = std::fabs(value - previous_) > maxChangePerMinute_ * minutes;
  }
  hasPrevious_ = true;
  previous_ = value;
  previousMs_ = nowMs;
  return tooFast;
}

void StepCheck::reset() { hasPrevious_ = false; }

StuckDetector::StuckDetector(float tolerance, uint32_t windowMs)
    : tolerance_(tolerance), windowMs_(windowMs) {}

bool StuckDetector::isStuck(float value, uint32_t nowMs) {
  if (!hasReference_ || std::fabs(value - reference_) > tolerance_) {
    hasReference_ = true;
    reference_ = value;
    sinceMs_ = nowMs;
    return false;
  }
  return nowMs - sinceMs_ >= windowMs_;
}

void StuckDetector::reset() { hasReference_ = false; }

}  // namespace loza
