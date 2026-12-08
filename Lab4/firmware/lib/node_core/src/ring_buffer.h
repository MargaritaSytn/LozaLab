#pragma once

#include <array>
#include <cstddef>

namespace loza {

// Fixed-size FIFO queue that overwrites its oldest element when full.
// The storage is allocated once, so the node never fragments its heap
// however long it runs without a connection.
template <typename T, std::size_t Capacity>
class RingBuffer {
  static_assert(Capacity > 0, "RingBuffer needs room for at least one element");

 public:
  // Returns false when the oldest element had to be overwritten.
  bool push(const T& item) {
    const bool kept = !full();
    if (!kept) {
      popFront();
    }
    items_[(head_ + size_) % Capacity] = item;
    ++size_;
    return kept;
  }

  void popFront() {
    if (size_ == 0) {
      return;
    }
    head_ = (head_ + 1) % Capacity;
    --size_;
  }

  // Element `index` counted from the oldest one; index must be below size().
  T& at(std::size_t index) { return items_[(head_ + index) % Capacity]; }
  const T& at(std::size_t index) const { return items_[(head_ + index) % Capacity]; }

  void clear() {
    head_ = 0;
    size_ = 0;
  }

  std::size_t size() const { return size_; }
  bool empty() const { return size_ == 0; }
  bool full() const { return size_ == Capacity; }
  static constexpr std::size_t capacity() { return Capacity; }

 private:
  std::array<T, Capacity> items_{};
  std::size_t head_ = 0;
  std::size_t size_ = 0;
};

}  // namespace loza
