#include "nvs_settings_store.h"

namespace loza {

namespace {

constexpr char kNamespace[] = "loza-cfg";
constexpr char kSettingsKey[] = "settings";
constexpr char kLayoutKey[] = "layout";
// Raise when NodeSettings changes: a blob of an older firmware is then ignored
// and the node starts from its factory settings instead of reading garbage.
constexpr uint32_t kLayoutVersion = 2;  // 2: power mode and batch size
constexpr uint32_t kNoLayout = 0;

}  // namespace

void NvsSettingsStore::begin() { preferences_.begin(kNamespace, /*readOnly=*/false); }

bool NvsSettingsStore::load(NodeSettings& settings) {
  if (preferences_.getUInt(kLayoutKey, kNoLayout) != kLayoutVersion ||
      preferences_.getBytesLength(kSettingsKey) != sizeof(NodeSettings)) {
    return false;
  }
  NodeSettings stored{};
  if (preferences_.getBytes(kSettingsKey, &stored, sizeof(stored)) != sizeof(stored)) {
    return false;
  }
  settings = stored;
  return true;
}

bool NvsSettingsStore::save(const NodeSettings& settings) {
  return preferences_.putBytes(kSettingsKey, &settings, sizeof(settings)) == sizeof(settings) &&
         preferences_.putUInt(kLayoutKey, kLayoutVersion) > 0;
}

void NvsSettingsStore::erase() { preferences_.clear(); }

}  // namespace loza
