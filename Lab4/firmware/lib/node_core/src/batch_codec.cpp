#include "batch_codec.h"

#include <ArduinoJson.h>

#include <algorithm>
#include <cmath>

#include "firmware_version.h"
#include "json_arena.h"

namespace loza {

namespace {

// One decimal is the resolution of the DHT22 and more than enough for soil moisture.
constexpr double kDecimalScale = 10.0;

// Rounding in double precision gives "21.3" in JSON instead of the float
// artefact "21.29999924".
double roundToOneDecimal(float value) {
  return std::round(static_cast<double>(value) * kDecimalScale) / kDecimalScale;
}

void setValue(JsonObject item, const char* key, const std::optional<float>& value) {
  if (value) {
    item[key] = roundToOneDecimal(*value);
  } else {
    item[key] = nullptr;
  }
}

void addRecord(JsonArray items, const Measurement& measurement, const UtcClock& clock) {
  char measuredAt[kIsoTimestampSize];
  formatIsoUtc(clock.toEpochMs(measurement.takenAtUptimeMs), measuredAt);

  JsonObject item = items.add<JsonObject>();
  item["seq_no"] = measurement.seqNo;
  item["measured_at"] = static_cast<const char*>(measuredAt);
  setValue(item, "soil_moisture_pct", measurement.soilMoisturePct);
  setValue(item, "air_temperature_c", measurement.airTemperatureC);
  setValue(item, "air_humidity_pct", measurement.airHumidityPct);
  if (measurement.leafIsWet) {
    item["leaf_is_wet"] = *measurement.leafIsWet;
  } else {
    item["leaf_is_wet"] = nullptr;
  }
  item["quality_flags"] = measurement.qualityFlags;
}

}  // namespace

EncodedBatch encodeBatch(const MeasurementQueue& queue, std::size_t maxRecords,
                         const UtcClock& clock, char* out, std::size_t capacity) {
  EncodedBatch batch;
  std::size_t count = std::min({maxRecords, kMaxBatchSize, queue.size()});
  if (count == 0 || capacity == 0) {
    return batch;
  }

  // Halving on overflow is a safeguard: the arena is sized for a full batch.
  for (; count > 0; count /= 2) {
    JsonArena& arena = jsonArena();
    arena.reset();
    JsonDocument document(&arena);
    document["firmware_version"] = kFirmwareVersion;
    JsonArray items = document["measurements"].to<JsonArray>();
    for (std::size_t i = 0; i < count; ++i) {
      addRecord(items, queue.at(i), clock);
    }
    if (document.overflowed()) {
      continue;
    }
    // Drop the newest records until the body fits; one terminating zero is reserved.
    while (count > 0 && measureJson(document) >= capacity) {
      items.remove(--count);
    }
    if (count == 0) {
      return batch;
    }
    batch.records = count;
    batch.length = serializeJson(document, out, capacity);
    batch.lastSeqNo = queue.at(count - 1).seqNo;
    return batch;
  }
  return batch;
}

bool parseBatchReply(const char* json, std::size_t length, BatchReply& reply) {
  jsonArena().reset();
  JsonDocument document(&jsonArena());
  if (deserializeJson(document, json, length) != DeserializationError::Ok) {
    return false;
  }
  const JsonVariantConst lastSeqNo = document["last_seq_no"];
  if (!lastSeqNo.is<uint32_t>()) {
    return false;
  }
  reply.lastSeqNo = lastSeqNo.as<uint32_t>();
  reply.accepted = document["accepted"] | 0U;
  reply.duplicates = document["duplicates"] | 0U;
  return true;
}

}  // namespace loza
