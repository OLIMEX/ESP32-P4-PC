# Settings: on the screen, in Home Assistant and in Tessera

Every screen setting can be changed in three places: the **settings page on the screen itself**
(firmware 0.2.44+), its **entity in Home Assistant** (firmware 0.2.49+), and the **Screen settings**
panel of the add-on editor. This page says who owns a value, what the page is made of, and exactly what
adding one more setting takes.

## Who owns a setting

**Firmware 0.2.49 and newer: the screen.** It keeps every value in its own preferences and offers each one
as an entity in the *config* category of its ESPHome device. The settings page, an automation and Tessera
all change a value through `settings_screen::set()`, so they never disagree, and nothing has to catch up
after Tessera or Home Assistant was away. Tessera reads the values from Home Assistant's states,
changes them with the entity's own action, and leaves them out of the layout message.

| Row on the screen | Entity | Key in Tessera |
|---|---|---|
| Brightness | `number.<screen>_normal_brightness` | `brightness` |
| Dark mode (0.2.54+) | `switch.<screen>_dark_mode` | `dark_mode` |
| Auto standby | `switch.<screen>_auto_standby` | `standby_enabled` |
| Standby after | `number.<screen>_standby_after` | `standby_seconds` |
| Standby brightness | `number.<screen>_standby_brightness` | `standby_brightness` |
| Screen on in standby (backlight without levels) | `number.<screen>_standby_brightness` (0 or 100) | `standby_brightness` |
| Night mode | `switch.<screen>_night_mode` | `night_enabled` |
| Starts, Ends | `time.<screen>_night_starts`, `time.<screen>_night_ends` | `night_start`, `night_end` |
| Night brightness | `number.<screen>_night_brightness` | `night_brightness` |
| Screen on at night (backlight without levels) | `number.<screen>_night_brightness` (0 or 100) | `night_brightness` |
| Back to Home, After | `switch.<screen>_back_to_page_1`, `number.<screen>_back_to_page_1_after` | `auto_home`, `auto_home_seconds` |
| Also on standby | `switch.<screen>_back_to_page_1_on_standby` | `home_on_standby` |
| Swipe between pages | `switch.<screen>_swipe_between_pages` | `swipe_pages` |
| Page buttons (0.2.69+) | `switch.<screen>_page_buttons` | `page_buttons` |
| Loop pages | `switch.<screen>_loop_pages` | `loop_pages` (on by default: past the last page comes the first, by swipe and by the bar) |
| Show home button (0.2.100+) | `switch.<screen>_show_home_button` | `home_button` |
| Rotation | `select.<screen>_rotation` | `rotation` (0.2.80+ on every board: a half turn on any glass, the quarter turns as well on a square one; standing up or lying down on other glass is the editor's Grid button, firmware 0.53.0+, because it changes the grid) |
| Debug mode (This screen) | `switch.<screen>_debug_mode`, a diagnostic entity | none: the screen and Home Assistant only, and the troubleshooting report, which turns it on for its own read of the log |

**Debug mode** is the screen's log. Off, which is how every screen starts, the screen writes its warnings and errors
alone: the records a crash leaves (the crash, the main loop at a task watchdog, an abort, the last calls to the P4's
picture engine, the internal RAM of the boot before) are warnings and errors and come either way. On, it writes
everything its firmware is built with, INFO as before (DEBUG where its own YAML builds that level). It is off by
default because writing log lines costs the glass: on a Guition 10.1 every line written, to the UART or to a
subscriber over Wi-Fi, came with a flash on the live camera tiles, and with the log silent there were none
(docs/PLATFORM_PLAN.md 4.7). Turn it on to read a screen's log in ESPHome or Home Assistant; the troubleshooting
report turns it on for its own 45 seconds and back to what it was (`reports.screen_log`, `debug=True`).

**The measuring sensors** follow Debug mode in Home Assistant. A screen measures itself: Heap Free, Heap Fragmentation,
Heap Largest Block, Heap Minimum Free, Psram Free, Psram Largest Block and Loop Stack Free on every board, Wi-Fi
co-processor, Panel watch and Panel misses on an ESP32-P4, Pressure on a board with a camera and Echo cancellation
status on one that cancels echo. They are for a diagnosis, so the firmware marks them `disabled_by_default`: Home
Assistant has them switched off and records nothing of them, and anyone can switch one on under the screen's device.
Once a screen's Debug mode has been on for a minute and a half, the app switches on the diagnostic entities of that
screen that Home Assistant holds switched off, and it switches the same ones off again when Debug mode goes off
(`screen_manager/app/debug_sensors.py`, `tests/test_debug_sensors.py`). It undoes only its own work: a sensor someone
switched on stays on, one someone switched off stays off, and a screen that had them on before this firmware keeps them
on, because Home Assistant reads the mark only when it first meets an entity. Switching an entity on makes Home
Assistant load the screen's integration again half a minute later, so the screen's link drops for a moment then. The
troubleshooting report needs none of this: it reads the figures from the screen itself. A new sensor that measures the
firmware gets the mark, right under its `name:`; what the app reads through Home Assistant (Screen firmware, Screen
board, the settings) never does, and the test says so.

A screen starts with each setting's default until it stores a value of its own. Swipe between pages is the one whose
default depends on the screen: off in the firmware and in `SETTING_RULES`, because every screen set up before had it off
and one whose settings were never changed stores no choice, so a default of on would turn it on with an update. A screen
set up with New screen starts with it on: its own YAML has `SWIPE_PAGES_DEFAULT: "1"` (`core.installation_yaml`), which
the boot of `packages/core.yaml` puts in `settings_screen::swipe_pages` before `runtime_tiles::load_settings()` reads a
stored choice. A YAML without the line builds the core's `"0"`. A stored choice wins either way.

The row on the screen and in the editor says Back to Home; its three entities keep the names
"Back to page 1", "Back to page 1 after" and "Back to page 1 on standby", which `SETTING_ENTITIES` and
`OWNED_SETTINGS_MARKERS` match on. Don't rename them.

Not every board has every row. A board whose screen cannot go dark (`CAN_STANDBY` false: the Waveshare 4.3, 5 and
7 inch) has no Auto standby, Standby after, Standby brightness, Also on standby or Night group, on the screen, in
Home Assistant or in Tessera. A board whose backlight takes no levels (`BACKLIGHT_DIMMABLE` false) has no
Brightness row and shows Standby and Night brightness as the Screen on in standby and Screen on at night toggles,
which write 0 or 100 to the same keys.

The 12 or 24-hour clock was a row and an entity of its own (`switch.<screen>_24_hour_clock`) from firmware 0.2.49 to
0.2.75. Since app 0.2.90 and firmware 0.2.76 it is one setting for every screen, with the language and the number format:
Settings → Language & region in Tessera, which sends `clock_24h` and `numbers` in the layout message.

The first four entities and Auto standby existed before 0.2.49; Tessera recognizes a screen that owns
its settings by one of the others (`OWNED_SETTINGS_MARKERS` in `core.py`). Dark mode came with firmware 0.2.54:
a screen without its switch shows no Dark mode row in Tessera, and firmware that gets its settings with the
layout never gets it at all. What Dark mode changes on the glass is in [docs/THEME.md](THEME.md).

**Older firmware: Tessera.** The values travel in the layout message: `settings`, the frozen block of
eleven keys, with `swipe_pages`, `auto_home`, `auto_home_seconds` and `rotation` as keys of their own. A
change on the screen comes back as an `esphome.screen_setting` event, which Tessera stores with the
layout without sending it back.

## What the user sees

A swipe down from the top edge of the glass opens the page from anywhere, over a card too (firmware 0.28.0+, the edge
swipe in `runtime_tiles::touch_input`). Holding the top bar of the overview for about one and a half seconds opens it
as well; a line in the accent colour grows along the top edge while you hold, and letting go before it finishes
cancels. Both follow **Swipe between pages** for the swipe and `settings_screen::may_open` for the rest. A screen can also carry a
`screen.settings` tile, which opens the page with or without Home Assistant, and Home Assistant can open it
with `esphome.<screen>_open_settings`. A page number the screen has nothing on (Night on a board that cannot go dark, a
number past the last page) opens the menu (`settings_screen::offered`).

The page is a menu of groups, each of which opens a page of its own:

| Group | Rows |
|---|---|
| Brightness, called Display on a glass without a light (e-paper) | Brightness (dimmable backlight), Dark mode, Auto standby, After, Standby brightness or Screen on in standby (boards that can go dark) |
| Night (boards that can go dark, and whose glass is lit) | Night mode, Starts, Ends, Night brightness or Screen on at night |
| Screen | Back to Home, After, Also on standby (boards that can go dark), Swipe between pages, Page buttons, Loop pages, Show home button, Rotation |
| This screen | Screen, Address, Wi-Fi (network and signal), Firmware, Home Assistant, Tessera, Debug mode, Calibrate touch (a resistive panel that has a wizard), Restart; the rows say their values again every two seconds while the page is open |

The standby's time says After on the screen, as the row under Back to Home does: it stands right under Auto standby,
and the entity's longer name, Standby after, was cut beside its keys on a narrow glass.

Every change is stored on the screen, applied at once and published on its entity, so Home Assistant and
Tessera show it within a second. The editor's **Screen settings** tab has the same rows, grouped by what a person looks
for instead of as on the screen (docs/PAGES.md, "Settings"): Display, Standby & night and Navigation, each a part of
its own, with a switch for a toggle, `-` and `+` that repeat while held, chips for the rotation. A screen whose device
has a Calibrate touch button also gets that button under This board.
The 12 or 24-hour clock is not on this panel: it is Settings → Language & region, for every screen. A change there applies at once, without Save. An offline screen shows its values as
unknown and takes no changes until it is back.

## The rules the page follows

- **Two levels, never three.** A group page is the deepest place a setting can live.
- **No free scrolling.** A group that does not fit gets the same pager as the tile pages: a chevron in each
  half of the bar and a dot per page between them (firmware 0.2.69+). How many rows fit is measured on
  the glass (`fitting_rows()` in `settings_screen.h`): a 320x240 board shows five rows, a 480x480 board six;
  with the pager four and five.
- **A row is a control, not a form.** Toggles flip on tap, numbers and times have `-` and `+`, a choice
  cycles through its options in a chip on the right.
- **A row that depends on a switch above it is greyed out, not hidden**, so the page never jumps around.
- **Only settings that belong to this piece of glass.** Tiles, the top bar and pages belong to the editor,
  which has a mouse and a keyboard; the screen gets what you want to change while standing in front of it.

## Adding a setting

The example below adds "Beep on touch" (`beep`), a switch. Every firmware that has it also owns its
settings, so a new setting never travels in the layout message.

### 1. Where the value lives

- `screen_settings::Settings` in `components/smart_display/screen_settings.h` is the **frozen** block of
  eleven values that Tessera sends older firmware as `settings`. Its format is version 1 and changing it
  needs a preference migration *and* firmware-version gating in the add-on, because older firmware refuses a
  `settings` object that does not have exactly its own keys. Don't.
- Anything new is a value of `settings_screen::Beside` in `settings_screen.h`, next to `swipe_pages`, `rotation`
  and `auto_home`, with a reference of its name beside the others (the way the rest of the firmware reaches it) and a
  preference record of its own: load it in `runtime_tiles::load_settings()` and write it in `persist_settings()`.
  `set()` compares the record whole, so the new value takes part in "nothing changed" by itself.
- Every preference key in use stays what it is (`load_settings()` in `runtime_tiles.h`): `0x53435231` the frozen
  block, and one key each for swipe (`0x53575031`), Back to page 1 (`0x484F4D31`, `HomeTimeout`, two uint32: on or
  off, and after how many seconds), dark mode (`0x44524B31`), page buttons (`0x50474231`), loop pages (`0x4C4F5031`),
  the home button (`0x48425431`, firmware 0.60.0: before it the button was back after every restart, GitHub #319),
  debug mode (`0x44424731`), number format (`0x4E554D31`) and rotation (`0x524F5431`); beside the settings, the grids
  ESP Screens gave the screen (`0x47524431`), the alarm lock (`runtime_tiles.h`) and the CYD's calibration
  (`0x43594403`, `cyd_calibration.h`). Never reuse, renumber or reshape an existing key's record without a migration;
  a new value gets a new key.

```cpp
// settings_screen.h, in the record beside the frozen block and among the names
struct Beside {
  int32_t swipe_pages = 0, rotation = 0, /* ... */ home_button = 1, beep = 0;
  // ...
};
inline int32_t &swipe_pages = beside.swipe_pages, /* ... */ &beep = beside.beep;
```

### 2. The one write path, and the row

`settings_screen::set(key, value)` is where every writer ends up. Give the key a branch that clamps it the
way the page steps it; the comparison at the bottom takes the frozen block and the record beside it whole, so a value
the screen already has is not stored, applied or reported again:

```cpp
else if (key == "beep") reported = beep = flag(value);
```

Then one line in the table of the group it belongs to. A row's label is a key into the screen's language
(`screen.settings` in `screen_manager/translations/en.json`, turned into `screen_text_keys.h` by `tools/i18n.py`),
not a string:

```cpp
toggle(screen_text::txt::settings_beep, []() -> int32_t { return beep; }, [](int32_t value) { set("beep", value); }),
```

`set()` calls `changed(key, value)`, which stores, applies and reports in one go; `key` must be the add-on's
key exactly. The row kinds are `toggle`, `number` (fixed step, optional unit), `duration` (seconds, steps
grow with the value), `moment` (minutes since midnight, quarters by tap and hours while held), `choice`,
`info` and `action`. A row can carry `shown` (leave it out on boards that lack the hardware) and `enabled`
(grey while the switch it depends on is off).

An `action` is not a setting: it runs something and stores nothing, so it has no key, no entity of its own in
`SETTING_ENTITIES` and no line in `SETTING_RULES`. It takes the glass away for a while, so it names the words it
asks first and shows them in place on the first tap, and it calls a hook the board binds
(`restart_device`, `calibrate_touch`) instead of doing the work itself. Where the add-on offers the same action,
it presses the screen's own entity for it: `Calibrate touch` is a button on the device, and the button being
there is also how the app knows this screen has a wizard at all (`core.calibrate_entity`).

Watch the count: a group of more than five rows gets a pager on a 320x240 board. Six is the maximum
that still fits a 480x480 board in one go. The Screen group already has eight rows.

### 3. The entity

In `packages/core.yaml`, which every board builds from, with the same name as the row:

```yaml
switch:
  - platform: template
    id: setting_beep
    name: "Beep on touch"
    entity_category: config
    restore_mode: DISABLED
    lambda: 'return settings_screen::beep != 0;'
    turn_on_action:
      - lambda: 'settings_screen::set("beep", 1);'
    turn_off_action:
      - lambda: 'settings_screen::set("beep", 0);'
```

The screen's preferences hold the value, so the entity reads it in a lambda instead of keeping a copy
(`restore_value` cannot be combined with a lambda). A switch publishes its own changes. A number, time or
select takes `update_interval: never` and one line in `apply_screen_settings`, which publishes it when it
differs; that script runs after every change and on every Home Assistant connection (the time sync), so the
entity has a value before Home Assistant reads the states. A setting only some boards have is hidden
by a board fact rather than written into one board file: `shown` on the row, and on the entity the
`internal` switch that `packages/features/backlight-always-on.yaml` uses for `CAN_STANDBY` (docs/PROFILES.md).

### 4. The add-on

- `screen_manager/app/core.py`: one line in `SETTING_RULES` (`'beep': (False, None, None)`) for validation, and
  one in `SETTING_ENTITIES` (`'beep': ('switch', 'Beep on touch')`, the entity name exactly as in
  `packages/core.yaml`). `SETTINGS_BLOCK` beside them is the frozen block's eleven keys; every other key of
  `SETTING_RULES` travels beside it (`SETTINGS_BESIDE_BLOCK`, worked out), so a new one never enters the block.
- A setting only some boards have is left out of the app's settings panel by the same fact that hides its row on the
  screen: `STANDBY_KEYS` for a board that cannot go dark (`can_standby`), `PAPER_KEYS` for a glass of ink (`lit`), and
  the normal brightness for a backlight without levels (`dimmable`). A row whose `shown` reads one of them puts its key
  in that tuple; `tests/test_settings_page.py` compares the tuples with the rows of `settings_screen.h`.
- `screen_manager/app/server.py`: `settings_view` already leaves a key out for a screen whose device has no
  entity for it. Leave it out for a screen that does not own its settings too (`owner` `'layout'`): add the key to
  the list there with `dark_mode`, `page_buttons`, `loop_pages` and `home_button`, since such firmware cannot have it.
- `web/src/model/settings.ts`: one row in `SETTING_GROUPS`; its label is `editor.screen_settings.rows.<key>` in
  `screen_manager/translations/en.json`, in the words the screen uses. The key also goes in the part of the editor's
  Settings tab that shows it, `SCREEN_PART_ROWS` in `web/src/model/settings-parts.ts` (`web/tests/settings-parts.spec.ts`
  fails on a key no part shows); then build the editor (`cd web && npm test && npm run build`, AGENTS.md).
- `screen_manager/app/claude_skill.py`: a row in the table of screen entities. A number's range there is
  `_range(key)`, read from `SETTING_RULES`.
- `screen_manager/app/core.py`: a `<KEY>_MIN_FIRMWARE` constant with the first firmware that has the setting, such
  as `HOME_BUTTON_MIN_FIRMWARE = '0.2.100'`. The skill's row prints it ("Firmware X or newer"), and
  `tests/test_min_firmware.py` holds every `*_MIN_FIRMWARE` of `core.py` at or below `FIRMWARE_VERSION`. It gates
  nothing by itself: an older screen is kept from the key by `settings_view` (no entity on the device, or the list of
  keys left out for owner `'layout'`).
- The words in every full language under `screen_manager/translations/`, not only `en.json`:
  `screen.settings.<key>` for the row on the screen and `editor.screen_settings.rows.<key>` for the editor.
  `tools/i18n.py check` fails on a missing key, and `tools/i18n.py header` writes
  `components/smart_display/screen_text_keys.h` and `tests/screen_text_en.h` from them (both generated).

### 5. Tests and proof

- `tests/test_settings_screen.cpp` (`clang++ -std=c++17 -Wall -Wextra -Werror -I.`) walks every page and
  every row, and checks `set()`: add the key to its table of clamps.
- `tests/test_setting_ranges.py` reads a setting's kind and range in every place it is written (`set()`, the row,
  the entity in `packages/core.yaml`, `SETTING_RULES`, the editor's `SETTING_GROUPS` and the skill) and fails where one
  differs. `tests/test_settings_page.py` checks that every key a row writes is one the app knows and `set()` handles,
  the frozen block against `screen_settings::Settings`, and the keys a board lacks against the rows' `shown`.
- `tests/test_screen_owned_settings.py` checks the entities on every board, `SETTING_ENTITIES`, the editor
  rows against the rows of `settings_screen.h` and the add-on's calls; `tests/test_settings_view.py` and
  `tests/test_layout.py` cover the rest of the add-on side. The duration ladder and the -/+ steps are run on both
  sides over the same edges (`web/tests/settings.spec.ts`, `tests/test_settings_screen.cpp`), and
  `web/wasm/test_settings_tile.mjs` taps the settings card with the link down in the firmware preview.
- `tools/render/run.py guition --only standby` runs Wake, Sleep, Auto standby, Back to page 1 and a setting the
  screen changes itself on the real firmware (a host build), and reads its clocks, pages and entities back.
- Look at it before believing it: `tools/render/run.py <board>` builds the real firmware of a board as a program
  for this computer (`tools/render/host.py`, SDL2) and drives it over its API (docs/TESTING.md). It renders the
  tile pages, the cards and the alerts, not the settings pages, so walk every settings page on a screen as well,
  in English and in one long language. The host build takes its time from the computer instead of Home Assistant
  (`time: platform: host`).

### 6. Release

A setting is firmware, so it is a shared release (docs/BOARD_RELEASES.md, "A shared fix or feature"): the next
shared number from `tools/affected_boards.py` in `packages/core.yaml` and `FIRMWARE_VERSION`, `screen_manager/config.yaml`
and the CHANGELOG. `settings_screen.h` is part of the firmware preview's sources, so the preview is rebuilt
(`sh web/wasm/build.sh`, or `.github/workflows/preview.yml` on the branch). The user docs that list the settings follow:
the tables at the top of this page, README_EXTENDED.md and docs/EASY_SETUP.md.

## A board's own settings

Some boards have something the others do not: a microphone, a motion sensor, a relay. A setting for it belongs to that
board, not to every screen, so it does not go into the table above. It is an ESPHome entity of the board's files (a
`switch`, `number`, `select`, `text` or `button`, or a `media_player`, whose volume is the setting), and Tessera shows
it in three places at once:

- **Home Assistant**, as every entity of the screen's device;
- **the screen**, on its settings page under **Extras**, a page that only a screen with such a setting has;
- **the editor**, in the screen's Settings tab under This board, in an **Extras** card.

All three show and change the same entity, so there is no second copy of the value to keep in step.

Which board has which is its `settings` in `boards.yaml`, in the order the screen and the editor show them.

A plugin's settings work the same way, from its own ESPHome entities, on its own settings page and in its details on
the screen's Plugins tab (docs/PLUGINS.md); the code that finds and changes them is one module for both.

### Adding one

1. **The entity.** In the file of the hardware it belongs to: a feature when every board with that hardware has it
   (`features/wake-when-moved.yaml` for Wake when moved, `features/buzzer.yaml` for Tap sound,
   `features/paper-greys.yaml` for Greys on a panel of e-paper that prints four greys when asked,
   `features/audio-player.yaml` for the speaker's volume, the microphone and a call's switches,
   `features/chip-speaker.yaml` for a second chip's volume), a part (`hardware/parts/es7210-controls.yaml` for the
   microphones' gain, `hardware/parts/echo-cancel.yaml` for echo cancellation), or the board file for what only that
   board has (the 4-inch Guition's backlight). A template switch that keeps its state over a restart, with
   `entity_category: config`:

   ```yaml
   switch:
     - platform: template
       id: board_wake_when_moved
       name: "Wake when moved"
       entity_category: config
       optimistic: true
       restore_mode: RESTORE_DEFAULT_OFF
   ```

2. **The row on the screen.** A row in `settings_screen::board_rows`, in the same file as the entity, through that
   file's own hook in `packages/core.yaml`: `BOOT_AUDIO` (`audio-player.yaml`, `chip-speaker.yaml`),
   `BOOT_WAKE_WHEN_MOVED`, `BOOT_BUZZER`, `BOOT_PAPER_GREYS`, `BOOT_MIC_CONTROLS` (`es7210-controls.yaml`), `BOOT_MICROPHONE_PART`
   (`echo-cancel.yaml`) and `BOOT_BOARD_SETTINGS` (the board file), each empty in the core. A row is built with the same
   builders as the core's rows and bound to the entity. A switch is a `toggle`:

   ```yaml
   substitutions:
     BOOT_WAKE_WHEN_MOVED: |-
       settings_screen::board_rows.push_back(settings_screen::toggle(screen_text::txt::settings_wake_when_moved,
           []() -> int32_t { return id(board_wake_when_moved).state ? 1 : 0; },
           [](int32_t on) { if (on) id(board_wake_when_moved).turn_on(); else id(board_wake_when_moved).turn_off(); }));
   ```

   A number (and a volume) is a `number` row with its lowest and highest value, its step and its unit, as the volume
   in `features/audio-player.yaml`:

   ```yaml
       settings_screen::board_rows.push_back(settings_screen::number(screen_text::txt::settings_media_player,
           []() -> int32_t { return static_cast<int32_t>(lroundf(id(ts_media_player).volume * 100.0f)); },
           [](int32_t value) { id(ts_media_player).make_call().set_volume(value / 100.0f).perform(); }, 0, 100, 5, "%"));
   ```

   The core runs the hooks in the order above, and that is the order of the rows on the screen. A feature that brings a
   row of a new kind of hardware gets a hook of its own there, empty in the core, at the place its rows belong; a file
   never writes into another file's hook, since only one value of a substitution wins.

3. **The words.** The row's label in the `screen` section of every translation (`screen.settings.<key>`, then
   `tools/i18n.py header`), and the editor's label and a one-line hint under `addon.labels.extras.<key>`.

4. **The list.** The setting's key in the board's entry in `boards.yaml`, `settings: [media_player, microphone,
   wake_when_moved]`, in the order of the hooks above, which is the order the screen and the editor show them
   (`tests/test_board_extras.py` holds the screen's rows against it). The key is the entity's name as ESPHome writes it in an id ("Wake when moved" is
   `wake_when_moved`); `tools/generate_board_shapes.py` stops when no entity of the board's files has that name, and
   writes the list into `boards.json`.

A switch that does something the moment it turns does it in its own `turn_on_action` and `turn_off_action`, as
Greys does (`features/paper-greys.yaml`: the glass is told its inks and the theme paints again). A switch restores
its state before most of the screen is set up, so such an action must be safe to run that early. How a feature's
switch stands on a new screen is a substitution of the feature that a board file may state
(`WAKE_WHEN_MOVED_AT_FIRST`, `PAPER_GREYS_AT_FIRST`: `RESTORE_DEFAULT_OFF` or `RESTORE_DEFAULT_ON`).

The app finds the entity in Home Assistant's entity registry by that name on the screen's own device
(`screen_manager/app/entity_settings.py`, the same code a plugin's settings use), and changes only an entity the board
lists (`/api/screens/<inbox>/extras`). `tests/test_board_extras.py` holds the list, the entity, the screen's row and the
words together.
