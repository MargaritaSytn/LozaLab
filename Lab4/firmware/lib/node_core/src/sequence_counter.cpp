#include "sequence_counter.h"

namespace loza {

namespace {
constexpr uint32_t kFirstSeqNo = 1;  // the server requires seq_no >= 1
}  // namespace

SequenceCounter::SequenceCounter(SequenceStore& store) : store_(store) {}

void SequenceCounter::begin() {
  const uint32_t stored = store_.loadNextFree();
  next_ = stored < kFirstSeqNo ? kFirstSeqNo : stored;
  reservedEnd_ = next_;
}

uint32_t SequenceCounter::take() {
  if (next_ >= reservedEnd_) {
    reservedEnd_ = next_ + kSequenceBlock;
    store_.saveNextFree(reservedEnd_);
  }
  return next_++;
}

void SequenceCounter::skipPast(uint32_t seqNo) {
  if (seqNo < next_) {
    return;
  }
  next_ = seqNo + 1;
  // The saved block lies behind the new position; the next take() saves a new one.
  reservedEnd_ = next_;
}

}  // namespace loza
