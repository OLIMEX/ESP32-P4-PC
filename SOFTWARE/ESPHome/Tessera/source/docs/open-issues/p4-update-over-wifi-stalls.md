# An update over Wi-Fi that stalls on a P4 screen whose link is lossy

## The symptom

A Guition JC8012P4A1 V3 on firmware 0.64.0 (ESPHome 2026.9.0) did not take its update over Wi-Fi. The app built the
firmware, and the upload ended after minutes in `ERROR receiving chunk result: Unknown error from ESP`, twice. Between
the tries ESPHome's uploader also logged `receiving features: Device closed connection without responding`. The screen
never restarted and kept running the firmware it had; the app said "Build or install failed".

## What we know (2026-11-28)

- The screen's update code answers "unknown" when no data arrives for 105 seconds, on a read error, or when the other
  side closes (ESPHome's `ota_esphome.cpp`, `OTA_SOCKET_TIMEOUT_DATA`). So the upload stalled. The image was sound: the
  same build written over USB started and ran.
- In that hour the screen's link was lossy although its signal read -61 dBm. Of twelve TCP connections to its API port
  from a computer on the same network, six failed within 4 seconds and the others took 0.08 to 3.2 seconds; 60 to 80 %
  of pings were lost. Home Assistant lost the screen for minutes at a time, and after the second failed upload it could
  not connect to it for more than a quarter of an hour, while the screen's API still answered a client that waited.
- Two other screens on the same network answered in 5 to 100 ms at the same time. A fourth, a 4-inch Guition (ESP32-S3)
  on current firmware, was slow as well (0.15 to 3 seconds) and dropped out of Home Assistant three times that hour.
- A restart of the screen and standby did not help. On its own settings page, with no tiles on the glass and so no live
  pictures, every connection succeeded again, still in 0.04 to 3.2 seconds.
- After the write over USB (firmware 0.68.0, ESPHome 2026.11.1), at another place in the same house, twelve of twelve
  connections took 5 to 23 ms at a signal of -60 dBm. The firmware and the place changed together, so this does not say
  which of the two it was.
- The build server could not build that day (build-server-cannot-install-esphome-2026-11.md), so the first compile ran
  55 minutes on the Home Assistant host, and the app restarted once near the end of the first upload: its connection
  to Home Assistant closed with code 1006.

## Ruled out

- An address conflict: the hardware address that answered for each slow screen stayed the same.
- A weak signal: -60 to -61 dBm before and after.
- The image, and the display driver it brought: written over USB it runs, with picture and touch.

## Candidates

1. The network of that hour, at the place where the two slow screens were.
2. The older firmware's Wi-Fi link under load. The screen's page held live tiles, its own camera kept it awake, and
   nothing in the firmware stops live pictures when an update begins: a screen's `ota:` has no `on_begin`.
3. The Home Assistant host short of memory after a long compile, which would also explain the app's restart.

## The deciding experiment

On a P4 screen with live tiles on its page, on current firmware: time twelve TCP connections to port 6053 and one update
over Wi-Fi with that page on the glass, then the same from the settings page. If the page with live tiles alone slows
the connections or stalls the upload, the firmware should stop its live pictures when an update begins. If both are
fast, look at the network and at the host's memory during a compile on Home Assistant itself.

## Pointers

ESPHome's `esphome/components/esphome/ota/ota_esphome.cpp` and `esphome/espota2.py` (`DATA_PHASE_TIMEOUT`),
`installation_yaml` in `screen_manager/app/core.py` (a screen's `ota:`), `components/smart_display/live_view.cpp`,
docs/BUILDS.md.
