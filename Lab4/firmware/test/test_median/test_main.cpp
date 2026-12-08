#include <unity.h>

#include <cstdint>

#include "median.h"

using loza::medianOf;

void setUp() {}
void tearDown() {}

void test_odd_count_takes_middle_value() {
  const float values[] = {21.4F, 35.0F, 21.6F};  // one spike
  TEST_ASSERT_EQUAL_FLOAT(21.6F, *medianOf(values, 3));
}

void test_even_count_averages_two_middle_values() {
  const float values[] = {4.0F, 1.0F, 3.0F, 2.0F};
  TEST_ASSERT_EQUAL_FLOAT(2.5F, *medianOf(values, 4));
}

void test_integer_adc_values() {
  const uint16_t values[] = {2048, 4095, 2050, 0, 2049};
  TEST_ASSERT_EQUAL_FLOAT(2049.0F, *medianOf(values, 5));
}

void test_empty_series_has_no_median() {
  const float values[] = {1.0F};
  TEST_ASSERT_FALSE(medianOf(values, 0).has_value());
}

void test_input_is_not_reordered() {
  const float values[] = {3.0F, 1.0F, 2.0F};
  medianOf(values, 3);
  TEST_ASSERT_EQUAL_FLOAT(3.0F, values[0]);
}

void test_values_beyond_capacity_are_ignored() {
  float values[loza::kMaxMedianCount + 1] = {};
  values[loza::kMaxMedianCount] = 1000.0F;
  TEST_ASSERT_EQUAL_FLOAT(0.0F, *medianOf(values, loza::kMaxMedianCount + 1));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_odd_count_takes_middle_value);
  RUN_TEST(test_even_count_averages_two_middle_values);
  RUN_TEST(test_integer_adc_values);
  RUN_TEST(test_empty_series_has_no_median);
  RUN_TEST(test_input_is_not_reordered);
  RUN_TEST(test_values_beyond_capacity_are_ignored);
  return UNITY_END();
}
