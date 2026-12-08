#include "command_console.h"

#include <cstring>

#include "text.h"

namespace loza {

namespace {

constexpr char kQrSeparator = ':';
constexpr std::size_t kCalibrationValues = 5;
constexpr std::size_t kThresholdValues = 3;

using Setter = bool (*)(char* value, NodeSettings& settings);

struct SettingDefinition {
  const char* name;
  const char* usage;
  Setter apply;
  uint8_t change;
};

bool setSsid(char* value, NodeSettings& settings) {
  return value[0] != '\0' && copyText(settings.wifi.ssid, value);
}

bool setWifiPassword(char* value, NodeSettings& settings) {
  return isValidWifiPassword(value) && copyText(settings.wifi.password, value);
}

bool setWifiChannel(char* value, NodeSettings& settings) {
  uint32_t channel = 0;
  if (!parseUint(value, channel) || !isValidChannel(channel)) {
    return false;
  }
  settings.wifi.channel = static_cast<uint8_t>(channel);
  return true;
}

bool setServer(char* value, NodeSettings& settings) {
  return isValidServerUrl(value) && copyText(settings.server.baseUrl, value);
}

// Accepts the bare UUID or the text of the QR label, "VCMS:NODE:<serial>:<uuid>",
// so a technician can paste whatever the scanner gave.
bool setNode(char* value, NodeSettings& settings) {
  const char* separator = std::strrchr(value, kQrSeparator);
  const char* id = separator == nullptr ? value : separator + 1;
  return isUuid(id) && copyText(settings.server.nodeId, id);
}

bool setDeviceKey(char* value, NodeSettings& settings) {
  return isValidDeviceKey(value) && copyText(settings.server.deviceKey, value);
}

bool setInterval(char* value, NodeSettings& settings) {
  uint32_t seconds = 0;
  if (!parseUint(value, seconds) || !isValidInterval(seconds)) {
    return false;
  }
  settings.measurementIntervalS = seconds;
  return true;
}

bool setCalibration(char* value, NodeSettings& settings) {
  char* words[kCalibrationValues];
  uint32_t adcDry = 0;
  uint32_t adcWet = 0;
  uint32_t leafWet = 0;
  SensorCalibration calibration{};
  if (splitWords(value, words, kCalibrationValues) != kCalibrationValues ||
      !parseUint(words[0], adcDry) || !parseUint(words[1], adcWet) ||
      !parseFloat(words[2], calibration.soilMoistureDryPct) ||
      !parseFloat(words[3], calibration.soilMoistureWetPct) || !parseUint(words[4], leafWet) ||
      adcDry > kAdcMax || adcWet > kAdcMax || leafWet > kAdcMax) {
    return false;
  }
  calibration.soilAdcDry = static_cast<uint16_t>(adcDry);
  calibration.soilAdcWet = static_cast<uint16_t>(adcWet);
  calibration.leafWetAdc = static_cast<uint16_t>(leafWet);
  if (!isValid(calibration)) {
    return false;
  }
  settings.calibration = calibration;
  return true;
}

bool setThresholds(char* value, NodeSettings& settings) {
  char* words[kThresholdValues];
  LocalThresholds thresholds{};
  if (splitWords(value, words, kThresholdValues) != kThresholdValues ||
      !parseFloat(words[0], thresholds.frostC) || !parseFloat(words[1], thresholds.heatC) ||
      !parseFloat(words[2], thresholds.soilLowPct) || !isValid(thresholds)) {
    return false;
  }
  settings.thresholds = thresholds;
  return true;
}

bool setPowerMode(char* value, NodeSettings& settings) {
  if (std::strcmp(value, "normal") == 0) {
    settings.powerMode = PowerMode::kNormal;
  } else if (std::strcmp(value, "eco") == 0) {
    settings.powerMode = PowerMode::kEco;
  } else {
    return false;
  }
  return true;
}

bool setBatchEvery(char* value, NodeSettings& settings) {
  uint32_t measurements = 0;
  if (!parseUint(value, measurements) || !isValidBatchEvery(measurements)) {
    return false;
  }
  settings.batchEvery = measurements;
  return true;
}

constexpr SettingDefinition kSettings[] = {
    {"wifi.ssid", "<network name>", setSsid, settings_change::kWifi},
    {"wifi.password", "[password, empty for an open network]", setWifiPassword,
     settings_change::kWifi},
    {"wifi.channel", "<0-13, 0 = scan>", setWifiChannel, settings_change::kWifi},
    {"server", "<http(s)://host:port>", setServer, settings_change::kServer},
    {"node", "<uuid or QR text>", setNode, settings_change::kServer},
    {"key", "<device key>", setDeviceKey, settings_change::kServer},
    {"interval", "<10-3600 seconds>", setInterval, settings_change::kInterval},
    {"calibration", "<adc_dry> <adc_wet> <pct_dry> <pct_wet> <leaf_wet_adc>", setCalibration,
     settings_change::kCalibration},
    {"thresholds", "<frost_c> <heat_c> <soil_low_pct>", setThresholds,
     settings_change::kThresholds},
    {"power", "<normal|eco>", setPowerMode, settings_change::kPower},
    {"batch", "<1-100 measurements per transmission in eco mode>", setBatchEvery,
     settings_change::kPower},
};

const SettingDefinition* findSetting(const char* name) {
  for (const SettingDefinition& definition : kSettings) {
    if (std::strcmp(definition.name, name) == 0) {
      return &definition;
    }
  }
  return nullptr;
}

const char* presence(const char* secret) {
  return secret[0] == '\0' ? "(not set)" : "(set, hidden)";
}

const char* orNotSet(const char* value) { return value[0] == '\0' ? "(not set)" : value; }

}  // namespace

ConsoleResult CommandConsole::execute(char* line, NodeSettings& settings) {
  char* command = trimSpaces(line);
  char* arguments = splitFirstWord(command);
  ConsoleResult result;
  if (command[0] == '\0') {
    return result;
  }
  if (std::strcmp(command, "set") == 0) {
    return set(arguments, settings);
  }
  if (std::strcmp(command, "show") == 0) {
    show(settings);
  } else if (std::strcmp(command, "help") == 0) {
    help();
  } else if (std::strcmp(command, "status") == 0) {
    result.action = ConsoleAction::kShowStatus;
  } else if (std::strcmp(command, "sync") == 0) {
    result.action = ConsoleAction::kSyncConfig;
  } else if (std::strcmp(command, "reboot") == 0) {
    result.action = ConsoleAction::kReboot;
  } else if (std::strcmp(command, "factory-reset") == 0) {
    result.action = ConsoleAction::kFactoryReset;
  } else {
    out_.printf("unknown command '%s', type help\n", command);
  }
  return result;
}

ConsoleResult CommandConsole::set(char* arguments, NodeSettings& settings) {
  ConsoleResult result;
  char* value = splitFirstWord(arguments);
  const SettingDefinition* definition = findSetting(arguments);
  if (definition == nullptr) {
    out_.printf("unknown setting '%s', type help\n", arguments);
    return result;
  }
  // Changes go to a copy first: a refused value leaves the settings untouched.
  NodeSettings changed = settings;
  if (!definition->apply(value, changed)) {
    out_.printf("invalid value; usage: set %s %s\n", definition->name, definition->usage);
    return result;
  }
  // The stored config_version belongs to the previous node or server; without
  // the reset a new node whose configuration has the same number would never get it.
  if (definition->change == settings_change::kServer) {
    changed.configVersion = 0;
  }
  settings = changed;
  result.changed = definition->change;
  out_.printf("%s updated\n", definition->name);
  return result;
}

void CommandConsole::show(const NodeSettings& settings) {
  out_.printf("wifi.ssid      %s\n", orNotSet(settings.wifi.ssid));
  out_.printf("wifi.password  %s\n",
              settings.wifi.password[0] == '\0' ? "(open network)" : "(set, hidden)");
  out_.printf("wifi.channel   %u\n", settings.wifi.channel);
  out_.printf("server         %s\n", orNotSet(settings.server.baseUrl));
  out_.printf("node           %s\n", orNotSet(settings.server.nodeId));
  out_.printf("key            %s\n", presence(settings.server.deviceKey));
  out_.printf("interval       %u s\n", static_cast<unsigned>(settings.measurementIntervalS));
  const SensorCalibration& calibration = settings.calibration;
  out_.printf("calibration    %u %u %.1f %.1f %u\n", calibration.soilAdcDry,
              calibration.soilAdcWet, calibration.soilMoistureDryPct,
              calibration.soilMoistureWetPct, calibration.leafWetAdc);
  out_.printf("thresholds     frost %.1f C, heat %.1f C, soil low %.1f %%\n",
              settings.thresholds.frostC, settings.thresholds.heatC,
              settings.thresholds.soilLowPct);
  out_.printf("power          %s, eco sends every %u measurements\n",
              settings.powerMode == PowerMode::kEco ? "eco" : "normal",
              static_cast<unsigned>(settings.batchEvery));
  out_.printf("config         version %u from the server\n",
              static_cast<unsigned>(settings.configVersion));
}

void CommandConsole::help() {
  out_.write("show | status | sync | reboot | factory-reset | help\n");
  for (const SettingDefinition& definition : kSettings) {
    out_.printf("set %s %s\n", definition.name, definition.usage);
  }
}

}  // namespace loza
