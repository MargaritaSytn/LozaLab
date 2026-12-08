#include "serial_console.h"

#include <Arduino.h>

namespace loza {

// Serial terminals expect CR LF; the console text uses plain line feeds.
void SerialOutput::write(const char* text) {
  for (const char* symbol = text; *symbol != '\0'; ++symbol) {
    if (*symbol == '\n') {
      Serial.write('\r');
    }
    Serial.write(*symbol);
  }
}

char* SerialLineReader::poll() {
  while (Serial.available() > 0) {
    char* line = editor_.feed(static_cast<char>(Serial.read()));
    if (line != nullptr) {
      return line;
    }
  }
  return nullptr;
}

}  // namespace loza
