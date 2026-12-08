#include "remote_config.h"

#include <ArduinoJson.h>

#include "json_arena.h"
#include "utc_clock.h"

namespace loza {

namespace {

bool fitsAdc(JsonVariantConst value) {
  return value.is<uint16_t>() && value.as<uint16_t>() <= kAdcMax;
}

std::optional<SensorCalibration> readCalibration(JsonVariantConst source) {
  if (!source.is<JsonObjectConst>() || !fitsAdc(source["soil_adc_dry"]) ||
      !fitsAdc(source["soil_adc_wet"]) || !fitsAdc(source["leaf_wet_adc"]) ||
      !source["soil_moisture_dry_pct"].is<float>() ||
      !source["soil_moisture_wet_pct"].is<float>()) {
    return std::nullopt;
  }
  return SensorCalibration{source["soil_adc_dry"].as<uint16_t>(),
                           source["soil_adc_wet"].as<uint16_t>(),
                           source["soil_moisture_dry_pct"].as<float>(),
                           source["soil_moisture_wet_pct"].as<float>(),
                           source["leaf_wet_adc"].as<uint16_t>()};
}

std::optional<LocalThresholds> readThresholds(JsonVariantConst source) {
  if (!source.is<JsonObjectConst>() || !source["frost_c"].is<float>() ||
      !source["heat_c"].is<float>() || !source["soil_low_pct"].is<float>()) {
    return std::nullopt;
  }
  return LocalThresholds{source["frost_c"].as<float>(), source["heat_c"].as<float>(),
                         source["soil_low_pct"].as<float>()};
}

bool sameCalibration(const SensorCalibration& a, const SensorCalibration& b) {
  return a.soilAdcDry == b.soilAdcDry && a.soilAdcWet == b.soilAdcWet &&
         a.soilMoistureDryPct == b.soilMoistureDryPct &&
         a.soilMoistureWetPct == b.soilMoistureWetPct && a.leafWetAdc == b.leafWetAdc;
}

bool sameThresholds(const LocalThresholds& a, const LocalThresholds& b) {
  return a.frostC == b.frostC && a.heatC == b.heatC && a.soilLowPct == b.soilLowPct;
}

}  // namespace

bool parseRemoteConfig(const char* json, std::size_t length, RemoteConfig& config) {
  jsonArena().reset();
  JsonDocument document(&jsonArena());
  if (deserializeJson(document, json, length) != DeserializationError::Ok ||
      !document["config_version"].is<uint32_t>() ||
      !document["measurement_interval_s"].is<uint32_t>()) {
    return false;
  }
  config.configVersion = document["config_version"].as<uint32_t>();
  config.measurementIntervalS = document["measurement_interval_s"].as<uint32_t>();
  config.calibration = readCalibration(document["calibration"]);
  config.thresholds = readThresholds(document["thresholds"]);
  int64_t serverTimeMs = 0;
  const char* serverTime = document["server_time"] | "";
  if (parseIsoUtc(serverTime, serverTimeMs)) {
    config.serverTimeMs = serverTimeMs;
  }
  return true;
}

ConfigApplyResult applyRemoteConfig(const RemoteConfig& config, NodeSettings& settings) {
  ConfigApplyResult result;
  if (config.configVersion == settings.configVersion) {
    return result;
  }
  result.newVersion = true;
  settings.configVersion = config.configVersion;

  if (!isValidInterval(config.measurementIntervalS)) {
    result.refused |= settings_change::kInterval;
  } else if (config.measurementIntervalS != settings.measurementIntervalS) {
    settings.measurementIntervalS = config.measurementIntervalS;
    result.changed |= settings_change::kInterval;
  }

  if (config.calibration) {
    if (!isValid(*config.calibration)) {
      result.refused |= settings_change::kCalibration;
    } else if (!sameCalibration(*config.calibration, settings.calibration)) {
      settings.calibration = *config.calibration;
      result.changed |= settings_change::kCalibration;
    }
  }

  if (config.thresholds) {
    if (!isValid(*config.thresholds)) {
      result.refused |= settings_change::kThresholds;
    } else if (!sameThresholds(*config.thresholds, settings.thresholds)) {
      settings.thresholds = *config.thresholds;
      result.changed |= settings_change::kThresholds;
    }
  }
  return result;
}

}  // namespace loza
