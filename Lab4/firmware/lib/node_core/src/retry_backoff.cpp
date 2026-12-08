#include "retry_backoff.h"

namespace loza {

RetryBackoff::RetryBackoff(uint32_t baseDelayMs, uint32_t maxDelayMs)
    : baseDelayMs_(baseDelayMs), maxDelayMs_(maxDelayMs < baseDelayMs ? baseDelayMs : maxDelayMs) {}

uint32_t RetryBackoff::nextDelayMs(uint32_t random) {
  // Doubling in a loop stops at the limit and cannot overflow, unlike a shift by `failures_`.
  uint32_t delay = baseDelayMs_;
  for (uint32_t i = 0; i < failures_ && delay < maxDelayMs_; ++i) {
    delay = delay > maxDelayMs_ / 2 ? maxDelayMs_ : delay * 2;
  }
  ++failures_;
  const uint32_t half = delay / 2;
  return half + random % (delay - half + 1);
}

}  // namespace loza
