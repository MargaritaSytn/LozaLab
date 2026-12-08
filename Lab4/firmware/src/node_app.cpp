#include "node_app.h"

#include <Arduino.h>
#include <esp_system.h>

#include <array>

#include "firmware_version.h"
#include "provisioning_config.h"
#include "settings_limits.h"
#include "text.h"

namespace loza {

namespace {

// The server may change the configuration at any time; ten minutes keeps the
// node close to it without loading the radio and the server.
constexpr uint32_t kConfigSyncPeriodMs = 10 * 60 * kMsPerSecond;

uint32_t hardwareRandom() { return esp_random(); }

// The values written into the firmware for this node (see provisioning.example.h).
// Too long values are left empty; the console then shows "(not set)".
NodeSettings factorySettings() {
  NodeSettings settings = defaultSettings();
  copyText(settings.wifi.ssid, provisioning::kWifiSsid);
  copyText(settings.wifi.password, provisioning::kWifiPassword);
  settings.wifi.channel = provisioning::kWifiChannel;
  copyText(settings.server.baseUrl, provisioning::kServerUrl);
  copyText(settings.server.nodeId, provisioning::kNodeId);
  copyText(settings.server.deviceKey, provisioning::kDeviceKey);
  return settings;
}

}  // namespace

NodeApp::NodeApp()
    : settings_(defaultSettings()),
      console_(consoleOutput_),
      processor_(settings_.calibration),
      sequenceCounter_(sequenceStore_),
      queue_(sequenceCounter_),
      measurementTimer_(settings_.measurementIntervalS * kMsPerSecond),
      transport_(provisioning::kServerCaPem),
      delivery_(queue_, clock_, transport_, settings_.server, hardwareRandom),
      configSync_(transport_),
      configTimer_(kConfigSyncPeriodMs) {}

void NodeApp::begin() {
  Serial.printf("\nLozaLab sensor node, firmware %s; type help for commands\n", kFirmwareVersion);
  sensors_.begin();
  led_.begin();
  button_.begin();
  sequenceStore_.begin();
  sequenceCounter_.begin();
  loadSettings();
  applySettings(settings_change::kWifi | settings_change::kInterval |
                settings_change::kCalibration);
  timeSync_.begin();
  const uint32_t nowMs = millis();
  measurementTimer_.expire(nowMs);
  configTimer_.expire(nowMs);
}

void NodeApp::loop() {
  const uint32_t nowMs = millis();
  serveConsole(nowMs);
  measureOnRequest(nowMs);
  measureIfDue(nowMs);
  if (wifi_.update(nowMs)) {
    timeSync_.update(clock_);
    syncConfigIfDue(nowMs);
    deliver(nowMs);
  }
  const bool alarmActive = thresholdMonitor_.active() != alarm::kNone;
  led_.show(selectLedPattern(alarmActive, wifi_.isUp() && serverReachable_), millis());
}

void NodeApp::loadSettings() {
  settingsStore_.begin();
  if (settingsStore_.load(settings_)) {
    Serial.println("[settings] loaded from NVS");
    return;
  }
  settings_ = factorySettings();
  settingsStore_.save(settings_);
  Serial.println("[settings] factory settings");
}

// Re-applies only the parts that changed. The server address, node id and key
// need no action: the delivery service and the sync read them from settings_.
void NodeApp::applySettings(uint8_t changed) {
  if (changed & settings_change::kWifi) {
    wifi_.configure(settings_.wifi.ssid, settings_.wifi.password, settings_.wifi.channel);
  }
  if (changed & settings_change::kInterval) {
    measurementTimer_.setPeriod(settings_.measurementIntervalS * kMsPerSecond);
  }
  if (changed & settings_change::kCalibration) {
    processor_.setCalibration(settings_.calibration);
  }
  if (changed & settings_change::kServer) {
    // New credentials deserve an attempt now, not after the backoff of the old ones.
    delivery_.retryNow();
    configTimer_.expire(millis());
  }
}

void NodeApp::serveConsole(uint32_t nowMs) {
  char* line = consoleInput_.poll();
  if (line == nullptr) {
    return;
  }
  const ConsoleResult result = console_.execute(line, settings_);
  if (result.changed != settings_change::kNone) {
    applySettings(result.changed);
    if (!settingsStore_.save(settings_)) {
      consoleOutput_.write("warning: settings were not saved to NVS\n");
    }
  }
  perform(result.action, nowMs);
}

void NodeApp::perform(ConsoleAction action, uint32_t nowMs) {
  switch (action) {
    case ConsoleAction::kNone:
      break;
    case ConsoleAction::kShowStatus:
      printStatus();
      break;
    case ConsoleAction::kSyncConfig:
      configTimer_.expire(nowMs);
      consoleOutput_.write("configuration will be requested when Wi-Fi is up\n");
      break;
    case ConsoleAction::kReboot:
      consoleOutput_.write("rebooting\n");
      Serial.flush();
      ESP.restart();
      break;
    case ConsoleAction::kFactoryReset:
      // The sequence counter survives: the server already knows its numbers,
      // and starting again from 1 would make new records look like duplicates.
      settingsStore_.erase();
      consoleOutput_.write("factory settings restored, rebooting\n");
      Serial.flush();
      ESP.restart();
      break;
  }
}

void NodeApp::printStatus() {
  consoleOutput_.printf("firmware       %s\n", kFirmwareVersion);
  consoleOutput_.printf("wifi           %s\n", wifi_.isUp() ? "connected" : "offline");
  if (clock_.isSynced()) {
    char now[kIsoTimestampSize];
    formatIsoUtc(clock_.toEpochMs(uptimeMs()), now);
    consoleOutput_.printf("time           %s\n", now);
  } else {
    consoleOutput_.write("time           not synchronized\n");
  }
  consoleOutput_.printf("buffer         %u of %u records, %u dropped\n",
                        static_cast<unsigned>(queue_.size()),
                        static_cast<unsigned>(kBufferCapacity),
                        static_cast<unsigned>(queue_.droppedCount()));
  consoleOutput_.printf("next seq_no    %u\n", static_cast<unsigned>(sequenceCounter_.peekNext()));
  char alarms[kAlarmTextCapacity];
  consoleOutput_.printf("alarms         %s\n", describeAlarms(thresholdMonitor_.active(), alarms));
  consoleOutput_.printf("next measure   in %u s\n",
                        static_cast<unsigned>(measurementTimer_.remainingMs(millis()) /
                                              kMsPerSecond));
}

void NodeApp::measureIfDue(uint32_t nowMs) {
  if (measurementTimer_.poll(nowMs)) {
    recordMeasurement();
  }
}

// The schedule is left as it is: the extra reading does not move the next one.
void NodeApp::measureOnRequest(uint32_t nowMs) {
  if (!button_.wasPressed(nowMs)) {
    return;
  }
  Serial.println("[button] measuring out of schedule");
  recordMeasurement();
  // Whoever pressed the button expects to see the reading on the server now.
  delivery_.retryNow();
}

void NodeApp::recordMeasurement() {
  Measurement measurement = measure();
  measurement.takenAtUptimeMs = uptimeMs();
  queue_.enqueue(measurement);
  logMeasurement(queue_.at(queue_.size() - 1));
  logBuffer(queue_.size(), kBufferCapacity, queue_.droppedCount());

  const AlarmChange change = thresholdMonitor_.update(measurement, settings_.thresholds);
  logAlarms(change);
  if (change.raised != alarm::kNone) {
    // An alarm must reach the agronomist now, not after the backoff of a failed attempt.
    delivery_.retryNow();
  }
}

Measurement NodeApp::measure() {
  std::array<RawSample, kSamplesPerMeasurement> series;
  for (std::size_t i = 0; i < series.size(); ++i) {
    if (i > 0) {
      delay(sensors_.minSamplingPeriodMs());
    }
    series[i] = sensors_.readOnce();
  }
  return processor_.process(series.data(), series.size(), millis());
}

void NodeApp::deliver(uint32_t nowMs) {
  const DeliveryReport report = delivery_.deliver(nowMs);
  deliveryLog_.report(report, queue_.size());
  switch (report.status) {
    case DeliveryStatus::kDelivered:
    case DeliveryStatus::kResynchronized:
    case DeliveryStatus::kRejected:  // the server answered, even if it refused the records
      serverReachable_ = true;
      break;
    case DeliveryStatus::kUnauthorized:
    case DeliveryStatus::kFailed:
    case DeliveryStatus::kNotConfigured:
      serverReachable_ = false;
      break;
    case DeliveryStatus::kIdle:
    case DeliveryStatus::kWaiting:
      break;
  }
}

void NodeApp::syncConfigIfDue(uint32_t nowMs) {
  if (!configTimer_.poll(nowMs)) {
    return;
  }
  const SyncReport report = configSync_.sync(settings_);
  logConfigSync(report, settings_.configVersion);
  if (report.status == SyncStatus::kApplied) {
    applySettings(report.apply.changed);
    settingsStore_.save(settings_);
  }
  // NTP may be blocked in the farm network; the server clock is better than no time.
  if (report.serverTimeMs && !clock_.isSynced()) {
    clock_.sync(*report.serverTimeMs, uptimeMs());
    Serial.println("[time] taken from the server");
  }
}

}  // namespace loza
