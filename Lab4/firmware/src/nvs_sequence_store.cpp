#include "nvs_sequence_store.h"

namespace loza {

namespace {
constexpr char kNamespace[] = "loza-seq";
constexpr char kNextFreeKey[] = "next_free";
constexpr uint32_t kNothingStored = 0;
}  // namespace

void NvsSequenceStore::begin() { preferences_.begin(kNamespace, /*readOnly=*/false); }

uint32_t NvsSequenceStore::loadNextFree() {
  return preferences_.getUInt(kNextFreeKey, kNothingStored);
}

void NvsSequenceStore::saveNextFree(uint32_t nextFree) {
  preferences_.putUInt(kNextFreeKey, nextFree);
}

}  // namespace loza
