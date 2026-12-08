#include "text.h"

#include <cctype>
#include <cerrno>
#include <cmath>
#include <cstdlib>

namespace loza {

namespace {
constexpr int kDecimalBase = 10;
}  // namespace

bool parseUint(const char* text, uint32_t& value) {
  if (text == nullptr || *text < '0' || *text > '9') {
    return false;  // strtoul would accept a sign or leading spaces
  }
  char* end = nullptr;
  errno = 0;
  const unsigned long parsed = std::strtoul(text, &end, kDecimalBase);
  if (errno != 0 || *end != '\0' || parsed > UINT32_MAX) {
    return false;
  }
  value = static_cast<uint32_t>(parsed);
  return true;
}

bool parseFloat(const char* text, float& value) {
  if (text == nullptr || *text == '\0') {
    return false;
  }
  char* end = nullptr;
  errno = 0;
  const float parsed = std::strtof(text, &end);
  if (errno != 0 || *end != '\0' || !std::isfinite(parsed)) {
    return false;
  }
  value = parsed;
  return true;
}

bool startsWith(const char* text, const char* prefix) {
  return std::strncmp(text, prefix, std::strlen(prefix)) == 0;
}

char* trimSpaces(char* text) {
  while (std::isspace(static_cast<unsigned char>(*text))) {
    ++text;
  }
  std::size_t length = std::strlen(text);
  while (length > 0 && std::isspace(static_cast<unsigned char>(text[length - 1]))) {
    text[--length] = '\0';
  }
  return text;
}

char* splitFirstWord(char* text) {
  char* rest = text;
  while (*rest != '\0' && !std::isspace(static_cast<unsigned char>(*rest))) {
    ++rest;
  }
  if (*rest != '\0') {
    *rest++ = '\0';
  }
  return trimSpaces(rest);
}

std::size_t splitWords(char* text, char** words, std::size_t maxWords) {
  std::size_t count = 0;
  char* rest = trimSpaces(text);
  while (*rest != '\0') {
    if (count == maxWords) {
      return maxWords + 1;
    }
    words[count++] = rest;
    rest = splitFirstWord(rest);
  }
  return count;
}

}  // namespace loza
