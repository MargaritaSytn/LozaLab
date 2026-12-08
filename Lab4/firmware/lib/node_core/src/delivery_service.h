#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "batch_codec.h"
#include "http_transport.h"
#include "measurement_queue.h"
#include "retry_backoff.h"
#include "server_access.h"
#include "utc_clock.h"

namespace loza {

enum class DeliveryStatus {
  kIdle,            // nothing to send
  kWaiting,         // clock not synchronized yet or a retry is scheduled
  kDelivered,       // the server confirmed the batch
  kResynchronized,  // the records were renumbered and will be sent again
  kUnauthorized,    // the device key or the node id is wrong or revoked
  kRejected,        // the server refused the records themselves; they were dropped
  kFailed,          // no answer or a temporary server error; the batch will be retried
  kNotConfigured,   // the server address, node id or key is missing
};

struct DeliveryReport {
  DeliveryStatus status = DeliveryStatus::kIdle;
  int httpStatus = 0;
  std::size_t sent = 0;
  std::size_t removed = 0;
  uint32_t retryInMs = 0;
};

// Sends the buffered measurements to the server (IR-27), one batch per call.
//
// Records leave the queue only after the server confirmed them. Temporary
// failures are retried with exponential backoff; the data stay in the buffer
// meanwhile.
class DeliveryService {
 public:
  using RandomSource = uint32_t (*)();

  DeliveryService(MeasurementQueue& queue, const UtcClock& clock, HttpTransport& transport,
                  const ServerAccess& access, RandomSource random);

  // The caller invokes it only while the network is up.
  DeliveryReport deliver(uint32_t nowMs);

  // Allows an immediate attempt, e.g. after a local threshold was crossed.
  void retryNow() { retryDelayMs_ = 0; }
  std::size_t batchLimit() const { return batchLimit_; }

 private:
  uint32_t remainingWaitMs(uint32_t nowMs) const;
  void scheduleRetry(uint32_t nowMs, DeliveryReport& report);
  void handleReply(const HttpResponse& response, const EncodedBatch& batch, uint32_t nowMs,
                   DeliveryReport& report);
  void handleConfirmation(const HttpResponse& response, const EncodedBatch& batch,
                          uint32_t nowMs, DeliveryReport& report);

  MeasurementQueue& queue_;
  const UtcClock& clock_;
  HttpTransport& transport_;
  const ServerAccess& access_;
  RandomSource random_;
  RetryBackoff backoff_;
  std::size_t batchLimit_ = kMaxBatchSize;
  // A delay counted from a start point stays correct when millis() wraps around.
  uint32_t retryFromMs_ = 0;
  uint32_t retryDelayMs_ = 0;
  // 100 records take about 16 KB of JSON; the buffer is allocated once.
  std::array<char, 18 * 1024> body_{};
  std::array<char, 512> response_{};
};

}  // namespace loza
