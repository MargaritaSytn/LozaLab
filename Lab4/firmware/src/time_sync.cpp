#include "time_sync.h"

#include <Arduino.h>
#include <esp_timer.h>
#include <sys/time.h>

#include "serial_log.h"

namespace loza {

namespace {
constexpr char kPrimaryNtpServer[] = "pool.ntp.org";
constexpr char kSecondaryNtpServer[] = "time.google.com";
constexpr long kUtcOffsetS = 0;  // the node works in UTC only
constexpr int kDaylightOffsetS = 0;
// Before the first answer the system clock counts from 1970; any time before
// 2024-01-01 means "not synchronized yet".
constexpr time_t kEarliestValidEpochS = 1704067200;
constexpr int64_t kMsPerSecond = 1000;
constexpr int64_t kUsPerMs = 1000;
}  // namespace

void TimeSync::begin() {
  configTime(kUtcOffsetS, kDaylightOffsetS, kPrimaryNtpServer, kSecondaryNtpServer);
}

void TimeSync::update(UtcClock& clock) {
  timeval now{};
  gettimeofday(&now, nullptr);
  if (now.tv_sec < kEarliestValidEpochS) {
    return;
  }
  clock.sync(static_cast<int64_t>(now.tv_sec) * kMsPerSecond + now.tv_usec / kUsPerMs, uptimeMs());
  if (!reported_) {
    reported_ = true;
    char text[kIsoTimestampSize];
    formatIsoUtc(clock.toEpochMs(uptimeMs()), text);
    logPrintf("[time] synchronized: %s\r\n", text);
  }
}

uint64_t uptimeMs() { return static_cast<uint64_t>(esp_timer_get_time() / kUsPerMs); }

}  // namespace loza
