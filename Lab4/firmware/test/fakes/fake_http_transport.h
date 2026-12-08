#pragma once

#include <algorithm>
#include <cstring>
#include <string>

#include "http_transport.h"

// Records the request and answers with a prepared status and body.
class FakeHttpTransport : public loza::HttpTransport {
 public:
  void answer(int status, const std::string& body = "") {
    status_ = status;
    replyBody_ = body;
  }

  loza::HttpResponse postJson(const char* url, const char* deviceKey, const char* body,
                              std::size_t bodyLength, char* response,
                              std::size_t responseCapacity) override {
    lastBody.assign(body, bodyLength);
    return reply(url, deviceKey, response, responseCapacity);
  }

  loza::HttpResponse get(const char* url, const char* deviceKey, char* response,
                         std::size_t responseCapacity) override {
    lastBody.clear();
    return reply(url, deviceKey, response, responseCapacity);
  }

  int calls = 0;
  std::string lastUrl;
  std::string lastKey;
  std::string lastBody;

 private:
  loza::HttpResponse reply(const char* url, const char* deviceKey, char* response,
                           std::size_t responseCapacity) {
    ++calls;
    lastUrl = url;
    lastKey = deviceKey;
    const std::size_t length = std::min(replyBody_.size(), responseCapacity - 1);
    std::memcpy(response, replyBody_.data(), length);
    response[length] = '\0';
    return {status_, length};
  }

  int status_ = 0;
  std::string replyBody_;
};
