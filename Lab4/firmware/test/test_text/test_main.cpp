#include <unity.h>

#include "text.h"

void setUp() {}
void tearDown() {}

void test_copy_text_refuses_too_long_value() {
  char target[4] = "old";
  TEST_ASSERT_TRUE(loza::copyText(target, "abc"));
  TEST_ASSERT_EQUAL_STRING("abc", target);
  TEST_ASSERT_FALSE(loza::copyText(target, "abcd"));
  TEST_ASSERT_EQUAL_STRING("abc", target);  // unchanged, not cut to "abc" by chance
}

void test_parse_uint_needs_whole_number() {
  uint32_t value = 7;
  TEST_ASSERT_TRUE(loza::parseUint("900", value));
  TEST_ASSERT_EQUAL_UINT32(900, value);
  TEST_ASSERT_FALSE(loza::parseUint("15s", value));
  TEST_ASSERT_FALSE(loza::parseUint("-1", value));
  TEST_ASSERT_FALSE(loza::parseUint(" 5", value));
  TEST_ASSERT_FALSE(loza::parseUint("", value));
  TEST_ASSERT_FALSE(loza::parseUint("4294967296", value));  // 2^32
  TEST_ASSERT_EQUAL_UINT32(900, value);
}

void test_parse_float() {
  float value = 0.0F;
  TEST_ASSERT_TRUE(loza::parseFloat("-2.5", value));
  TEST_ASSERT_EQUAL_FLOAT(-2.5F, value);
  TEST_ASSERT_FALSE(loza::parseFloat("1,5", value));
  TEST_ASSERT_FALSE(loza::parseFloat("nan", value));
  TEST_ASSERT_FALSE(loza::parseFloat("", value));
}

void test_starts_with() {
  TEST_ASSERT_TRUE(loza::startsWith("https://host", "https://"));
  TEST_ASSERT_FALSE(loza::startsWith("http", "https://"));
}

void test_trim_and_split_first_word() {
  char line[] = "  set   wifi.ssid  My Vineyard  \r\n";
  char* command = loza::trimSpaces(line);
  char* rest = loza::splitFirstWord(command);
  TEST_ASSERT_EQUAL_STRING("set", command);
  char* value = loza::splitFirstWord(rest);
  TEST_ASSERT_EQUAL_STRING("wifi.ssid", rest);
  TEST_ASSERT_EQUAL_STRING("My Vineyard", value);  // inner spaces are kept
}

void test_split_words() {
  char line[] = " 3100  1250 0 50 2000 ";
  char* words[5];
  TEST_ASSERT_EQUAL_UINT32(5, loza::splitWords(line, words, 5));
  TEST_ASSERT_EQUAL_STRING("3100", words[0]);
  TEST_ASSERT_EQUAL_STRING("2000", words[4]);

  char tooMany[] = "1 2 3 4";
  TEST_ASSERT_EQUAL_UINT32(4, loza::splitWords(tooMany, words, 3));
  char empty[] = "   ";
  TEST_ASSERT_EQUAL_UINT32(0, loza::splitWords(empty, words, 3));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_copy_text_refuses_too_long_value);
  RUN_TEST(test_parse_uint_needs_whole_number);
  RUN_TEST(test_parse_float);
  RUN_TEST(test_starts_with);
  RUN_TEST(test_trim_and_split_first_word);
  RUN_TEST(test_split_words);
  return UNITY_END();
}
