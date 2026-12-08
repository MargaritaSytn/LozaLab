#pragma once

#include <cstdint>

namespace loza {

// Measurement interval limits; the same values are enforced by the server
// (MIN_INTERVAL_S, MAX_INTERVAL_S and DEFAULT_INTERVAL_S in Lab3/app/models/node.py).
constexpr uint32_t kMinIntervalS = 10;
constexpr uint32_t kMaxIntervalS = 3600;
constexpr uint32_t kDefaultIntervalS = 900;

constexpr uint32_t kMsPerSecond = 1000;

}  // namespace loza
