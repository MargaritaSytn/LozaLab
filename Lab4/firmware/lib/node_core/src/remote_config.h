#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>

#include "node_settings.h"

namespace loza {

// The answer of GET /nodes/{id}/config. Calibration and thresholds are empty
// when the agronomist has not set them; the node then keeps its own values.
struct RemoteConfig {
  uint32_t configVersion = 0;
  uint32_t measurementIntervalS = 0;
  std::optional<SensorCalibration> calibration;
  std::optional<LocalThresholds> thresholds;
  std::optional<int64_t> serverTimeMs;
};

bool parseRemoteConfig(const char* json, std::size_t length, RemoteConfig& config);

struct ConfigApplyResult {
  bool newVersion = false;  // false: the node already runs this configuration
  uint8_t changed = settings_change::kNone;
  uint8_t refused = settings_change::kNone;  // parts outside the limits of the node
};

// Applies a configuration with a different version (IR-28). Each part is
// checked separately: one out-of-range value must not block the others.
ConfigApplyResult applyRemoteConfig(const RemoteConfig& config, NodeSettings& settings);

}  // namespace loza
