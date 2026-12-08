#include <unity.h>

#include <cstring>
#include <string>

#include "../fakes/fake_http_transport.h"
#include "../fakes/fake_sequence_store.h"
#include "delivery_service.h"

using loza::DeliveryReport;
using loza::DeliveryService;
using loza::DeliveryStatus;
using loza::Measurement;

namespace {

constexpr char kBaseUrl[] = "http://10.13.37.1:8000";
constexpr char kNodeId[] = "3f2c1a9e-8b7d-4e6f-9a01-23456789abcd";
constexpr char kDeviceKey[] = "demo-device-key";
constexpr int kServiceUnavailable = 503;
constexpr int kNoAnswer = 0;

uint32_t noJitter() { return 0; }

std::string reply(uint32_t lastSeqNo) {
  return R"({"accepted":1,"duplicates":0,"last_seq_no":)" + std::to_string(lastSeqNo) + "}";
}

struct Fixture {
  FakeSequenceStore store;
  loza::SequenceCounter counter{store};
  loza::MeasurementQueue queue{counter};
  loza::UtcClock clock;
  loza::ServerAccess access;
  FakeHttpTransport transport;
  DeliveryService service{queue, clock, transport, access, noJitter};

  Fixture() {
    counter.begin();
    clock.sync(1765203930000LL, 0);
    std::strcpy(access.baseUrl, kBaseUrl);
    std::strcpy(access.nodeId, kNodeId);
    std::strcpy(access.deviceKey, kDeviceKey);
  }

  void fill(int count) {
    for (int i = 0; i < count; ++i) {
      Measurement measurement;
      measurement.soilMoisturePct = 25.0F;
      queue.enqueue(measurement);
    }
  }
};

}  // namespace

void setUp() {}
void tearDown() {}

void test_nothing_to_send() {
  Fixture fixture;
  TEST_ASSERT_EQUAL(DeliveryStatus::kIdle, fixture.service.deliver(0).status);
  TEST_ASSERT_EQUAL_INT(0, fixture.transport.calls);
}

void test_confirmed_batch_leaves_the_buffer() {
  Fixture fixture;
  fixture.fill(3);
  fixture.transport.answer(loza::kHttpOk, reply(3));
  const DeliveryReport report = fixture.service.deliver(0);
  TEST_ASSERT_EQUAL(DeliveryStatus::kDelivered, report.status);
  TEST_ASSERT_EQUAL_UINT32(3, report.sent);
  TEST_ASSERT_EQUAL_UINT32(3, report.removed);
  TEST_ASSERT_TRUE(fixture.queue.empty());
  TEST_ASSERT_EQUAL_STRING(
      "http://10.13.37.1:8000/api/v1/nodes/3f2c1a9e-8b7d-4e6f-9a01-23456789abcd/"
      "measurements:batch",
      fixture.transport.lastUrl.c_str());
  TEST_ASSERT_EQUAL_STRING(kDeviceKey, fixture.transport.lastKey.c_str());
}

void test_no_answer_keeps_data_and_backs_off() {
  Fixture fixture;
  fixture.fill(2);
  fixture.transport.answer(kNoAnswer);
  const DeliveryReport first = fixture.service.deliver(1000);
  TEST_ASSERT_EQUAL(DeliveryStatus::kFailed, first.status);
  TEST_ASSERT_EQUAL_UINT32(2, fixture.queue.size());
  TEST_ASSERT_EQUAL_UINT32(2500, first.retryInMs);  // half of the 5 s base delay without jitter

  const DeliveryReport waiting = fixture.service.deliver(2000);
  TEST_ASSERT_EQUAL(DeliveryStatus::kWaiting, waiting.status);
  TEST_ASSERT_EQUAL_UINT32(1500, waiting.retryInMs);
  TEST_ASSERT_EQUAL_INT(1, fixture.transport.calls);

  const DeliveryReport second = fixture.service.deliver(3500);
  TEST_ASSERT_EQUAL_UINT32(5000, second.retryInMs);  // the delay doubled
  TEST_ASSERT_EQUAL_INT(2, fixture.transport.calls);
}

void test_success_after_failure_resets_backoff() {
  Fixture fixture;
  fixture.fill(1);
  fixture.transport.answer(kServiceUnavailable);
  fixture.service.deliver(0);
  fixture.transport.answer(loza::kHttpOk, reply(1));
  TEST_ASSERT_EQUAL(DeliveryStatus::kDelivered, fixture.service.deliver(2500).status);

  fixture.fill(1);
  fixture.transport.answer(kNoAnswer);
  TEST_ASSERT_EQUAL_UINT32(2500, fixture.service.deliver(2600).retryInMs);
}

void test_revoked_key_keeps_data() {
  Fixture fixture;
  fixture.fill(2);
  fixture.transport.answer(loza::kHttpUnauthorized);
  const DeliveryReport report = fixture.service.deliver(0);
  TEST_ASSERT_EQUAL(DeliveryStatus::kUnauthorized, report.status);
  TEST_ASSERT_EQUAL_UINT32(2, fixture.queue.size());
  TEST_ASSERT_TRUE(report.retryInMs > 0);
}

