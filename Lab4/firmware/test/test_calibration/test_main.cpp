#include <unity.h>

#include "calibration.h"

using loza::SensorCalibration;

namespace {
// The calibration of the demo nodes on the server (Lab3/scripts/seed_demo.py).
constexpr SensorCalibration kDemo{3100, 1250, 0.0F, 50.0F, 2000};
}  // namespace

void setUp() {}
void tearDown() {}

void test_calibration_points_map_to_their_moisture() {
  TEST_ASSERT_EQUAL_FLOAT(0.0F, loza::soilMoisturePct(kDemo, 3100.0F));
  TEST_ASSERT_EQUAL_FLOAT(50.0F, loza::soilMoisturePct(kDemo, 1250.0F));
}

void test_moisture_between_points_is_linear() {
  // (3100 - 2175) / (3100 - 1250) = 0.5 of the 0..50 % span.
  TEST_ASSERT_EQUAL_FLOAT(25.0F, loza::soilMoisturePct(kDemo, 2175.0F));
}

void test_value_beyond_dry_point_is_not_clamped() {
  TEST_ASSERT_TRUE(loza::soilMoisturePct(kDemo, 3300.0F) < 0.0F);
}

void test_sensor_with_rising_output_is_supported() {
  const SensorCalibration rising{800, 3000, 5.0F, 45.0F, 2000};
  TEST_ASSERT_EQUAL_FLOAT(25.0F, loza::soilMoisturePct(rising, 1900.0F));
}

void test_leaf_is_wet_from_threshold() {
  TEST_ASSERT_FALSE(loza::leafIsWet(kDemo, 1999.0F));
  TEST_ASSERT_TRUE(loza::leafIsWet(kDemo, 2000.0F));
}

void test_adc_rails_mean_broken_wire() {
  TEST_ASSERT_TRUE(loza::adcAtRail(0.0F));
  TEST_ASSERT_TRUE(loza::adcAtRail(4095.0F));
  TEST_ASSERT_FALSE(loza::adcAtRail(2048.0F));
}

void test_valid_calibrations() {
  TEST_ASSERT_TRUE(loza::isValid(kDemo));
  TEST_ASSERT_TRUE(loza::isValid(loza::kDefaultCalibration));
}

void test_invalid_calibrations() {
  SensorCalibration samePoints = kDemo;
  samePoints.soilAdcWet = samePoints.soilAdcDry;
  SensorCalibration reversedPct = kDemo;
  reversedPct.soilMoistureDryPct = 60.0F;
  SensorCalibration adcTooHigh = kDemo;
  adcTooHigh.leafWetAdc = 5000;
  SensorCalibration notPercent = kDemo;
  notPercent.soilMoistureWetPct = 120.0F;
  TEST_ASSERT_FALSE(loza::isValid(samePoints));
  TEST_ASSERT_FALSE(loza::isValid(reversedPct));
  TEST_ASSERT_FALSE(loza::isValid(adcTooHigh));
  TEST_ASSERT_FALSE(loza::isValid(notPercent));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_calibration_points_map_to_their_moisture);
  RUN_TEST(test_moisture_between_points_is_linear);
  RUN_TEST(test_value_beyond_dry_point_is_not_clamped);
  RUN_TEST(test_sensor_with_rising_output_is_supported);
  RUN_TEST(test_leaf_is_wet_from_threshold);
  RUN_TEST(test_adc_rails_mean_broken_wire);
  RUN_TEST(test_valid_calibrations);
  RUN_TEST(test_invalid_calibrations);
  return UNITY_END();
}
