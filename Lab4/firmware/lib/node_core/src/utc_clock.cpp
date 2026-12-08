#include "utc_clock.h"

#include <cstdio>

namespace loza {

namespace {

constexpr int64_t kMsPerSecond = 1000;
constexpr int64_t kSecondsPerDay = 86400;
constexpr int64_t kSecondsPerHour = 3600;
constexpr int64_t kSecondsPerMinute = 60;

struct CivilDate {
  int64_t year;
  unsigned month;
  unsigned day;
};

constexpr int64_t kDaysFrom0000March1To1970 = 719468;
constexpr int64_t kDaysPerEra = 146097;  // 400 Gregorian years

// Days since 1970-01-01 to a Gregorian date (H. Hinnant, "chrono-compatible
// low-level date algorithms"). The node has no time zone database, and the
// formula gives the same result on the ESP32 and in the tests. The remaining
// numbers belong to the published formula and are kept as they are there.
CivilDate civilFromDays(int64_t days) {
  days += kDaysFrom0000March1To1970;
  const int64_t era = (days >= 0 ? days : days - (kDaysPerEra - 1)) / kDaysPerEra;
  const auto dayOfEra = static_cast<unsigned>(days - era * kDaysPerEra);
  const unsigned yearOfEra =
      (dayOfEra - dayOfEra / 1460 + dayOfEra / 36524 - dayOfEra / 146096) / 365;
  const unsigned dayOfYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100);
  const unsigned shiftedMonth = (5 * dayOfYear + 2) / 153;  // March = 0
  const unsigned day = dayOfYear - (153 * shiftedMonth + 2) / 5 + 1;
  const unsigned month = shiftedMonth < 10 ? shiftedMonth + 3 : shiftedMonth - 9;
  const int64_t year = static_cast<int64_t>(yearOfEra) + era * 400 + (month <= 2 ? 1 : 0);
  return {year, month, day};
}

int64_t floorDiv(int64_t value, int64_t divisor) {
  const int64_t quotient = value / divisor;
  return (value % divisor != 0 && value < 0) ? quotient - 1 : quotient;
}

}  // namespace

void UtcClock::sync(int64_t epochMs, uint64_t uptimeMs) {
  offsetMs_ = epochMs - static_cast<int64_t>(uptimeMs);
  synced_ = true;
}

int64_t UtcClock::toEpochMs(uint64_t uptimeMs) const {
  return static_cast<int64_t>(uptimeMs) + offsetMs_;
}

void formatIsoUtc(int64_t epochMs, char (&out)[kIsoTimestampSize]) {
  const int64_t seconds = floorDiv(epochMs, kMsPerSecond);
  const int64_t days = floorDiv(seconds, kSecondsPerDay);
  const int64_t secondOfDay = seconds - days * kSecondsPerDay;
  const CivilDate date = civilFromDays(days);
  std::snprintf(out, kIsoTimestampSize, "%04d-%02u-%02uT%02d:%02d:%02dZ",
                static_cast<int>(date.year), date.month, date.day,
                static_cast<int>(secondOfDay / kSecondsPerHour),
                static_cast<int>(secondOfDay % kSecondsPerHour / kSecondsPerMinute),
                static_cast<int>(secondOfDay % kSecondsPerMinute));
}

}  // namespace loza
