#pragma once

#include <cstdint>

namespace loza {

// Bit flags of a reading; the values match QUALITY_* in Lab3/app/models/measurement.py.
namespace quality {
constexpr uint8_t kOk = 0;
constexpr uint8_t kOutOfRange = 1;   // implausible value or too fast change
constexpr uint8_t kSensorError = 2;  // the sensor did not answer or is disconnected
constexpr uint8_t kStuck = 4;        // the value has not changed for too long
}  // namespace quality

}  // namespace loza
