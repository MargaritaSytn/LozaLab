#include "utc_clock.h"

#include <cctype>
#include <cstdio>
#include <cstring>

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

// The inverse of civilFromDays, from the same publication.
int64_t daysFromCivil(int64_t year, unsigned month, unsigned day) {
  year -= month <= 2 ? 1 : 0;
  const int64_t era = (year >= 0 ? year : year - 399) / 400;
  const auto yearOfEra = static_cast<unsigned>(year - era * 400);
  const unsigned dayOfYear = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
  const unsigned dayOfEra = yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear;
  return era * kDaysPerEra + static_cast<int64_t>(dayOfEra) - kDaysFrom0000March1To1970;
}

constexpr unsigned kMonthsPerYear = 12;
constexpr unsigned kMaxDayOfMonth = 31;
constexpr int kHoursPerDay = 24;
constexpr int kMinutesPerHour = 60;
constexpr int kMillisecondDigits = 3;

bool isUtcSuffix(const char* text) {
  return std::strcmp(text, "Z") == 0 || std::strcmp(text, "+00:00") == 0;
}

// Reads ".123456" into milliseconds and returns the position after the digits.
const char* readFraction(const char* text, int64_t& milliseconds) {
  milliseconds = 0;
  if (*text != '.') {
    return text;
  }
  ++text;
  int digits = 0;
  while (std::isdigit(static_cast<unsigned char>(*text))) {
    if (digits < kMillisecondDigits) {
      milliseconds = milliseconds * 10 + (*text - '0');
    }
    ++digits;
    ++text;
  }
  for (; digits < kMillisecondDigits; ++digits) {
    milliseconds *= 10;
  }
  return text;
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

bool parseIsoUtc(const char* text, int64_t& epochMs) {
  int year = 0;
  unsigned month = 0;
  unsigned day = 0;
  int hour = 0;
  int minute = 0;
  int second = 0;
  int consumed = 0;
  if (std::sscanf(text, "%4d-%2u-%2uT%2d:%2d:%2d%n", &year, &month, &day, &hour, &minute,
                  &second, &consumed) != 6 ||
      month < 1 || month > kMonthsPerYear || day < 1 || day > kMaxDayOfMonth || hour < 0 ||
      hour >= kHoursPerDay || minute < 0 || minute >= kMinutesPerHour || second < 0 ||
      second >= kSecondsPerMinute) {
    return false;
  }
  int64_t milliseconds = 0;
  const char* suffix = readFraction(text + consumed, milliseconds);
  if (!isUtcSuffix(suffix)) {
    return false;
  }
  const int64_t seconds = daysFromCivil(year, month, day) * kSecondsPerDay +
                          hour * kSecondsPerHour + minute * kSecondsPerMinute + second;
  epochMs = seconds * kMsPerSecond + milliseconds;
  return true;
}

}  // namespace loza
