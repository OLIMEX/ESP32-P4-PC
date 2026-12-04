# Adding a board

To request a board, search [New boards on the wishlist](https://tessera-maxgramser.on-forge.com/wishlist?category=board) and upvote an existing request or add one. This guide is for implementing board support. Link that wish in your pull request to `dev`.

The recipe, in the order the work actually goes: the hardware is looked up, the layout is computed, and only the
grid is a choice. `docs/RESPONSIVE.md` says why the layout works the way it does.

## 1. The board's details

Its name and SKU, its resolution, its diagonal in inches, its chip (ESP32, S3, P4), how much flash and PSRAM it
has, and what its touch panel is. The shop page or `devices.esphome.io` has all of it.

## 2. Look it up in ESPHome

ESPHome supports many panels by name, and then one line sets the pins, the timings and the dimensions:

| Driver | For | Example models |
|---|---|---|
| `mipi_spi` | small SPI panels | `ESP32-2432S028` (the CYD), `JC4827W543`, `WT32-SC01-PLUS`, `T-DISPLAY-S3` |
| `mipi_rgb` | 16-bit parallel panels | `ST7701S` with a board's own pins (the Waveshare 4B), `GUITION-4848S040`, `ESP32-S3-TOUCH-LCD-4.3`, `ESP32-S3-TOUCH-LCD-7-800X480`, `ESP32-8048S070`, `WAVESHARE-5-1024X600` |
| `mipi_dsi` | ESP32-P4 panels | `WAVESHARE-P4-86-PANEL`, `M5STACK-TAB5`, `JC8012P4A1`, `JC8012P4A1-V2`, `JC1060P470` |

A board that is not in those lists needs its pins, its init sequence and its timings from the manufacturer's
example, which is the one genuinely difficult part of a new board.

A board with an ESP32-P4 states `min_version: 2026.9.1` or newer in its board file: ESPHome's `mipi_dsi` starts a chip
of revision 3 from that version on, and a board of any P4 model may carry one ([CHIP_REVISIONS.md](CHIP_REVISIONS.md),
"The ESP32-P4"). `tests/test_p4_core.py` fails without it.

## 3. A base configuration from ESPHome

A board file is its hardware, the facts of its glass, and the packages it includes (docs/PROFILES.md). Step 4 writes
it from the board that resembles the new one most; what you replace by hand are its hardware sections: `display`,
`touchscreen`, the `output` that drives the backlight (always `id: gpio_backlight_pwm`), `i2c`/`spi`, `esp32` (board,
variant, flash size) and `psram`. Keep the ids the other boards use (`my_display`, `ts_touch`, `gpio_backlight_pwm`):
the shared tree, the features and owners' overrides find the parts by them.

Those sections stay in the board file because the panels, the touch and the chips have no part of their own yet
(docs/PROFILES.md, "Parts"). `tests/test_board_declarations.py` holds the rule that a board file is moving to
declarations only: it lists, per top-level key, the board files that still hold it, and `tools/new_board.py` lists the
new board under each key it copied. What already is a part (a codec, an amplifier, the camera's sensor) is declared,
never written out in the board file again.

Then choose what the board includes:

- `hardware/esp-idf.yaml`, always (directly, or through a hardware file that includes it);
- a hardware file of its family when it has one: `hardware/esp32s3-rgb.yaml` for an ESP32-S3 with octal PSRAM that
  drives an RGB panel, `hardware/waveshare-ch422g.yaml` for a Waveshare with the CH422G expander. A family file names
  what its boards share; the board file adds its flash size and names its panel with `display: - id: !extend
  my_display`. When a second board turns out to share hardware with one that has no family file yet, move the shared
  part into one instead of copying it (`tools/check_packages.py` refuses a block two board files carry word for word);
- one look: `looks/standard.yaml`, or `looks/compact.yaml` for glass too small for it;
- how its touch panel is read: `features/capacitive-touch.yaml` (GT911, GSL3670: pixels, no calibration) or
  `features/resistive-touch.yaml` (XPT2046: calibrated on the glass, and the board states the raw range it measured,
  `TOUCH_CAL_*`), or `features/no-touch.yaml` for a board without a touch panel (docs/PAPER.md);
- `features/backlight.yaml`, and `features/backlight-always-on.yaml` after it for a backlight that must never go dark.
  A board whose glass is e-paper includes `features/paper.yaml` instead: it has no light, and its panel is a display of
  ESPHome's `epaper_spi` named `paper_panel`, with no `gpio_backlight_pwm` (docs/PAPER.md, "What a board states");
- `features/standby-key.yaml` on a board that can go dark: its own key if it has one the chip reads, else its BOOT key
  (GPIO0 on the ESP32 and ESP32-S3, GPIO35 on the ESP32-P4). Check the schematic or the vendor's code, and leave it out
  when other hardware drives that pin (`esphome config` says so when the display uses it, not when a chip ESPHome does
  not drive does). How the board reaches its key is the board's part of the contract, and these are the only names
  for it: `STANDBY_KEY_PIN`, the pin (always); `STANDBY_KEY_INVERTED` and `STANDBY_KEY_PULLUP`, `"false"` for a key
  that reads high while pressed; and for a key on an IO expander, `STANDBY_KEY` with the expander and `mode: INPUT`
  (`{pca9554: io_expander, mode: INPUT}`), which ESPHome merges into the feature's pin. The feature's header has both
  forms. A BOOT key is on a strapping pin, so a build logs ESPHome's `WARNING GPIO0 is a strapping PIN` for it, next to
  the ones the display pins of many boards already give. That is harmless: the pin only decides how the chip starts,
  and the key is read after that. Nothing in the app reads a WARNING as trouble: a build is judged by ESPHome's exit
  code, the reason of a failed one is its last line with `error` in it (`build_failures.py`), Save & check runs
  `esphome --quiet config`, which logs no warnings, and a report carries the build log as it is. The line is only seen
  in the full log, and for a moment as the newest line under a screen's update in the sidebar. The note stays because
  an expander's pin refuses `ignore_strapping_warning`, and one definition serves both;
- `features/wake-when-moved.yaml` on a board with a motion sensor (accelerometer and gyroscope): name it `board_motion`,
  read it every 100 ms and list `wake_when_moved` in its boards.yaml `settings`; the row under Extras comes with the
  feature;
- with PSRAM: `features/camera.yaml`, `features/self-test.yaml`, and `features/snapshot.yaml` when there is memory for
  a second frame;
- its audio as parts: name the parts, give the pins, done. `hardware/parts/es7210.yaml` for an ES7210's microphones,
  `es8311.yaml` or `es8388.yaml` for the speaker's codec, `amplifier.yaml` for an amplifier with an enable pin, and in
  the board's substitutions their I2C bus, the five I2S pins, the voice's input and whatever else a part names without
  a default (each part's header says what). A board whose audio is wired like a family's includes that family's
  declarations instead (`hardware/wavesharep4-audio.yaml`). docs/PROFILES.md, "Parts", says how a part's defaults and a
  board's values meet, and `tools/config_diff.py` shows what a move to parts changed.

One number to look at on a parallel (RGB) panel: `LVGL_BUFFER_SIZE`. The picture lives in PSRAM, but LVGL's draw
buffer lives in the memory inside the chip, next to Wi-Fi, the API and the panel's bounce buffers, and a quarter of
800 × 480 is 192 KB of it. The Waveshare 4.3 ran on 15 KB free that way and hung under a large layout; at 12 % it
boots with 112 KB. Read `sensor.<screen>_heap_free` after the first boot with a full layout: under 40 KB is too
little.

ESPHome rounds the share to a whole fraction of the screen: an eighth below 19 %, a quarter up to 37.5 %, a half up to
75 % and the whole screen above that. An eighth or a quarter goes inside the chip when a block that size is free there,
and into PSRAM when it is not; a half or more always goes into PSRAM. So 8 % and 12 % are the same eighth, which is
96 KB on 800 × 480 but 154 KB on 1024 × 600. On glass that large, a quarter (307 KB) never fits inside the chip and
always lands in PSRAM, which keeps the inside free for the rest (the Waveshare 7B).

### A board's own ESPHome

A board whose panel, touch or chip needs a newer ESPHome than the packages promise (`min_version` in
`packages/core.yaml`) states that version under `esphome: min_version:`, in its board file or in the hardware file that
needs it. The oldest ESPHome that builds the board is then the newest `min_version` of its files and the core's
(`esphome_floor` in `tools/profiles.py`), and everything that builds follows that one number. While the app's own ESPHome
(`screen_manager/Dockerfile`) is older, New screen leaves the board out (`offered` in `screen_manager/app/firmware.py`,
from `esphome` in boards.json), so nobody can start a build that ESPHome would refuse, and `tools/check.sh --firmware`
and `tools/render/run.py` skip the board's build; a render that names the board fails and says which version it needs.
Build such a board with the ESPHome it asks for:

```
ESPHOME="uvx --python 3.13 --from esphome==<its version> esphome" tools/check.sh --firmware --board <key>
```

and `tools/render/run.py` the same way, with that ESPHome's Python (docs/PAPER.md shows the whole command for a render).

## 4. The layout: two grids, and sizes the look works out

```
python3 tools/propose_grid.py             # what grid the resolution and the diagonal ask for, each way up
python3 tools/new_board.py <name> --from waveshare43 --width 800 --height 480 --inch 4.3 [--cols 3 --rows 2] \
                                  [--portrait-cols 1 --portrait-rows 4] [--rotation 0|90|180|270] [--look compact] \
                                  [--title Waveshare] [--model ESP32-S3-Touch-LCD-4.3] [--status new|experimental]
```

`tools/new_board.py` adds the whole board in one go: its board file, its entry in `boards.yaml`, its two entry files
(`packages/<name>.yaml` and `checkout/<name>.yaml`, written by `tools/generate_entries.py`), `boards.json`
(`tools/generate_board_shapes.py`), and an override case in `tests/fixtures/overrides/<name>-contract.yaml`. A board
only tried out is called `lab-<name>`: it gets its board file and stays out of the catalog and out of Git. The cards of
its grid are made at boot, one per cell (`runtime_tiles::make_cells`), so a board brings none.

`--from` is the key of the board that resembles the new one most (its entry in `boards.yaml`): the new file starts with
its packages, its hardware sections and its own hardware values (a backlight frequency, a display model, calibration
figures), which stay the template's until you replace them; `tools/check_packages.py` refuses a hardware section that
is still the template's word for word. `--width` and `--height` are the canvas of the screen lying down and `--rotation`
the LVGL angle that lays the panel out that way, so the board file states the panel's own pixels (`PANEL_W`,
`PANEL_H`) and, when it is not 0, that angle (`ROTATION_LANDSCAPE`: the core's is 0, and `tools/check_packages.py`
refuses a board line that only repeats it). It then states its density (`DISPLAY_DPI`, with the decimals it has) and
its grid the two ways the screen can hang (`GRID_COLS`, `GRID_ROWS`, and `GRID_COLS_PORTRAIT`, `GRID_ROWS_PORTRAIT`
when standing up differs).
Every size comes from the look, scaled to that density, so a tile, a letter and a key keep their size in millimetres,
and what depends on the canvas the firmware works out on the glass (see below).

The grid is the one real choice: the proposal keeps a tile at about 33 × 16 mm and never smaller than 30 × 12 mm,
but a board of the same size can be read as "more tiles" or "bigger tiles". Render both and look. It is two
choices on glass that is not square, because a card keeps its size in millimetres: a screen that holds three
columns lying down may hold one standing up. The board's grid is where a screen starts and what New screen suggests;
the owner may give it another, within what its glass holds ([RESPONSIVE.md](RESPONSIVE.md), "The grid a screen is
given"), and the layout audit lays out the finest of those too.

One thing to weigh for the standing grid: a screen holds 64 tiles in all over at most eight pages unless its board file says
more (firmware 0.18.0+; `SCREEN_MAX_TILES` and `SCREEN_MAX_PAGES`, firmware 0.34.0+): a page need not be full, but a
page of many cells fills its tiles in fewer pages. A board with PSRAM states 128 tiles on 24 pages on an ESP32-S3 and
256 on 16 pages on an ESP32-P4; a board without keeps the 64 and eight. [TILE_MEMORY.md](TILE_MEMORY.md) says why and
how the screen's memory then decides how many a layout takes.

State no number in the board file that follows from the canvas. The tile area, the cells, the page keys, the strip
that opens the settings, the crosses of the touch test and the card of an alert are all measured at boot from the
canvas LVGL hands the screen. That is what lets one firmware serve the board either way round, and a board file
that states such a number would be right one way and wrong the other.

## 5. Look at it before it ever reaches the glass

`tools/render/run.py <board>` builds the real firmware of the board as a program for this computer and draws it into
an SDL window (it needs ESPHome and SDL2; run it with ESPHome's Python). It sends the demo layout of every kind of card,
runs the firmware's own self test (`ui_self_test`: every page and overlay, each page's cards and bar, and the check that
nothing falls outside its area), and saves every page, the alerts (a camera picture included, on a board that draws
pictures) and Dark mode as PNGs under `.esphome/render/out/<board>/`, with a sheet of all of them. A board whose glass
is not square is done standing up as well (`<board>-portrait`). That catches a cramped forecast, a clipped name or a
card that falls outside its area without a board on the desk. `tools/check.sh --render` does it for every board and
`tools/check.sh --render --sample` for the smallest, a middle and the largest glass (`RENDER_SAMPLE` in
`tools/profiles.py`). Renders run by hand, not in CI. docs/TESTING.md says what it checks and what only the glass shows.

## 6. Then the board itself

Flash it once: touch (the corners and a drag), the backlight, the colour order, the rotation, and a page switch.
What a render cannot show is exactly what the hardware check is for. Then stand it up, with Grid beside the pages
in the editor (the same firmware turns a quarter further and starts again) or a build with `LVGL_ROTATION` a quarter
further than `ROTATION_LANDSCAPE`, and walk the same list again.

## 7. Write it down

Say what the backlight can do. `BACKLIGHT_DIMMABLE` is true unless the board states false: a PWM pin takes levels,
a line on an expander is lit or dark, and the percentages become switches. A board that cannot go dark at all, as the
Waveshare 4.3 browns out when its backlight boost switches on again, includes `features/backlight-always-on.yaml`:
that sets `CAN_STANDBY` to false, keeps the entities of standby and night internal, and takes the blinks out of an
alert. `tools/generate_board_shapes.py` writes both flags into boards.json for the add-on, and
`tests/test_easy_package.py` keeps the flag and the entities together.

A screen also says what it can do while it runs, in its **Screen features** sensor (firmware 0.2.99): one word per
ability, so the add-on follows the screen itself and only falls back to boards.json for firmware from before that
sensor and for a screen that is offline. That matters for a board that was changed after it was built: a Waveshare
whose backlight was rewired to a PWM pin (`docs/WAVESHARE7.md`) really does dim, and a table per board would keep
saying it cannot. An ability is one row on each side: a line in the `features` list of the sensor in
`packages/core.yaml`, and a row in `FEATURES` in `screen_manager/app/core.py` naming the boards.json key it falls
back to. A word the add-on does not know is skipped, so new firmware may report one an older add-on never heard of.
A word that says what the firmware draws and not what the board has (`text_icons`, docs/ICONS.md "An icon in a text")
has no row in boards.json and no fallback: a firmware that never said it does not do it.

The board file carries its own `BOARD_ID` (the screen reports it; `tools/new_board.py` sets it). The Rotation select
comes from the core, with the angles the glass allows. Its entry in `boards.yaml`, the catalog, says what the board is
called, what is printed on it, how far it has been tried (`stable`, `new` or `experimental`), whether the project recommends it (`recommended`, only
for a stable board: New screen shows it first, in a section of its own), and, for a part that
differs between boards sold under one name, the `choices` someone makes when a screen of it is built. That is all ESP
Screens needs: New screen and the screen list draw every board from the catalog and the board's own files (the size in
inches from its pixels and density, the touch controller from its `touchscreen:` platform (or `TOUCH_CONTROLLER` if its driver name differs), a touch calibration on the first
start from `features/resistive-touch.yaml`), so no board is written into the editor or its translations. After a
change to its board file, run `tools/generate_board_shapes.py` again. `tools/new_board.py` also ran
`tools/generate_issue_templates.py`, which lists the board in the dropdown of the GitHub issue form; after a later
change to its `boards.yaml` entry, run that again too (`tools/check.sh` fails until it is).

What else a new board touches (the Sunton 8048S070, the Waveshare 7B and the JC8012P4A1 V2 each did):

- The names an Override YAML and a plugin hang on (docs/PROFILES.md, "What an override may rely on"): `my_display`,
  `ts_touch`, `gpio_backlight_pwm`, and `touch_bus` for the I2C bus of the touch panel. `tools/check_packages.py` fails
  a board that calls its bus otherwise.

- `screen_manager/app/claude_skill.py` `DESCRIPTION` names the boards from the catalog, and must stay at 200
  characters or fewer (`tests/test_show_page.py`). A new manufacturer's name can push it over, and
  `tests/test_show_page.py`, which quotes that list, then needs the new name.
- The firmware preview builds one renderer per density and look in `boards.json` (`web/wasm/preview_profiles.py`), from
  the first checkout entry of each pair. A board that brings a new pair, or sorts first for an existing one, changes
  the preview: `web/wasm/generate_renderer_manifest.py --check` fails until it is rebuilt (`sh web/wasm/build.sh`, or
  `.github/workflows/preview.yml` on the branch).
- `tools/render/host.py` `HARDWARE_BLOCKS`, when the board brings a hardware block the host build must take out (the
  Waveshare 7B's `waveshare_io_ch32v003`).
- A glass of e-paper: `features/paper.yaml` in place of the backlight, the panel as `paper_panel` with the driver's
  partial refresh on (`full_update_every: 255`, `update_interval: never`), `features/paper-greys.yaml` when the panel prints four
  greys as well (docs/PAPER.md, "Four greys"; `PAPER_GREY_PARTS: "true"` where its driver makes greys in a partial refresh), `LVGL_BUFFER_SIZE: "100%"` where the board has the PSRAM, the touch panel's axes against the panel's own
  pixels (the panel is never turned, so try a tap in each corner), and the ESPHome version its panel's driver needs as
  the board file's `min_version` ("A board's own ESPHome" above). Its keys and its buzzer are `features/page-keys.yaml` and `features/buzzer.yaml`.
  docs/PAPER.md has the whole list and what the shared tree does with it (the reTerminal Sticky did).
- A battery: a sensor in the `battery` device class (and a `battery_charging` binary sensor when the board can tell)
  in its files (the board file, or the features below), which the firmware finds and the top bar shows. `packages/features/battery-voltage.yaml` and
  `battery-adc.yaml` turn a voltage on a pin into one (docs/BATTERY.md). A board that runs on its battery may
  include `packages/features/sleeps-at-rest.yaml`, which lets the chip sleep while the screen rests (docs/BATTERY.md,
  "A screen that rests"): not on a board whose log or flashing runs over the chip's own USB, which the chip drops
  when it sleeps.
- A speaker and microphones: `packages/features/audio.yaml`, with the board's I2S buses, DAC and ADC in its own file,
  and how its DAC turns ESPHome's volume into decibels (`AUDIO_DAC_DB_AT_0`, `AUDIO_DAC_DB_AT_1`, from the codec's
  datasheet or ESPHome's driver), so 0 to 100 % runs evenly in decibels up to the DAC's full scale. A board whose
  microphone and speaker share one I2S bus sets `AUDIO_HALF_DUPLEX` and `AUDIO_MIC_BUS` and includes
  `features/audio-half-duplex.yaml` (the microphone lets the speaker have the bus for every sound), and
  `features/audio-amplifier.yaml` for an amplifier that follows the sound (the Waveshare P4 86 panel, the M5Stack Tab5).
  A codec with one I2S bus can also work both ways at once on two of the chip's I2S ports that share its clock pins
  (`allow_other_uses`), one of them `i2s_mode: secondary`, as on the Guition P4 panels (`hardware/guition-p4-audio.yaml`).
  A camera clocked from a pin takes LEDC timer 0 and channel 0: give the board's own PWM outputs another channel. The screen is then a media player in
  Home Assistant, and plugins that need a speaker or a microphone fit it.
- Settings of its own, for hardware the other boards do not have (a volume, a microphone switch, waking when the board
  is moved): an ESPHome entity in its files, a row on the screen through the hook of the file that has the entity
  (`BOOT_BOARD_SETTINGS` for the board file's own), words in the translations and the key in its `boards.yaml` entry,
  in the order of the hooks. They show under Extras on the screen, in the app's Screen
  settings and in Home Assistant, all three the same entity (docs/SETTINGS.md, "A board's own settings").
- A camera on the MIPI-CSI port: the board powers the sensor at start and names its I2C bus in `CAMERA_I2C` (the
  feature `camera_sensor`); the Screen camera plugin drives it.
- Bluetooth for plugins (the feature `bluetooth`, for a Bluetooth proxy) comes by itself with an `esp32_hosted:` block
  in the board's files, an ESP32-C6 beside the chip for Wi-Fi and Bluetooth: every ESP32-P4 board has it, nothing to
  state. An ESP32-S3 with an RGB panel never has it: Bluetooth takes the internal memory the panel and Wi-Fi need.
- The docs: `docs/<BOARD>.md` for what is particular to it and what has been tried on glass, the board table in
  README.md and docs/EASY_SETUP.md, and the boards and tile counts in README_EXTENDED.md.

## 8. Release it

A new board is a release of the app, not of the firmware: no screen runs it yet, and it builds the shared firmware
from main like every other board. So it takes no firmware number of its own, the shared number stays, and no other
screen is offered an update. `tools/affected_boards.py` should say "New board" and nothing else; if it names an
existing board, part of the change reaches that board and is a release of its own. docs/BOARD_RELEASES.md ("A new
board") has the steps. The checks are `tools/check.sh`, `tools/check.sh --firmware --board <key>` and
`tools/render/run.py <key>`; the other boards need no build.

A later fix for this board alone gets its own firmware number in its board file, so only its screens are offered it
(docs/BOARD_RELEASES.md, "A fix for one board").
