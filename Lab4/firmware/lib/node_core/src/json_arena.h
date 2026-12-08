#pragma once

#include <ArduinoJson.h>

#include <cstddef>
#include <cstdint>

namespace loza {

// Gives ArduinoJson memory from a fixed buffer instead of the heap, so that
// building and parsing documents in the endless loop of the node cannot
// fragment the heap. Blocks are taken one after another and all are returned
// at once by reset(); a block is freed or resized in place only when it is the
// last one, which is the usual pattern of ArduinoJson.
class JsonArena : public ArduinoJson::Allocator {
 public:
  JsonArena(uint8_t* buffer, std::size_t capacity) : buffer_(buffer), capacity_(capacity) {}

  void* allocate(std::size_t size) override;
  void deallocate(void* pointer) override;
  void* reallocate(void* pointer, std::size_t newSize) override;

  // Call before a new document: everything allocated earlier becomes free.
  void reset();
  std::size_t used() const { return used_; }
  std::size_t capacity() const { return capacity_; }

 private:
  // Each block starts with a header that stores its size.
  static std::size_t& sizeOf(void* pointer);
  bool isLast(const void* pointer) const;

  uint8_t* buffer_;
  std::size_t capacity_;
  std::size_t used_ = 0;
  std::size_t lastOffset_ = 0;  // header of the last block
  bool hasLast_ = false;
};

// Memory for the largest document, a full batch of 100 records. ArduinoJson
// slots hold pointers, so the need grows with the pointer size: the batch
// takes about 35 KB on a 64-bit computer and about half of it on the 32-bit
// ESP32. The size leaves a quarter in reserve; the tests check that a full batch fits.
constexpr std::size_t kJsonArenaSize = 6 * 1024 * sizeof(void*);

// The one arena of the firmware. Documents are built one at a time in the
// single loop of the node, so they never need the arena at the same moment.
JsonArena& jsonArena();

}  // namespace loza
