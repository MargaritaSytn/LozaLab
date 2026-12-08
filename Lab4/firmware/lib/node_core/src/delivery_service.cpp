#include "delivery_service.h"

namespace loza {

namespace {

constexpr char kBatchResource[] = "measurements:batch";
constexpr uint32_t kRetryBaseDelayMs = 5000;
constexpr uint32_t kRetryMaxDelayMs = 5UL * 60UL * 1000UL;

// The server refused the content of the batch (invalid records or a retired
// node). Sending it again would fail forever and block the newer records.
bool isRejection(int status) {
  return status == kHttpBadRequest || status == kHttpConflict || status == kHttpUnprocessable ||
         status == kHttpPayloadTooLarge;
}

}  // namespace

DeliveryService::DeliveryService(MeasurementQueue& queue, const UtcClock& clock,
                                 HttpTransport& transport, const ServerAccess& access,
                                 RandomSource random)
    : queue_(queue),
      clock_(clock),
      transport_(transport),
      access_(access),
      random_(random),
      backoff_(kRetryBaseDelayMs, kRetryMaxDelayMs) {}

DeliveryReport DeliveryService::deliver(uint32_t nowMs) {
  DeliveryReport report;
  if (queue_.empty()) {
    return report;
  }
  char url[kUrlCapacity];
  if (!isComplete(access_) || !buildNodeUrl(access_, kBatchResource, url)) {
    report.status = DeliveryStatus::kNotConfigured;
    return report;
  }
  report.retryInMs = remainingWaitMs(nowMs);
  if (!clock_.isSynced() || report.retryInMs > 0) {
    report.status = DeliveryStatus::kWaiting;
    return report;
  }

  const EncodedBatch batch =
      encodeBatch(queue_, batchLimit_, clock_, body_.data(), body_.size());
  const HttpResponse response = transport_.postJson(
      url, access_.deviceKey, body_.data(), batch.length, response_.data(), response_.size());
  report.sent = batch.records;
  report.httpStatus = response.status;
  handleReply(response, batch, nowMs, report);
  return report;
}

void DeliveryService::handleReply(const HttpResponse& response, const EncodedBatch& batch,
                                  uint32_t nowMs, DeliveryReport& report) {
  if (response.status == kHttpOk) {
    handleConfirmation(response, batch, nowMs, report);
    return;
  }
  if (response.status == kHttpPayloadTooLarge && batch.records > 1) {
    // The server limit is lower than ours: halve the batch and try again at once.
    batchLimit_ = batch.records / 2;
    report.status = DeliveryStatus::kFailed;
    return;
  }
  if (isRejection(response.status)) {
    queue_.discardOldest(batch.records);
    backoff_.reset();
    retryDelayMs_ = 0;
    report.removed = batch.records;
    report.status = DeliveryStatus::kRejected;
    return;
  }
  report.status = response.status == kHttpUnauthorized ? DeliveryStatus::kUnauthorized
                                                       : DeliveryStatus::kFailed;
  scheduleRetry(nowMs, report);
}

void DeliveryService::handleConfirmation(const HttpResponse& response, const EncodedBatch& batch,
                                         uint32_t nowMs, DeliveryReport& report) {
  BatchReply reply;
  if (!parseBatchReply(response_.data(), response.length, reply)) {
    // Something answered, but not our server (e.g. a captive portal of the Wi-Fi network).
    report.status = DeliveryStatus::kFailed;
    scheduleRetry(nowMs, report);
    return;
  }
  const AckResult ack = queue_.acknowledge(reply.lastSeqNo, batch.lastSeqNo);
  backoff_.reset();
  retryDelayMs_ = 0;
  report.removed = ack.removed;
  report.status = ack.resynchronized ? DeliveryStatus::kResynchronized : DeliveryStatus::kDelivered;
}

uint32_t DeliveryService::remainingWaitMs(uint32_t nowMs) const {
  const uint32_t waited = nowMs - retryFromMs_;
  return waited >= retryDelayMs_ ? 0 : retryDelayMs_ - waited;
}

void DeliveryService::scheduleRetry(uint32_t nowMs, DeliveryReport& report) {
  retryFromMs_ = nowMs;
  retryDelayMs_ = backoff_.nextDelayMs(random_());
  report.retryInMs = retryDelayMs_;
}

}  // namespace loza
