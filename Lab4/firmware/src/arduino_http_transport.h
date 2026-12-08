#pragma once

#include "http_transport.h"

namespace loza {

// HttpTransport on top of the Arduino HTTPClient. Plain http:// goes over
// WiFiClient; https:// goes over TLS and is refused without a root certificate,
// because an unverified server could collect the device key.
class ArduinoHttpTransport : public HttpTransport {
 public:
  explicit ArduinoHttpTransport(const char* caCertificatePem)
      : caCertificatePem_(caCertificatePem) {}

  HttpResponse postJson(const char* url, const char* deviceKey, const char* body,
                        std::size_t bodyLength, char* response,
                        std::size_t responseCapacity) override;

  HttpResponse get(const char* url, const char* deviceKey, char* response,
                   std::size_t responseCapacity) override;

 private:
  const char* caCertificatePem_;
};

}  // namespace loza
