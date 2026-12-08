#pragma once

namespace loza {

// Destination of console replies: the serial port on the node, a string in the tests.
class TextOutput {
 public:
  virtual ~TextOutput() = default;
  virtual void write(const char* text) = 0;

  // Formats into a fixed buffer; longer lines are cut, never allocated.
  void printf(const char* format, ...) __attribute__((format(printf, 2, 3)));
};

}  // namespace loza
