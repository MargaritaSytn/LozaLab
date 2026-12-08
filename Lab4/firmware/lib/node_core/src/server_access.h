#pragma once

#include <cstddef>

namespace loza {

constexpr std::size_t kBaseUrlCapacity = 129;   // up to 128 characters
constexpr std::size_t kNodeIdCapacity = 37;     // UUID in text form
constexpr std::size_t kDeviceKeyCapacity = 65;  // the server issues 43-character keys
constexpr std::size_t kUrlCapacity = 224;

// Where the node sends its data and how it proves its identity.
struct ServerAccess {
  char baseUrl[kBaseUrlCapacity] = "";  // e.g. http://192.168.1.10:8000, without /api/v1
  char nodeId[kNodeIdCapacity] = "";
  char deviceKey[kDeviceKeyCapacity] = "";
};

bool isComplete(const ServerAccess& access);

// "<base>/api/v1/nodes/<node id>/<resource>"; false when it does not fit.
bool buildNodeUrl(const ServerAccess& access, const char* resource, char (&out)[kUrlCapacity]);

}  // namespace loza
