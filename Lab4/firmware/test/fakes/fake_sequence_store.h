#pragma once

#include "sequence_counter.h"

// In-memory replacement of the NVS storage of the sequence counter.
class FakeSequenceStore : public loza::SequenceStore {
 public:
  explicit FakeSequenceStore(uint32_t stored = 0) : stored_(stored) {}

  uint32_t loadNextFree() override { return stored_; }
  void saveNextFree(uint32_t nextFree) override {
    stored_ = nextFree;
    ++writes_;
  }

  uint32_t stored() const { return stored_; }
  int writes() const { return writes_; }

 private:
  uint32_t stored_;
  int writes_ = 0;
};
