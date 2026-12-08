#include <unity.h>

#include "retry_backoff.h"

using loza::RetryBackoff;

namespace {
constexpr uint32_t kNoJitter = 0;            // the lowest delay of the range
constexpr uint32_t kFullJitter = UINT32_MAX;  // gives the upper part of the range
}  // namespace

void setUp() {}
void tearDown() {}

void test_delay_doubles_after_each_failure() {
  RetryBackoff backoff(1000, 60000);
  TEST_ASSERT_EQUAL_UINT32(500, backoff.nextDelayMs(kNoJitter));
  TEST_ASSERT_EQUAL_UINT32(1000, backoff.nextDelayMs(kNoJitter));
  TEST_ASSERT_EQUAL_UINT32(2000, backoff.nextDelayMs(kNoJitter));
  TEST_ASSERT_EQUAL_UINT32(3, backoff.failures());
}

void test_delay_stays_within_half_and_full_value() {
  RetryBackoff backoff(1000, 60000);
  for (uint32_t random = 0; random < 2000; random += 97) {
    backoff.reset();
    const uint32_t delay = backoff.nextDelayMs(random);
    TEST_ASSERT_TRUE(delay >= 500 && delay <= 1000);
  }
}

void test_delay_is_capped() {
  RetryBackoff backoff(1000, 60000);
  for (int i = 0; i < 40; ++i) {  // far beyond the 32 bits of a shift
    backoff.nextDelayMs(kNoJitter);
  }
  TEST_ASSERT_EQUAL_UINT32(30000, backoff.nextDelayMs(kNoJitter));
  TEST_ASSERT_TRUE(backoff.nextDelayMs(kFullJitter) <= 60000);
}

void test_reset_starts_from_base_delay() {
  RetryBackoff backoff(1000, 60000);
  backoff.nextDelayMs(kNoJitter);
  backoff.nextDelayMs(kNoJitter);
  backoff.reset();
  TEST_ASSERT_EQUAL_UINT32(500, backoff.nextDelayMs(kNoJitter));
}

void test_limit_below_base_is_raised_to_base() {
  RetryBackoff backoff(1000, 10);
  TEST_ASSERT_EQUAL_UINT32(500, backoff.nextDelayMs(kNoJitter));
  TEST_ASSERT_EQUAL_UINT32(500, backoff.nextDelayMs(kNoJitter));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_delay_doubles_after_each_failure);
  RUN_TEST(test_delay_stays_within_half_and_full_value);
  RUN_TEST(test_delay_is_capped);
  RUN_TEST(test_reset_starts_from_base_delay);
  RUN_TEST(test_limit_below_base_is_raised_to_base);
  return UNITY_END();
}
