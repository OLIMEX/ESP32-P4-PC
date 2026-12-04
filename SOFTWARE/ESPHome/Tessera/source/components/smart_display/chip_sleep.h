#pragma once
// The chip's own sleep, on a board that has it (packages/features/sleeps-at-rest.yaml, a board on a battery).
//
// ESPHome's power management (esp32_power_management, which that file turns on) lets the chip sleep whenever no task
// has work and lowers its clock when it idles: ESP-IDF's automatic light sleep. It wakes for a beacon of the router,
// a timer, an interrupt of a key or of the touch panel, and goes on where it was, so Wi-Fi and Home Assistant stay
// connected. This file is the one switch on it: a lock that keeps the chip at full speed and awake, held from the
// start and let go only while the screen rests. When that is, is screen_power.h's to say (its `sleepy`), never a
// card's or a board's.
//
// It knows nothing of the screen. In a build without power management (every board that does not include that file,
// and the host) allow() does nothing.
#if __has_include("sdkconfig.h")
#include "sdkconfig.h"
#endif
#ifdef CONFIG_PM_ENABLE
#include <esp_pm.h>
#endif

namespace chip_sleep {

// How often the chip was let sleep since the start, for the log and for whoever measures a battery.
inline unsigned times = 0;

// The chip may sleep between its work (true), or stays awake at full speed (false). Awake until the first call.
inline void allow(bool on) {
#ifdef CONFIG_PM_ENABLE
  static esp_pm_lock_handle_t awake = nullptr;
  static bool held = false;
  if (awake == nullptr && esp_pm_lock_create(ESP_PM_CPU_FREQ_MAX, 0, "screen_awake", &awake) != ESP_OK) return;
  if (on != held) return;  // already so
  if (on) {
    esp_pm_lock_release(awake);
    times++;
  } else {
    esp_pm_lock_acquire(awake);
  }
  held = !on;
#else
  (void) on;
#endif
}

}  // namespace chip_sleep
