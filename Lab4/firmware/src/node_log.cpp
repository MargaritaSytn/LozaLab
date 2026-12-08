#include "node_log.h"

#include <Arduino.h>

namespace loza {

namespace {

constexpr uint32_t kMsPerSecond = 1000;

void printValue(const char* name, const std::optional<float>& value, const char* unit) {
  if (value) {
    Serial.printf(" %s %.1f%s", name, *value, unit);
  } else {
    Serial.printf(" %s -", name);
  }
}

void printAdc(const std::optional<float>& code) {
  if (code) {
    Serial.printf(" (adc %.0f)", *code);
  }
}

bool isRepeatedState(DeliveryStatus status) {
  return status == DeliveryStatus::kIdle || status == DeliveryStatus::kWaiting ||
         status == DeliveryStatus::kNotConfigured;
}

void printRefusedParts(uint8_t refused) {
  if (refused & settings_change::kInterval) {
    Serial.println("[config] interval is outside 10-3600 s; kept the local value");
  }
  if (refused & settings_change::kCalibration) {
    Serial.println("[config] calibration is not usable; kept the local values");
  }
  if (refused & settings_change::kThresholds) {
    Serial.println("[config] thresholds are not usable; kept the local values");
  }
}

}  // namespace

void logMeasurement(const Measurement& measurement, const AdcReadings& adc) {
  Serial.printf("[measure] #%u", measurement.seqNo);
  printValue("air", measurement.airTemperatureC, "C");
  printValue("rh", measurement.airHumidityPct, "%");
  printValue("soil", measurement.soilMoisturePct, "%");
  printAdc(adc.soil);
  const char* leaf = !measurement.leafIsWet ? "-" : (*measurement.leafIsWet ? "wet" : "dry");
  Serial.printf(" leaf %s", leaf);
  printAdc(adc.leaf);
  Serial.printf(" flags %u\r\n", measurement.qualityFlags);
}

void logBuffer(std::size_t size, std::size_t capacity, uint32_t dropped) {
  Serial.printf("[buffer] %u of %u records, %u dropped\r\n", size, capacity, dropped);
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
      Serial.println("[send] waiting for time synchronization or the next attempt");
      break;
    case DeliveryStatus::kNotConfigured:
      Serial.println("[send] server address, node id or device key is not set");
      break;
    case DeliveryStatus::kDelivered:
      Serial.printf("[send] %u records confirmed, %u left\r\n", report.removed, pending);
      break;
    case DeliveryStatus::kResynchronized:
      Serial.println("[send] the server already has newer numbers; records renumbered");
      break;
    case DeliveryStatus::kUnauthorized:
      Serial.printf("[send] device key refused (HTTP %d), retry in %u s\r\n", report.httpStatus,
                    report.retryInMs / kMsPerSecond);
      break;
    case DeliveryStatus::kRejected:
      Serial.printf("[send] server refused %u records (HTTP %d); they were dropped\r\n",
                    report.removed, report.httpStatus);
      break;
    case DeliveryStatus::kFailed:
      Serial.printf("[send] failed (HTTP %d), retry in %u s\r\n", report.httpStatus,
                    report.retryInMs / kMsPerSecond);
      break;
  }
}

void logAlarms(const AlarmChange& change) {
  char text[kAlarmTextCapacity];
  if (change.raised != alarm::kNone) {
    Serial.printf("[alarm] started: %s; sending at once\r\n",
                  describeAlarms(change.raised, text));
  }
  if (change.cleared != alarm::kNone) {
    Serial.printf("[alarm] ended: %s\r\n", describeAlarms(change.cleared, text));
  }
}

void logConfigSync(const SyncReport& report, uint32_t configVersion) {
  switch (report.status) {
    case SyncStatus::kNotConfigured:
    case SyncStatus::kUnchanged:
      break;
    case SyncStatus::kApplied:
      Serial.printf("[config] version %u applied\r\n", static_cast<unsigned>(configVersion));
      printRefusedParts(report.apply.refused);
      break;
    case SyncStatus::kUnauthorized:
      Serial.printf("[config] device key refused (HTTP %d)\r\n", report.httpStatus);
      break;
    case SyncStatus::kFailed:
      Serial.printf("[config] download failed (HTTP %d)\r\n", report.httpStatus);
      break;
  }
}

}  // namespace loza
