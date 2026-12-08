#include <unity.h>

#include <cstdio>

#include "../fakes/fake_http_transport.h"
#include "config_sync.h"

namespace {

constexpr char kConfig[] = R"({"node_id": "3f2c1a9e-8b7d-4e6f-9a01-23456789abcd",
  "config_version": 4, "measurement_interval_s": 120, "calibration": null,
  "thresholds": null, "server_time": "2026-12-08T14:05:00Z"})";

FakeHttpTransport transport;
loza::ConfigSync configSync(transport);
loza::NodeSettings settings;

void configure(loza::NodeSettings& target) {
  std::snprintf(target.server.baseUrl, sizeof(target.server.baseUrl), "http://10.0.0.5:8000/");
  std::snprintf(target.server.nodeId, sizeof(target.server.nodeId), "%s",
                "3f2c1a9e-8b7d-4e6f-9a01-23456789abcd");
  std::snprintf(target.server.deviceKey, sizeof(target.server.deviceKey), "%s",
                "Xy7_kq-9Lm2Np4Rs6Tu8Vw0Yz1Ab3Cd5Ef7Gh9Ij1Kl");
}

}  // namespace

void setUp() {
  transport = FakeHttpTransport();
  settings = loza::defaultSettings();
  configure(settings);
}
void tearDown() {}

void test_not_configured_does_not_call_server() {
  settings = loza::defaultSettings();
  TEST_ASSERT_TRUE(configSync.sync(settings).status == loza::SyncStatus::kNotConfigured);
  TEST_ASSERT_EQUAL_INT(0, transport.calls);
}

void test_new_config_is_applied() {
  transport.answer(200, kConfig);
  const loza::SyncReport report = configSync.sync(settings);
  TEST_ASSERT_TRUE(report.status == loza::SyncStatus::kApplied);
  TEST_ASSERT_EQUAL_STRING(
      "http://10.0.0.5:8000/api/v1/nodes/3f2c1a9e-8b7d-4e6f-9a01-23456789abcd/config",
      transport.lastUrl.c_str());
  TEST_ASSERT_EQUAL_STRING("Xy7_kq-9Lm2Np4Rs6Tu8Vw0Yz1Ab3Cd5Ef7Gh9Ij1Kl", transport.lastKey.c_str());
  TEST_ASSERT_EQUAL_UINT32(120, settings.measurementIntervalS);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kInterval, report.apply.changed);
  TEST_ASSERT_TRUE(report.serverTimeMs.has_value());
  TEST_ASSERT_EQUAL_INT64(1796738700000LL, *report.serverTimeMs);
}

void test_same_version_is_unchanged() {
  settings.configVersion = 4;
  transport.answer(200, kConfig);
  TEST_ASSERT_TRUE(configSync.sync(settings).status == loza::SyncStatus::kUnchanged);
  TEST_ASSERT_EQUAL_UINT32(900, settings.measurementIntervalS);
}

void test_refused_key() {
  transport.answer(401, R"({"detail": "invalid device key"})");
  const loza::SyncReport report = configSync.sync(settings);
  TEST_ASSERT_TRUE(report.status == loza::SyncStatus::kUnauthorized);
  TEST_ASSERT_EQUAL_INT(401, report.httpStatus);
}

void test_server_error_and_garbage_fail() {
  transport.answer(500, "Internal Server Error");
  TEST_ASSERT_TRUE(configSync.sync(settings).status == loza::SyncStatus::kFailed);
  transport.answer(200, "not json");
  TEST_ASSERT_TRUE(configSync.sync(settings).status == loza::SyncStatus::kFailed);
  transport.answer(0);  // no connection
  TEST_ASSERT_TRUE(configSync.sync(settings).status == loza::SyncStatus::kFailed);
  TEST_ASSERT_EQUAL_UINT32(0, settings.configVersion);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_not_configured_does_not_call_server);
  RUN_TEST(test_new_config_is_applied);
  RUN_TEST(test_same_version_is_unchanged);
  RUN_TEST(test_refused_key);
  RUN_TEST(test_server_error_and_garbage_fail);
  return UNITY_END();
}
