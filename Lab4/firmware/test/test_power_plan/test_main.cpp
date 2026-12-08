#include <unity.h>

#include "power_plan.h"

namespace {

constexpr uint32_t kTimeoutMs = 60000;
constexpr uint32_t kBatchEvery = 3;

loza::RadioSchedule ecoSchedule() {
  loza::RadioSchedule schedule(kTimeoutMs);
  schedule.configure(loza::PowerMode::kEco, kBatchEvery);
  return schedule;
}

loza::SleepConditions idleEco(uint32_t untilNextMs) {
  return loza::SleepConditions{loza::PowerMode::kEco, false, false, untilNextMs};
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_normal_mode_keeps_radio_on() {
  loza::RadioSchedule schedule(kTimeoutMs);
  TEST_ASSERT_TRUE(schedule.step(0) == loza::RadioStep::kOn);
  TEST_ASSERT_TRUE(schedule.step(10 * kTimeoutMs) == loza::RadioStep::kOn);
}

void test_eco_waits_for_a_full_batch() {
  loza::RadioSchedule schedule = ecoSchedule();
  schedule.onMeasurement();
  schedule.onMeasurement();
  TEST_ASSERT_TRUE(schedule.step(1000) == loza::RadioStep::kOff);
  schedule.onMeasurement();
  TEST_ASSERT_TRUE(schedule.step(2000) == loza::RadioStep::kStarted);
  TEST_ASSERT_TRUE(schedule.step(3000) == loza::RadioStep::kOn);
}

void test_finished_session_starts_a_new_count() {
  loza::RadioSchedule schedule = ecoSchedule();
  for (uint32_t i = 0; i < kBatchEvery; ++i) {
    schedule.onMeasurement();
  }
  schedule.step(0);
  schedule.finishSession();
  TEST_ASSERT_EQUAL_UINT32(0, schedule.collected());
  TEST_ASSERT_TRUE(schedule.step(100) == loza::RadioStep::kOff);
}

void test_request_starts_session_at_once() {
  loza::RadioSchedule schedule = ecoSchedule();
  schedule.onMeasurement();
  schedule.requestSession();
  TEST_ASSERT_TRUE(schedule.step(0) == loza::RadioStep::kStarted);
}

void test_request_during_session_is_served_by_it() {
  loza::RadioSchedule schedule = ecoSchedule();
  schedule.requestSession();
  schedule.step(0);
  schedule.requestSession();
  schedule.step(10);
  schedule.finishSession();
  TEST_ASSERT_TRUE(schedule.step(20) == loza::RadioStep::kOff);
}

void test_timed_out_session_waits_for_next_measurement() {
  loza::RadioSchedule schedule = ecoSchedule();
  for (uint32_t i = 0; i < kBatchEvery; ++i) {
    schedule.onMeasurement();
  }
  schedule.step(0);
  TEST_ASSERT_TRUE(schedule.step(kTimeoutMs - 1) == loza::RadioStep::kOn);
  TEST_ASSERT_TRUE(schedule.step(kTimeoutMs) == loza::RadioStep::kTimedOut);
  TEST_ASSERT_TRUE(schedule.step(kTimeoutMs + 1000) == loza::RadioStep::kOff);
  schedule.onMeasurement();  // the data is still unsent: try again
  TEST_ASSERT_TRUE(schedule.step(kTimeoutMs + 2000) == loza::RadioStep::kStarted);
}

void test_session_timeout_survives_counter_wrap() {
  loza::RadioSchedule schedule = ecoSchedule();
  schedule.requestSession();
  const uint32_t start = 0xFFFFFF00U;
  schedule.step(start);
  TEST_ASSERT_TRUE(schedule.step(start + 1000) == loza::RadioStep::kOn);
  TEST_ASSERT_TRUE(schedule.step(start + kTimeoutMs) == loza::RadioStep::kTimedOut);
}

void test_sleep_only_in_idle_eco_mode() {
  TEST_ASSERT_EQUAL_UINT32(5000, loza::plannedSleepMs(idleEco(5000)));
  TEST_ASSERT_EQUAL_UINT32(
      0, loza::plannedSleepMs(loza::SleepConditions{loza::PowerMode::kNormal, false, false, 5000}));
  TEST_ASSERT_EQUAL_UINT32(
      0, loza::plannedSleepMs(loza::SleepConditions{loza::PowerMode::kEco, true, false, 5000}));
  TEST_ASSERT_EQUAL_UINT32(
      0, loza::plannedSleepMs(loza::SleepConditions{loza::PowerMode::kEco, false, true, 5000}));
}

void test_short_pause_is_not_worth_sleeping() {
  TEST_ASSERT_EQUAL_UINT32(0, loza::plannedSleepMs(idleEco(0)));
  TEST_ASSERT_EQUAL_UINT32(0, loza::plannedSleepMs(idleEco(49)));
  TEST_ASSERT_EQUAL_UINT32(50, loza::plannedSleepMs(idleEco(50)));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_normal_mode_keeps_radio_on);
  RUN_TEST(test_eco_waits_for_a_full_batch);
  RUN_TEST(test_finished_session_starts_a_new_count);
  RUN_TEST(test_request_starts_session_at_once);
  RUN_TEST(test_request_during_session_is_served_by_it);
  RUN_TEST(test_timed_out_session_waits_for_next_measurement);
  RUN_TEST(test_session_timeout_survives_counter_wrap);
  RUN_TEST(test_sleep_only_in_idle_eco_mode);
  RUN_TEST(test_short_pause_is_not_worth_sleeping);
  return UNITY_END();
}
