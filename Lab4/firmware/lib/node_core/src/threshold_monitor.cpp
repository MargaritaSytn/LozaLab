#include "threshold_monitor.h"

#include <cstdio>

namespace loza {

namespace {

// Margins of the size of the sensor error (DHT22: +-0.5 C), so noise alone
// cannot end an alarm and start it again.
constexpr float kTemperatureMarginC = 0.5F;
constexpr float kSoilMarginPct = 1.0F;

// Like the server, the node does not trust readings out of range or stuck.
constexpr uint8_t kUnreliable = quality::kOutOfRange | quality::kStuck;

struct AlarmName {
  uint8_t bit;
  const char* name;
};

constexpr AlarmName kAlarmNames[] = {
    {alarm::kFrost, "frost"}, {alarm::kHeat, "heat"}, {alarm::kSoilDry, "dry soil"}};

// Applies one alarm rule; a missing value keeps the alarm as it was.
void updateAlarm(uint8_t bit, const std::optional<float>& value, bool crossed, bool recovered,
                 uint8_t& active) {
  if (!value) {
    return;
  }
  if (crossed) {
    active |= bit;
  } else if (recovered) {
    active &= static_cast<uint8_t>(~bit);
  }
}

}  // namespace

AlarmChange ThresholdMonitor::update(const Measurement& measurement,
                                     const LocalThresholds& thresholds) {
  const uint8_t previous = active_;
  if ((measurement.qualityFlags & kUnreliable) == 0) {
    const float air = measurement.airTemperatureC.value_or(0.0F);
    const float soil = measurement.soilMoisturePct.value_or(0.0F);
    updateAlarm(alarm::kFrost, measurement.airTemperatureC, air <= thresholds.frostC,
                air > thresholds.frostC + kTemperatureMarginC, active_);
    updateAlarm(alarm::kHeat, measurement.airTemperatureC, air >= thresholds.heatC,
                air < thresholds.heatC - kTemperatureMarginC, active_);
    updateAlarm(alarm::kSoilDry, measurement.soilMoisturePct, soil < thresholds.soilLowPct,
                soil >= thresholds.soilLowPct + kSoilMarginPct, active_);
  }
  AlarmChange change;
  change.active = active_;
  change.raised = static_cast<uint8_t>(active_ & ~previous);
  change.cleared = static_cast<uint8_t>(previous & ~active_);
  return change;
}

const char* describeAlarms(uint8_t alarms, char (&text)[kAlarmTextCapacity]) {
  std::size_t used = 0;
  for (const AlarmName& alarmName : kAlarmNames) {
    if ((alarms & alarmName.bit) != 0) {
      used += static_cast<std::size_t>(std::snprintf(text + used, kAlarmTextCapacity - used,
                                                     "%s%s", used == 0 ? "" : ", ",
                                                     alarmName.name));
    }
  }
  return used == 0 ? "none" : text;
}

}  // namespace loza
