#include "line_editor.h"

#include <cstring>

namespace loza {

namespace {

constexpr char kCarriageReturn = '\r';
constexpr char kLineFeed = '\n';
constexpr char kBackspace = '\b';
constexpr char kDelete = 0x7F;  // what most terminals send for the Backspace key
// Commands are plain ASCII. Other bytes come from a wrong keyboard layout
// (a Cyrillic letter is two UTF-8 bytes) and would only spoil the command.
constexpr unsigned char kFirstPrintable = ' ';
constexpr unsigned char kLastPrintable = '~';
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
  } else if (const auto code = static_cast<unsigned char>(symbol);
             code >= kFirstPrintable && code <= kLastPrintable) {
    append(symbol);
  }
  return nullptr;  // control characters and non-ASCII bytes are ignored
}

void LineEditor::makeRoomForLog() {
  if (length_ == 0 || movedByLog_) {
    return;
  }
  echo_.write("\n");
  movedByLog_ = true;
}

void LineEditor::restoreAfterLog() {
  if (!movedByLog_) {
    return;
  }
  movedByLog_ = false;
  redraw();
}

char* LineEditor::finishLine() {
  movedByLog_ = false;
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
  const bool secret = secretAt(length_);
  line_[length_++] = symbol;
  echo(secret ? kSecretMask : symbol);
}

// A character is secret when it follows a complete secret prefix.
bool LineEditor::secretAt(std::size_t position) const {
  for (const char* prefix : kSecretPrefixes) {
    const std::size_t prefixLength = std::strlen(prefix);
    if (position >= prefixLength && std::strncmp(line_, prefix, prefixLength) == 0) {
      return true;
    }
  }
  return false;
}

void LineEditor::redraw() {
  for (std::size_t position = 0; position < length_; ++position) {
    echo(secretAt(position) ? kSecretMask : line_[position]);
  }
}

void LineEditor::echo(char symbol) {
  const char text[] = {symbol, '\0'};
  echo_.write(text);
}

}  // namespace loza
