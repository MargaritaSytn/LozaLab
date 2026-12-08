#include <unity.h>

#include "../fakes/fake_sequence_store.h"
#include "measurement_queue.h"

using loza::AckResult;
using loza::kBufferCapacity;
using loza::Measurement;
using loza::MeasurementQueue;
using loza::SequenceCounter;

namespace {

Measurement reading(float soil) {
  Measurement measurement;
  measurement.soilMoisturePct = soil;
  return measurement;
}

struct Fixture {
  FakeSequenceStore store;
  SequenceCounter counter{store};
  MeasurementQueue queue{counter};

  Fixture() { counter.begin(); }

  void fill(std::size_t count) {
    for (std::size_t i = 0; i < count; ++i) {
      queue.enqueue(reading(static_cast<float>(i)));
    }
  }
};

}  // namespace

void setUp() {}
void tearDown() {}

void test_records_are_numbered_in_order() {
  Fixture fixture;
  fixture.fill(3);
  TEST_ASSERT_EQUAL_UINT32(1, fixture.queue.at(0).seqNo);
  TEST_ASSERT_EQUAL_UINT32(3, fixture.queue.at(2).seqNo);
}

void test_acknowledged_records_leave_the_queue() {
  Fixture fixture;
  fixture.fill(5);
  const AckResult result = fixture.queue.acknowledge(3, 3);
  TEST_ASSERT_EQUAL_UINT32(3, result.removed);
  TEST_ASSERT_FALSE(result.resynchronized);
  TEST_ASSERT_EQUAL_UINT32(2, fixture.queue.size());
  TEST_ASSERT_EQUAL_UINT32(4, fixture.queue.at(0).seqNo);
}

void test_records_not_stored_by_server_stay() {
  Fixture fixture;
  fixture.fill(2);
  // The server answered but has nothing of this node yet (last_seq_no = 0).
  const AckResult result = fixture.queue.acknowledge(0, 2);
  TEST_ASSERT_EQUAL_UINT32(0, result.removed);
  TEST_ASSERT_EQUAL_UINT32(2, fixture.queue.size());
}

void test_overflow_drops_oldest_and_counts_them() {
  Fixture fixture;
  fixture.fill(kBufferCapacity + 2);
  TEST_ASSERT_EQUAL_UINT32(kBufferCapacity, fixture.queue.size());
  TEST_ASSERT_EQUAL_UINT32(2, fixture.queue.droppedCount());
  TEST_ASSERT_EQUAL_UINT32(3, fixture.queue.at(0).seqNo);
}

void test_counter_behind_server_renumbers_records() {
  Fixture fixture;  // e.g. after a factory reset the node starts from 1 again
  fixture.fill(3);
  const AckResult result = fixture.queue.acknowledge(192, 3);
  TEST_ASSERT_TRUE(result.resynchronized);
  TEST_ASSERT_EQUAL_UINT32(0, result.removed);
  TEST_ASSERT_EQUAL_UINT32(3, fixture.queue.size());
  TEST_ASSERT_EQUAL_UINT32(193, fixture.queue.at(0).seqNo);
  TEST_ASSERT_EQUAL_UINT32(195, fixture.queue.at(2).seqNo);
  TEST_ASSERT_EQUAL_FLOAT(0.0F, *fixture.queue.at(0).soilMoisturePct);  // data unchanged

  fixture.queue.enqueue(reading(9.0F));
  TEST_ASSERT_EQUAL_UINT32(196, fixture.queue.at(3).seqNo);
}

void test_discard_oldest() {
  Fixture fixture;
  fixture.fill(3);
  fixture.queue.discardOldest(2);
  TEST_ASSERT_EQUAL_UINT32(1, fixture.queue.size());
  TEST_ASSERT_EQUAL_UINT32(3, fixture.queue.at(0).seqNo);
  fixture.queue.discardOldest(5);  // more than stored
  TEST_ASSERT_TRUE(fixture.queue.empty());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_records_are_numbered_in_order);
  RUN_TEST(test_acknowledged_records_leave_the_queue);
  RUN_TEST(test_records_not_stored_by_server_stay);
  RUN_TEST(test_overflow_drops_oldest_and_counts_them);
  RUN_TEST(test_counter_behind_server_renumbers_records);
  RUN_TEST(test_discard_oldest);
  return UNITY_END();
}
