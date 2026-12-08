#pragma once

#include <string>

#include "text_output.h"

// Collects everything the console prints, so a test can look for a phrase.
class StringOutput : public loza::TextOutput {
 public:
  void write(const char* text) override { text_ += text; }

  bool contains(const std::string& phrase) const { return text_.find(phrase) != std::string::npos; }
  void clear() { text_.clear(); }
  const std::string& text() const { return text_; }

 private:
  std::string text_;
};
