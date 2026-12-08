#pragma once

#include <cstddef>

#include "text_output.h"

namespace loza {

// Builds a command line from typed characters. Serial terminals usually send
// every key at once and show nothing themselves, so the editor echoes what is
// typed and handles Backspace. The values of secret settings (the Wi-Fi
// password and the device key) are echoed as '*', so they never reach the log.
class LineEditor {
 public:
  explicit LineEditor(TextOutput& echo) : echo_(echo) {}

  // Returns the finished line when Enter arrives, otherwise nullptr. The line
  // stays valid until the next call.
  char* feed(char symbol);

  static constexpr std::size_t kCapacity = 160;

 private:
  char* finishLine();
  void erase();
  void append(char symbol);
  bool typingSecret() const;
  void echo(char symbol);

  TextOutput& echo_;
  char line_[kCapacity] = "";
  std::size_t length_ = 0;
  bool overflow_ = false;
  bool lastWasCarriageReturn_ = false;
};

}  // namespace loza
