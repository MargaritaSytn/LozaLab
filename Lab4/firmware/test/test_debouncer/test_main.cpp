#include <unity.h>

#include "debouncer.h"

namespace {
constexpr uint32_t kSettleMs = 50;
}

void setUp() {}
void tearDown() {}

void test_steady_press_gives_one_event() {
  loza::Debouncer button(kSettleMs);
  TEST_ASSERT_FALSE(button.update(true, 1000));
  TEST_ASSERT_FALSE(button.update(true, 1049));
  TEST_ASSERT_TRUE(button.update(true, 1050));
  TEST_ASSERT_FALSE(button.update(true, 1100));  // held down: no repeat
  TEST_ASSERT_FALSE(button.update(true, 5000));
}

void test_bounce_is_ignored() {
  loza::Debouncer button(kSettleMs);
  button.update(true, 1000);
  button.update(false, 1010);
  button.update(true, 1020);
  TEST_ASSERT_FALSE(button.update(true, 1060));  // only 40 ms since the last change
  TEST_ASSERT_TRUE(button.update(true, 1070));
}

void test_short_glitch_gives_nothing() {
  loza::Debouncer button(kSettleMs);
  button.update(true, 1000);
  button.update(false, 1020);
  TEST_ASSERT_FALSE(button.update(false, 2000));
}

void test_release_and_second_press() {
  loza::Debouncer button(kSettleMs);
  button.update(true, 0);
  TEST_ASSERT_TRUE(button.update(true, 50));
  button.update(false, 100);
  TEST_ASSERT_FALSE(button.update(false, 150));  // release is not an event
  button.update(true, 200);
  TEST_ASSERT_TRUE(button.update(true, 250));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_steady_press_gives_one_event);
  RUN_TEST(test_bounce_is_ignored);
  RUN_TEST(test_short_glitch_gives_nothing);
  RUN_TEST(test_release_and_second_press);
  return UNITY_END();
}
