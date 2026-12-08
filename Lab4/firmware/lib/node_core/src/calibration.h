#pragma once

#include <cstdint>

namespace loza {

constexpr uint16_t kAdcMax = 4095;  // 12-bit ADC of the ESP32

// Two-point soil moisture calibration and the leaf wetness threshold.
// Field names follow the "calibration" object of the server API.
struct SensorCalibration {
  uint16_t soilAdcDry;
  uint16_t soilAdcWet;
  float soilMoistureDryPct;
  float soilMoistureWetPct;
  uint16_t leafWetAdc;
};

// Typical capacitive soil sensor powered from 3.3 V: drier soil gives a higher ADC value.
constexpr SensorCalibration kDefaultCalibration{3100, 1250, 0.0F, 50.0F, 2000};

// The same rules as the server: the ADC points differ (the formula divides by
// their difference) and the dry point has the lower moisture.
bool isValid(const SensorCalibration& calibration);

// IR-23: θ = θdry + (θwet − θdry) · (ADCdry − ADC) / (ADCdry − ADCwet).
// The result is not clamped: a value outside 0..100 % means that the sensor
// needs a new calibration, and the quality check reports it.
float soilMoisturePct(const SensorCalibration& calibration, float adc);

// The leaf wetness sensor gives a higher ADC value when water bridges its electrodes.
bool leafIsWet(const SensorCalibration& calibration, float adc);

// A reading pinned to 0 or to the ADC maximum means a broken wire or a short circuit.
bool adcAtRail(float adc);

}  // namespace loza
