#include <unity.h>

#include "utc_clock.h"

using loza::UtcClock;

namespace {

void assertIso(const char* expected, int64_t epochMs) {
  char text[loza::kIsoTimestampSize];
  loza::formatIsoUtc(epochMs, text);
  TEST_ASSERT_EQUAL_STRING(expected, text);
}

}  // namespace

void setUp() {}
void tearDown() {}

// Expected values were computed with Python's datetime.fromtimestamp(..., timezone.utc).
void test_format_epoch_start() { assertIso("1970-01-01T00:00:00Z", 0); }

void test_format_leap_days() {
  assertIso("2000-02-29T00:00:00Z", 951782400000LL);
  assertIso("2024-02-29T00:00:00Z", 1709164800000LL);
}

void test_format_ordinary_moment() { assertIso("2025-12-08T14:25:30Z", 1765203930123LL); }

void test_format_end_of_century() { assertIso("2099-12-31T23:59:59Z", 4102444799999LL); }

void test_not_synced_by_default() {
  UtcClock clock;
  TEST_ASSERT_FALSE(clock.isSynced());
}

void test_uptime_maps_to_utc_after_sync() {
  UtcClock clock;
  clock.sync(1765203930000LL, 60000);  // NTP answered one minute after boot
  TEST_ASSERT_TRUE(clock.isSynced());
  TEST_ASSERT_EQUAL_INT64(1765203930000LL, clock.toEpochMs(60000));
  // A reading taken 10 s after boot, before the time was known.
  TEST_ASSERT_EQUAL_INT64(1765203880000LL, clock.toEpochMs(10000));
}

void test_resync_replaces_offset() {
  UtcClock clock;
  clock.sync(1000000, 0);
  clock.sync(1000500, 1000);  // NTP corrected a drift of 500 ms
  TEST_ASSERT_EQUAL_INT64(1001500, clock.toEpochMs(2000));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_format_epoch_start);
  RUN_TEST(test_format_leap_days);
  RUN_TEST(test_format_ordinary_moment);
  RUN_TEST(test_format_end_of_century);
  RUN_TEST(test_not_synced_by_default);
  RUN_TEST(test_uptime_maps_to_utc_after_sync);
  RUN_TEST(test_resync_replaces_offset);
  return UNITY_END();
}
