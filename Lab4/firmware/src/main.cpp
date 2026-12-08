#include <Arduino.h>

#include <array>

#include "firmware_version.h"
#include "interval_timer.h"
#include "measurement_processor.h"
#include "node_sensors.h"
#include "settings_limits.h"

namespace {

constexpr uint32_t kSerialBaud = 115200;

loza::NodeSensors sensors;
loza::MeasurementProcessor processor(loza::kDefaultCalibration);
loza::IntervalTimer measurementTimer(loza::kDefaultIntervalS * loza::kMsPerSecond);

loza::Measurement measure() {
  std::array<loza::RawSample, loza::kSamplesPerMeasurement> series;
  for (std::size_t i = 0; i < series.size(); ++i) {
    if (i > 0) {
      delay(sensors.minSamplingPeriodMs());
    }
    series[i] = sensors.readOnce();
  }
  return processor.process(series.data(), series.size(), millis());
}

void printValue(const char* name, const std::optional<float>& value, const char* unit) {
  if (value) {
    Serial.printf(" %s %.1f %s", name, *value, unit);
  } else {
    Serial.printf(" %s -", name);
  }
}

void logMeasurement(const loza::Measurement& measurement) {
  Serial.print("[measure]");
  printValue("air", measurement.airTemperatureC, "C");
  printValue("rh", measurement.airHumidityPct, "%");
  printValue("soil", measurement.soilMoisturePct, "%");
  const char* leaf = !measurement.leafIsWet ? "-" : (*measurement.leafIsWet ? "wet" : "dry");
  Serial.printf(" leaf %s flags %u\n", leaf, measurement.qualityFlags);
}

}  // namespace

void setup() {
  Serial.begin(kSerialBaud);
  Serial.printf("\nLozaLab sensor node, firmware %s\n", loza::kFirmwareVersion);
  sensors.begin();
  measurementTimer.expire(millis());
}

void loop() {
  if (measurementTimer.poll(millis())) {
    logMeasurement(measure());
  }
}
