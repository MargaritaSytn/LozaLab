#include <unity.h>

#include "measurement_processor.h"

using loza::Measurement;
using loza::MeasurementProcessor;
using loza::RawSample;
namespace quality = loza::quality;

namespace {

constexpr loza::SensorCalibration kDemo{3100, 1250, 0.0F, 50.0F, 2000};
constexpr uint32_t kTenSeconds = 10000;
constexpr uint32_t kHour = 3600000;

RawSample sample(float temperature, float humidity, uint16_t soilAdc, uint16_t leafAdc) {
  RawSample raw;
  raw.climateOk = true;
  raw.airTemperatureC = temperature;
  raw.airHumidityPct = humidity;
  raw.soilAdc = soilAdc;
  raw.leafAdc = leafAdc;
  return raw;
}

RawSample failedClimate(uint16_t soilAdc, uint16_t leafAdc) {
  RawSample raw = sample(0.0F, 0.0F, soilAdc, leafAdc);
  raw.climateOk = false;
  return raw;
}

Measurement processSame(MeasurementProcessor& processor, const RawSample& raw, uint32_t nowMs) {
  const RawSample series[] = {raw, raw, raw};
  return processor.process(series, 3, nowMs);
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_median_and_calibration() {
  MeasurementProcessor processor(kDemo);
  const RawSample series[] = {sample(21.0F, 70.0F, 2175, 2500), sample(35.0F, 71.0F, 2170, 2600),
                              sample(21.2F, 69.0F, 2180, 1000)};
  const Measurement result = processor.process(series, 3, 0);
  TEST_ASSERT_EQUAL_FLOAT(21.2F, *result.airTemperatureC);  // the 35 °C spike is filtered
  TEST_ASSERT_EQUAL_FLOAT(70.0F, *result.airHumidityPct);
  TEST_ASSERT_EQUAL_FLOAT(25.0F, *result.soilMoisturePct);
  TEST_ASSERT_TRUE(*result.leafIsWet);  // median ADC 2500 >= 2000
  TEST_ASSERT_EQUAL_UINT8(quality::kOk, result.qualityFlags);
}

void test_median_adc_codes_are_kept_for_the_log() {
  MeasurementProcessor processor(kDemo);
  const RawSample series[] = {sample(21.0F, 70.0F, 2175, 2500), sample(21.0F, 70.0F, 2170, 2600),
                              sample(21.0F, 70.0F, 2180, 1000)};
  processor.process(series, 3, 0);
  TEST_ASSERT_EQUAL_FLOAT(2175.0F, *processor.lastAdc().soil);
  TEST_ASSERT_EQUAL_FLOAT(2500.0F, *processor.lastAdc().leaf);
  // A code at the rail gives no moisture, but the code itself is still shown.
  processSame(processor, sample(21.0F, 70.0F, 0, 0), kTenSeconds);
  TEST_ASSERT_EQUAL_FLOAT(0.0F, *processor.lastAdc().soil);
}

void test_one_failed_dht_read_is_skipped() {
  MeasurementProcessor processor(kDemo);
  const RawSample series[] = {failedClimate(2175, 0), sample(20.0F, 60.0F, 2175, 0),
                              sample(22.0F, 64.0F, 2175, 0)};
  const Measurement result = processor.process(series, 3, 0);
  TEST_ASSERT_EQUAL_FLOAT(21.0F, *result.airTemperatureC);
  TEST_ASSERT_EQUAL_UINT8(quality::kOk, result.qualityFlags);
}

void test_silent_dht_is_sensor_error() {
  MeasurementProcessor processor(kDemo);
  const Measurement result = processSame(processor, failedClimate(2175, 0), 0);
  TEST_ASSERT_FALSE(result.airTemperatureC.has_value());
  TEST_ASSERT_FALSE(result.airHumidityPct.has_value());
  TEST_ASSERT_TRUE(result.soilMoisturePct.has_value());
  TEST_ASSERT_EQUAL_UINT8(quality::kSensorError, result.qualityFlags);
}

void test_soil_adc_at_rail_is_sensor_error() {
  MeasurementProcessor processor(kDemo);
  const Measurement result = processSame(processor, sample(20.0F, 60.0F, 4095, 0), 0);
  TEST_ASSERT_FALSE(result.soilMoisturePct.has_value());
  TEST_ASSERT_TRUE(result.airTemperatureC.has_value());
  TEST_ASSERT_EQUAL_UINT8(quality::kSensorError, result.qualityFlags);
}

void test_implausible_temperature_is_out_of_range() {
  MeasurementProcessor processor(kDemo);
  const Measurement result = processSame(processor, sample(55.0F, 20.0F, 2175, 0), 0);
  TEST_ASSERT_EQUAL_FLOAT(55.0F, *result.airTemperatureC);  // kept, but flagged
  TEST_ASSERT_EQUAL_UINT8(quality::kOutOfRange, result.qualityFlags);
}

void test_soil_outside_calibration_is_out_of_range() {
  MeasurementProcessor processor(kDemo);
  const Measurement result = processSame(processor, sample(20.0F, 60.0F, 3400, 0), 0);
  TEST_ASSERT_TRUE(*result.soilMoisturePct < 0.0F);
  TEST_ASSERT_EQUAL_UINT8(quality::kOutOfRange, result.qualityFlags);
}

void test_jump_is_flagged_once() {
  MeasurementProcessor processor(kDemo);
  processSame(processor, sample(22.0F, 60.0F, 2175, 0), 0);
  const Measurement jump = processSame(processor, sample(36.0F, 60.0F, 2175, 0), kTenSeconds);
  const Measurement next = processSame(processor, sample(36.0F, 60.0F, 2175, 0), 2 * kTenSeconds);
  TEST_ASSERT_EQUAL_UINT8(quality::kOutOfRange, jump.qualityFlags);
  TEST_ASSERT_EQUAL_UINT8(quality::kOk, next.qualityFlags);
}

void test_frozen_values_are_stuck_after_six_hours() {
  MeasurementProcessor processor(kDemo);
  const RawSample frozen = sample(18.3F, 77.0F, 2175, 0);
  TEST_ASSERT_EQUAL_UINT8(quality::kOk, processSame(processor, frozen, 0).qualityFlags);
  TEST_ASSERT_EQUAL_UINT8(quality::kStuck, processSame(processor, frozen, 6 * kHour).qualityFlags);
}

void test_new_calibration_is_not_a_fast_change() {
  MeasurementProcessor processor(kDemo);
  processSame(processor, sample(20.0F, 60.0F, 2175, 0), 0);
  loza::SensorCalibration shifted = kDemo;
  shifted.soilMoistureWetPct = 90.0F;
  processor.setCalibration(shifted);
  const Measurement result = processSame(processor, sample(20.0F, 60.0F, 2175, 0), kTenSeconds);
  TEST_ASSERT_EQUAL_FLOAT(45.0F, *result.soilMoisturePct);
  TEST_ASSERT_EQUAL_UINT8(quality::kOk, result.qualityFlags);
}

void test_flags_of_different_sensors_combine() {
  MeasurementProcessor processor(kDemo);
  const Measurement result = processSame(processor, failedClimate(0, 0), 0);
  TEST_ASSERT_EQUAL_UINT8(quality::kSensorError, result.qualityFlags);
  TEST_ASSERT_FALSE(*result.leafIsWet);

  const Measurement mixed = processSame(processor, sample(60.0F, 50.0F, 4095, 0), kHour);
  TEST_ASSERT_EQUAL_UINT8(quality::kSensorError | quality::kOutOfRange, mixed.qualityFlags);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_median_and_calibration);
  RUN_TEST(test_median_adc_codes_are_kept_for_the_log);
  RUN_TEST(test_one_failed_dht_read_is_skipped);
  RUN_TEST(test_silent_dht_is_sensor_error);
  RUN_TEST(test_soil_adc_at_rail_is_sensor_error);
  RUN_TEST(test_implausible_temperature_is_out_of_range);
  RUN_TEST(test_soil_outside_calibration_is_out_of_range);
  RUN_TEST(test_jump_is_flagged_once);
  RUN_TEST(test_frozen_values_are_stuck_after_six_hours);
  RUN_TEST(test_new_calibration_is_not_a_fast_change);
  RUN_TEST(test_flags_of_different_sensors_combine);
  return UNITY_END();
}
