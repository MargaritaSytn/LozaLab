#include <unity.h>

#include <string>

#include "../fakes/string_output.h"
#include "line_editor.h"

namespace {

StringOutput echo;

// Feeds the text and returns the line the editor completed, or "" if none.
std::string type(loza::LineEditor& editor, const std::string& text) {
  std::string finished;
  for (const char symbol : text) {
    const char* line = editor.feed(symbol);
    if (line != nullptr) {
      finished = line;
    }
  }
  return finished;
}

}  // namespace

void setUp() { echo.clear(); }
void tearDown() {}

void test_typed_line_is_echoed_and_returned_on_enter() {
  loza::LineEditor editor(echo);
  TEST_ASSERT_EQUAL_STRING("show", type(editor, "show\r").c_str());
  TEST_ASSERT_EQUAL_STRING("show\n", echo.text().c_str());
}

void test_cr_lf_is_one_enter() {
  loza::LineEditor editor(echo);
  type(editor, "status\r\n");
  TEST_ASSERT_EQUAL_STRING("status\n", echo.text().c_str());
  TEST_ASSERT_EQUAL_STRING("help", type(editor, "help\n").c_str());
}

void test_backspace_removes_last_character() {
  loza::LineEditor editor(echo);
  TEST_ASSERT_EQUAL_STRING("show", type(editor, "shox\x7Fw\r").c_str());
  TEST_ASSERT_TRUE(echo.contains("\b \b"));
  TEST_ASSERT_EQUAL_STRING("ok", type(editor, "\bok\r").c_str());  // nothing to erase: ignored
}

void test_secret_values_are_masked() {
  loza::LineEditor editor(echo);
  TEST_ASSERT_EQUAL_STRING("set key Abc123", type(editor, "set key Abc123\r").c_str());
  TEST_ASSERT_TRUE(echo.contains("set key ******"));
  TEST_ASSERT_FALSE(echo.contains("Abc123"));
  echo.clear();
  type(editor, "set wifi.password grapevine\r");
  TEST_ASSERT_TRUE(echo.contains("set wifi.password *********"));
  echo.clear();
  type(editor, "set wifi.ssid Vineyard\r");
  TEST_ASSERT_TRUE(echo.contains("Vineyard"));  // not a secret
}

void test_empty_line_and_control_characters_give_nothing() {
  loza::LineEditor editor(echo);
  TEST_ASSERT_EQUAL_STRING("", type(editor, "\r").c_str());
  TEST_ASSERT_EQUAL_STRING("ab", type(editor, "a\x1b" "b\r").c_str());
}

void test_too_long_line_is_refused() {
  loza::LineEditor editor(echo);
  const std::string tooLong(loza::LineEditor::kCapacity + 10, 'x');
  TEST_ASSERT_EQUAL_STRING("", type(editor, tooLong + "\r").c_str());
  TEST_ASSERT_TRUE(echo.contains("line longer than 159 characters ignored"));
  TEST_ASSERT_EQUAL_STRING("show", type(editor, "show\r").c_str());
}

void test_non_ascii_bytes_are_ignored() {
  loza::LineEditor editor(echo);
  // "\xD0\xB2" is the Cyrillic letter typed with a wrong keyboard layout.
  TEST_ASSERT_EQUAL_STRING("set", type(editor, "\xD0\xB2set\r").c_str());
  TEST_ASSERT_EQUAL_STRING("set\n", echo.text().c_str());
}

void test_typed_text_is_shown_again_after_log_lines() {
  loza::LineEditor editor(echo);
  type(editor, "set int");
  echo.clear();
  editor.makeRoomForLog();
  editor.makeRoomForLog();  // several log lines move the text once
  echo.write("[measure] soil 24.3%\n");
  editor.restoreAfterLog();
  TEST_ASSERT_EQUAL_STRING("\n[measure] soil 24.3%\nset int", echo.text().c_str());
  TEST_ASSERT_EQUAL_STRING("set interval 10", type(editor, "erval 10\r").c_str());
}

void test_log_without_typed_text_changes_nothing() {
  loza::LineEditor editor(echo);
  editor.makeRoomForLog();
  editor.restoreAfterLog();
  TEST_ASSERT_EQUAL_STRING("", echo.text().c_str());
  type(editor, "show\r");
  echo.clear();
  editor.makeRoomForLog();  // the finished line is no longer pending
  TEST_ASSERT_EQUAL_STRING("", echo.text().c_str());
}

void test_secret_stays_masked_when_shown_again() {
  loza::LineEditor editor(echo);
  type(editor, "set key Ab");
  echo.clear();
  editor.makeRoomForLog();
  editor.restoreAfterLog();
  TEST_ASSERT_EQUAL_STRING("\nset key **", echo.text().c_str());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_non_ascii_bytes_are_ignored);
  RUN_TEST(test_typed_text_is_shown_again_after_log_lines);
  RUN_TEST(test_log_without_typed_text_changes_nothing);
  RUN_TEST(test_secret_stays_masked_when_shown_again);
  RUN_TEST(test_typed_line_is_echoed_and_returned_on_enter);
  RUN_TEST(test_cr_lf_is_one_enter);
  RUN_TEST(test_backspace_removes_last_character);
  RUN_TEST(test_secret_values_are_masked);
  RUN_TEST(test_empty_line_and_control_characters_give_nothing);
  RUN_TEST(test_too_long_line_is_refused);
  return UNITY_END();
}
