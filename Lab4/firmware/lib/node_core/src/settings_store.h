#pragma once

#include "node_settings.h"

namespace loza {

// Non-volatile storage of the settings (NVS on the node, a fake in the tests).
class SettingsStore {
 public:
  virtual ~SettingsStore() = default;
  // False when nothing valid is stored; `settings` is then left unchanged.
  virtual bool load(NodeSettings& settings) = 0;
  virtual bool save(const NodeSettings& settings) = 0;
  virtual void erase() = 0;
};

}  // namespace loza
