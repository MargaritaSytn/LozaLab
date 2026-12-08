#include <unity.h>

#include "led_pattern.h"

void setUp() {}
void tearDown() {}

void test_alarm_wins_over_offline() {
  TEST_ASSERT_TRUE(loza::selectLedPattern(true, false) == loza::LedPattern::kAlarm);
  TEST_ASSERT_TRUE(loza::selectLedPattern(false, false) == loza::LedPattern::kOffline);
  TEST_ASSERT_TRUE(loza::selectLedPattern(false, true) == loza::LedPattern::kHeartbeat);
}

void test_heartbeat_is_a_short_flash() {
  TEST_ASSERT_TRUE(loza::isLedOn(loza::LedPattern::kHeartbeat, 0));
  TEST_ASSERT_TRUE(loza::isLedOn(loza::LedPattern::kHeartbeat, 49));
  TEST_ASSERT_FALSE(loza::isLedOn(loza::LedPattern::kHeartbeat, 50));
  TEST_ASSERT_FALSE(loza::isLedOn(loza::LedPattern::kHeartbeat, 4999));
  TEST_ASSERT_TRUE(loza::isLedOn(loza::LedPattern::kHeartbeat, 5000));
}

void test_alarm_blinks_fast() {
  TEST_ASSERT_TRUE(loza::isLedOn(loza::LedPattern::kAlarm, 100));
  TEST_ASSERT_FALSE(loza::isLedOn(loza::LedPattern::kAlarm, 300));
  TEST_ASSERT_TRUE(loza::isLedOn(loza::LedPattern::kAlarm, 600));
}

void test_offline_flashes_every_second() {
  TEST_ASSERT_TRUE(loza::isLedOn(loza::LedPattern::kOffline, 2050));
  TEST_ASSERT_FALSE(loza::isLedOn(loza::LedPattern::kOffline, 2500));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_alarm_wins_over_offline);
  RUN_TEST(test_heartbeat_is_a_short_flash);
  RUN_TEST(test_alarm_blinks_fast);
  RUN_TEST(test_offline_flashes_every_second);
  return UNITY_END();
}
