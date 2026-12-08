#pragma once

#include <cstddef>
#include <cstdint>

#include "delivery_service.h"
#include "measurement.h"

namespace loza {

// Diagnostic journal of the node on the serial port (IR-29). Secrets are never printed.
void logMeasurement(const Measurement& measurement);
void logBuffer(std::size_t size, std::size_t capacity, uint32_t dropped);

// Prints attempts and their results; repeated "waiting" or "not configured"
// states are printed once, otherwise they would flood the log on every loop.
class DeliveryLog {
 public:
  void report(const DeliveryReport& report, std::size_t pending);

 private:
  DeliveryStatus lastStatus_ = DeliveryStatus::kIdle;
};

}  // namespace loza
