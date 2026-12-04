# Testing a change to the screens

A test counts when it walks the path the product walks and looks at the moment a bug would live in. A function called
directly, or a screen looked at once it has settled, can pass while the screen on the wall shows the bug for a second
after every page change (GitHub #27 was exactly that). So before calling a change tested, say which entry point was
driven (a finger, a layout message from the add-on, an action from Home Assistant) and which moment was looked at.

## A test reads behaviour, not lines

Many tests here read the firmware's source, because most of it cannot run on a PC. That is right for a rule that holds
everywhere: no colour outside the theme's table, every label a card draws itself going through `draw_text::label`,
every draw callback opening its card's scope. Such a test names the rule, searches every file, and fails with the
sentence that says what to do.

It is wrong for behaviour. A test that looks for one line as it was written (`assertIn('theme::pressed(bare ? ...')`)
proves that the line was not edited, not that the card is painted right: it breaks when the code is improved and keeps
passing when the behaviour is broken somewhere else. For behaviour, in this order: a pure function with a test of its
own (the planners, `picture_store`, `section_layout`), a case both sides answer from one fixture
(`tests/fixtures/page-conformance.json`, `plugin-conformance.json`), a check the compiler makes (`static_assert`), the
firmware preview (`web/wasm/test_*.mjs`, `tests/test_editor_parity.py`), the host render (`tools/render`). When code
that a line-quoting test names is rewritten, the test is replaced by one of those, not edited to the new line.

The firmware preview's `preview_layout()` gives what a test needs to read a card without its lines: every object's box,
its ground (`bg`), and for a label its text and its ink (`color`), as the firmware set them. An icon is a label whose
text is its glyph (`icon`). `web/wasm/test_state_look.mjs` reads a card's state that way.

There are six levels, from fast to real. Each is a different check: a green level does not stand in for the next.
Work on dev is proven at level 4, on the screens a change concerns; a release runs every level, the sixth included
(docs/RELEASING.md).

## 1. The fast checks: `tools/check.sh`

`tools/check.sh --app` is the short list of a release that changes only the app and the editor (docs/RELEASING.md,
"An app and editor release"): the checks below that read no firmware, after a first one that stops when a firmware
source changed.

One command, the same on a laptop and in CI (`.github/workflows/ci.yml` runs it on every push to main, every pull
request, each night and on a release's commit). On a development machine run it with `PYTHON=.venv-portal/bin/python`. It needs aiohttp, PyYAML, Pillow,
fontTools and jinja2, and stops when one is missing, because a skipped test proves nothing. In order:

- **Python tests** (`python -m unittest discover -s tests`): the add-on, the tools, the catalogue, the release rules
  (`tests/test_release_lint.py`), the font set (`tests/test_font_set.py`), the saved layouts of 0.4.31
  (`tests/test_compat_0431.py`), and the guards below.
- **Layout audit** (`tests/test_layout_audit.py`): every type of the tile catalogue, with each of its faces and control
  sets, in every size, on every board shape lying down and standing up, laid out through the firmware preview without
  drawing a picture. It checks where every object and text ended up and that no control shrinks below its type's touch
  floor. A new catalogue type fails it until it has a case; what the firmware does today that it would flag is listed
  in its `KNOWN` and `TOUCH_FLOORS` with the code behind it. Without Node or the preview it is skipped on a laptop and
  fails in CI, and a preview older than the firmware sources fails everywhere.
- **The editor draws the firmware's numbers** (`tests/test_editor_parity.py`): the editor's mockup ports the firmware's
  sizes to TypeScript (`web/src/model/`), and this test compiles the real C++ headers, runs the real TypeScript and,
  where LVGL's grid decides, asks the firmware preview, on every board shape: the scale, the pill and mode bar, card
  widths and heights, the top bar, a Big number card (its head, faces and places, with and without the page bar),
  tile sizes and spans, and the colours of a tile. Change one side and it fails until the other follows.
  `tests/test_editor_parity_faces.py` does the same for a sensor's meter (meter_card.h's plan, on a sweep of rooms) and
  the screensaver's clock faces (module_clock_faces.cpp's Bauhaus and Glass ring), and `tests/test_language_region.py`
  for the editor's plural rules. `tests/test_icon_glyphs.py` holds every icon of the fixed set in its circle on every
  board: the face and the place runtime_tiles' own `center_icon` gives it, compiled against a font that answers with the
  glyph ESPHome's `glyph_to_glyphinfo` builds, against the editor's `circleIcon` (docs/ICONS.md, "An icon in its
  circle"); it needs the add-on's ESPHome. `tools/check.sh` runs all four with `EDITOR_PARITY=1` after its `npm ci`. `tests/test_setting_ranges.py` does the same for the range of every screen setting, in all five places it
  is written.
- **No feature bit counted by hand** (`tests/test_feature_bits.py`): the firmware, the add-on and the editor test Home
  Assistant's `supported_features` only through the constants generated from the catalogue (docs/CATALOGUE.md).
- **C++ tests**: every `tests/*.cpp`, compiled with `clang++ -std=c++17 -Wall -Wextra -Werror -I.` and run. They test
  the firmware's logic and layout arithmetic (cards, settings, theme, touch filter, protocol) on this computer.
- **Generated files are current**: `tools/check_packages.py` (the boards define every name the core uses, and no board
  file repeats what it would get anyway), and the `--check` of `tools/generate_board_shapes.py`,
  `generate_entries.py`, `generate_issue_templates.py`, `generate_icons.py` and `generate_catalogue.py`.
  `generate_icons.py` asks ESPHome for the box of every icon (docs/ICONS.md, "An icon in its circle"), so it needs the
  add-on's ESPHome (`screen_manager/Dockerfile`), which `tools/check.sh` asks for with the other Python packages.
- **Firmware numbers** (`tools/affected_boards.py --verify`): a change that reaches a board raises that board's
  number (docs/BOARD_RELEASES.md).
- **Home Assistant's facts**: `catalogue/_ha.json` and `catalogue/_remote_commands.json` are snapshots read from Home
  Assistant's source. With `HA_CORE` naming a checkout of home-assistant/core, the check reads them again and fails
  when Home Assistant changed (docs/CATALOGUE.md, "When Home Assistant changes"). Without it the snapshots are taken
  as they are.
  `.github/workflows/ha-source.yml` does this every week against Home Assistant's latest release and fails when the
  release has something the snapshots lack or contradict.
- **Translations** (`tools/i18n.py check`, `header --check` and `lint`): every language against English, the key
  header the firmware builds against, and no English left in the firmware's code.
- **The editor**: `npm ci`, the Vitest suite, ESLint (`npm run lint`, which `npm run check` and so the build run too),
  the type check and the build, and whether the bundle in Git equals that build.
- **The firmware preview**, the shared firmware compiled to WebAssembly for the editor: whether it is older than the
  firmware sources, and its tests at four glass shapes (`web/wasm/test.sh`, the one list of them: a test that is not
  in it runs nowhere). `.github/workflows/preview.yml` rebuilds it when the firmware sources move, runs the same list
  and commits it to the branch (docs/RELEASING.md, "Firmware preview", says how it lands on a branch that moves);
  locally, `sh web/wasm/build.sh` with Emscripten builds it. `tests/test_preview_land.py` proves the landing. A new
  ESPHome in the app's image makes it stale too, and is built with it in the same change (docs/RELEASING.md, "ESPHome
  versions").

### Running a test

Every Python test runs in each of these ways, from the root of a working copy:

```bash
python -m unittest discover -s tests
```

```bash
python -m unittest tests.test_wifi_chip
```

```bash
python -m unittest tests.test_wifi_chip.TheRestart.test_the_c6_reset_line_is_left_to_esp_hosted
```

```bash
python tests/test_wifi_chip.py
```

A test imports its helpers (`firmware_sources`, `manager_fixtures`, the fakes of another test) by their plain name,
and none puts `tests/` on `sys.path` itself. The way of running puts it there: discover and a file run alone by their
own rules, and `tests/__init__.py` for `tests.X`. A test that needs the add-on or the tools puts
`screen_manager/app` in front and appends `tools/` after it (`sys.path.append`): both folders have an `i18n.py` and
a `build_cache.py`, and the tools' must not hide the add-on's. A test that means the tools' own script of such a name
asks for it by path, `tool_modules.tool('i18n')`, which loads it as `tools_i18n`: a plain `import i18n` gives the tool
when the test runs alone and the add-on's in the whole run. A test that only passes after another test has imported
something for it is a broken test. Run a file alone to see whether it stands on its own.

## 2. Firmware builds

`tools/check.sh --firmware` compiles boards the way their owners build them: from the checkout entries, with
placeholder secrets, and with the Wi-Fi fallback hotspot only where users get it. It has ESPHome read every override
from `tests/fixtures/overrides/` on its board, and applies the flash budget to every board with 4 MB of flash it builds (docs/RELEASING.md step 2).

- `--affected` builds the boards the change reaches (`tools/affected_boards.py --build-keys`); when that is every
  board, it builds the sample of four in `tools/profiles.py` `SAMPLE` instead (the CYD and the Guition always, and two
  that differ in chip, flash or glass). `--affected --every-board` builds them all.
- `--sample` builds the sample directly, and `--board <key>` (repeatable) one board.
- Whenever the Guition is among the boards built, the plugin host goes with it: `check-plugin.yaml` is the Guition's
  entry with the host probe plugin (`tests/fixtures/plugins/host_probe`) in it, built the way the app builds a screen
  with plugins. A change to the plugin API that no plugin builds against any more (a signature, a name) fails here,
  on the add-on's ESPHome, before a release instead of on a screen.
- On an ESPHome older than the add-on's (the packages' `min_version`), a change that reaches every board builds one
  board, `MIN_VERSION_SAMPLE` in `tools/profiles.py` (the Guition 4848S040, since the CYD's own file asks for the
  add-on's ESPHome), plus a board for each changed file that one doesn't build
  (`tools/affected_boards.py --older-sample`). What an older ESPHome refuses is a newer option or API in the
  shared YAML and C++, the same on every board, so one board says it.
- CI's firmware job builds with the ESPHome the add-on ships and with the packages' `min_version`, on the boards the
  push reaches as above, and every board on both every night and when started by hand.

A build that passes says the YAML and the C++ compile and fit their slot. It says nothing about what the glass shows.

## 3. Every board on this computer: renders, by hand

`tools/render/run.py` builds the real firmware of a board as a program for this computer: the same C++ and LVGL as on
the glass, with an SDL surface in place of the panel and the touch chip. Lying down, and standing up where the glass is
not square. `tools/check.sh --render` does it for every board, and `tools/check.sh --render --sample` for the three of
`RENDER_SAMPLE` in `tools/profiles.py` (the smallest, a middle and the largest glass). It needs SDL2 and ESPHome's
Python and takes long, so it runs by hand when a change reaches what a screen draws. CI does not run it. It needs the
ESPHome of the app (`screen_manager/Dockerfile`) or newer, and refuses an older one before it builds: an older ESPHome
fails the host build on what it lacks, which reads as a broken test. Without one installed, uv brings it:
`uv run --no-project --python 3.13 --with esphome==<the app's version> --with pillow python tools/render/run.py guition`.
For each variant it:

- sends the demo layout through the screen's inbox, as the add-on does, with a title per page;
- runs the firmware's own self test (`ui_self_test`): every page and overlay, each page's cards and bar, and the check
  that nothing falls outside its area. A FAIL fails the run;
- changes page with a finger: from the edge of the glass across the tiles and back, through ESPHome's own touchscreen
  (its transform, the touch guard, the edge swipe or LVGL's gesture), read at the rate the board reads its touch panel;
- reads back, every 50 ms from the moment the finger lifts, the page title as its label shows it: a title that stands
  in dots for a moment and then whole is a failure;
- shows the alerts and one with a camera picture, and reads the card back as it opens, before the picture, and right
  after the picture arrives: every part inside the card, nothing over anything else;
- checks that every page is still on the glass once its picture is taken, and that two pages with other tiles give
  other pictures;
- saves every page, the alerts and Dark mode as PNGs under `.esphome/render/out`, with a sheet of all of them. To
  compare with an earlier commit, render a checkout of it with `--tree <checkout> --out .esphome/render/base` and run
  `tools/compare_renders.py` on the two folders.

The run must be the program's only API client. A Home Assistant on the same computer that was once given a host
program as a device (its ESPHome integration keeps the address and the port) connects to the next program that listens
there, and the self test then stops with `An API client stayed connected during the gesture`: its swipe without a link
finds a link. Stop that Home Assistant for the run, or give the run other ports (`--port-base`).

Two renders of one tree are not the same in every picture, so before a difference is laid at a change, render the
older tree a second time and see whether that picture differs there too. What moves by itself stands elsewhere in
each run: the spinner of the starting screens and of the favourites that wait, the circle of an alarm that arrives or
arms, the rolling line of the media card's full view. Everything else is the same to the pixel, which is what a
change that should draw nothing new is held to. A host program without `KEPT_PAGES_HOST=1` keeps one download at a
time, so on the media round's favourites page the tile that loaded last has its picture and the others have none,
the same in every run. A tree from before 2026-11-28 loaded those pictures in turn, and there the favourites and the
library's albums differ from run to run.

`--tree` also shows that a new check fails before its fix: run this checkout's `run.py` with `--tree` set to a worktree
of the commit before the fix and `--work` set to a folder of its own, so the two builds do not share one. The harness
is today's, the firmware the older one. The `hello_again` round was shown failing that way before its fix went in.

What it cannot show: colours and timing of a real panel, a real finger on real glass, memory and heat, and anything a
real Home Assistant or camera adds.

A board whose glass is e-paper is built on paper there, and its pictures come out as the panel's inks: the theme's
ink table, the still glass and the ink step are the firmware's own. `--only paper` makes a look book of such a board,
and `tools/render/sheets.py` puts a folder of renders on contact sheets. Every picture of such a board goes through
the ink audit (`tools/render/ink_audit.py`, docs/GLASS_KINDS.md "The audit"): a glyph or a word that stands on a
raster or on a picture fails the round and is listed in `ink-audit.txt` beside the pictures. docs/PAPER.md, "Seeing it
without a screen", has the commands and what each round shows.

### The plugin host

```sh
ESPHOME=... python3 tools/render/run.py cyd guition --plugin tests/fixtures/plugins/host_probe
KEPT_PAGES_HOST=1 ESPHOME=... python3 tools/render/run.py guition --plugin tests/fixtures/plugins/host_probe --work .esphome/render/kept
```

builds the board with the host probe plugin in it (`tests/fixtures/plugins/host_probe`, a complete plugin whose only
work is a log line at every moment of the plugin API) into a build folder and port of its own (`cyd-plugin`), and runs
the plugin round alone: a layout with a plugin tile on page 1 and on page 2 and a sensor tile whose tap is the
plugin's tap action, then every moment in the order the API promises them. The hello names the plugin; create, then
state, then tick; new data reaches `on_state` without a new object, and so do two days of 96 prices (a full 2.6 KB
`x`, as a tile of an entity gets them); dark and light reach `on_theme`; the plugin's question is answered through the
screen's inbox and reaches `on_message`, also as a mapped answer of 96 prices; a finger on the tile reaches `on_press` and `on_tap` and
opens the plugin's card, which closes with the cards; on a board with pictures the card's place asks
for its picture as a card (plugin API 0.13), the harness answers as the app does and the piece shows on the place, and
with `KEPT_PAGES_HOST=1` the store holds it while the card is open and frees it when the card closes; a board without
pictures asks for none; the tap action opens the card with the sensor's entity, which asks again for it; page 2 and back count the tile objects made and deleted; standby reaches `on_standby` both ways, and the probe's `tessera::wake` (plugin API 0.16) lights a screen in standby through the script Home Assistant's Wake runs (`wake_from`, the log naming the plugin) and only restarts the standby time of a lit one; the probe's popup (plugin API 0.18) shows, ticks, takes a tap with its place and goes on a tap beside it, by `close_popup`, by itself inside its own `on_tap` and when an alert comes. The self test
runs on the layout too. Run it twice, after any change to `plugin_host.cpp`, `plugin_api.h` or the receiver's plugin
fields (docs/PLUGINS.md): plain, where every host program makes a card anew when its page comes back, as the CYD does,
and with `KEPT_PAGES_HOST=1`, the path a board with PSRAM takes (docs/KEPT_PAGES.md), where the kept card shows again
and the probe counts no new object. A host program never has PSRAM, so a Guition built plain proves the CYD's path at
the Guition's sizes, not the kept one.

### Feature pictures

`tools/render/features.py` renders the to-do card, calls between screens and the doorbell's Talk on a board lying and a
board standing up, for the website and the release notes. It drives the host program with the messages the app sends
(the to-do round of `run.py`, the ops `call`, `contacts` and `doorbell` made by `calls.py`), answers the screen's picture
questions from `--pictures DIR` (`caller.jpg`, `door.jpg`) and writes beside each PNG where every picture lands on the
glass. Its own build folder carries the audio caps of a board that plays and hears (`HW_SPEAKER`, `HW_MICROPHONE`), and
the host's stand-in microphone of `talk_uplink.h` (`USE_HOST`, the action `render_talk`) lets the Talk key show each of
its states without a microphone.

## 4. One screen on the glass

`diagnostics/send_layout.py` pushes the same demo layout to a screen over its API; `diagnostics/run_ui_test.py` runs
its self test (don't touch the screen meanwhile); `diagnostics/capture_ui.py` saves what LVGL draws as a picture (`--glass`: the panel's frame buffer, live pictures
included; both the whole glass, docs/PICTURE_ARCHITECTURE.md). A
new board is flashed and walked through by hand: touch in the corners, a drag, the backlight, the colour order, a page
swipe from each edge, and the same standing up (docs/ADDING_A_BOARD.md). A resistive panel's calibration is tapped by
a person (docs/CALIBRATING.md); a GT911 panel is checked with `tools/verify_gt911.py`.

Only the glass shows: touch accuracy under a real finger, the panel's colours, flicker and stripes, the backlight,
standby and the wake from dark (a brownout shows only there), free heap after hours with a full layout, and Wi-Fi under
load. A count read over the API is not such a result; an eye on the glass is.

## 5. The whole chain

The release a user gets, from end to end, on a screen of its own (not one a household depends on):

1. Update Tessera Screen Manager in Home Assistant to the release.
2. Add the screen with **New screen**. With the board on the Home Assistant machine, flash it there; otherwise choose
   **Download** and flash the file from your own computer.
3. Watch it join Home Assistant by itself: Tessera adds the screen as soon as it is on the Wi-Fi, and its first tap
   on a tile works (the integration allows it to perform actions).
4. Give it tiles in Tessera, with real entities, and look at the glass.
5. Send an alert the way an automation does, `esp_screens_show_alert` with a `camera`: every screen gets the picture at
   the size of its own frame, and older firmware its old frame. It goes to every screen, so choose a moment for it.
6. Swipe, tap the alert's button, open a camera. Leave tiles that switch real things alone unless that is the test.

## 6. The upgrade

What a user goes through when a release comes out: the app they run updates, and then each screen, from the release
before. Every release runs it, on the commit that will be published (docs/RELEASING.md, "The release", step 5). The
test Home Assistant is the owner's own home Home Assistant (the bench VM is gone): its screens are the real ones plus
the bench boards, and every build runs on the app's build server. The steps below are done over Home Assistant's own
API from the machine the release is made on; nothing runs on the build server's machine but the build server. Before
anything, keep a backup of the app in Home Assistant; everything made there for a test carries `tessera:test` in its
name, so it can all be cleaned up one day. After the release the house runs the app from GitHub, which is then the
release, on the house's own data, and the dev app is stopped.

1. **Start from main.** The app as main has it, and every test screen on main's firmware: `ref: main` under
   `packages: display:` in its YAML, built by the app (Firmware & USB, Install over Wi-Fi). The screens keep the
   layouts they normally have, heavy ones included. Note what the app holds: its screens, their documents and settings.
2. **The app of the release.** Put the release's `screen_manager/` in place of main's and rebuild. The data is the same
   after the update (the documents byte for byte: `release-test` compares the data of a backup before and after, and
   names what differs), and every screen still gets its tiles while it runs the old firmware. Look at each screen.
3. **Each screen's own Update.** `tools/release.py candidate`, `ref: release-candidate` in the test screens' YAML, and
   **Update** on each screen in the app: the app builds the release with its own ESPHome, fetching every component and
   font from GitHub, and sends it over Wi-Fi, as it will for every user. The screen comes back on the new firmware with
   its settings and calibration kept, and gets its tiles. Look at each screen: its pages, a tap on a tile, a card, its
   settings, standby and the wake.
4. **The other order**, when the release changes the firmware: a screen updated before its app (a Device Builder
   install, a new screen). With main's app back, build the release for one screen and check that it works with that
   app or asks for its update, as "Updating at different times" in docs/PAGES.md promises. Then update the app.
5. **A CYD with its original flash table**, when the release touches the flash layout or the CYD's size: flashed over
   USB with a release from before app 0.4.56, then **Update**, which goes over the bridge (docs/FLASH_LAYOUT.md).
6. Once the release is out, point the test screens back at main.

A release says in its CHANGELOG entry which of these levels were run, on which boards, and what they showed.
