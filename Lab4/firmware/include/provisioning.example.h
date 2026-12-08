#pragma once

#include <cstdint>

// Factory settings of the node. Copy this file to provisioning.h (ignored by
// git, because it holds the device key) and fill in the values; without it
// the node starts with these empty defaults.
namespace loza::provisioning {

constexpr char kWifiSsid[] = "Wokwi-GUEST";  // open access point of the Wokwi simulator
constexpr char kWifiPassword[] = "";
constexpr uint8_t kWifiChannel = 6;  // Wokwi-GUEST uses channel 6; 0 scans all channels

constexpr char kServerUrl[] = "";  // without /api/v1; in Wokwi: http://host.wokwi.internal:8000
constexpr char kNodeId[] = "";     // id of the node: GET /api/v1/farms/{farm_id}/nodes
constexpr char kDeviceKey[] = "";  // printed once on registration or by scripts.seed_demo

// Root certificate (PEM) that signs the server certificate; needed only for https:// URLs.
constexpr const char* kServerCaPem = nullptr;

}  // namespace loza::provisioning
