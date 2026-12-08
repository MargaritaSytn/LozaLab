#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace loza {

// Copies a C string into a fixed buffer; returns false (and leaves the
// target unchanged) when the text does not fit, so a setting is never cut short.
template <std::size_t N>
bool copyText(char (&target)[N], const char* source) {
  const std::size_t length = std::strlen(source);
  if (length >= N) {
    return false;
  }
  std::memcpy(target, source, length + 1);
  return true;
}

// Whole-string number parsing: "15s" or "" are refused instead of read as 15 or 0.
bool parseUint(const char* text, uint32_t& value);
bool parseFloat(const char* text, float& value);

bool startsWith(const char* text, const char* prefix);

// In-place helpers for command lines; they write terminating zeros into `text`.
char* trimSpaces(char* text);
// Cuts the first word off and returns the rest of the line without leading spaces.
char* splitFirstWord(char* text);
// Splits into at most `maxWords` words; returns how many were found, or
// maxWords + 1 when there are more.
std::size_t splitWords(char* text, char** words, std::size_t maxWords);

}  // namespace loza
