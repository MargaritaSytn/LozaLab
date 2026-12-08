#include "status_led.h"

#include <Arduino.h>

#include "board_pins.h"

namespace loza {

void StatusLed::begin() {
  pinMode(pins::kStatusLed, OUTPUT);
  digitalWrite(pins::kStatusLed, LOW);
}

void StatusLed::turnOff() {
  on_ = false;
  digitalWrite(pins::kStatusLed, LOW);
}

void StatusLed::show(LedPattern pattern, uint32_t nowMs) {
  const bool on = isLedOn(pattern, nowMs);
  if (on != on_) {
    on_ = on;
    digitalWrite(pins::kStatusLed, on ? HIGH : LOW);
  }
}

}  // namespace loza
