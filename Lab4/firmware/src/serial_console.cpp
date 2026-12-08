#include "serial_console.h"

#include <Arduino.h>

namespace loza {

void SerialOutput::write(const char* text) { Serial.print(text); }

char* SerialLineReader::poll() {
  while (Serial.available() > 0) {
    const char symbol = static_cast<char>(Serial.read());
    if (symbol != '\n' && symbol != '\r') {
      if (length_ + 1 < kLineCapacity) {
        line_[length_++] = symbol;
      } else {
        overflow_ = true;
      }
      continue;
    }
    // Terminals send "\r\n", "\r" or "\n"; an empty line between them is skipped.
    if (length_ == 0 && !overflow_) {
      continue;
    }
    line_[length_] = '\0';
    length_ = 0;
    if (overflow_) {
      overflow_ = false;
      Serial.printf("line longer than %u characters ignored\n",
                    static_cast<unsigned>(kLineCapacity - 1));
      continue;
    }
    // No echo: the line may carry the Wi-Fi password or the device key.
    return line_;
  }
  return nullptr;
}

}  // namespace loza
