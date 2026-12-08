#include "measurement_processor.h"

#include <algorithm>
#include <array>

#include "median.h"

namespace loza {

namespace {

constexpr uint32_t kStuckWindowMs = 6UL * 60UL * 60UL * 1000UL;

// Plausible limits from IR-24 and the fastest believable change of each value.
constexpr float kAirTemperatureMinC = -30.0F;
constexpr float kAirTemperatureMaxC = 50.0F;
constexpr float kAirTemperatureMaxStepCPerMin = 2.0F;
constexpr float kPercentMin = 0.0F;
constexpr float kPercentMax = 100.0F;
constexpr float kAirHumidityMaxStepPctPerMin = 10.0F;
constexpr float kSoilMoistureMaxStepPctPerMin = 5.0F;

// Half of the DHT22 resolution (0.1) and of one ADC count: any real change exceeds it.
constexpr float kClimateStuckTolerance = 0.05F;
constexpr float kAdcStuckTolerance = 0.5F;

using Series = std::array<float, kMaxMedianCount>;

}  // namespace

MeasurementProcessor::MeasurementProcessor(const SensorCalibration& calibration)
    : calibration_(calibration),
      airTemperature_{kAirTemperatureMinC, kAirTemperatureMaxC,
                      StepCheck(kAirTemperatureMaxStepCPerMin),
                      StuckDetector(kClimateStuckTolerance, kStuckWindowMs)},
      airHumidity_{kPercentMin, kPercentMax, StepCheck(kAirHumidityMaxStepPctPerMin),
                   StuckDetector(kClimateStuckTolerance, kStuckWindowMs)},
      soilMoisture_{kPercentMin, kPercentMax, StepCheck(kSoilMoistureMaxStepPctPerMin),
                    StuckDetector(kAdcStuckTolerance, kStuckWindowMs)} {}

void MeasurementProcessor::setCalibration(const SensorCalibration& calibration) {
  calibration_ = calibration;
  // New calibration points shift the soil value at once; that is not a fast change.
  soilMoisture_.step.reset();
}

Measurement MeasurementProcessor::process(const RawSample* samples, std::size_t count,
                                          uint32_t nowMs) {
  count = std::min(count, kMaxMedianCount);
  Measurement result;
  processClimate(samples, count, nowMs, result);
  processSoil(samples, count, nowMs, result);
  processLeaf(samples, count, result);
  return result;
}

void MeasurementProcessor::processClimate(const RawSample* samples, std::size_t count,
                                          uint32_t nowMs, Measurement& result) {
  // Failed DHT22 reads are skipped: one lost answer must not spoil the other two.
  Series temperatures{};
  Series humidities{};
  std::size_t valid = 0;
  for (std::size_t i = 0; i < count; ++i) {
    if (samples[i].climateOk) {
      temperatures[valid] = samples[i].airTemperatureC;
      humidities[valid] = samples[i].airHumidityPct;
      ++valid;
    }
  }
  if (valid == 0) {
    result.qualityFlags |= quality::kSensorError;
    return;
  }
  const float temperature = *medianOf(temperatures.data(), valid);
  const float humidity = *medianOf(humidities.data(), valid);
  result.airTemperatureC = temperature;
  result.airHumidityPct = humidity;
  result.qualityFlags |= check(airTemperature_, temperature, temperature, nowMs);
  result.qualityFlags |= check(airHumidity_, humidity, humidity, nowMs);
}

void MeasurementProcessor::processSoil(const RawSample* samples, std::size_t count,
                                       uint32_t nowMs, Measurement& result) {
  Series adc{};
  for (std::size_t i = 0; i < count; ++i) {
    adc[i] = samples[i].soilAdc;
  }
  const std::optional<float> soilAdc = medianOf(adc.data(), count);
  lastAdc_.soil = soilAdc;
  if (!soilAdc || adcAtRail(*soilAdc)) {
    result.qualityFlags |= quality::kSensorError;
    return;
  }
  const float moisture = soilMoisturePct(calibration_, *soilAdc);
  result.soilMoisturePct = moisture;
  // The stuck check looks at the raw ADC value: the calibrated value of a
  // working sensor may legitimately stay at the same percentage for hours.
  result.qualityFlags |= check(soilMoisture_, moisture, *soilAdc, nowMs);
}

void MeasurementProcessor::processLeaf(const RawSample* samples, std::size_t count,
                                       Measurement& result) {
  Series adc{};
  for (std::size_t i = 0; i < count; ++i) {
    adc[i] = samples[i].leafAdc;
  }
  const std::optional<float> leafAdc = medianOf(adc.data(), count);
  lastAdc_.leaf = leafAdc;
  if (leafAdc) {
    result.leafIsWet = leafIsWet(calibration_, *leafAdc);
  }
}

uint8_t MeasurementProcessor::check(Channel& channel, float value, float stuckValue,
                                    uint32_t nowMs) {
  uint8_t flags = quality::kOk;
  // Both history checks run on every reading so that their state stays current.
  const bool tooFast = channel.step.isTooFast(value, nowMs);
  if (value < channel.plausibleMin || value > channel.plausibleMax || tooFast) {
    flags |= quality::kOutOfRange;
  }
  if (channel.stuck.isStuck(stuckValue, nowMs)) {
    flags |= quality::kStuck;
  }
  return flags;
}

}  // namespace loza
