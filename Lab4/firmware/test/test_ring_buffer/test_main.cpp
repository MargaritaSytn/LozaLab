#include <unity.h>

#include "ring_buffer.h"

using Buffer = loza::RingBuffer<int, 3>;

void setUp() {}
void tearDown() {}

void test_keeps_fifo_order() {
  Buffer buffer;
  buffer.push(1);
  buffer.push(2);
  TEST_ASSERT_EQUAL_INT(2, buffer.size());
  TEST_ASSERT_EQUAL_INT(1, buffer.at(0));
  TEST_ASSERT_EQUAL_INT(2, buffer.at(1));
}

void test_overflow_drops_oldest() {
  Buffer buffer;
  TEST_ASSERT_TRUE(buffer.push(1));
  TEST_ASSERT_TRUE(buffer.push(2));
  TEST_ASSERT_TRUE(buffer.push(3));
  TEST_ASSERT_TRUE(buffer.full());
  TEST_ASSERT_FALSE(buffer.push(4));
  TEST_ASSERT_EQUAL_INT(3, buffer.size());
  TEST_ASSERT_EQUAL_INT(2, buffer.at(0));
  TEST_ASSERT_EQUAL_INT(4, buffer.at(2));
}

void test_pop_front_and_wrap_around() {
  Buffer buffer;
  for (int value = 1; value <= 3; ++value) {
    buffer.push(value);
  }
  buffer.popFront();
  buffer.popFront();
  buffer.push(4);
  buffer.push(5);
  TEST_ASSERT_EQUAL_INT(3, buffer.at(0));
  TEST_ASSERT_EQUAL_INT(5, buffer.at(2));
}

void test_pop_on_empty_buffer_is_harmless() {
  Buffer buffer;
  buffer.popFront();
  TEST_ASSERT_TRUE(buffer.empty());
  buffer.push(7);
  TEST_ASSERT_EQUAL_INT(7, buffer.at(0));
}

void test_elements_are_editable_in_place() {
  Buffer buffer;
  buffer.push(1);
  buffer.at(0) = 10;
  TEST_ASSERT_EQUAL_INT(10, buffer.at(0));
}

void test_clear() {
  Buffer buffer;
  buffer.push(1);
  buffer.clear();
  TEST_ASSERT_TRUE(buffer.empty());
  TEST_ASSERT_EQUAL_INT(3, Buffer::capacity());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_keeps_fifo_order);
  RUN_TEST(test_overflow_drops_oldest);
  RUN_TEST(test_pop_front_and_wrap_around);
  RUN_TEST(test_pop_on_empty_buffer_is_harmless);
  RUN_TEST(test_elements_are_editable_in_place);
  RUN_TEST(test_clear);
  return UNITY_END();
}
