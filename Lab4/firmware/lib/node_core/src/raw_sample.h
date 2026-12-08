#pragma once

#include <cstdint>

namespace loza {

// One unprocessed reading of all sensors of the node, as the hardware gave it.
struct RawSample {
  bool climateOk = false;  // false when the DHT22 did not answer or the checksum failed
  float airTemperatureC = 0.0F;
  float airHumidityPct = 0.0F;
  uint16_t soilAdc = 0;
  uint16_t leafAdc = 0;
};

}  // namespace loza
