#include "serial_log.h"

#include <Arduino.h>

#include <cstdarg>
#include <cstdio>

namespace loza {

namespace {

// The longest journal line is about 120 characters; Print::printf would take
// longer text from the heap, a fixed buffer keeps the log out of it.
constexpr std::size_t kLogTextCapacity = 256;

LineEditor* consoleLine = nullptr;

void makeRoomForLog() {
  if (consoleLine != nullptr) {
    consoleLine->makeRoomForLog();
  }
}

}  // namespace

void attachConsoleLine(LineEditor& editor) { consoleLine = &editor; }

void logPrintf(const char* format, ...) {
  static char text[kLogTextCapacity];
  va_list arguments;
  va_start(arguments, format);
  std::vsnprintf(text, sizeof(text), format, arguments);
  va_end(arguments);
  makeRoomForLog();
  Serial.print(text);
}

void logLine(const char* text) {
  makeRoomForLog();
  Serial.print(text);
  Serial.print("\r\n");
}

}  // namespace loza
