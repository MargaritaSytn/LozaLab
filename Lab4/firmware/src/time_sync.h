#pragma once

#include "utc_clock.h"

namespace loza {

// Synchronizes the system time over NTP (IR-27) and passes it to the UtcClock.
// The SNTP client of ESP-IDF works in the background and corrects the time
// periodically once the network is up.
class TimeSync {
 public:
  void begin();
  // Copies the current system time to the clock when it is valid.
  void update(UtcClock& clock);

 private:
  bool reported_ = false;
};

// Milliseconds since boot from the 64-bit timer; unlike millis() it does not wrap.
uint64_t uptimeMs();

}  // namespace loza
