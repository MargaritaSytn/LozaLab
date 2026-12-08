#pragma once

#include <cstdint>

namespace loza {

// What the single status LED tells a person standing next to the node.
enum class LedPattern {
  kHeartbeat,  // short flash every few seconds: measuring and delivering
  kOffline,    // short flash every second: Wi-Fi or the server is not reachable
  kAlarm,      // fast blinking: a local threshold is crossed
};

// An alarm matters more than a lost connection, so it wins.
LedPattern selectLedPattern(bool alarmActive, bool serverReachable);

bool isLedOn(LedPattern pattern, uint32_t nowMs);

}  // namespace loza
