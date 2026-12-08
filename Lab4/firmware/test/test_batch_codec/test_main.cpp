#include <ArduinoJson.h>
#include <unity.h>

#include <cstring>
#include <string>

#include "../fakes/fake_sequence_store.h"
#include "batch_codec.h"
#include "firmware_version.h"

using loza::BatchReply;
using loza::EncodedBatch;
using loza::Measurement;
using loza::MeasurementQueue;
using loza::SequenceCounter;
using loza::UtcClock;

namespace {

constexpr int64_t kSyncEpochMs = 1765203930000LL;  // 2025-12-08T14:25:30Z
constexpr uint64_t kSyncUptimeMs = 60000;
constexpr std::size_t kBodyCapacity = 20 * 1024;

struct Fixture {
  FakeSequenceStore store;
  SequenceCounter counter{store};
  MeasurementQueue queue{counter};
  UtcClock clock;
  char body[kBodyCapacity] = {};

  Fixture() {
    counter.begin();
    clock.sync(kSyncEpochMs, kSyncUptimeMs);
  }

  void add(uint64_t uptimeMs, std::optional<float> temperature = 21.3F) {
    Measurement measurement;
    measurement.takenAtUptimeMs = uptimeMs;
    measurement.airTemperatureC = temperature;
    measurement.airHumidityPct = 64.25F;
    measurement.soilMoisturePct = 27.04F;
    measurement.leafIsWet = false;
    measurement.qualityFlags = loza::quality::kStuck;
    queue.enqueue(measurement);
  }

  EncodedBatch encode(std::size_t maxRecords = loza::kMaxBatchSize,
                      std::size_t capacity = kBodyCapacity) {
    return loza::encodeBatch(queue, maxRecords, clock, body, capacity);
  }
};

JsonDocument parse(const char* text) {
  JsonDocument document;
  TEST_ASSERT_TRUE(deserializeJson(document, text) == DeserializationError::Ok);
  return document;
}

}  // namespace

void setUp() {}
void tearDown() {}

void test_batch_matches_server_schema() {
  Fixture fixture;
  fixture.add(kSyncUptimeMs);
  const EncodedBatch batch = fixture.encode();
  TEST_ASSERT_EQUAL_UINT32(1, batch.records);
  TEST_ASSERT_EQUAL_UINT32(1, batch.lastSeqNo);
  TEST_ASSERT_EQUAL_UINT32(std::strlen(fixture.body), batch.length);

  JsonDocument document = parse(fixture.body);
  TEST_ASSERT_EQUAL_STRING(loza::kFirmwareVersion, document["firmware_version"]);
  JsonObject item = document["measurements"][0];
  TEST_ASSERT_EQUAL_UINT32(1, item["seq_no"].as<uint32_t>());
  TEST_ASSERT_EQUAL_STRING("2025-12-08T14:25:30Z", item["measured_at"]);
  TEST_ASSERT_FALSE(item["leaf_is_wet"].as<bool>());
  TEST_ASSERT_TRUE(item["leaf_is_wet"].is<bool>());
  TEST_ASSERT_EQUAL_UINT8(loza::quality::kStuck, item["quality_flags"].as<uint8_t>());
}

void test_values_are_rounded_to_one_decimal() {
  Fixture fixture;
  fixture.add(kSyncUptimeMs);
  fixture.encode();
  const std::string body(fixture.body);
  TEST_ASSERT_TRUE(body.find("\"air_temperature_c\":21.3,") != std::string::npos);
  TEST_ASSERT_TRUE(body.find("\"air_humidity_pct\":64.3,") != std::string::npos);
  TEST_ASSERT_TRUE(body.find("\"soil_moisture_pct\":27,") != std::string::npos);
}

void test_missing_value_is_null() {
  Fixture fixture;
  fixture.add(kSyncUptimeMs, std::nullopt);
  fixture.encode();
  // The key is present with null: the server stores "no value", not "not sent".
  TEST_ASSERT_TRUE(std::string(fixture.body).find("\"air_temperature_c\":null") !=
                   std::string::npos);
}

