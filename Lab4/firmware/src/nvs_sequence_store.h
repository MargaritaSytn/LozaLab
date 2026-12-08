#pragma once

#include <Preferences.h>

#include "sequence_counter.h"

namespace loza {

// Keeps the sequence counter in the non-volatile storage (NVS) of the ESP32.
class NvsSequenceStore : public SequenceStore {
 public:
  void begin();
  uint32_t loadNextFree() override;
  void saveNextFree(uint32_t nextFree) override;

 private:
  Preferences preferences_;
};

}  // namespace loza
