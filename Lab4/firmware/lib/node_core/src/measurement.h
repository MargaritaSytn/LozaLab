#pragma once

#include <cstdint>
#include <optional>

#include "quality_flags.h"

namespace loza {

// A processed reading, ready to be buffered and sent to the server.
// An empty value is sent as null: the sensor gave nothing usable.
struct Measurement {
  uint32_t seqNo = 0;            // assigned when the record enters the buffer
  uint64_t takenAtUptimeMs = 0;  // converted to UTC when the record is sent
  std::optional<float> soilMoisturePct;
  std::optional<float> airTemperatureC;
  std::optional<float> airHumidityPct;
  std::optional<bool> leafIsWet;
  uint8_t qualityFlags = quality::kOk;
};

}  // namespace loza
