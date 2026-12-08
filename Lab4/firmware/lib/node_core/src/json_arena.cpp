#include "json_arena.h"

#include <cstring>

namespace loza {

namespace {

// Every block and its header are aligned like the strictest built-in type.
constexpr std::size_t kAlignment = alignof(std::max_align_t);
constexpr std::size_t kHeaderSize = kAlignment;

std::size_t alignUp(std::size_t size) { return (size + kAlignment - 1) / kAlignment * kAlignment; }

}  // namespace

std::size_t& JsonArena::sizeOf(void* pointer) {
  return *reinterpret_cast<std::size_t*>(static_cast<uint8_t*>(pointer) - kHeaderSize);
}

bool JsonArena::isLast(const void* pointer) const {
  return hasLast_ && pointer == buffer_ + lastOffset_ + kHeaderSize;
}

void* JsonArena::allocate(std::size_t size) {
  const std::size_t needed = kHeaderSize + alignUp(size);
  if (needed > capacity_ - used_) {
    return nullptr;  // ArduinoJson then marks the document as overflowed
  }
  lastOffset_ = used_;
  hasLast_ = true;
  used_ += needed;
  void* block = buffer_ + lastOffset_ + kHeaderSize;
  sizeOf(block) = size;
  return block;
}

void JsonArena::deallocate(void* pointer) {
  if (pointer != nullptr && isLast(pointer)) {
    used_ = lastOffset_;
    hasLast_ = false;
  }
}

void* JsonArena::reallocate(void* pointer, std::size_t newSize) {
  if (pointer == nullptr) {
    return allocate(newSize);
  }
  const std::size_t oldSize = sizeOf(pointer);
  if (isLast(pointer)) {
    const std::size_t needed = kHeaderSize + alignUp(newSize);
    if (needed > capacity_ - lastOffset_) {
      return nullptr;
    }
    used_ = lastOffset_ + needed;
    sizeOf(pointer) = newSize;
    return pointer;
  }
  if (newSize <= oldSize) {
    return pointer;  // the unused tail stays reserved until reset()
  }
  void* moved = allocate(newSize);
  if (moved != nullptr) {
    std::memcpy(moved, pointer, oldSize);
  }
  return moved;
}

void JsonArena::reset() {
  used_ = 0;
  hasLast_ = false;
}

JsonArena& jsonArena() {
  alignas(kAlignment) static uint8_t storage[kJsonArenaSize];
  static JsonArena arena(storage, sizeof(storage));
  return arena;
}

}  // namespace loza
