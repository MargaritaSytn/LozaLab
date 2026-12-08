#pragma once

#include <DHTesp.h>

#include "raw_sample.h"

namespace loza {

// Hardware adapter for the DHT22 and the two analog sensors.
class NodeSensors {
 public:
  void begin();
  RawSample readOnce();
  // The DHT22 returns stale data when it is polled more often than this.
  uint32_t minSamplingPeriodMs();

 private:
  DHTesp dht_;
};

}  // namespace loza
