#pragma once

#include <cstddef>
#include <cstdint>

#include "measurement.h"
#include "node_settings.h"

namespace loza {

// Local alarms of the node (IR-25), one bit each.
namespace alarm {
constexpr uint8_t kNone = 0;
constexpr uint8_t kFrost = 1;    // air temperature at or below frost_c
constexpr uint8_t kHeat = 2;     // air temperature at or above heat_c
constexpr uint8_t kSoilDry = 4;  // soil moisture below soil_low_pct
}  // namespace alarm

struct AlarmChange {
  uint8_t active = alarm::kNone;
  uint8_t raised = alarm::kNone;   // started with this measurement
  uint8_t cleared = alarm::kNone;  // ended with this measurement
};

// Compares measurements with the local thresholds. An alarm starts when the
// value crosses the limit and ends only when it has moved back by a margin:
// a value that hovers at the limit would otherwise start a new alarm, and an
// out-of-turn transmission, with every measurement.
class ThresholdMonitor {
 public:
  AlarmChange update(const Measurement& measurement, const LocalThresholds& thresholds);
  uint8_t active() const { return active_; }

 private:
  uint8_t active_ = alarm::kNone;
};

// Room for the names of all alarms at once.
constexpr std::size_t kAlarmTextCapacity = 32;

// The alarms as text for the log and the console, e.g. "frost, dry soil";
// returns "none" when no bit is set.
const char* describeAlarms(uint8_t alarms, char (&text)[kAlarmTextCapacity]);

}  // namespace loza
