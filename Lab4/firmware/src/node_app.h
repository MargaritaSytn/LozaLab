#pragma once

#include "arduino_http_transport.h"
#include "delivery_service.h"
#include "interval_timer.h"
#include "measurement_processor.h"
#include "measurement_queue.h"
#include "node_log.h"
#include "node_sensors.h"
#include "nvs_sequence_store.h"
#include "server_access.h"
#include "time_sync.h"
#include "utc_clock.h"
#include "wifi_link.h"

namespace loza {

// Wires the hardware adapters to the business logic and runs the main cycle:
// measure on schedule, buffer, deliver when the network is up.
// The object holds the measurement buffer, so it must be a global, not a stack variable.
class NodeApp {
 public:
  NodeApp();

  void begin();
  void loop();

 private:
  void measureIfDue(uint32_t nowMs);
  Measurement measure();
  void deliver(uint32_t nowMs);

  NodeSensors sensors_;
  MeasurementProcessor processor_;
  NvsSequenceStore sequenceStore_;
  SequenceCounter sequenceCounter_;
  MeasurementQueue queue_;
  IntervalTimer measurementTimer_;
  UtcClock clock_;
  TimeSync timeSync_;
  WifiLink wifi_;
  ServerAccess access_;
  ArduinoHttpTransport transport_;
  DeliveryService delivery_;
  DeliveryLog deliveryLog_;
};

}  // namespace loza
