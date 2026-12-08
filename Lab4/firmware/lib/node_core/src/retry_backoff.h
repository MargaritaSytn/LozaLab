#pragma once

#include <cstdint>

namespace loza {

// Exponential backoff with "equal jitter" for repeated connection attempts (IR-27).
//
// The delay doubles after every failure up to a limit, so a server outage
// does not drain the battery with constant attempts. The random half of the
// delay spreads the nodes of a farm in time: after a power cut they do not
// all reconnect in the same second.
class RetryBackoff {
 public:
  RetryBackoff(uint32_t baseDelayMs, uint32_t maxDelayMs);

  // Delay before the next attempt; `random` is any uniformly distributed number.
  uint32_t nextDelayMs(uint32_t random);
  void reset() { failures_ = 0; }
  uint32_t failures() const { return failures_; }

 private:
  uint32_t baseDelayMs_;
  uint32_t maxDelayMs_;
  uint32_t failures_ = 0;
};

}  // namespace loza