void test_reading_before_time_sync_gets_correct_time() {
  Fixture fixture;
  fixture.add(10000);  // 50 s before the synchronization
  fixture.add(kSyncUptimeMs);
  fixture.encode();
  JsonDocument document = parse(fixture.body);
  TEST_ASSERT_EQUAL_STRING("2025-12-08T14:24:40Z", document["measurements"][0]["measured_at"]);
  TEST_ASSERT_EQUAL_STRING("2025-12-08T14:25:30Z", document["measurements"][1]["measured_at"]);
}

void test_batch_takes_oldest_records_up_to_limit() {
  Fixture fixture;
  for (int i = 0; i < 5; ++i) {
    fixture.add(kSyncUptimeMs + i * 1000);
  }
  const EncodedBatch batch = fixture.encode(3);
  TEST_ASSERT_EQUAL_UINT32(3, batch.records);
  TEST_ASSERT_EQUAL_UINT32(3, batch.lastSeqNo);
  TEST_ASSERT_EQUAL_UINT32(3, parse(fixture.body)["measurements"].size());
}

void test_full_queue_is_limited_to_one_hundred_records() {
  Fixture fixture;
  for (int i = 0; i < 150; ++i) {
    fixture.add(kSyncUptimeMs + i * 1000);
  }
  const EncodedBatch batch = fixture.encode(500);
  TEST_ASSERT_EQUAL_UINT32(loza::kMaxBatchSize, batch.records);
  TEST_ASSERT_TRUE(batch.length < kBodyCapacity);
}

void test_small_buffer_takes_fewer_records() {
  Fixture fixture;
  for (int i = 0; i < 10; ++i) {
    fixture.add(kSyncUptimeMs + i * 1000);
  }
  const EncodedBatch batch = fixture.encode(10, 600);
  TEST_ASSERT_TRUE(batch.records > 0 && batch.records < 10);
  TEST_ASSERT_TRUE(batch.length < 600);
  TEST_ASSERT_EQUAL_UINT32(batch.records, parse(fixture.body)["measurements"].size());
}

void test_empty_queue_gives_empty_batch() {
  Fixture fixture;
  TEST_ASSERT_EQUAL_UINT32(0, fixture.encode().records);
}

void test_parse_server_reply() {
  const char json[] = R"({"accepted":98,"duplicates":2,"last_seq_no":1200})";
  BatchReply reply;
  TEST_ASSERT_TRUE(loza::parseBatchReply(json, std::strlen(json), reply));
  TEST_ASSERT_EQUAL_UINT32(1200, reply.lastSeqNo);
  TEST_ASSERT_EQUAL_UINT32(98, reply.accepted);
  TEST_ASSERT_EQUAL_UINT32(2, reply.duplicates);
}

void test_reply_without_last_seq_no_is_invalid() {
  const char notJson[] = "<html>Wi-Fi login</html>";
  const char noField[] = R"({"accepted":1})";
  BatchReply reply;
  TEST_ASSERT_FALSE(loza::parseBatchReply(notJson, std::strlen(notJson), reply));
  TEST_ASSERT_FALSE(loza::parseBatchReply(noField, std::strlen(noField), reply));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_batch_matches_server_schema);
  RUN_TEST(test_values_are_rounded_to_one_decimal);
  RUN_TEST(test_missing_value_is_null);
  RUN_TEST(test_reading_before_time_sync_gets_correct_time);
  RUN_TEST(test_batch_takes_oldest_records_up_to_limit);
  RUN_TEST(test_full_queue_is_limited_to_one_hundred_records);
  RUN_TEST(test_small_buffer_takes_fewer_records);
  RUN_TEST(test_empty_queue_gives_empty_batch);
  RUN_TEST(test_parse_server_reply);
  RUN_TEST(test_reply_without_last_seq_no_is_invalid);
  return UNITY_END();
}
