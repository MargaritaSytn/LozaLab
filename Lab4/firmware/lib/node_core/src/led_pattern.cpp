#include "led_pattern.h"

namespace loza {

namespace {

struct Blink {
  uint32_t onMs;
  uint32_t periodMs;
};

constexpr Blink kHeartbeatBlink{50, 5000};
constexpr Blink kOfflineBlink{100, 1000};
constexpr Blink kAlarmBlink{250, 500};

Blink blinkOf(LedPattern pattern) {
  switch (pattern) {
    case LedPattern::kAlarm:
      return kAlarmBlink;
    case LedPattern::kOffline:
      return kOfflineBlink;
    case LedPattern::kHeartbeat:
      break;
  }
  return kHeartbeatBlink;
}

}  // namespace

LedPattern selectLedPattern(bool alarmActive, bool serverReachable) {
  if (alarmActive) {
    return LedPattern::kAlarm;
  }
  return serverReachable ? LedPattern::kHeartbeat : LedPattern::kOffline;
}

bool isLedOn(LedPattern pattern, uint32_t nowMs) {
  const Blink blink = blinkOf(pattern);
  return nowMs % blink.periodMs < blink.onMs;
}

}  // namespace loza
