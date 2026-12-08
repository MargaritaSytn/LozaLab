#pragma once

#include <cstdint>

#include "node_settings.h"
#include "text_output.h"

namespace loza {

// Commands that need the hardware or the runtime state; the firmware performs them.
enum class ConsoleAction { kNone, kShowStatus, kSyncConfig, kReboot, kFactoryReset };

struct ConsoleResult {
  ConsoleAction action = ConsoleAction::kNone;
  uint8_t changed = settings_change::kNone;
};

// Text commands of the serial console (IR-28): show and change the settings,
// reboot, restore the factory settings. Every value is checked before it is
// accepted, so a typo can never leave the node with an unusable configuration.
class CommandConsole {
 public:
  explicit CommandConsole(TextOutput& out) : out_(out) {}

  // `line` is modified while it is split into words.
  ConsoleResult execute(char* line, NodeSettings& settings);

 private:
  ConsoleResult set(char* arguments, NodeSettings& settings);
  void show(const NodeSettings& settings);
  void help();

  TextOutput& out_;
};

}  // namespace loza
