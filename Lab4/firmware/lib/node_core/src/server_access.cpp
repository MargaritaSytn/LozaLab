#include "server_access.h"

#include <cstdio>
#include <cstring>

namespace loza {

namespace {
constexpr char kApiPrefix[] = "/api/v1/nodes/";
}  // namespace

bool isComplete(const ServerAccess& access) {
  return access.baseUrl[0] != '\0' && access.nodeId[0] != '\0' && access.deviceKey[0] != '\0';
}

bool buildNodeUrl(const ServerAccess& access, const char* resource, char (&out)[kUrlCapacity]) {
  // A trailing slash typed in the settings would give "//api" in the path.
  std::size_t baseLength = std::strlen(access.baseUrl);
  while (baseLength > 0 && access.baseUrl[baseLength - 1] == '/') {
    --baseLength;
  }
  const int written = std::snprintf(out, kUrlCapacity, "%.*s%s%s/%s", static_cast<int>(baseLength),
                                    access.baseUrl, kApiPrefix, access.nodeId, resource);
  return written > 0 && static_cast<std::size_t>(written) < kUrlCapacity;
}

}  // namespace loza
