#include <unity.h>

#include <cstring>

#include "remote_config.h"

namespace {

// The shape of GET /nodes/{id}/config of the Lab3 server. Some percentages are
// written as integers on purpose: JSON does not tell 0 from 0.0, so both must be read.
constexpr char kFullConfig[] = R"({
  "node_id": "3f2c1a9e-8b7d-4e6f-9a01-23456789abcd",
  "config_version": 3,
  "measurement_interval_s": 300,
  "calibration": {"soil_adc_dry": 3000, "soil_adc_wet": 1300,
                  "soil_moisture_dry_pct": 0, "soil_moisture_wet_pct": 48.5,
                  "leaf_wet_adc": 1900},
  "thresholds": {"frost_c": -1.5, "heat_c": 36.0, "soil_low_pct": 20},
  "server_time": "2026-12-08T14:05:00.123456Z"
})";

constexpr char kEmptyParts[] = R"({"config_version": 1, "measurement_interval_s": 900,
  "calibration": null, "thresholds": null, "server_time": "2026-12-08T14:05:00Z"})";

bool parse(const char* json, loza::RemoteConfig& config) {
  return loza::parseRemoteConfig(json, std::strlen(json), config);
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_parse_full_config() {
  loza::RemoteConfig config;
  TEST_ASSERT_TRUE(parse(kFullConfig, config));
  TEST_ASSERT_EQUAL_UINT32(3, config.configVersion);
  TEST_ASSERT_EQUAL_UINT32(300, config.measurementIntervalS);
  TEST_ASSERT_TRUE(config.calibration.has_value());
  TEST_ASSERT_EQUAL_UINT16(3000, config.calibration->soilAdcDry);
  TEST_ASSERT_EQUAL_FLOAT(0.0F, config.calibration->soilMoistureDryPct);
  TEST_ASSERT_EQUAL_FLOAT(48.5F, config.calibration->soilMoistureWetPct);
  TEST_ASSERT_TRUE(config.thresholds.has_value());
  TEST_ASSERT_EQUAL_FLOAT(-1.5F, config.thresholds->frostC);
  TEST_ASSERT_EQUAL_FLOAT(20.0F, config.thresholds->soilLowPct);
  TEST_ASSERT_TRUE(config.serverTimeMs.has_value());
  TEST_ASSERT_EQUAL_INT64(1796738700123LL, *config.serverTimeMs);
}

void test_parse_null_parts() {
  loza::RemoteConfig config;
  TEST_ASSERT_TRUE(parse(kEmptyParts, config));
  TEST_ASSERT_FALSE(config.calibration.has_value());
  TEST_ASSERT_FALSE(config.thresholds.has_value());
}

void test_parse_refuses_incomplete_answer() {
  loza::RemoteConfig config;
  TEST_ASSERT_FALSE(parse(R"({"measurement_interval_s": 900})", config));
  TEST_ASSERT_FALSE(parse(R"({"config_version": 1})", config));
  TEST_ASSERT_FALSE(parse("<html>Bad gateway</html>", config));
}

void test_calibration_with_adc_out_of_range_is_ignored() {
  loza::RemoteConfig config;
  TEST_ASSERT_TRUE(parse(R"({"config_version": 2, "measurement_interval_s": 900,
      "calibration": {"soil_adc_dry": 5000, "soil_adc_wet": 1300, "soil_moisture_dry_pct": 0,
                      "soil_moisture_wet_pct": 50, "leaf_wet_adc": 2000}})",
                         config));
  TEST_ASSERT_FALSE(config.calibration.has_value());
}

void test_apply_new_version() {
  loza::RemoteConfig config;
  parse(kFullConfig, config);
  loza::NodeSettings settings = loza::defaultSettings();
  const loza::ConfigApplyResult result = loza::applyRemoteConfig(config, settings);
  TEST_ASSERT_TRUE(result.newVersion);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kInterval | loza::settings_change::kCalibration |
                              loza::settings_change::kThresholds,
                          result.changed);
  TEST_ASSERT_EQUAL_UINT32(3, settings.configVersion);
  TEST_ASSERT_EQUAL_UINT32(300, settings.measurementIntervalS);
  TEST_ASSERT_EQUAL_FLOAT(36.0F, settings.thresholds.heatC);
}

void test_same_version_is_not_applied_again() {
  loza::RemoteConfig config;
  parse(kFullConfig, config);
  loza::NodeSettings settings = loza::defaultSettings();
  settings.configVersion = 3;
  settings.measurementIntervalS = 60;  // a local change made after the last sync
  const loza::ConfigApplyResult result = loza::applyRemoteConfig(config, settings);
  TEST_ASSERT_FALSE(result.newVersion);
  TEST_ASSERT_EQUAL_UINT32(60, settings.measurementIntervalS);
}

void test_null_parts_keep_local_values() {
  loza::RemoteConfig config;
  parse(kEmptyParts, config);
  loza::NodeSettings settings = loza::defaultSettings();
  settings.thresholds = loza::LocalThresholds{-3.0F, 30.0F, 10.0F};
  const loza::ConfigApplyResult result = loza::applyRemoteConfig(config, settings);
  TEST_ASSERT_TRUE(result.newVersion);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kNone, result.changed);
  TEST_ASSERT_EQUAL_FLOAT(-3.0F, settings.thresholds.frostC);
}

void test_invalid_part_is_refused_others_applied() {
  loza::RemoteConfig config;
  parse(kFullConfig, config);
  config.measurementIntervalS = 5;
  config.thresholds = loza::LocalThresholds{40.0F, 30.0F, 20.0F};
  loza::NodeSettings settings = loza::defaultSettings();
  const loza::ConfigApplyResult result = loza::applyRemoteConfig(config, settings);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kInterval | loza::settings_change::kThresholds,
                          result.refused);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kCalibration, result.changed);
  TEST_ASSERT_EQUAL_UINT32(900, settings.measurementIntervalS);
  TEST_ASSERT_EQUAL_UINT16(3000, settings.calibration.soilAdcDry);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_parse_full_config);
  RUN_TEST(test_parse_null_parts);
  RUN_TEST(test_parse_refuses_incomplete_answer);
  RUN_TEST(test_calibration_with_adc_out_of_range_is_ignored);
  RUN_TEST(test_apply_new_version);
  RUN_TEST(test_same_version_is_not_applied_again);
  RUN_TEST(test_null_parts_keep_local_values);
  RUN_TEST(test_invalid_part_is_refused_others_applied);
  return UNITY_END();
}
