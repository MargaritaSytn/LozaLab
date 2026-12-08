#include "light_sleep.h"

#include <Arduino.h>
#include <driver/gpio.h>
#include <driver/uart.h>
#include <esp_sleep.h>

#include "board_pins.h"

namespace loza {

namespace {

constexpr uint64_t kUsPerMs = 1000;
constexpr uart_port_t kConsoleUart = UART_NUM_0;
// The smallest number of signal edges the UART accepts as a wake-up; the
// characters that wake the chip are lost, so the command is typed again.
constexpr int kUartWakeupEdges = 3;

}  // namespace

void LightSleep::begin() {
  // The button pulls the pin to ground; a low level wakes the chip.
  gpio_wakeup_enable(static_cast<gpio_num_t>(pins::kMeasureButton), GPIO_INTR_LOW_LEVEL);
  esp_sleep_enable_gpio_wakeup();
  uart_set_wakeup_threshold(kConsoleUart, kUartWakeupEdges);
  esp_sleep_enable_uart_wakeup(kConsoleUart);
}

WakeCause LightSleep::sleep(uint32_t durationMs) {
  Serial.flush();  // the UART stops in sleep; unsent log lines would be cut
  esp_sleep_enable_timer_wakeup(static_cast<uint64_t>(durationMs) * kUsPerMs);
  esp_light_sleep_start();
  switch (esp_sleep_get_wakeup_cause()) {
    case ESP_SLEEP_WAKEUP_GPIO:
      return WakeCause::kButton;
    case ESP_SLEEP_WAKEUP_UART:
      return WakeCause::kConsole;
    default:
      return WakeCause::kTimer;
  }
}

}  // namespace loza
