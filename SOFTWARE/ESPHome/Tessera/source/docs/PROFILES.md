# How a screen is put together: the core, looks, features, hardware and boards

A screen's ESPHome configuration is a handful of small files that ESPHome's own
[packages](https://esphome.io/components/packages/) mechanism puts together. Everything a screen does lives once, in
`packages/core.yaml` or in a file every board that needs it includes. A board file is what is left: the board's own
hardware, the facts of its glass, and the list of what it has. A change to how screens behave is made once and reaches
every board; a new board is a short file.

This is the layout since app 0.2.127. Before 0.2.84 each board was one 5,000-line profile; from 0.2.84 to 0.2.126 a
board file was 550 to 720 lines, most of it the same as the other boards' and filled in by copying one and scaling its
numbers.

## The files

| Folder | What a file there holds | Who includes it |
|---|---|---|
| `packages/core.yaml` | Everything every screen shares: the LVGL tree (tiles, cards, overlays, the touch test page), the scripts, the API actions, the entities, the fonts, the globals, the Rotation select. It names no board and no hardware, and gives a default for every value a board may change. | The entry files |
| `packages/looks/` | How big everything is: `standard.yaml` (drawn on the 4-inch Guition at 170 dpi) and `compact.yaml` (drawn on the CYD at 143 dpi). Every size is written at the look's own density and scaled to the board's `DISPLAY_DPI`, so a tile, a letter and a key keep their size in millimetres. | Every board, exactly one |
| `packages/features/` | What a board can do, once for every board that can, one file per ability, each opening with what it does and what a board states for it: how its touch panel is read (`capacitive-touch.yaml`, `resistive-touch.yaml`), its light (`backlight.yaml`, `backlight-always-on.yaml`) or its glass of e-paper (`paper.yaml`), its sound (`audio*.yaml`, `chip-speaker.yaml`, `buzzer.yaml`), its battery (`battery-*.yaml`, and `sleeps-at-rest.yaml` for a chip that sleeps while the screen rests), its keys and sensors (`standby-key.yaml`, `page-keys.yaml`, `wake-when-moved.yaml`, `rgb-led.yaml`), and what needs memory (`camera.yaml`, `snapshot.yaml`). docs/ADDING_A_BOARD.md, step 3, says which a board includes. | Board files |
| `packages/hardware/` | Hardware that several boards share: `esp-idf.yaml` (how every firmware is built), `esp32s3-rgb.yaml` (an ESP32-S3 with octal PSRAM driving an RGB panel), `waveshare-ch422g.yaml` (the Waveshare boards whose panel, touch and backlight hang on a CH422G expander), `guition-esp32p4.yaml` (the Guition ESP32-P4 boards with an ESP32-C6 for Wi-Fi) and the Guition boards on it, `guition-jc1060p470.yaml` and `guition-jc8012p4a1.yaml`, `m5stack-tab5.yaml` (the Tab5's different ESP32-C6 pins and I/O expander), and `cyd-2432s028.yaml` (the CYD apart from its display controller). | Board files, and each other |
| `packages/hardware/parts/` | One part: a codec, a sensor or an amplifier (`es7210.yaml`, `es8311.yaml`, `es8388.yaml`, `amplifier.yaml`), the chip's own facts as defaults and the components it turns into, bound to the ids the features build on (`ts_microphone`, `ts_speaker_out`, `ts_audio_dac`). A part that runs a bus knows its transport (`es7210/aec.yaml`, `es7210/i2s.yaml`). See "Parts" below. | Board files and the hardware files that declare a family's wiring (`wavesharep4-audio.yaml`) |
| `packages/boards/` | One board: its word (`BOARD_ID`), its glass (`PANEL_W`, `PANEL_H`, `DISPLAY_DPI`, and `ROTATION_LANDSCAPE` when it is not the core's 0), its grid, its draw buffer, the packages it includes, and its own hardware sections. `TOUCH_CONTROLLER` may name the physical chip when the ESPHome platform uses another chip's protocol driver. | The entry files |
| `packages/<board>.yaml` | The entry a screen installed from Tessera builds from over GitHub. Tessera Screen Manager writes every screen's YAML with `files: [packages/<board>.yaml]`, so these names never change. | A screen's own YAML |
| `checkout/<board>.yaml` | The same entry for a build from a clone of this repository (checkout/README.md), with the secrets from `checkout/secrets.yaml` and the components of the checkout. | You |

Both entries of every board are written from `boards.yaml` by `tools/generate_entries.py` (`--check` in tools/check.sh
fails when one is out of date), so neither is edited by hand. The old profiles in the root of the repository are gone
(app 0.2.129); a build from a checkout names `checkout/<board>.yaml`.

When a board selects a transport through an include such as `audio/${TRANSPORT}.yaml`,
entry generation also discovers the sibling YAML variants' local components. This
lets an override pick the other transport without editing generated entries. The
settings in `boards.yaml` are checked against the default files only, so a board lists only the settings its default
firmware has. Normal profile resolution follows the default transport too, and listing an external component does
not enable it in the firmware.

A board file reads like this (the 4-inch Guition, without its comments):

```yaml
packages:
  hardware: !include ../hardware/esp32s3-rgb.yaml
  look: !include ../looks/standard.yaml
  touch: !include ../features/capacitive-touch.yaml
  backlight: !include ../features/backlight.yaml
  camera: !include ../features/camera.yaml
  self_test: !include ../features/self-test.yaml
  snapshot: !include ../features/snapshot.yaml

substitutions:
  BOARD_ID: "guition"
  DEVICE_NAME: "guition-new"
  DEVICE_FRIENDLY_NAME: "My Guition"
  PANEL_W: "480"
  PANEL_H: "480"
  DISPLAY_DPI: "170"
  GRID_COLS: "2"
  GRID_ROWS: "3"
  LVGL_BUFFER_SIZE: "25%"
  BACKLIGHT_FREQUENCY: "150Hz"

# ... then its flash size, logger, the buses, the backlight output, the touch panel and the display
# (esp-idf.yaml and the S3's PSRAM come with hardware/esp32s3-rgb.yaml)
```

## Which value wins

ESPHome merges the files in this order: the core, then the board file's own packages (each one's packages before it),
then the board file, then the entry, then a screen's own YAML and its override file. For a value set in more than one
place, the later one wins:

1. a screen's own YAML and its Override YAML (`<name>.local.yaml`, docs/EASY_SETUP.md);
2. the board file;
3. the board file's packages, a later one over an earlier one (a feature over the look, `backlight-always-on.yaml` over
   `backlight.yaml`);
4. the core's default.

So the core says what holds unless someone says otherwise, a look or a feature says what holds on every board that
has it, and a board file only states what is its own. `tools/check_packages.py` refuses a board file line that
repeats what the board would get anyway: a change to a default then reaches that board too.

A mapping merges key by key. A list of components with ids merges by id: `!extend` adds to a widget, a script or a
component defined anywhere in the chain, and `!remove` takes one away. Any other list is joined, the earlier file's
items first.
A list and a mapping under the same key are not joined: the later one replaces the other whole. That is why a board
file has no `esphome: on_boot:` of its own. The core writes its boot steps as one trigger, and a board's list there
threw all of them away (the Waveshare 4B up to firmware 0.3.9 never took its tiles); `tools/check_packages.py`
refuses it. A step that belongs to one board's hardware goes in that board's own sections, or in a hook.
`esphome config checkout/<board>.yaml` shows the result.

The firmware version is one of these values too. `SCREEN_FIRMWARE_VERSION` in the core is the version every board
builds; a board file may set its own under `BOARD_ID` after a fix for that board alone (the core's 0.4.0 becomes
0.4.1 for that board), and that board then builds and reports its own number (docs/BOARD_RELEASES.md). Only the core
and a board file may set it, and a board's own number keeps the core's X.Y with a higher last number;
`tools/check_packages.py` holds both.

## Parts: declare below, resolve above

A board file declares its parts and their pins; a part file turns that into ESPHome's components; the features build on
the ids alone; the firmware and the plugins ask for "the microphone of this board" (docs/PLATFORM_PLAN.md, 3.7). The
Tab5 reads like this:

```yaml
packages:
  microphones: !include ../hardware/parts/es7210.yaml
  speaker: !include ../hardware/parts/es8388.yaml
  amplifier: !include ../hardware/parts/amplifier.yaml

substitutions:
  AUDIO_I2C: tab5_bus
  AUDIO_MCLK_PIN: GPIO30
  # ... the other four I2S pins
  AUDIO_MIC_INPUT: "2"
  AUDIO_REFERENCE_GAIN: "0dB"
  AUDIO_DAC_OUTPUT: LINE1
  AUDIO_AMPLIFIER_PIN: {pi4ioe5v6408: tab5_ioe, number: 1}
```

A part gives each of its names a default, the chip's own fact where there is one (the ES8311's address and its dB
range, the ES7210's transport), and the file that includes the part wins over it, as any file wins over its packages
("Which value wins"): the Tab5's speaker buffer of 500 ms over the part's 100, the Waveshare P4's ALC over the part's
off. A name a part cannot know, a pin or the reference's gain, has no default, so a board that forgets it does not
build. A part works out what follows from the chip: the ES7210 turns the voice's input (MIC1 or MIC2) into its TDM slot
and its I2S channel. Boards wired alike declare their wiring once, in a hardware file of only substitutions and
includes (`hardware/wavesharep4-audio.yaml` for four Waveshare P4 boards). A part's code at start goes in its own slot
of the core (`BOOT_SPEAKER_PART`, `BOOT_MICROPHONE_PART`), so `BOOT_BOARD_SETTINGS` stays the board's.

`tests/test_board_declarations.py` holds the rule: a board file has `packages:` and `substitutions:` only, and a list
says which board files still hold which other keys. A board that moves a block to a part leaves the list for that key,
and no board takes on a key it did not hold. The audio is declared as parts (the Tab5, the Waveshare P4 boards and the
reTerminal D1001), and so is the camera's sensor (`CAMERA_I2C`, `CAMERA_XCLK_PIN`). The panels, the touch and the chips
have no parts yet and move last, so a new board still holds them: `tools/new_board.py` copies them from the board it
starts from and lists the new board under each of those keys.

## Sizes: the look works them out

A size is a line in the look, for example:

```yaml
  LOOK_SCALE: ${ (DISPLAY_DPI | float) / 170 }
  TILE_ICON_SIZE: ${ (54 * LOOK_SCALE | float) | round | int }
```

That is 54 px at 170 dpi, scaled to the board's density; ESPHome works the sum out when it reads the file (its Jinja
expressions, in every ESPHome since the packages' `min_version`). A board states `DISPLAY_DPI` with the decimals it has
(diagonal pixels over diagonal inches); the firmware itself takes the nearest whole number.

A board can still state any size itself, and its value wins. Do that only for a size set on the glass, and say why next
to it: a few boards keep a value that was set by hand before this layout existed.

What depends on the canvas is not in the look at all: the firmware measures it at boot on the glass LVGL hands it,
lying down or standing up. The tile area and its cells, the page bar, the strip that opens the settings, and the alert
card (screen_alert::layout, firmware 0.2.103+: the look's card fitted to the glass, its title one line of its font, a
camera picture in the camera's own proportions above the words or on their left, docs/CAMERA.md). Tessera sizes
the alert's picture with the same rule (screen_manager/app/alert_layout.py, kept equal to the firmware's by
tests/test_alert_layout.py).

To make something bigger or smaller on every board of a look, change the number in the look.

## Hooks: board code inside a shared lambda

Some of the core's lambdas have a line that differs between boards, for instance what the first boot step does with
the touch panel, or the camera images a board with PSRAM sets up. The core writes a `${NAME}` there, a *hook*, and
gives it a default (empty, or what most boards do). A hook is for a choice of the board that exactly one package makes:
`features/capacitive-touch.yaml` and `features/resistive-touch.yaml` set `BOOT_TOUCH` and `BOOT_PAGE_GESTURE`;
`features/backlight.yaml` sets `OTA_BACKLIGHT`; `features/camera.yaml` sets `BOOT_CAMERA_HOOKS`,
its code at boot; `features/wake-when-moved.yaml` and `features/buzzer.yaml` set `BOOT_WAKE_WHEN_MOVED` and
`BOOT_BUZZER`, their rows under Extras (docs/SETTINGS.md, "A board's own settings"); `features/sleeps-at-rest.yaml`
sets `BOOT_SLEEPS_AT_REST`, how the chip sleeps while the screen rests (docs/BATTERY.md, "A screen that rests"). Every screen reads a touch panel and
lights a backlight, so those have no default and a board without them does not build. A board file sets a hook only for
code no other board has: `BOOT_BOARD_SETTINGS`, the Extras of hardware only that board has (the 4-inch Guition's
backlight). Since app 0.2.129 no board drives its backlight or runs its self test its own way (the CYD used to).

Hooks are a stretch of C++ inside a shared lambda because ESPHome cannot merge two lambdas into one, and one
substitution holds one piece of code: a second package that set the same hook would silently replace the first.

## The screen's moments: lists, not hooks

What a feature or a plugin wants to do at a moment of the core is added to a list in `components/smart_display/
screen_hooks.h`, never written into a substitution, so several parts can each add their own:

| List | When |
|---|---|
| `screen_hooks::tick()` | Every 250 ms, after `runtime_tiles::tick()`. |
| `screen_hooks::cards_closed()` | The cards closed (`runtime_tiles::dismiss`). |
| `screen_hooks::keeps_settings_closed()` | Any true keeps the settings page from opening (a camera full screen). |
| `screen_hooks::away()` | Any true counts as away from page 1, so Back to page 1 closes it in time. |
| `screen_hooks::alert_show()` | An alert is about to show, before its card is made. |

`features/camera.yaml` adds the camera's part in its boot code; the plugins take part through `plugin_host.cpp` (a
plugin's card counts as away, `on_cards_closed`, `on_alert`; docs/PLUGINS.md). A new moment is a new list here, not a
`${...}` in `packages/core.yaml`.

## Widgets made only in C++

ESPHome compiles only the LVGL widget types the YAML names. A widget the firmware makes only in C++ therefore needs a
hidden seed of its type in the YAML (`busy_spinner_seed`, `brand_mark_seed` and `roller_seed` in `packages/core.yaml`)
or an `-DLV_USE_<X>=1` build flag (the core's, and `LV_USE_IMAGE` in `features/camera.yaml` for the pictures). A seed
looks unused; don't remove it.

## What an override may rely on

An owner's Override YAML hangs on names in these files, and it lives on the owner's own Home Assistant where no test of
ours sees it. A plugin's `plugin.yaml` hangs on the same names (docs/PLUGINS.md). These stay, whichever file they move to:

- on every board: `my_display` (the display), `ts_touch` (the touch panel), `gpio_backlight_pwm` (the output that drives
  the backlight) and `back_light` (the light on it); on the Waveshare 4.3, 5 and 7, `backlight_line` as well;
- on every board with an I2C bus: `touch_bus`, the bus its touch panel is on, where a plugin finds the other chips on it
  (the audio codecs of the Waveshare P4 panel). The M5Stack Tab5 calls its bus `tab5_bus`. `tools/check_packages.py`
  keeps the name;
- the substitutions a board offers for its hardware: `DISPLAY_MODEL`, `DISPLAY_DATA_RATE` and `DISPLAY_INVERT_COLORS`
  on the CYD, `BACKLIGHT_FREQUENCY` on the boards with a PWM backlight, and `BACKLIGHT_DIMMABLE`, `LVGL_ROTATION` and the
  `TOUCH_*` values on every board; the grid's range, `GRID_MIN_*`, `GRID_MAX_*` and `GRID_CELL_MIN_*_MM`, on every board
  (firmware 0.53.0+).

The overrides people shared in GitHub issues are kept in `tests/fixtures/overrides/`. `tests/test_overrides.py` keeps
the names they use, and `tools/check.sh --firmware` has ESPHome read each of them on its board, the way a screen's own
YAML loads it.

## Adding a board

docs/ADDING_A_BOARD.md is the whole recipe. In short: `tools/new_board.py` writes the board file from the board that
resembles it most, you replace its hardware sections, add its entry to `boards.yaml` (the catalog New screen is drawn from) and run
`tools/generate_entries.py` (the entries `packages/<board>.yaml` and `checkout/<board>.yaml`),
`tools/generate_board_shapes.py` and `tools/check.sh --firmware --board <key>`. A board that shares a family's hardware includes that family's file under
`packages/hardware/` and states only what differs; a board with hardware like no other keeps it in its own file until
a second board shares it.

A variant of a board that is sold with other parts (a CYD with another display controller, a panel of another size in
the same family) is the same thing: a choice in `boards.yaml`, for a part the board offers a substitution for and people
with that board confirmed (New screen then asks, and writes the value into the screen's own YAML), a line in a
screen's Override YAML for anything else the board offers a substitution for, or a board file of its own that includes
the same hardware and states what differs.

## How this layout was checked

The move to this layout changed no firmware. For every board, through every way a screen is built (a checkout, the
package a screen builds from over GitHub, standing up, and with each override from `tests/fixtures/overrides/`), the
validated configuration of `esphome config` and the C++ that `esphome compile --only-generate` writes were compared with
those of app 0.2.126, with ESPHome 2026.9.0 and the packages' `min_version` 2026.6.2. Every size resolved to the same
number, every component and lambda was the same, and the generated C++ held the same statements. What differs is the
order in which ESPHome registers components and API actions, which follows the order of the files, and the numbers
ESPHome gives what it names itself.

The move of the Tab5's and the Waveshare P4 boards' audio to parts (firmware 0.58) was checked the same way, with
`tools/config_diff.py`: the validated configuration of each board at the commit before and in the working tree, with
the echo-cancelling transport and with the plain I2S bus, the same in everything but the order of a domain's
components. The one difference meant: the Tab5's plain I2S bus reads its microphones with `es7210_extended`, as the
Waveshare P4 does. A move of another board's hardware to parts gives the same proof with one command:

```bash
tools/config_diff.py HEAD <board> [--set NAME=VALUE]
```
