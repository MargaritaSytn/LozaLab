#include "debouncer.h"

namespace loza {

bool Debouncer::update(bool pressed, uint32_t nowMs) {
  if (pressed != candidate_) {
    candidate_ = pressed;
    changedAtMs_ = nowMs;
    return false;
  }
  if (candidate_ == stable_ || nowMs - changedAtMs_ < settleMs_) {
    return false;
  }
  stable_ = candidate_;
  return stable_;
}

}  // namespace loza