void test_refused_records_are_dropped() {
  Fixture fixture;
  fixture.fill(3);
  fixture.transport.answer(loza::kHttpUnprocessable);
  const DeliveryReport report = fixture.service.deliver(0);
  TEST_ASSERT_EQUAL(DeliveryStatus::kRejected, report.status);
  TEST_ASSERT_EQUAL_UINT32(3, report.removed);
  TEST_ASSERT_TRUE(fixture.queue.empty());
}

void test_too_large_batch_is_halved_and_retried_at_once() {
  Fixture fixture;
  fixture.fill(80);
  fixture.transport.answer(loza::kHttpPayloadTooLarge);
  const DeliveryReport first = fixture.service.deliver(0);
  TEST_ASSERT_EQUAL_UINT32(80, first.sent);
  TEST_ASSERT_EQUAL_UINT32(40, fixture.service.batchLimit());
  TEST_ASSERT_EQUAL_UINT32(80, fixture.queue.size());

  fixture.transport.answer(loza::kHttpOk, reply(40));
  const DeliveryReport second = fixture.service.deliver(1);
  TEST_ASSERT_EQUAL_UINT32(40, second.sent);
  TEST_ASSERT_EQUAL_UINT32(40, fixture.queue.size());
}

void test_one_hundred_records_per_request() {
  Fixture fixture;
  fixture.fill(130);
  fixture.transport.answer(loza::kHttpOk, reply(100));
  TEST_ASSERT_EQUAL_UINT32(100, fixture.service.deliver(0).sent);
  fixture.transport.answer(loza::kHttpOk, reply(130));
  TEST_ASSERT_EQUAL_UINT32(30, fixture.service.deliver(1).sent);
  TEST_ASSERT_TRUE(fixture.queue.empty());
}

void test_waits_for_time_synchronization() {
  Fixture fixture;
  loza::UtcClock unsynced;
  DeliveryService service(fixture.queue, unsynced, fixture.transport, fixture.access, noJitter);
  fixture.fill(1);
  TEST_ASSERT_EQUAL(DeliveryStatus::kWaiting, service.deliver(0).status);
  TEST_ASSERT_EQUAL_INT(0, fixture.transport.calls);
}

void test_missing_settings_are_reported() {
  Fixture fixture;
  fixture.access.deviceKey[0] = '\0';
  fixture.fill(1);
  TEST_ASSERT_EQUAL(DeliveryStatus::kNotConfigured, fixture.service.deliver(0).status);
  TEST_ASSERT_EQUAL_INT(0, fixture.transport.calls);
}

void test_foreign_answer_is_a_failure() {
  Fixture fixture;
  fixture.fill(1);
  fixture.transport.answer(loza::kHttpOk, "<html>Wi-Fi login page</html>");
  const DeliveryReport report = fixture.service.deliver(0);
  TEST_ASSERT_EQUAL(DeliveryStatus::kFailed, report.status);
  TEST_ASSERT_EQUAL_UINT32(1, fixture.queue.size());
}

void test_counter_behind_server_is_resynchronized() {
  Fixture fixture;
  fixture.fill(2);
  fixture.transport.answer(loza::kHttpOk, reply(192));
  const DeliveryReport report = fixture.service.deliver(0);
  TEST_ASSERT_EQUAL(DeliveryStatus::kResynchronized, report.status);
  TEST_ASSERT_EQUAL_UINT32(193, fixture.queue.at(0).seqNo);

  fixture.transport.answer(loza::kHttpOk, reply(194));
  TEST_ASSERT_EQUAL(DeliveryStatus::kDelivered, fixture.service.deliver(1).status);
  TEST_ASSERT_NOT_EQUAL(std::string::npos, fixture.transport.lastBody.find("\"seq_no\":193"));
}

void test_retry_now_skips_the_wait() {
  Fixture fixture;
  fixture.fill(1);
  fixture.transport.answer(kNoAnswer);
  fixture.service.deliver(0);
  fixture.service.retryNow();
  fixture.service.deliver(10);
  TEST_ASSERT_EQUAL_INT(2, fixture.transport.calls);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_nothing_to_send);
  RUN_TEST(test_confirmed_batch_leaves_the_buffer);
  RUN_TEST(test_no_answer_keeps_data_and_backs_off);
  RUN_TEST(test_success_after_failure_resets_backoff);
  RUN_TEST(test_revoked_key_keeps_data);
  RUN_TEST(test_refused_records_are_dropped);
  RUN_TEST(test_too_large_batch_is_halved_and_retried_at_once);
  RUN_TEST(test_one_hundred_records_per_request);
  RUN_TEST(test_waits_for_time_synchronization);
  RUN_TEST(test_missing_settings_are_reported);
  RUN_TEST(test_foreign_answer_is_a_failure);
  RUN_TEST(test_counter_behind_server_is_resynchronized);
  RUN_TEST(test_retry_now_skips_the_wait);
  return UNITY_END();
}
