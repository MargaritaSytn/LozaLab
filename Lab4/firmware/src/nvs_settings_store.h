#pragma once

#include <Preferences.h>

#include "settings_store.h"

namespace loza {

// Keeps NodeSettings in the NVS of the ESP32 as one blob with a layout version.
class NvsSettingsStore : public SettingsStore {
 public:
  void begin();
  bool load(NodeSettings& settings) override;
  bool save(const NodeSettings& settings) override;
  void erase() override;

 private:
  Preferences preferences_;
};

}  // namespace loza
