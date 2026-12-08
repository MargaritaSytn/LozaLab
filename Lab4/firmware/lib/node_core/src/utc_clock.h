#pragma once

#include <cstddef>
#include <cstdint>

namespace loza {

// "YYYY-MM-DDTHH:MM:SSZ" and the terminating zero.
constexpr std::size_t kIsoTimestampSize = 21;

// Maps the monotonic uptime of the node to UTC once the time is known (NTP).
//
// Measurements are stamped with uptime, so readings taken before the first
// synchronization, e.g. while Wi-Fi was still down after boot, still get a
// correct UTC time when they are sent.
class UtcClock {
 public:
  void sync(int64_t epochMs, uint64_t uptimeMs);
  bool isSynced() const { return synced_; }
  // Valid only when isSynced().
  int64_t toEpochMs(uint64_t uptimeMs) const;

 private:
  bool synced_ = false;
  int64_t offsetMs_ = 0;  // epoch time minus uptime
};

// ISO 8601 in UTC, as the server expects for measured_at.
void formatIsoUtc(int64_t epochMs, char (&out)[kIsoTimestampSize]);

// Reads a UTC time such as "2026-12-08T14:05:00.123456Z" or "...+00:00" (the
// server_time of the node configuration). Other offsets are refused: the
// server always answers in UTC.
bool parseIsoUtc(const char* text, int64_t& epochMs);

}  // namespace loza
