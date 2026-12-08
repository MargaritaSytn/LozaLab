#include "node_sensors.h"

#include <Arduino.h>

#include "board_pins.h"

namespace loza {

namespace {
// 12 bits give the 0..4095 range used by the soil calibration on the server.
constexpr uint8_t kAdcResolutionBits = 12;
}  // namespace

void NodeSensors::begin() {
  dht_.setup(pins::kDht22, DHTesp::DHT22);
  analogReadResolution(kAdcResolutionBits);
  // 11 dB attenuation lets the ADC measure the whole 0..3.3 V output of the sensors.
  analogSetPinAttenuation(pins::kSoilMoistureAdc, ADC_11db);
  analogSetPinAttenuation(pins::kLeafWetnessAdc, ADC_11db);
}

RawSample NodeSensors::readOnce() {
  const TempAndHumidity climate = dht_.getTempAndHumidity();
  RawSample sample;
  sample.climateOk = dht_.getStatus() == DHTesp::ERROR_NONE;
  sample.airTemperatureC = climate.temperature;
  sample.airHumidityPct = climate.humidity;
  sample.soilAdc = analogRead(pins::kSoilMoistureAdc);
  sample.leafAdc = analogRead(pins::kLeafWetnessAdc);
  return sample;
}

uint32_t NodeSensors::minSamplingPeriodMs() { return dht_.getMinimumSamplingPeriod(); }

}  // namespace loza
