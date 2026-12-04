# ESPHome 2026.11: the P4's Wi-Fi driver is a major version ahead of the co-processor's firmware

## The symptom

A P4 screen built with ESPHome 2026.11.1 logs once at boot, from ESP-Hosted's `sdio_process_rx`:
`eh_init_evt: major version mismatch`, followed by words that ask for an update of the co-processor from the host. Its
diagnostic sensor **Wi-Fi co-processor** reads `ESP-Hosted 2.12.12 (host 3.1.0)`. Built with ESPHome 2026.9.0 the same
screen read `ESP-Hosted 2.12.12 (host 2.12.12)` and logged no such line.

## What we know (2026-11-28)

- Seen on a Guition JC8012P4A1 V3 (chip revision v3.2) with dev's firmware 0.68.0, in the first minute of its boot log.
- With the mismatch the screen joined Wi-Fi, Home Assistant connected, twelve TCP connections to its API port took 5 to
  23 ms, and its pages and touch worked (a person looked and tapped).
- Flashing a screen does not change the co-processor's firmware (docs/JC8012P4A1.md, "The Wi-Fi chip after a restart"),
  so every P4 screen that moves to the app's ESPHome 2026.11.1 gets this pairing: a host of 3.x on whatever its ESP32-C6
  shipped with.
- Not measured: a day of running, live camera tiles, a call, a Bluetooth proxy, or a co-processor older than 2.12.

## Ruled out

Nothing.

## Candidates

1. The pairing is supported and the line is a notice: ESP-Hosted's host 3.x keeps the calls of a 2.x co-processor.
2. Only the basic calls work, and something a screen uses less often (the power save at standby, Bluetooth, the reset
   of the whole chip at a restart) fails or times out with an older co-processor.
3. A co-processor older than 2.12 does not come up at all with host 3.x.

## The deciding experiment

Read ESP-Hosted's own compatibility notes for host 3.1 against a 2.x co-processor. Then run a P4 screen on ESPHome
2026.11.1 for a day with live tiles, one call, a dark standby and a few restarts, and compare the restarts and the
lost answers of the Wi-Fi driver with the same day on 2026.9.0. On a bench board, try the co-processor's update from
the host that the line asks for, and read the sensor again.

## Pointers

`packages/hardware/esp32p4-c6.yaml` (`esp32_hosted`), `components/smart_display/wifi_chip.h` (the sensor and the reset
at a restart), docs/JC8012P4A1.md, `packages/hardware/esp32p4-core.yaml` (the watchdog and the driver's buffers).
