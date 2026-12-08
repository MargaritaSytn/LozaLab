#include <unity.h>

#include <cstring>
#include <string>

#include "../fakes/string_output.h"
#include "command_console.h"

namespace {

constexpr char kNodeId[] = "3f2c1a9e-8b7d-4e6f-9a01-23456789abcd";
constexpr char kDeviceKey[] = "Xy7_kq-9Lm2Np4Rs6Tu8Vw0Yz1Ab3Cd5Ef7Gh9Ij1Kl";

StringOutput output;
loza::CommandConsole console(output);
loza::NodeSettings settings;

loza::ConsoleResult run(const char* text) {
  char line[256];
  std::strncpy(line, text, sizeof(line) - 1);
  line[sizeof(line) - 1] = '\0';
  return console.execute(line, settings);
}

}  // namespace

void setUp() {
  output.clear();
  settings = loza::defaultSettings();
}
void tearDown() {}

void test_set_interval() {
  const loza::ConsoleResult result = run("set interval 60\r\n");
  TEST_ASSERT_EQUAL_UINT32(60, settings.measurementIntervalS);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kInterval, result.changed);
  TEST_ASSERT_TRUE(output.contains("interval updated"));
}

void test_invalid_value_keeps_settings_and_shows_usage() {
  const loza::ConsoleResult result = run("set interval 5");
  TEST_ASSERT_EQUAL_UINT32(900, settings.measurementIntervalS);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kNone, result.changed);
  TEST_ASSERT_TRUE(output.contains("usage: set interval <10-3600 seconds>"));
}

void test_ssid_with_spaces() {
  run("set wifi.ssid Vineyard North");
  TEST_ASSERT_EQUAL_STRING("Vineyard North", settings.wifi.ssid);
}

void test_node_from_qr_text() {
  const std::string command = std::string("set node VCMS:NODE:SN-0001:") + kNodeId;
  const loza::ConsoleResult result = run(command.c_str());
  TEST_ASSERT_EQUAL_STRING(kNodeId, settings.server.nodeId);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kServer, result.changed);
}

void test_new_node_forgets_config_version() {
  settings.configVersion = 7;
  run("set interval 60");
  TEST_ASSERT_EQUAL_UINT32(7, settings.configVersion);
  run((std::string("set node ") + kNodeId).c_str());
  TEST_ASSERT_EQUAL_UINT32(0, settings.configVersion);
}

void test_power_mode_and_batch() {
  const loza::ConsoleResult result = run("set power eco");
  TEST_ASSERT_TRUE(settings.powerMode == loza::PowerMode::kEco);
  TEST_ASSERT_EQUAL_UINT8(loza::settings_change::kPower, result.changed);
  run("set power turbo");
  TEST_ASSERT_TRUE(settings.powerMode == loza::PowerMode::kEco);
  run("set batch 12");
  TEST_ASSERT_EQUAL_UINT32(12, settings.batchEvery);
  run("set batch 101");
  TEST_ASSERT_EQUAL_UINT32(12, settings.batchEvery);
  output.clear();
  run("show");
  TEST_ASSERT_TRUE(output.contains("power          eco, eco sends every 12 measurements"));
}

void test_set_calibration() {
  run("set calibration 3000 1300 2 48 1900");
  TEST_ASSERT_EQUAL_UINT16(3000, settings.calibration.soilAdcDry);
  TEST_ASSERT_EQUAL_UINT16(1300, settings.calibration.soilAdcWet);
  TEST_ASSERT_EQUAL_FLOAT(48.0F, settings.calibration.soilMoistureWetPct);
  TEST_ASSERT_EQUAL_UINT16(1900, settings.calibration.leafWetAdc);
}

void test_calibration_needs_all_values() {
  run("set calibration 3000 1300 2 48");
  TEST_ASSERT_EQUAL_UINT16(3100, settings.calibration.soilAdcDry);
  run("set calibration 3000 1300 2 48 1900 7");
  TEST_ASSERT_EQUAL_UINT16(3100, settings.calibration.soilAdcDry);
}

void test_set_thresholds_checks_order() {
  run("set thresholds -1 38 20");
  TEST_ASSERT_EQUAL_FLOAT(-1.0F, settings.thresholds.frostC);
  run("set thresholds 40 38 20");  // frost above heat
  TEST_ASSERT_EQUAL_FLOAT(-1.0F, settings.thresholds.frostC);
}

void test_show_hides_secrets() {
  run("set wifi.password grapevine-secret");
  run((std::string("set key ") + kDeviceKey).c_str());
  output.clear();
  run("show");
  TEST_ASSERT_TRUE(output.contains("interval       900 s"));
  TEST_ASSERT_TRUE(output.contains("(set, hidden)"));
  TEST_ASSERT_FALSE(output.contains("grapevine-secret"));
  TEST_ASSERT_FALSE(output.contains(kDeviceKey));
}

void test_runtime_actions() {
  TEST_ASSERT_TRUE(run("reboot").action == loza::ConsoleAction::kReboot);
  TEST_ASSERT_TRUE(run("factory-reset").action == loza::ConsoleAction::kFactoryReset);
  TEST_ASSERT_TRUE(run("sync").action == loza::ConsoleAction::kSyncConfig);
  TEST_ASSERT_TRUE(run("status").action == loza::ConsoleAction::kShowStatus);
  TEST_ASSERT_TRUE(run("   ").action == loza::ConsoleAction::kNone);
}

void test_unknown_command_and_setting() {
  run("format");
  TEST_ASSERT_TRUE(output.contains("unknown command 'format'"));
  run("set colour red");
  TEST_ASSERT_TRUE(output.contains("unknown setting 'colour'"));
}

void test_help_lists_every_setting() {
  run("help");
  TEST_ASSERT_TRUE(output.contains("factory-reset"));
  TEST_ASSERT_TRUE(output.contains("set wifi.channel"));
  TEST_ASSERT_TRUE(output.contains("set thresholds"));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_set_interval);
  RUN_TEST(test_invalid_value_keeps_settings_and_shows_usage);
  RUN_TEST(test_ssid_with_spaces);
  RUN_TEST(test_node_from_qr_text);
  RUN_TEST(test_new_node_forgets_config_version);
  RUN_TEST(test_power_mode_and_batch);
  RUN_TEST(test_set_calibration);
  RUN_TEST(test_calibration_needs_all_values);
  RUN_TEST(test_set_thresholds_checks_order);
  RUN_TEST(test_show_hides_secrets);
  RUN_TEST(test_runtime_actions);
  RUN_TEST(test_unknown_command_and_setting);
  RUN_TEST(test_help_lists_every_setting);
  return UNITY_END();
}
