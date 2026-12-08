#pragma once

#include <cstdint>

namespace loza {

// Persistent storage of the sequence counter (NVS on the node).
class SequenceStore {
 public:
  virtual ~SequenceStore() = default;
  // The first number that has never been reserved; 0 when nothing is stored yet.
  virtual uint32_t loadNextFree() = 0;
  virtual void saveNextFree(uint32_t nextFree) = 0;
};

// Numbers that are reserved with one flash write. A larger block wears the
// flash less; after a reboot the unused rest of the block becomes a gap,
// which the server accepts.
constexpr uint32_t kSequenceBlock = 100;

// Issues the seq_no of measurements (IR-26).
//
// The server stores a reading only once per (node, seq_no), so a number used
// twice would make a new reading look like a duplicate and get lost. The
// counter therefore survives reboots: it reserves numbers in blocks and saves
// the end of the block before handing out its first number.
class SequenceCounter {
 public:
  explicit SequenceCounter(SequenceStore& store);

  // Continues after the last reserved block of the previous run.
  void begin();
  uint32_t take();
  // Moves past a number the server already has, e.g. after the node memory was erased.
  void skipPast(uint32_t seqNo);
  uint32_t peekNext() const { return next_; }

 private:
  SequenceStore& store_;
  uint32_t next_ = 1;
  uint32_t reservedEnd_ = 1;  // first number outside the saved block
};

}  // namespace loza
