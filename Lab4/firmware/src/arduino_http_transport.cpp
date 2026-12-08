#include "arduino_http_transport.h"

#include <HTTPClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>

#include <algorithm>
#include <cstring>

namespace loza {

namespace {

constexpr uint16_t kTimeoutMs = 10000;
constexpr char kHttpsPrefix[] = "https://";
constexpr int kNoAnswer = 0;

bool isHttps(const char* url) {
  return std::strncmp(url, kHttpsPrefix, sizeof(kHttpsPrefix) - 1) == 0;
}

void readBody(HTTPClient& http, HttpResponse& result, char* response, std::size_t capacity) {
  if (result.status <= 0 || capacity == 0) {
    return;
  }
  const String payload = http.getString();
  result.length = std::min<std::size_t>(payload.length(), capacity - 1);
  std::memcpy(response, payload.c_str(), result.length);
  response[result.length] = '\0';
}

// Opens the connection (plain or TLS), lets `send` issue the request and reads the answer.
template <typename Send>
HttpResponse request(const char* url, const char* caCertificatePem, const char* deviceKey,
                     char* response, std::size_t capacity, Send send) {
  WiFiClient plainClient;
  WiFiClientSecure secureClient;
  WiFiClient* client = &plainClient;
  if (isHttps(url)) {
    if (caCertificatePem == nullptr) {
      return {kNoAnswer, 0};
    }
    secureClient.setCACert(caCertificatePem);
    client = &secureClient;
  }
  HTTPClient http;
  if (!http.begin(*client, url)) {
    return {kNoAnswer, 0};
  }
  http.setTimeout(kTimeoutMs);
  http.addHeader("X-Device-Key", deviceKey);
  HttpResponse result;
  result.status = send(http);
  readBody(http, result, response, capacity);
  http.end();
  return result;
}

}  // namespace

HttpResponse ArduinoHttpTransport::postJson(const char* url, const char* deviceKey,
                                            const char* body, std::size_t bodyLength,
                                            char* response, std::size_t responseCapacity) {
  return request(url, caCertificatePem_, deviceKey, response, responseCapacity,
                 [body, bodyLength](HTTPClient& http) {
                   http.addHeader("Content-Type", "application/json");
                   return http.POST(reinterpret_cast<uint8_t*>(const_cast<char*>(body)),
                                    bodyLength);
                 });
}

HttpResponse ArduinoHttpTransport::get(const char* url, const char* deviceKey, char* response,
                                       std::size_t responseCapacity) {
  return request(url, caCertificatePem_, deviceKey, response, responseCapacity,
                 [](HTTPClient& http) { return http.GET(); });
}

}  // namespace loza
