#pragma once

#include <cstdint>

namespace loza::pins {

// Wiring of the node; it matches diagram.json of the Wokwi simulation.
constexpr uint8_t kDht22 = 15;
// Analog sensors use ADC1 pins: ADC2 cannot be read while Wi-Fi is on.
constexpr uint8_t kSoilMoistureAdc = 34;
constexpr uint8_t kLeafWetnessAdc = 35;
constexpr uint8_t kStatusLed = 4;
// The button connects the pin to ground; the internal pull-up keeps it high otherwise.
constexpr uint8_t kMeasureButton = 13;

}  // namespace loza::pins
