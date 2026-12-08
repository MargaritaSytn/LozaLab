#include <Arduino.h>
#include <esp_timer.h>

#include <array>

#include "firmware_version.h"
#include "interval_timer.h"
#include "measurement_processor.h"
#include "measurement_queue.h"
#include "node_sensors.h"
#include "nvs_sequence_store.h"
#include "settings_limits.h"

namespace {

constexpr uint32_t kSerialBaud = 115200;

loza::NodeSensors sensors;
loza::MeasurementProcessor processor(loza::kDefaultCalibration);
loza::NvsSequenceStore sequenceStore;
loza::SequenceCounter sequenceCounter(sequenceStore);
loza::MeasurementQueue queue(sequenceCounter);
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
  Serial.printf("[measure] #%u", measurement.seqNo);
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
  sequenceStore.begin();
  sequenceCounter.begin();
  measurementTimer.expire(millis());
}

void loop() {
  if (measurementTimer.poll(millis())) {
    loza::Measurement measurement = measure();
    // 64-bit microsecond timer: unlike millis(), it does not wrap after 49 days.
    measurement.takenAtUptimeMs = esp_timer_get_time() / 1000;
    queue.enqueue(measurement);
    logMeasurement(queue.at(queue.size() - 1));
    Serial.printf("[buffer] %u of %u records, %u dropped\n", queue.size(),
                  loza::kBufferCapacity, queue.droppedCount());
  }
}
