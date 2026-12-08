#pragma once

#include <cstdint>

#include "retry_backoff.h"

namespace loza {

// Keeps the Wi-Fi station connected without blocking the measurement loop.
// Failed attempts are repeated with exponential backoff instead of the
// built-in auto-reconnect, which retries every second and wastes energy.
class WifiLink {
 public:
  WifiLink();

  // The strings must outlive the link: it keeps the pointers, not copies.
  void configure(const char* ssid, const char* password, uint8_t channel);
  // Call often; returns true while the node has an IP address.
  bool update(uint32_t nowMs);
  // Switches the radio off (eco mode); the next update() switches it on again.
  void stop();
  bool isUp() const { return up_; }

 private:
  void startAttempt(uint32_t nowMs);
  void reportChange(bool up);

  const char* ssid_ = "";
  const char* password_ = "";
  uint8_t channel_ = 0;
  RetryBackoff backoff_;
  bool attempting_ = false;
  bool up_ = false;
  bool radioOff_ = false;
  uint32_t attemptStartMs_ = 0;
  uint32_t retryFromMs_ = 0;
  uint32_t retryDelayMs_ = 0;
};

}  // namespace loza
