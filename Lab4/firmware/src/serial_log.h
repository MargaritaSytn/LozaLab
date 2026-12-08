#pragma once

#include "line_editor.h"

namespace loza {

// Every journal line goes through these functions, so a log line printed while
// a command is typed does not break it: the typed text moves below the log.

// The console line to keep readable; without it the log is printed as is.
void attachConsoleLine(LineEditor& editor);

// Prints formatted text; the caller ends the line with "\r\n".
void logPrintf(const char* format, ...) __attribute__((format(printf, 1, 2)));

// Prints the text and ends the line.
void logLine(const char* text);

}  // namespace loza
