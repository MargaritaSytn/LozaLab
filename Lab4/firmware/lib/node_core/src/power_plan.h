#pragma once

#include <cstdint>

#include "node_settings.h"

namespace loza {

enum class RadioStep {
  kOff,       // eco mode between transmissions: Wi-Fi must be off
  kStarted,   // a transmission session begins now
  kOn,        // keep Wi-Fi on
  kTimedOut,  // the session ran out of time; Wi-Fi goes off until the next measurement
};

// Decides when the radio is on. Wi-Fi takes most of the energy of the node, so
// in eco mode it is switched on only for a session that sends a batch of
// measurements, or at once for an alarm or a request of a person.
class RadioSchedule {
 public:
  explicit RadioSchedule(uint32_t sessionTimeoutMs) : sessionTimeoutMs_(sessionTimeoutMs) {}

  void configure(PowerMode mode, uint32_t batchEvery);

  void onMeasurement();
  // An alarm, the button or the sync command: start a session without waiting for the batch.
  void requestSession();
  RadioStep step(uint32_t nowMs);
  // All data is delivered: the radio may go off.
  void finishSession();

  bool sessionActive() const { return sessionActive_; }
  uint32_t collected() const { return collected_; }

 private:
  bool shouldStart() const;

  uint32_t sessionTimeoutMs_;
  PowerMode mode_ = PowerMode::kNormal;
  uint32_t batchEvery_ = kDefaultBatchEvery;
  uint32_t collected_ = 0;  // measurements since the last successful session
  bool requested_ = false;
  // After a failed session the next try waits for a new measurement; otherwise
  // a server that is down would keep the radio on all the time.
  bool waitForMeasurement_ = false;
  bool sessionActive_ = false;
  uint32_t sessionStartMs_ = 0;
};

struct SleepConditions {
  PowerMode mode;
  bool radioOn;
  bool consoleInUse;
  uint32_t untilNextMeasurementMs;
};

// How long the node may sleep now; 0 means stay awake.
uint32_t plannedSleepMs(const SleepConditions& conditions);

}  // namespace loza
