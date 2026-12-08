#include "measurement_queue.h"

namespace loza {

MeasurementQueue::MeasurementQueue(SequenceCounter& counter) : counter_(counter) {}

void MeasurementQueue::enqueue(Measurement measurement) {
  measurement.seqNo = counter_.take();
  if (!buffer_.push(measurement)) {
    ++dropped_;
  }
}

AckResult MeasurementQueue::acknowledge(uint32_t serverLastSeqNo, uint32_t lastSentSeqNo) {
  AckResult result;
  // Records go out oldest first, so the server can know a number above the
  // batch only if this node used it before its memory was erased. Our records
  // then collided with old ones and were not stored: renumber and resend them.
  if (serverLastSeqNo > lastSentSeqNo) {
    renumberAfter(serverLastSeqNo);
    result.resynchronized = true;
    return result;
  }
  while (!buffer_.empty() && buffer_.at(0).seqNo <= serverLastSeqNo) {
    buffer_.popFront();
    ++result.removed;
  }
  return result;
}

void MeasurementQueue::discardOldest(std::size_t count) {
  for (std::size_t i = 0; i < count && !buffer_.empty(); ++i) {
    buffer_.popFront();
  }
}

void MeasurementQueue::renumberAfter(uint32_t serverLastSeqNo) {
  counter_.skipPast(serverLastSeqNo);
  for (std::size_t i = 0; i < buffer_.size(); ++i) {
    buffer_.at(i).seqNo = counter_.take();
  }
}

}  // namespace loza
