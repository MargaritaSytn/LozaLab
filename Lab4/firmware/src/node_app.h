#pragma once

#include "arduino_http_transport.h"
#include "command_console.h"
#include "config_sync.h"
#include "delivery_service.h"
#include "interval_timer.h"
#include "measurement_processor.h"
#include "measurement_queue.h"
#include "node_log.h"
#include "node_sensors.h"
#include "node_settings.h"
#include "nvs_sequence_store.h"
#include "nvs_settings_store.h"
#include "serial_console.h"
#include "time_sync.h"
#include "utc_clock.h"
#include "wifi_link.h"

namespace loza {

// Wires the hardware adapters to the business logic and runs the main cycle:
// serve the console, measure on schedule, buffer, deliver and refresh the
// configuration when the network is up.
// The object holds the measurement buffer, so it must be a global, not a stack variable.
class NodeApp {
 public:
  NodeApp();

  void begin();
  void loop();

 private:
  void loadSettings();
  void applySettings(uint8_t changed);
  void serveConsole(uint32_t nowMs);
  void perform(ConsoleAction action, uint32_t nowMs);
  void printStatus();
  void measureIfDue(uint32_t nowMs);
  Measurement measure();
  void deliver(uint32_t nowMs);
  void syncConfigIfDue(uint32_t nowMs);

  // Declared first: the services below keep references to its parts.
  NodeSettings settings_;
  NvsSettingsStore settingsStore_;
  SerialOutput consoleOutput_;
  SerialLineReader consoleInput_;
  CommandConsole console_;

  NodeSensors sensors_;
  MeasurementProcessor processor_;
  NvsSequenceStore sequenceStore_;
  SequenceCounter sequenceCounter_;
  MeasurementQueue queue_;
  IntervalTimer measurementTimer_;
  UtcClock clock_;
  TimeSync timeSync_;
  WifiLink wifi_;
  ArduinoHttpTransport transport_;
  DeliveryService delivery_;
  DeliveryLog deliveryLog_;
  ConfigSync configSync_;
  IntervalTimer configTimer_;
};

}  // namespace loza
