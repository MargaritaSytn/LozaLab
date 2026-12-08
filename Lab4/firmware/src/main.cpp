#include <Arduino.h>

#include "node_app.h"

namespace {

constexpr uint32_t kSerialBaud = 115200;

// Global: the application holds the measurement buffer, too large for the loop task stack.
loza::NodeApp app;

}  // namespace

void setup() {
  Serial.begin(kSerialBaud);
  app.begin();
}

void loop() { app.loop(); }
