#pragma once

#include <cstdint>

#include "debouncer.h"

namespace loza {

// The "measure now" button: closes the pin to ground, so it reads LOW when pressed.
class MeasureButton {
 public:
  MeasureButton();

  void begin();
  // True once per press.
  bool wasPressed(uint32_t nowMs);

 private:
  Debouncer debouncer_;
};

}  // namespace loza
