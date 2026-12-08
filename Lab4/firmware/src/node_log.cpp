#include "node_log.h"

#include "serial_log.h"

namespace loza {

namespace {

constexpr uint32_t kMsPerSecond = 1000;

void printValue(const char* name, const std::optional<float>& value, const char* unit) {
  if (value) {
    logPrintf(" %s %.1f%s", name, *value, unit);
  } else {
    logPrintf(" %s -", name);
  }
}

void printAdc(const std::optional<float>& code) {
  if (code) {
    logPrintf(" (adc %.0f)", *code);
  }
}

bool isRepeatedState(DeliveryStatus status) {
  return status == DeliveryStatus::kIdle || status == DeliveryStatus::kWaiting ||
         status == DeliveryStatus::kNotConfigured;
}

void printRefusedParts(uint8_t refused) {
  if (refused & settings_change::kInterval) {
    logLine("[config] interval is outside 10-3600 s; kept the local value");
  }
  if (refused & settings_change::kCalibration) {
    logLine("[config] calibration is not usable; kept the local values");
  }
  if (refused & settings_change::kThresholds) {
    logLine("[config] thresholds are not usable; kept the local values");
  }
}

}  // namespace

void logMeasurement(const Measurement& measurement, const AdcReadings& adc) {
  logPrintf("[measure] #%u", measurement.seqNo);
  printValue("air", measurement.airTemperatureC, "C");
  printValue("rh", measurement.airHumidityPct, "%");
  printValue("soil", measurement.soilMoisturePct, "%");
  printAdc(adc.soil);
  const char* leaf = !measurement.leafIsWet ? "-" : (*measurement.leafIsWet ? "wet" : "dry");
  logPrintf(" leaf %s", leaf);
  printAdc(adc.leaf);
  logPrintf(" flags %u\r\n", measurement.qualityFlags);
}

void logBuffer(std::size_t size, std::size_t capacity, uint32_t dropped) {
  logPrintf("[buffer] %u of %u records, %u dropped\r\n", size, capacity, dropped);
}

void DeliveryLog::report(const DeliveryReport& report, std::size_t pending) {
  const bool repeated = isRepeatedState(report.status) && report.status == lastStatus_;
  lastStatus_ = report.status;
  if (repeated) {
    return;
  }
  switch (report.status) {
    case DeliveryStatus::kIdle:
      break;
    case DeliveryStatus::kWaiting:
      logLine("[send] waiting for time synchronization or the next attempt");
      break;
    case DeliveryStatus::kNotConfigured:
      logLine("[send] server address, node id or device key is not set");
      break;
    case DeliveryStatus::kDelivered:
      logPrintf("[send] %u records confirmed, %u left\r\n", report.removed, pending);
      break;
    case DeliveryStatus::kResynchronized:
      logLine("[send] the server already has newer numbers; records renumbered");
      break;
    case DeliveryStatus::kUnauthorized:
      logPrintf("[send] device key refused (HTTP %d), retry in %u s\r\n", report.httpStatus,
                    report.retryInMs / kMsPerSecond);
      break;
    case DeliveryStatus::kRejected:
      logPrintf("[send] server refused %u records (HTTP %d); they were dropped\r\n",
                    report.removed, report.httpStatus);
      break;
    case DeliveryStatus::kFailed:
      logPrintf("[send] failed (HTTP %d), retry in %u s\r\n", report.httpStatus,
                    report.retryInMs / kMsPerSecond);
      break;
  }
}

void logAlarms(const AlarmChange& change) {
  char text[kAlarmTextCapacity];
  if (change.raised != alarm::kNone) {
    logPrintf("[alarm] started: %s; sending at once\r\n",
                  describeAlarms(change.raised, text));
  }
  if (change.cleared != alarm::kNone) {
    logPrintf("[alarm] ended: %s\r\n", describeAlarms(change.cleared, text));
  }
}

void logConfigSync(const SyncReport& report, uint32_t configVersion) {
  switch (report.status) {
    case SyncStatus::kNotConfigured:
    case SyncStatus::kUnchanged:
      break;
    case SyncStatus::kApplied:
      logPrintf("[config] version %u applied\r\n", static_cast<unsigned>(configVersion));
      printRefusedParts(report.apply.refused);
      break;
    case SyncStatus::kUnauthorized:
      logPrintf("[config] device key refused (HTTP %d)\r\n", report.httpStatus);
      break;
    case SyncStatus::kFailed:
      logPrintf("[config] download failed (HTTP %d)\r\n", report.httpStatus);
      break;
  }
}

}  // namespace loza
