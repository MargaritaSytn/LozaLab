#include <unity.h>

#include "../fakes/fake_sequence_store.h"
#include "sequence_counter.h"

using loza::kSequenceBlock;
using loza::SequenceCounter;

void setUp() {}
void tearDown() {}

void test_first_run_starts_at_one() {
  FakeSequenceStore store;
  SequenceCounter counter(store);
  counter.begin();
  TEST_ASSERT_EQUAL_UINT32(1, counter.take());
  TEST_ASSERT_EQUAL_UINT32(2, counter.take());
}

void test_block_is_saved_before_first_number_is_used() {
  FakeSequenceStore store;
  SequenceCounter counter(store);
  counter.begin();
  counter.take();
  TEST_ASSERT_EQUAL_UINT32(1 + kSequenceBlock, store.stored());
  TEST_ASSERT_EQUAL_INT(1, store.writes());
}

void test_one_flash_write_per_block() {
  FakeSequenceStore store;
  SequenceCounter counter(store);
  counter.begin();
  for (uint32_t i = 0; i < kSequenceBlock; ++i) {
    counter.take();
  }
  TEST_ASSERT_EQUAL_INT(1, store.writes());
  TEST_ASSERT_EQUAL_UINT32(kSequenceBlock + 1, counter.take());
  TEST_ASSERT_EQUAL_INT(2, store.writes());
}

void test_reboot_never_reuses_numbers() {
  FakeSequenceStore store;
  SequenceCounter beforeReboot(store);
  beforeReboot.begin();
  const uint32_t last = beforeReboot.take();

  SequenceCounter afterReboot(store);
  afterReboot.begin();
  const uint32_t next = afterReboot.take();
  TEST_ASSERT_TRUE(next > last);
  TEST_ASSERT_EQUAL_UINT32(1 + kSequenceBlock, next);  // the unused block becomes a gap
}

void test_skip_past_server_number() {
  FakeSequenceStore store;
  SequenceCounter counter(store);
  counter.begin();
  counter.take();
  counter.skipPast(250);
  TEST_ASSERT_EQUAL_UINT32(251, counter.take());
  TEST_ASSERT_EQUAL_UINT32(251 + kSequenceBlock, store.stored());
}

void test_skip_past_older_number_changes_nothing() {
  FakeSequenceStore store(500);
  SequenceCounter counter(store);
  counter.begin();
  counter.skipPast(100);
  TEST_ASSERT_EQUAL_UINT32(500, counter.peekNext());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_first_run_starts_at_one);
  RUN_TEST(test_block_is_saved_before_first_number_is_used);
  RUN_TEST(test_one_flash_write_per_block);
  RUN_TEST(test_reboot_never_reuses_numbers);
  RUN_TEST(test_skip_past_server_number);
  RUN_TEST(test_skip_past_older_number_changes_nothing);
  return UNITY_END();
}
