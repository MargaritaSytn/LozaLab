#include "node_app.h"

#include <Arduino.h>
#include <esp_system.h>

#include <array>
#include <cstdio>

#include "firmware_version.h"
#include "provisioning_config.h"
#include "settings_limits.h"

namespace loza {

namespace {

uint32_t hardwareRandom() { return esp_random(); }

template <std::size_t N>
void copyText(char (&target)[N], const char* source) {
  std::snprintf(target, N, "%s", source);
}

}  // namespace

NodeApp::NodeApp()
    : processor_(kDefaultCalibration),
      sequenceCounter_(sequenceStore_),
      queue_(sequenceCounter_),
      measurementTimer_(kDefaultIntervalS * kMsPerSecond),
      transport_(provisioning::kServerCaPem),
      delivery_(queue_, clock_, transport_, access_, hardwareRandom) {}

void NodeApp::begin() {
  Serial.printf("\nLozaLab sensor node, firmware %s\n", kFirmwareVersion);
  sensors_.begin();
  sequenceStore_.begin();
  sequenceCounter_.begin();

  copyText(access_.baseUrl, provisioning::kServerUrl);
  copyText(access_.nodeId, provisioning::kNodeId);
  copyText(access_.deviceKey, provisioning::kDeviceKey);
  wifi_.configure(provisioning::kWifiSsid, provisioning::kWifiPassword,
                  provisioning::kWifiChannel);
  timeSync_.begin();
  measurementTimer_.expire(millis());
}

void NodeApp::loop() {
  const uint32_t nowMs = millis();
  measureIfDue(nowMs);
  if (wifi_.update(nowMs)) {
    timeSync_.update(clock_);
    deliver(nowMs);
  }
}

void NodeApp::measureIfDue(uint32_t nowMs) {
  if (!measurementTimer_.poll(nowMs)) {
    return;
  }
  Measurement measurement = measure();
  measurement.takenAtUptimeMs = uptimeMs();
  queue_.enqueue(measurement);
  logMeasurement(queue_.at(queue_.size() - 1));
  logBuffer(queue_.size(), kBufferCapacity, queue_.droppedCount());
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
  deliveryLog_.report(delivery_.deliver(nowMs), queue_.size());
}

}  // namespace loza
