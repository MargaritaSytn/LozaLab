#include <Arduino.h>

#include "firmware_version.h"
#include "interval_timer.h"
#include "node_sensors.h"
#include "settings_limits.h"

namespace {

constexpr uint32_t kSerialBaud = 115200;

loza::NodeSensors sensors;
loza::IntervalTimer measurementTimer(loza::kDefaultIntervalS * loza::kMsPerSecond);

void logSample(const loza::RawSample& sample) {
  if (sample.climateOk) {
    Serial.printf("[sensor] air %.1f C, %.1f %%RH", sample.airTemperatureC, sample.airHumidityPct);
  } else {
    Serial.print("[sensor] air: DHT22 error");
  }
  Serial.printf(", soil ADC %u, leaf ADC %u\n", sample.soilAdc, sample.leafAdc);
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
    logSample(sensors.readOnce());
  }
}
