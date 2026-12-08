#include <unity.h>

#include "interval_timer.h"

using loza::IntervalTimer;

void setUp() {}
void tearDown() {}

void test_fires_once_per_period() {
  IntervalTimer timer(1000);
  timer.restart(0);
  TEST_ASSERT_FALSE(timer.poll(999));
  TEST_ASSERT_TRUE(timer.poll(1000));
  TEST_ASSERT_FALSE(timer.poll(1500));
  TEST_ASSERT_TRUE(timer.poll(2000));
}

void test_expire_makes_timer_due_now() {
  IntervalTimer timer(1000);
  timer.expire(500);
  TEST_ASSERT_TRUE(timer.poll(500));
  TEST_ASSERT_FALSE(timer.poll(501));
}

void test_late_poll_keeps_the_grid() {
  IntervalTimer timer(1000);
  timer.restart(0);
  TEST_ASSERT_TRUE(timer.poll(1300));  // late by 300 ms
  TEST_ASSERT_EQUAL_UINT32(700, timer.remainingMs(1300));
  TEST_ASSERT_TRUE(timer.poll(2000));
}

void test_missed_periods_fire_once() {
  IntervalTimer timer(1000);
  timer.restart(0);
  TEST_ASSERT_TRUE(timer.poll(5500));
  TEST_ASSERT_FALSE(timer.poll(5600));
  TEST_ASSERT_TRUE(timer.poll(6000));
}

void test_counter_wrap_around() {
  IntervalTimer timer(1000);
  const uint32_t beforeWrap = UINT32_MAX - 499;
  timer.restart(beforeWrap);
  TEST_ASSERT_FALSE(timer.poll(beforeWrap + 999));  // wraps to 499
  TEST_ASSERT_TRUE(timer.poll(beforeWrap + 1000));
}

void test_remaining_time() {
  IntervalTimer timer(1000);
  timer.restart(100);
  TEST_ASSERT_EQUAL_UINT32(1000, timer.remainingMs(100));
  TEST_ASSERT_EQUAL_UINT32(250, timer.remainingMs(850));
  TEST_ASSERT_EQUAL_UINT32(0, timer.remainingMs(5000));
}

void test_set_period_applies_to_current_deadline() {
  IntervalTimer timer(1000);
  timer.restart(0);
  timer.setPeriod(300);
  TEST_ASSERT_EQUAL_UINT32(300, timer.periodMs());
  TEST_ASSERT_TRUE(timer.poll(300));
}

void test_zero_period_is_raised_to_minimum() {
  IntervalTimer timer(0);
  TEST_ASSERT_EQUAL_UINT32(1, timer.periodMs());
  timer.restart(0);
  TEST_ASSERT_FALSE(timer.poll(0));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_fires_once_per_period);
  RUN_TEST(test_expire_makes_timer_due_now);
  RUN_TEST(test_late_poll_keeps_the_grid);
  RUN_TEST(test_missed_periods_fire_once);
  RUN_TEST(test_counter_wrap_around);
  RUN_TEST(test_remaining_time);
  RUN_TEST(test_set_period_applies_to_current_deadline);
  RUN_TEST(test_zero_period_is_raised_to_minimum);
  return UNITY_END();
}
