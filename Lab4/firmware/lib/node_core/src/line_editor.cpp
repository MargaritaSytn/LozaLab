#include "line_editor.h"

#include <cstring>

namespace loza {

namespace {

constexpr char kCarriageReturn = '\r';
constexpr char kLineFeed = '\n';
constexpr char kBackspace = '\b';
constexpr char kDelete = 0x7F;  // what most terminals send for the Backspace key
constexpr char kFirstPrintable = ' ';
constexpr char kSecretMask = '*';

// Commands whose value is a secret; the prefix itself is echoed as typed.
constexpr const char* kSecretPrefixes[] = {"set wifi.password ", "set key "};

}  // namespace

char* LineEditor::feed(char symbol) {
  const bool afterCarriageReturn = lastWasCarriageReturn_;
  lastWasCarriageReturn_ = symbol == kCarriageReturn;
  if (symbol == kCarriageReturn || symbol == kLineFeed) {
    // "\r\n" is one Enter: the line feed after a carriage return is ignored.
    if (symbol == kLineFeed && afterCarriageReturn) {
      return nullptr;
    }
    echo_.write("\n");
    return finishLine();
  }
  if (symbol == kBackspace || symbol == kDelete) {
    erase();
  } else if (symbol >= kFirstPrintable) {
    append(symbol);
  }
  return nullptr;  // other control characters are ignored
}

char* LineEditor::finishLine() {
  line_[length_] = '\0';
  const bool empty = length_ == 0;
  length_ = 0;
  if (overflow_) {
    overflow_ = false;
    echo_.printf("line longer than %u characters ignored\n",
                 static_cast<unsigned>(kCapacity - 1));
    return nullptr;
  }
  return empty ? nullptr : line_;
}

void LineEditor::erase() {
  if (length_ == 0) {
    return;
  }
  --length_;
  echo_.write("\b \b");  // step back, overwrite with a space, step back again
}

void LineEditor::append(char symbol) {
  if (length_ + 1 >= kCapacity) {
    overflow_ = true;
    return;
  }
  const bool secret = typingSecret();
  line_[length_++] = symbol;
  echo(secret ? kSecretMask : symbol);
}

bool LineEditor::typingSecret() const {
  for (const char* prefix : kSecretPrefixes) {
    const std::size_t prefixLength = std::strlen(prefix);
    if (length_ >= prefixLength && std::strncmp(line_, prefix, prefixLength) == 0) {
      return true;
    }
  }
  return false;
}

void LineEditor::echo(char symbol) {
  const char text[] = {symbol, '\0'};
  echo_.write(text);
}

}  // namespace loza
