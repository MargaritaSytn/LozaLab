#pragma once

#include <cstddef>
#include <cstdint>

#include "measurement_queue.h"
#include "utc_clock.h"

namespace loza {

// IR-27: at most 100 records per request, the default max_batch_size of the server.
constexpr std::size_t kMaxBatchSize = 100;

struct EncodedBatch {
  std::size_t records = 0;  // the oldest records of the queue that went into the body
  std::size_t length = 0;
  uint32_t lastSeqNo = 0;
};

// JSON body of POST /nodes/{id}/measurements:batch with the oldest records of
// the queue. Fewer records are taken when the body would not fit `capacity`.
// The clock must be synchronized.
EncodedBatch encodeBatch(const MeasurementQueue& queue, std::size_t maxRecords,
                         const UtcClock& clock, char* out, std::size_t capacity);

struct BatchReply {
  uint32_t lastSeqNo = 0;
  uint32_t accepted = 0;
  uint32_t duplicates = 0;
};

// Parses the BatchResult answer of the server; false when it is not valid.
bool parseBatchReply(const char* json, std::size_t length, BatchReply& reply);

}  // namespace loza
