#pragma once

#include <cstddef>
#include <cstdint>

#include "measurement.h"
#include "ring_buffer.h"
#include "sequence_counter.h"

namespace loza {

// IR-26: 500 records cover about 5 days without a connection at the default 15-minute interval.
constexpr std::size_t kBufferCapacity = 500;

struct AckResult {
  std::size_t removed = 0;
  bool resynchronized = false;  // the counter was behind the server and the records were renumbered
};

// Measurements waiting for delivery, oldest first.
//
// A record leaves the queue only when the server confirms it, so a lost
// response never loses data: the same records are simply sent again and the
// server ignores the duplicates.
class MeasurementQueue {
 public:
  explicit MeasurementQueue(SequenceCounter& counter);

  // Numbers the measurement and stores it; when full, the oldest record is dropped.
  void enqueue(Measurement measurement);

  // `lastSentSeqNo` is the newest record of the batch the server answered.
  AckResult acknowledge(uint32_t serverLastSeqNo, uint32_t lastSentSeqNo);

  // Drops records the server refused to store, so that they do not block newer ones.
  void discardOldest(std::size_t count);

  const Measurement& at(std::size_t index) const { return buffer_.at(index); }
  std::size_t size() const { return buffer_.size(); }
  bool empty() const { return buffer_.empty(); }
  uint32_t droppedCount() const { return dropped_; }

 private:
  void renumberAfter(uint32_t serverLastSeqNo);

  SequenceCounter& counter_;
  RingBuffer<Measurement, kBufferCapacity> buffer_;
  uint32_t dropped_ = 0;
};

}  // namespace loza
