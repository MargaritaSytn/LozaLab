#pragma once

#include <cstddef>

#include "text_output.h"

namespace loza {

// Console replies go straight to the serial port.
class SerialOutput : public TextOutput {
 public:
  void write(const char* text) override;
};

// Collects characters from the serial port into a line without blocking the main loop.
class SerialLineReader {
 public:
  // Returns the line once Enter was received, otherwise nullptr. The line
  // stays valid until the next call.
  char* poll();

 private:
  static constexpr std::size_t kLineCapacity = 160;

  char line_[kLineCapacity] = "";
  std::size_t length_ = 0;
  bool overflow_ = false;
};

}  // namespace loza
