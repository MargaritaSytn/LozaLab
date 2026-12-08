#include "measure_button.h"

#include <Arduino.h>

#include "board_pins.h"

namespace loza {

namespace {
// Mechanical contacts settle within a few milliseconds; 50 ms is safe and still feels instant.
constexpr uint32_t kSettleMs = 50;
}  // namespace

MeasureButton::MeasureButton() : debouncer_(kSettleMs) {}

void MeasureButton::begin() { pinMode(pins::kMeasureButton, INPUT_PULLUP); }

bool MeasureButton::wasPressed(uint32_t nowMs) {
  return debouncer_.update(digitalRead(pins::kMeasureButton) == LOW, nowMs);
}

}  // namespace loza
