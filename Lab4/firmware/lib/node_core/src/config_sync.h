#pragma once

#include <array>
#include <cstdint>
#include <optional>

#include "http_transport.h"
#include "node_settings.h"
#include "remote_config.h"

namespace loza {

enum class SyncStatus {
  kNotConfigured,  // the server address, node id or key is missing
  kUnchanged,      // the node already runs the current config_version
  kApplied,        // a new configuration was taken over
  kUnauthorized,   // the device key was refused
  kFailed,         // no answer or an answer that is not a configuration
};

struct SyncReport {
  SyncStatus status = SyncStatus::kFailed;
  int httpStatus = 0;
  ConfigApplyResult apply;
  // The server clock: a fallback when NTP is blocked in the network of the farm.
  std::optional<int64_t> serverTimeMs;
};

// Downloads the node configuration from the server (IR-28) and applies it
// when its version differs from the one the node runs.
class ConfigSync {
 public:
  explicit ConfigSync(HttpTransport& transport) : transport_(transport) {}

  SyncReport sync(NodeSettings& settings);

 private:
  HttpTransport& transport_;
  std::array<char, 768> response_{};
};

}  // namespace loza
