# LVGL's build flags: no form works from the packages' min_version to ESPHome 2026.12

## The symptom

Every build prints "esphome->platformio_options->build_flags is deprecated; use esphome->build_flags instead. Support
for it will be removed in 2026.12.0" (GitHub #484). The packages set six LVGL switches that way:
`-DLV_USE_SWITCH=1`, `-DLV_USE_BAR=1`, `-DLV_USE_SLIDER=1` and `-DLV_USE_SCALE=1` in `packages/core.yaml`,
`-DLV_USE_IMAGE=1` and `-DLV_USE_SNAPSHOT=1` in `packages/features/camera.yaml`, `-DLV_USE_SNAPSHOT=1` in
`packages/features/snapshot.yaml`. ESPHome's LVGL writes `lv_conf.h` with every widget the YAML does not name set to 0,
unless a build flag names it; so a flag LVGL does not see turns the switch, the sliders, the thermostat's scale and the
pictures off in `lv_conf.h`, whatever the compiler is given.

The app builds with ESPHome 2026.11.1 (`screen_manager/Dockerfile`) and stays there, so the app's own builds are not
at risk. A screen built from the packages with an ESPHome of its owner's (the ESPHome Device Builder) is, once that is
2026.12.

## What we know (2026-11-29)

Read from ESPHome's source: the sdists of 2026.6.2, 2026.7.0, 2026.8.0, 2026.9.0 and 2026.9.1 from PyPI, 2026.11.1 as
installed, and the `dev` branch of esphome/esphome (`__version__ = "2026.12.0-dev"`); no 2026.12 beta is on PyPI yet.
`generate_lv_conf_h()` in `esphome/components/lvgl/__init__.py` and `esphome/core/config.py`:

| ESPHome | `esphome: build_flags` accepted | LVGL reads it for `lv_conf.h` | LVGL reads `platformio_options: build_flags` |
|---|---|---|---|
| 2026.6.2 (`min_version` of `packages/core.yaml`) | yes | no | yes |
| 2026.7.0, 2026.8.0, 2026.9.0 | yes | no | yes |
| 2026.9.1 | yes | yes | yes, with the warning |
| 2026.11.1 (the app) | yes | yes | yes, with the warning |
| 2026.12.0-dev (dev branch today) | yes | yes | yes, with the warning; the code still says "Remove before 2026.12.0" |

A compile of the Waveshare P4 on 2026.11.1 with today's form (2026-11-29) shows how that looks when it works: its
`lv_conf.h` leaves `LV_USE_SWITCH`, `LV_USE_BAR`, `LV_USE_SLIDER`, `LV_USE_SCALE` and `LV_USE_SNAPSHOT` out, so the
compiler's `-D` flags set them, and has `LV_USE_IMAGE 1` from the YAML's own images. A form LVGL does not read would
show those five as `0` there.

So the comment in `packages/core.yaml` ("its LVGL only reads these flags when it writes lv_conf.h") is right for the
ESPHome up to 2026.9.0 and no longer for 2026.9.1 on.

- `esphome: build_flags` alone works on 2026.9.1 to 2026.12.0-dev, and on 2026.6.2 to 2026.9.0 leaves the six switches
  at 0 in `lv_conf.h`. The packages promise 2026.6.2 (the Guition 4-inch is the min_version build,
  `MIN_VERSION_SAMPLE` in `tools/profiles.py`), the CYD 2026.9.0 and the ILI9342 CYD 2026.7.0.
- Both forms at once would, by the code, reach `lv_conf.h` on every version above (not compiled), but keep the
  warning and fail wherever 2026.12 turns the old key into an error, so they solve nothing.

## Ruled out

- Switching the packages now: no form works on the packages' `min_version` and on 2026.12, so the packages stay as
  they are (2026-11-29).

## Candidates

1. Raise `min_version` in `packages/core.yaml` to 2026.9.1 (every ESP32-P4 board asks for it already) and move the
   flags to `esphome: build_flags` in the same release, with the comment in `core.yaml` corrected. That is a release of
   its own (docs/RELEASING.md, "ESPHome versions"): owners on an older ESPHome Device Builder are refused the build
   until they update it.
2. Wait for 2026.12.0 and read what it does with the old key: an error, or a key passed to PlatformIO that LVGL no
   longer reads. Only the first breaks the build outright; the second builds a firmware without the switch and the
   sliders, which is worse.

## The deciding experiment

When a 2026.12.0 beta is on PyPI: `esphome config` and `esphome compile` of `checkout/guition.yaml` on it as the
packages are, then with the flags under `esphome: build_flags`, and `grep -E 'LV_USE_(SWITCH|BAR|SLIDER|SCALE|IMAGE|SNAPSHOT)'`
in the build's `lv_conf.h`. The same compile on 2026.11.1 and on 2026.9.1 with the new form must show all six at 1.
This has to be decided before the app moves past 2026.11 and before owners on their own ESPHome reach 2026.12.

## Pointers

- `packages/core.yaml` (`esphome: platformio_options: build_flags`), `packages/features/camera.yaml`,
  `packages/features/snapshot.yaml`
- ESPHome: `esphome/components/lvgl/__init__.py` `generate_lv_conf_h()`, `esphome/core/config.py` (the deprecation of
  `platformio_options` `build_flags`)
- GitHub #484
