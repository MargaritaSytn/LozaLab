#include "arduino_http_transport.h"

#include <HTTPClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>

#include <cstring>

namespace loza {

namespace {

constexpr uint16_t kTimeoutMs = 10000;
constexpr char kHttpsPrefix[] = "https://";
constexpr int kNoAnswer = 0;

bool isHttps(const char* url) { return std::strncmp(url, kHttpsPrefix, sizeof(kHttpsPrefix) - 1) == 0; }

HttpResponse exchange(HTTPClient& http, const char* deviceKey, const char* body,
                      std::size_t bodyLength, char* response, std::size_t responseCapacity) {
  http.setTimeout(kTimeoutMs);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", deviceKey);
  HttpResponse result;
  result.status = http.POST(reinterpret_cast<uint8_t*>(const_cast<char*>(body)), bodyLength);
  if (result.status > 0 && responseCapacity > 0) {
    const String payload = http.getString();
    result.length = std::min<std::size_t>(payload.length(), responseCapacity - 1);
    std::memcpy(response, payload.c_str(), result.length);
    response[result.length] = '\0';
  }
  http.end();
  return result;
}

}  // namespace

HttpResponse ArduinoHttpTransport::postJson(const char* url, const char* deviceKey,
                                            const char* body, std::size_t bodyLength,
                                            char* response, std::size_t responseCapacity) {
  HTTPClient http;
  if (isHttps(url)) {
    if (caCertificatePem_ == nullptr) {
      return {kNoAnswer, 0};
    }
    WiFiClientSecure client;
    client.setCACert(caCertificatePem_);
    if (!http.begin(client, url)) {
      return {kNoAnswer, 0};
    }
    return exchange(http, deviceKey, body, bodyLength, response, responseCapacity);
  }
  WiFiClient client;
  if (!http.begin(client, url)) {
    return {kNoAnswer, 0};
  }
  return exchange(http, deviceKey, body, bodyLength, response, responseCapacity);
}

}  // namespace loza
