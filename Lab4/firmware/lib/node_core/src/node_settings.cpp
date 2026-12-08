#include "node_settings.h"

#include <cctype>
#include <cstring>

#include "batch_codec.h"
#include "settings_limits.h"
#include "text.h"

namespace loza {

namespace {

// Limits of the server schema NodeThresholds (Lab3/app/schemas/nodes.py).
constexpr float kThresholdMinC = -40.0F;
constexpr float kThresholdMaxC = 80.0F;
constexpr float kPercentMin = 0.0F;
constexpr float kPercentMax = 100.0F;

constexpr std::size_t kMinWifiPasswordLength = 8;
constexpr std::size_t kMinDeviceKeyLength = 20;
constexpr std::size_t kUuidLength = 36;

bool isTemperature(float value) { return value >= kThresholdMinC && value <= kThresholdMaxC; }
bool isPercent(float value) { return value >= kPercentMin && value <= kPercentMax; }

// Positions of the dashes in the 8-4-4-4-12 layout of a UUID.
constexpr std::size_t kUuidDashes[] = {8, 13, 18, 23};

bool isUuidDashPosition(std::size_t index) {
  for (const std::size_t dash : kUuidDashes) {
    if (index == dash) {
      return true;
    }
  }
  return false;
}

}  // namespace

NodeSettings defaultSettings() {
  NodeSettings settings{};
  settings.measurementIntervalS = kDefaultIntervalS;
  settings.calibration = kDefaultCalibration;
  settings.thresholds = kDefaultThresholds;
  settings.configVersion = 0;
  settings.powerMode = PowerMode::kNormal;
  settings.batchEvery = kDefaultBatchEvery;
  return settings;
}

bool isValidInterval(uint32_t seconds) {
  return seconds >= kMinIntervalS && seconds <= kMaxIntervalS;
}

bool isValid(const LocalThresholds& thresholds) {
  return isTemperature(thresholds.frostC) && isTemperature(thresholds.heatC) &&
         thresholds.frostC < thresholds.heatC && isPercent(thresholds.soilLowPct);
}

bool isValidChannel(uint32_t channel) { return channel <= kMaxWifiChannel; }

bool isValidBatchEvery(uint32_t measurements) {
  return measurements >= 1 && measurements <= kMaxBatchSize;
}

bool isValidWifiPassword(const char* password) {
  const std::size_t length = std::strlen(password);
  return length == 0 || (length >= kMinWifiPasswordLength && length < kWifiPasswordCapacity);
}

bool isValidServerUrl(const char* url) {
  if (!startsWith(url, "http://") && !startsWith(url, "https://")) {
    return false;
  }
  const std::size_t length = std::strlen(url);
  if (length >= kBaseUrlCapacity) {
    return false;
  }
  for (std::size_t i = 0; i < length; ++i) {
    if (std::isspace(static_cast<unsigned char>(url[i]))) {
      return false;
    }
  }
  return true;
}

bool isUuid(const char* text) {
  if (std::strlen(text) != kUuidLength) {
    return false;
  }
  for (std::size_t i = 0; i < kUuidLength; ++i) {
    const bool valid = isUuidDashPosition(i) ? text[i] == '-'
                                             : std::isxdigit(static_cast<unsigned char>(text[i]));
    if (!valid) {
      return false;
    }
  }
  return true;
}

bool isValidDeviceKey(const char* key) {
  const std::size_t length = std::strlen(key);
  if (length < kMinDeviceKeyLength || length >= kDeviceKeyCapacity) {
    return false;
  }
  for (std::size_t i = 0; i < length; ++i) {
    const char symbol = key[i];
    if (!std::isalnum(static_cast<unsigned char>(symbol)) && symbol != '-' && symbol != '_') {
      return false;
    }
  }
  return true;
}

}  // namespace loza
