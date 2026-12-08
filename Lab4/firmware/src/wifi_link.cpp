#include "wifi_link.h"

#include <WiFi.h>
#include <esp_system.h>

namespace loza {

namespace {
constexpr uint32_t kAttemptTimeoutMs = 15000;
constexpr uint32_t kRetryBaseDelayMs = 2000;
constexpr uint32_t kRetryMaxDelayMs = 60000;
}  // namespace

WifiLink::WifiLink() : backoff_(kRetryBaseDelayMs, kRetryMaxDelayMs) {}

void WifiLink::configure(const char* ssid, const char* password, uint8_t channel) {
  ssid_ = ssid;
  password_ = password;
  channel_ = channel;
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);
  // Leaves the old network, if any, so the next update() connects with the new values.
  WiFi.disconnect();
  radioOff_ = false;
  attempting_ = false;
  retryDelayMs_ = 0;
}

void WifiLink::stop() {
  if (radioOff_) {
    return;
  }
  WiFi.disconnect(/*wifioff=*/true);
  WiFi.mode(WIFI_OFF);
  radioOff_ = true;
  attempting_ = false;
  up_ = false;
  // Each session starts with a fresh attempt, not with the delay of the last one.
  backoff_.reset();
  retryDelayMs_ = 0;
  Serial.println("[wifi] radio off");
}

bool WifiLink::update(uint32_t nowMs) {
  const bool connected = WiFi.status() == WL_CONNECTED;
  if (connected != up_) {
    reportChange(connected);
  }
  if (connected) {
    attempting_ = false;
    backoff_.reset();
    return true;
  }
  if (attempting_ && nowMs - attemptStartMs_ >= kAttemptTimeoutMs) {
    attempting_ = false;
    retryFromMs_ = nowMs;
    retryDelayMs_ = backoff_.nextDelayMs(esp_random());
    Serial.printf("[wifi] no connection, next attempt in %u s\r\n", retryDelayMs_ / 1000);
  }
  if (!attempting_ && ssid_[0] != '\0' && nowMs - retryFromMs_ >= retryDelayMs_) {
    startAttempt(nowMs);
  }
  return false;
}

void WifiLink::startAttempt(uint32_t nowMs) {
  attempting_ = true;
  attemptStartMs_ = nowMs;
  if (radioOff_) {
    WiFi.mode(WIFI_STA);
    radioOff_ = false;
  }
  WiFi.disconnect();
  // A known channel skips the scan of all channels and saves several seconds of radio time.
  WiFi.begin(ssid_, password_, channel_);
  Serial.printf("[wifi] connecting to %s\r\n", ssid_);
}

void WifiLink::reportChange(bool up) {
  up_ = up;
  if (up) {
    Serial.printf("[wifi] connected, IP %s\r\n", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("[wifi] connection lost");
  }
}

}  // namespace loza
