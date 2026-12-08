#include <unity.h>

#include "signal_checks.h"

using loza::StepCheck;
using loza::StuckDetector;

namespace {
constexpr uint32_t kMinute = 60000;
constexpr uint32_t kHour = 60 * kMinute;
}  // namespace

void setUp() {}
void tearDown() {}

void test_first_reading_is_never_too_fast() {
  StepCheck check(2.0F);
  TEST_ASSERT_FALSE(check.isTooFast(40.0F, 0));
}

void test_change_is_compared_with_elapsed_time() {
  StepCheck check(2.0F);  // 2 units per minute
  check.isTooFast(20.0F, 0);
  TEST_ASSERT_FALSE(check.isTooFast(24.0F, 2 * kMinute));  // 4 in 2 min: allowed
  TEST_ASSERT_TRUE(check.isTooFast(30.0F, 3 * kMinute));   // 6 in 1 min: too fast
}

void test_new_level_is_accepted_on_next_reading() {
  StepCheck check(2.0F);
  check.isTooFast(22.0F, 0);
  TEST_ASSERT_TRUE(check.isTooFast(36.0F, 10000));
  TEST_ASSERT_FALSE(check.isTooFast(36.0F, 20000));
}

void test_readings_in_the_same_moment_use_one_second() {
  StepCheck check(60.0F);  // 1 unit per second
  check.isTooFast(10.0F, 5000);
  TEST_ASSERT_FALSE(check.isTooFast(10.5F, 5000));
  TEST_ASSERT_TRUE(check.isTooFast(12.0F, 5000));
}

void test_reset_forgets_previous_value() {
  StepCheck check(2.0F);
  check.isTooFast(10.0F, 0);
  check.reset();
  TEST_ASSERT_FALSE(check.isTooFast(90.0F, 1000));
}

void test_value_frozen_for_whole_window_is_stuck() {
  StuckDetector detector(0.05F, 6 * kHour);
  TEST_ASSERT_FALSE(detector.isStuck(21.3F, 0));
  TEST_ASSERT_FALSE(detector.isStuck(21.3F, 6 * kHour - 1));
  TEST_ASSERT_TRUE(detector.isStuck(21.3F, 6 * kHour));
}

void test_noise_above_tolerance_restarts_window() {
  StuckDetector detector(0.05F, 6 * kHour);
  detector.isStuck(21.3F, 0);
  TEST_ASSERT_FALSE(detector.isStuck(21.4F, 5 * kHour));
  TEST_ASSERT_FALSE(detector.isStuck(21.4F, 10 * kHour));
  TEST_ASSERT_TRUE(detector.isStuck(21.4F, 11 * kHour));
}

void test_change_within_tolerance_does_not_restart_window() {
  StuckDetector detector(0.5F, kHour);
  detector.isStuck(2048.0F, 0);
  TEST_ASSERT_TRUE(detector.isStuck(2048.4F, kHour));
}

void test_stuck_reset() {
  StuckDetector detector(0.05F, kHour);
  detector.isStuck(5.0F, 0);
  detector.reset();
  TEST_ASSERT_FALSE(detector.isStuck(5.0F, 2 * kHour));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_first_reading_is_never_too_fast);
  RUN_TEST(test_change_is_compared_with_elapsed_time);
  RUN_TEST(test_new_level_is_accepted_on_next_reading);
  RUN_TEST(test_readings_in_the_same_moment_use_one_second);
  RUN_TEST(test_reset_forgets_previous_value);
  RUN_TEST(test_value_frozen_for_whole_window_is_stuck);
  RUN_TEST(test_noise_above_tolerance_restarts_window);
  RUN_TEST(test_change_within_tolerance_does_not_restart_window);
  RUN_TEST(test_stuck_reset);
  return UNITY_END();
}
