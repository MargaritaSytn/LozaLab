#pragma once

#include "line_editor.h"
#include "text_output.h"

namespace loza {

// Console replies go straight to the serial port.
class SerialOutput : public TextOutput {
 public:
  void write(const char* text) override;
};

// Feeds the characters waiting in the serial port to the line editor without
// blocking the main loop.
class SerialLineReader {
 public:
  explicit SerialLineReader(TextOutput& echo) : editor_(echo) {}

  // Returns the line once Enter was received, otherwise nullptr.
  char* poll();

  // The line being typed; the log keeps it readable (see serial_log.h).
  LineEditor& editor() { return editor_; }

 private:
  LineEditor editor_;
};

}  // namespace loza
