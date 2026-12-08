#pragma once

#include <cstddef>

namespace loza {

// The answer of the server; a status of 0 or below means that no answer came
// (no route, refused connection, timeout).
struct HttpResponse {
  int status = 0;
  std::size_t length = 0;  // bytes written to the response buffer
};

constexpr int kHttpOk = 200;
constexpr int kHttpBadRequest = 400;
constexpr int kHttpUnauthorized = 401;
constexpr int kHttpConflict = 409;
constexpr int kHttpPayloadTooLarge = 413;
constexpr int kHttpUnprocessable = 422;

// HTTP access of the node; implemented with the Arduino HTTPClient on the
// ESP32 and with a fake in the tests. The device key goes to X-Device-Key.
class HttpTransport {
 public:
  virtual ~HttpTransport() = default;

  virtual HttpResponse postJson(const char* url, const char* deviceKey, const char* body,
                                std::size_t bodyLength, char* response,
                                std::size_t responseCapacity) = 0;

  virtual HttpResponse get(const char* url, const char* deviceKey, char* response,
                           std::size_t responseCapacity) = 0;
};

}  // namespace loza
