#include "text_output.h"

#include <cstdarg>
#include <cstdio>

namespace loza {

namespace {
constexpr int kLineCapacity = 256;
}  // namespace

void TextOutput::printf(const char* format, ...) {
  char line[kLineCapacity];
  va_list arguments;
  va_start(arguments, format);
  std::vsnprintf(line, sizeof(line), format, arguments);
  va_end(arguments);
  write(line);
}

}  // namespace loza
