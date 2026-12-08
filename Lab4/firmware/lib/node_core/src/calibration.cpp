#include "calibration.h"

namespace loza {

namespace {
constexpr float kMinPct = 0.0F;
constexpr float kMaxPct = 100.0F;
// ADC noise keeps a real sensor a few counts away from the rails.
constexpr float kRailMarginAdc = 16.0F;

bool isPercent(float value) { return value >= kMinPct && value <= kMaxPct; }
}  // namespace

bool isValid(const SensorCalibration& calibration) {
  return calibration.soilAdcDry <= kAdcMax && calibration.soilAdcWet <= kAdcMax &&
         calibration.leafWetAdc <= kAdcMax && calibration.soilAdcDry != calibration.soilAdcWet &&
         isPercent(calibration.soilMoistureDryPct) && isPercent(calibration.soilMoistureWetPct) &&
         calibration.soilMoistureDryPct < calibration.soilMoistureWetPct;
}

float soilMoisturePct(const SensorCalibration& calibration, float adc) {
  const float adcDry = calibration.soilAdcDry;
  const float adcWet = calibration.soilAdcWet;
  const float span = calibration.soilMoistureWetPct - calibration.soilMoistureDryPct;
  return calibration.soilMoistureDryPct + span * (adcDry - adc) / (adcDry - adcWet);
}

bool leafIsWet(const SensorCalibration& calibration, float adc) {
  return adc >= calibration.leafWetAdc;
}

bool adcAtRail(float adc) { return adc <= kRailMarginAdc || adc >= kAdcMax - kRailMarginAdc; }

}  // namespace loza
