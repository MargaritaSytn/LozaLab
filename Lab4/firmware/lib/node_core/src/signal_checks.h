#pragma once

#include <cstdint>

namespace loza {

// Flags a change that is faster than the physical process allows, e.g. a
// spike caused by a loose contact.
//
// The previous reading, not the last accepted one, is the reference: if the
// new level persists, the next reading is accepted again instead of being
// rejected until enough time has passed.
class StepCheck {
 public:
  explicit StepCheck(float maxChangePerMinute);

  // Returns true when the change since the previous reading is too fast.
  bool isTooFast(float value, uint32_t nowMs);
  void reset();

 private:
  float maxChangePerMinute_;
  bool hasPrevious_ = false;
  float previous_ = 0.0F;
  uint32_t previousMs_ = 0;
};

// Flags a value that has stayed the same for a whole window: a real sensor
// always shows some noise, so a frozen value means a hung sensor (rule R-09
// on the server uses the same 6-hour window).
class StuckDetector {
 public:
  StuckDetector(float tolerance, uint32_t windowMs);

  bool isStuck(float value, uint32_t nowMs);
  void reset();

 private:
  float tolerance_;
  uint32_t windowMs_;
  bool hasReference_ = false;
  float reference_ = 0.0F;
  uint32_t sinceMs_ = 0;
};

}  // namespace loza
