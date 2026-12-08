#pragma once

#include <cstddef>
#include <cstdint>

#include "config_sync.h"
#include "delivery_service.h"
#include "measurement.h"
#include "measurement_processor.h"
#include "threshold_monitor.h"

namespace loza {

// Diagnostic journal of the node on the serial port (IR-29). Secrets are never printed.
// The median ADC codes are printed next to the values to check the calibration.
void logMeasurement(const Measurement& measurement, const AdcReadings& adc);
void logBuffer(std::size_t size, std::size_t capacity, uint32_t dropped);

// Prints attempts and their results; repeated "waiting" or "not configured"
// states are printed once, otherwise they would flood the log on every loop.
class DeliveryLog {
 public:
  void report(const DeliveryReport& report, std::size_t pending);

 private:
  DeliveryStatus lastStatus_ = DeliveryStatus::kIdle;
};

// Prints the alarms that started or ended with the last measurement.
void logAlarms(const AlarmChange& change);

// Prints the result of a configuration download; "not configured" is left to
// the delivery log, which already reports it.
void logConfigSync(const SyncReport& report, uint32_t configVersion);

}  // namespace loza
