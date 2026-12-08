#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>

#include "calibration.h"
#include "measurement.h"
#include "raw_sample.h"
#include "signal_checks.h"

namespace loza {

// Readings taken in a row for one measurement; the median of them is stored.
constexpr std::size_t kSamplesPerMeasurement = 3;

// Turns raw sensor samples into a measurement (IR-22 – IR-24):
// median filtering, soil moisture calibration, leaf wetness state and
// quality flags. It keeps the history needed for the rate and stuck checks,
// so one instance must process all measurements of the node in order.
class MeasurementProcessor {
 public:
  explicit MeasurementProcessor(const SensorCalibration& calibration);

  void setCalibration(const SensorCalibration& calibration);
  const SensorCalibration& calibration() const { return calibration_; }

  Measurement process(const RawSample* samples, std::size_t count, uint32_t nowMs);

 private:
  struct Channel {
    float plausibleMin;
    float plausibleMax;
    StepCheck step;
    StuckDetector stuck;
  };

  void processClimate(const RawSample* samples, std::size_t count, uint32_t nowMs,
                      Measurement& result);
  void processSoil(const RawSample* samples, std::size_t count, uint32_t nowMs,
                   Measurement& result);
  void processLeaf(const RawSample* samples, std::size_t count, Measurement& result) const;

  static uint8_t check(Channel& channel, float value, float stuckValue, uint32_t nowMs);

  SensorCalibration calibration_;
  Channel airTemperature_;
  Channel airHumidity_;
  Channel soilMoisture_;
};

}  // namespace loza
