#include <unity.h>

#include <ArduinoJson.h>

#include <cstring>

#include "json_arena.h"

namespace {

constexpr std::size_t kSmallCapacity = 256;

alignas(std::max_align_t) uint8_t storage[kSmallCapacity];

}  // namespace

void setUp() {}
void tearDown() {}

void test_blocks_follow_each_other() {
  loza::JsonArena arena(storage, sizeof(storage));
  void* first = arena.allocate(10);
  void* second = arena.allocate(10);
  TEST_ASSERT_NOT_NULL(first);
  TEST_ASSERT_NOT_NULL(second);
  TEST_ASSERT_TRUE(static_cast<uint8_t*>(second) > static_cast<uint8_t*>(first));
  TEST_ASSERT_EQUAL_UINT32(0, reinterpret_cast<std::uintptr_t>(second) % alignof(std::max_align_t));
}

void test_full_arena_refuses_instead_of_using_the_heap() {
  loza::JsonArena arena(storage, sizeof(storage));
  TEST_ASSERT_NULL(arena.allocate(kSmallCapacity));
  TEST_ASSERT_EQUAL_UINT32(0, arena.used());
}

void test_last_block_grows_and_frees_in_place() {
  loza::JsonArena arena(storage, sizeof(storage));
  void* block = arena.allocate(8);
  std::memcpy(block, "abcdefg", 8);
  void* grown = arena.reallocate(block, 40);
  TEST_ASSERT_EQUAL_PTR(block, grown);
  TEST_ASSERT_EQUAL_STRING("abcdefg", static_cast<char*>(grown));
  arena.deallocate(grown);
  TEST_ASSERT_EQUAL_UINT32(0, arena.used());
}

void test_earlier_block_is_moved_with_its_content() {
  loza::JsonArena arena(storage, sizeof(storage));
  void* block = arena.allocate(8);
  std::memcpy(block, "abcdefg", 8);
  arena.allocate(8);
  void* moved = arena.reallocate(block, 32);
  TEST_ASSERT_NOT_NULL(moved);
  TEST_ASSERT_TRUE(moved != block);
  TEST_ASSERT_EQUAL_STRING("abcdefg", static_cast<char*>(moved));
  TEST_ASSERT_EQUAL_PTR(block, arena.reallocate(block, 4));  // shrinking never moves
}

void test_reset_frees_everything() {
  loza::JsonArena arena(storage, sizeof(storage));
  arena.allocate(100);
  arena.reset();
  TEST_ASSERT_EQUAL_UINT32(0, arena.used());
  TEST_ASSERT_NOT_NULL(arena.allocate(200));
}

void test_document_reports_overflow_of_a_small_arena() {
  loza::JsonArena arena(storage, sizeof(storage));
  JsonDocument document(&arena);
  JsonArray items = document.to<JsonArray>();
  for (int i = 0; i < 100; ++i) {
    items.add("a string that has to be copied into the document");
  }
  TEST_ASSERT_TRUE(document.overflowed());
}

void test_shared_arena_holds_a_parsed_answer() {
  loza::JsonArena& arena = loza::jsonArena();
  arena.reset();
  JsonDocument document(&arena);
  TEST_ASSERT_TRUE(deserializeJson(document, R"({"accepted": 3, "last_seq_no": 42})") ==
                   DeserializationError::Ok);
  TEST_ASSERT_EQUAL_UINT32(42, document["last_seq_no"].as<uint32_t>());
  TEST_ASSERT_TRUE(arena.used() > 0 && arena.used() < arena.capacity());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_blocks_follow_each_other);
  RUN_TEST(test_full_arena_refuses_instead_of_using_the_heap);
  RUN_TEST(test_last_block_grows_and_frees_in_place);
  RUN_TEST(test_earlier_block_is_moved_with_its_content);
  RUN_TEST(test_reset_frees_everything);
  RUN_TEST(test_document_reports_overflow_of_a_small_arena);
  RUN_TEST(test_shared_arena_holds_a_parsed_answer);
  return UNITY_END();
}
