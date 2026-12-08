#include <unity.h>

#include <optional>

#include "threshold_monitor.h"

namespace {

constexpr loza::LocalThresholds kThresholds{1.0F, 35.0F, 18.0F};

loza::Measurement reading(std::optional<float> airC, std::optional<float> soilPct,
                          uint8_t flags = loza::quality::kOk) {
  loza::Measurement measurement;
  measurement.airTemperatureC = airC;
  measurement.soilMoisturePct = soilPct;
  measurement.qualityFlags = flags;
  return measurement;
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_normal_values_raise_nothing() {
  loza::ThresholdMonitor monitor;
  const loza::AlarmChange change = monitor.update(reading(20.0F, 30.0F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kNone, change.active);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kNone, change.raised);
}

void test_frost_is_raised_once() {
  loza::ThresholdMonitor monitor;
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kFrost,
                          monitor.update(reading(1.0F, 30.0F), kThresholds).raised);
  const loza::AlarmChange next = monitor.update(reading(0.2F, 30.0F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kFrost, next.active);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kNone, next.raised);
}

void test_alarm_ends_only_past_the_margin() {
  loza::ThresholdMonitor monitor;
  monitor.update(reading(0.5F, 30.0F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kFrost,
                          monitor.update(reading(1.4F, 30.0F), kThresholds).active);
  const loza::AlarmChange change = monitor.update(reading(1.6F, 30.0F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kNone, change.active);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kFrost, change.cleared);
}

void test_heat_and_dry_soil_together() {
  loza::ThresholdMonitor monitor;
  const loza::AlarmChange change = monitor.update(reading(35.0F, 17.9F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kHeat | loza::alarm::kSoilDry, change.raised);
  const loza::AlarmChange after = monitor.update(reading(34.0F, 18.5F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kHeat, after.cleared);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kSoilDry, after.active);  // 18.5 is inside the margin
}

void test_missing_value_keeps_alarm() {
  loza::ThresholdMonitor monitor;
  monitor.update(reading(-2.0F, 30.0F), kThresholds);
  const loza::AlarmChange change = monitor.update(reading(std::nullopt, 30.0F), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kFrost, change.active);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kNone, change.cleared);
}

void test_unreliable_reading_is_ignored() {
  loza::ThresholdMonitor monitor;
  TEST_ASSERT_EQUAL_UINT8(
      loza::alarm::kNone,
      monitor.update(reading(-35.0F, 30.0F, loza::quality::kOutOfRange), kThresholds).raised);
  TEST_ASSERT_EQUAL_UINT8(
      loza::alarm::kNone,
      monitor.update(reading(0.0F, 30.0F, loza::quality::kStuck), kThresholds).raised);
}

void test_sensor_error_on_soil_does_not_hide_frost() {
  loza::ThresholdMonitor monitor;
  const loza::AlarmChange change =
      monitor.update(reading(-1.0F, std::nullopt, loza::quality::kSensorError), kThresholds);
  TEST_ASSERT_EQUAL_UINT8(loza::alarm::kFrost, change.raised);
}

void test_describe_alarms() {
  char text[loza::kAlarmTextCapacity];
  TEST_ASSERT_EQUAL_STRING("none", loza::describeAlarms(loza::alarm::kNone, text));
  TEST_ASSERT_EQUAL_STRING("heat", loza::describeAlarms(loza::alarm::kHeat, text));
  TEST_ASSERT_EQUAL_STRING(
      "frost, heat, dry soil",
      loza::describeAlarms(loza::alarm::kFrost | loza::alarm::kHeat | loza::alarm::kSoilDry, text));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_normal_values_raise_nothing);
  RUN_TEST(test_frost_is_raised_once);
  RUN_TEST(test_alarm_ends_only_past_the_margin);
  RUN_TEST(test_heat_and_dry_soil_together);
  RUN_TEST(test_missing_value_keeps_alarm);
  RUN_TEST(test_unreliable_reading_is_ignored);
  RUN_TEST(test_sensor_error_on_soil_does_not_hide_frost);
  RUN_TEST(test_describe_alarms);
  return UNITY_END();
}
