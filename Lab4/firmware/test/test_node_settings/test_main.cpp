#include <unity.h>

#include "node_settings.h"
#include "settings_limits.h"

void setUp() {}
void tearDown() {}

void test_defaults() {
  const loza::NodeSettings settings = loza::defaultSettings();
  TEST_ASSERT_EQUAL_UINT32(loza::kDefaultIntervalS, settings.measurementIntervalS);
  TEST_ASSERT_EQUAL_FLOAT(35.0F, settings.thresholds.heatC);
  TEST_ASSERT_EQUAL_UINT32(0, settings.configVersion);
  TEST_ASSERT_EQUAL_STRING("", settings.server.deviceKey);
  TEST_ASSERT_TRUE(loza::isValid(settings.calibration));
  TEST_ASSERT_TRUE(loza::isValid(settings.thresholds));
}

void test_power_defaults_and_batch_limits() {
  const loza::NodeSettings settings = loza::defaultSettings();
  TEST_ASSERT_TRUE(settings.powerMode == loza::PowerMode::kNormal);
  TEST_ASSERT_EQUAL_UINT32(loza::kDefaultBatchEvery, settings.batchEvery);
  TEST_ASSERT_FALSE(loza::isValidBatchEvery(0));
  TEST_ASSERT_TRUE(loza::isValidBatchEvery(1));
  TEST_ASSERT_TRUE(loza::isValidBatchEvery(100));
  TEST_ASSERT_FALSE(loza::isValidBatchEvery(101));  // more than one server batch
}

void test_interval_limits_match_server() {
  TEST_ASSERT_FALSE(loza::isValidInterval(9));
  TEST_ASSERT_TRUE(loza::isValidInterval(10));
  TEST_ASSERT_TRUE(loza::isValidInterval(3600));
  TEST_ASSERT_FALSE(loza::isValidInterval(3601));
}

void test_thresholds() {
  TEST_ASSERT_TRUE(loza::isValid(loza::LocalThresholds{-2.0F, 38.0F, 15.0F}));
  TEST_ASSERT_FALSE(loza::isValid(loza::LocalThresholds{35.0F, 1.0F, 18.0F}));  // frost >= heat
  TEST_ASSERT_FALSE(loza::isValid(loza::LocalThresholds{1.0F, 90.0F, 18.0F}));
  TEST_ASSERT_FALSE(loza::isValid(loza::LocalThresholds{1.0F, 35.0F, 101.0F}));
}

void test_wifi_values() {
  TEST_ASSERT_TRUE(loza::isValidChannel(0));
  TEST_ASSERT_TRUE(loza::isValidChannel(13));
  TEST_ASSERT_FALSE(loza::isValidChannel(14));
  TEST_ASSERT_TRUE(loza::isValidWifiPassword(""));
  TEST_ASSERT_FALSE(loza::isValidWifiPassword("short"));
  TEST_ASSERT_TRUE(loza::isValidWifiPassword("grapevine"));
}

void test_server_url() {
  TEST_ASSERT_TRUE(loza::isValidServerUrl("http://192.168.1.10:8000"));
  TEST_ASSERT_TRUE(loza::isValidServerUrl("https://vineyard.example"));
  TEST_ASSERT_FALSE(loza::isValidServerUrl("ftp://host"));
  TEST_ASSERT_FALSE(loza::isValidServerUrl("192.168.1.10:8000"));
  TEST_ASSERT_FALSE(loza::isValidServerUrl("http://my host"));
}

void test_uuid() {
  TEST_ASSERT_TRUE(loza::isUuid("3f2c1a9e-8b7d-4e6f-9a01-23456789abcd"));
  TEST_ASSERT_FALSE(loza::isUuid("3f2c1a9e8b7d4e6f9a0123456789abcd"));
  TEST_ASSERT_FALSE(loza::isUuid("3f2c1a9e-8b7d-4e6f-9a01-23456789abcg"));
  TEST_ASSERT_FALSE(loza::isUuid("3f2c1a9e-8b7d-4e6f-9a01-23456789abc"));
}

void test_device_key() {
  TEST_ASSERT_TRUE(loza::isValidDeviceKey("Xy7_kq-9Lm2Np4Rs6Tu8Vw0Yz1Ab3Cd5Ef7Gh9Ij1Kl"));
  TEST_ASSERT_FALSE(loza::isValidDeviceKey("short-key"));
  TEST_ASSERT_FALSE(loza::isValidDeviceKey("Xy7 kq 9Lm2Np4Rs6Tu8Vw0Yz1Ab3Cd5Ef7Gh9Ij1Kl"));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_defaults);
  RUN_TEST(test_power_defaults_and_batch_limits);
  RUN_TEST(test_interval_limits_match_server);
  RUN_TEST(test_thresholds);
  RUN_TEST(test_wifi_values);
  RUN_TEST(test_server_url);
  RUN_TEST(test_uuid);
  RUN_TEST(test_device_key);
  return UNITY_END();
}
