# How the firmware is put together

One page, one map. It says which layers the firmware has, what each one knows and does not know, where its code
lives, and which rules hold between them. Everything here is current as of 2026-10-28 (branch dev); every section
points to the document that has the detail and to the test that proves it. Read this first, then the document of the
thing you change, then the head of its file, then its test.

The product has four parts (AGENTS.md): the firmware (`packages/` and `components/smart_display/`), the boards
(`boards.yaml`, `packages/boards/`), the add-on (`screen_manager/`) and the editor (`web/`). This page is the
firmware's map, with the add-on where the firmware's layers end at it.

## The layers, from the panel up

```
  Home Assistant ──── add-on (screen_manager) ──── editor (web)
                          │  pictures, streams, layouts, events, the hello
                          ▼
  ┌──────────────────────────────────────────────────────────────┐
  │ runtime_tiles.h: the binder (pages, tiles, cards, the loop)   │
  │   picture_loader / picture_question / picture_fetch           │
  │   live_spots ── live_view (streams: Source + shared draw)      │
  │   pressure (the governor)   audio_owner   header_bar   plugins │
  ├──────────────────────────────────────────────────────────────┤
  │ hw::caps: what this screen can do, one record                  │
  ├──────────────────────────────────────────────────────────────┤
  │ picture_engine (per chip)       glass (per panel kind)        │
  │   P4: JPEG + PPA, ppa_guard      DSI (P4)   RGB (S3)   paper  │
  │   S3: esp_new_jpeg, CPU blit     core: the lock, the rooms    │
  │   other: BMP rows, no blit       other: no direct glass        │
  │                                  paper: inks and a printer    │
  ├──────────────────────────────────────────────────────────────┤
  │ ESPHome + ESP-IDF: LVGL, the display, Wi-Fi, the API, audio    │
  └──────────────────────────────────────────────────────────────┘
```

A layer talks only to the one beside it. The streams never touch the panel's driver, the engine never knows a socket,
the governor never knows a pixel, and nothing in the shared code reads a board's name, a chip or a pin.

### 1. The build decides the engine, the glass and the streams

`engine_build.py` is one table keyed by chip and by what the build has (LVGL, PSRAM), never by board. It gives a build
three defines, each with its own files, and one may come without the others:

| define | what it is | files |
|---|---|---|
| `PICTURE_ENGINE_P4` | the ESP32-P4's hardware JPEG decoder and PPA (scale, turn, copy) | `picture_engine_p4.cpp`, `ppa_guard.cpp`, `ppa_trace.h` |
| `PICTURE_ENGINE_S3` | Espressif's software decoder esp_new_jpeg on an ESP32-S3 with PSRAM, a CPU blit as-is | `picture_engine_s3.cpp` |
| `GLASS_DSI` / `GLASS_RGB` | a frame buffer a task may write past LVGL | `glass_dsi.cpp`, `glass_rgb.cpp`, shared `glass_core.cpp` |
| `USE_LIVE_VIEW` | the streams | `live_view.cpp` |
| none of them: a display of the `paper_glass` platform | a glass of e-paper, on any chip: the software engine, no direct glass, no streams | `components/paper_glass/` |

Without an engine a screen decodes BMP rows (`picture_fetch`) and LVGL draws every still; without a direct glass there
are no streams. A new chip or panel kind is a row in that table with files of its own; `picture_fetch`, `live_view`,
`live_spots` and `runtime_tiles` do not change for it. Detail: docs/PICTURE_ARCHITECTURE.md section 3.9;
test: `tests/test_live_view.py`.

A build whose display is the paper glass is the one row keyed by the panel and not by the chip: an ESP32-S3 or a P4
with a panel of e-paper gets no JPEG decoder and no stream, because its panel has no frame buffer a task writes
(`picture_engine(..., paper=True)`). Detail: docs/PAPER.md.

Modules work the same way one level up: `modules.py` gates the parts of the UI a 4 MB board has no room for behind a
define per module (docs/MODULES.md).

### 2. The glass: the panel as a surface

`glass.h` is what the panel is as ESP-IDF made it (size, pixel format, turn), the frame buffer, one lock and the rooms
LVGL keeps out of while a stream writes there. The glass knows nothing of pictures, streams or decoders.

The lock means two things at once, and both matter:

- **One writer at a time.** LVGL holds it for each refresh (REFR_START to REFR_READY); a stream's task holds it for each
  decode and each copy. Without it a stream's first picture landed under LVGL's last still (2026-10-12).
- **One user of the 2D-DMA at a time.** On a P4 the JPEG decoder, the PPA and LVGL's own turned strips all share the
  2D-DMA, and two of them from different tasks is what hangs the chip (espressif/esp-idf #18999, #19108, #19096).

On DSI the panel's DMA repeats the frame buffer by itself (`glass_dsi_refresh.cpp`, the hardware's auto-reload), so no interrupt
stands between two frames and a busy processor cannot lose one: docs/CAMERA.md, "A frame's restart". On DSI the glass counts the panel running dry (`glass::misses`, the "Panel misses" sensor), with the chip's mask on
that flag taken off (ESP-IDF masks underruns in the first lines of a frame, the ones that blue the whole glass), in the
panel's own callback at each frame's end (or, where the DMA repeating its frame took that callback away, a read of the DMA's address every 5 ms): the panel watch, which notes for each flash who held the glass and says each
minute in the "Panel watch" sensor (`glass::watch_said`), so a flash needs no eye on the glass. The runtime only tells
it what the glass cannot see (log lines, the finger: `glass::note_log_line`, `note_finger`); an RGB
panel's driver keeps no such count, so on an S3 a frame that shifts sideways is seen by eye only. Detail: docs/PICTURE_ARCHITECTURE.md 3.1, docs/CAMERA.md "Live on
the P4 boards" and "Live on an ESP32-S3"; tests: `tests/test_live_view.cpp` (a rectangle on a turned panel).

A panel of e-paper is a glass of another kind, and none of the above holds for it: it has no frame buffer a task may
write, no lock and no rooms. Its glass is the paper glass (`components/paper_glass/`), a display platform that stands
between LVGL and ESPHome's `epaper_spi` driver: every pixel LVGL flushes becomes one of the panel's inks
(`paper_ink.h`), and a printer decides when the panel refreshes and whether it refreshes a part or all of itself
(`paper_print.h`). The firmware reaches it through `glass_kind.h`: the kind of glass, with what follows from it under
its own name (`ink`, `still`, `keeps`, `lit`), and the moments the screen tells its glass, which are empty calls on
every other screen. What differs between the two kinds of glass differs in one layer, the theme's parts and their
two stylesheets, and no card asks which glass it is on (docs/GLASS_KINDS.md, `tests/test_glass_kinds.py`).
Detail: docs/PAPER.md; tests: `tests/test_paper_ink.cpp`, `tests/test_paper_print.cpp`.

### 3. The picture engine: decode, scale, turn

`picture_engine.h` turns bytes into pixels and pixels into other pixels, and says which formats this screen's decoder
takes. It owns every chip fact: the PPA's units, its macro block, the FIFO size and the turned block the hardware never
finishes (DIG-734), which `ppa_guard` cuts into pieces the hardware takes whole; the S3 decoder's memory, taken from
PSRAM first through linker wraps. Its `Limits` say what the chip affords: picture sizes, live tiles at once (P4 four,
S3 one), whether a decode may run under the glass lock, the full view's pictures a second, the tile budget (P4 40,
S3 6, shared as `tile_pps = clamp(budget / tiles, 2, 6)`) and which core the streams decode on (P4 1, S3 0).

The rule the app and the engine agree on: **the app sends a live tile's picture at its card's size and turned as the
glass is** (the hello's `picture_turn`, each picture's `X-Turn`), so an engine never scales or turns for a tile. The P4
only turns what is left between picture and glass; the S3 copies as-is. Detail: docs/PICTURE_ARCHITECTURE.md 3.2,
docs/PLATFORM_PLAN.md 3.2, 4.7 and 4.12; tests: `tests/test_picture_engine.cpp`, `tests/test_ppa_guard.cpp`,
`tests/test_ppa_trace.cpp`.

On a P4 every PPA call, the firmware's, LVGL's and a plugin's, passes the guard through the linker's wrap, is noted in
a ring that survives a restart (`ppa_trace.h`), and a copy that never comes back ends the boot by name within three
seconds from a watch task of its own, since nothing brings the engine back without a restart.

### 4. The streams: live_view and live_spots

`live_view.cpp` runs one task per stream (the full view, each live tile, a plugin's live place), owned by the main loop:
`open()` makes it, `close()` and `tick()` end it. Two halves:

- **Source**: where the pictures come from. The app's pull link, one picture per request (a live tile, since 2026-10-28);
  the app's multipart stream with sound (the full view, and a tile of an app before the pull link); the screen's own
  camera's frames (a tile of it, plugin API 0.22, no encoder on the way).
- **The shared draw path**: decode with the engine, lay out (a full view scaled to its room; a tile's corners, shade and
  name as one overlay made once per stream), copy onto the glass under the lock, only while nobody stopped the stream.

A live tile is paced by time (`pace`, never by skipping decodes: the link is pull-driven, so skipping only pulls faster),
at most `hw::LIVE_TILE_PPS` (10) a second, less on a busy screen. A tile of the screen's own camera comes over no network and has its own pace, `hw::OWN_TILE_PPS` (15), and follows the governor as the camera does. The full view shows the newest picture and uses the
sound as its clock. A stream's task runs at priority 2, below the wake word (3), and takes the writers' priority (5)
only while it holds the glass.

`live_spots.h` is the machine that decides, every round, which tile or plugin place may stream (its card on the glass,
the page clear, nothing over it), asks the app in turn, opens, stops when covered, gives up after its tries. The full
view's stream is not a spot: it is the loader's answer, and it opens once the page's streams have ended
(`live_view::ending`), never beside them: one connection at a time, as an S3 has internal RAM for one. Detail: docs/CAMERA.md "Live on the P4 boards", "A live
picture on a camera tile", docs/PICTURE_ARCHITECTURE.md 3.4 and 3.5; tests: `tests/test_live_view.cpp`,
`tests/test_live_spots.cpp`.

### 5. Pictures: one question, one loader, one download task

Every picture a screen shows goes one way. `picture_question.h` is the one shape of a request (who asks, of what, which
size and places, how painted, which formats, whether it may stream); `picture_loader.h` decides the order (an alert
first, the full view, a card, the library, the tiles on the glass, last what is fetched ahead); `picture_fetch.h` downloads
in a task beside the main loop and decodes a BMP as it streams; `camera_view.h` keeps the rhythm (a still every four
seconds, never a queue). The add-on answers every question the same way (`screen_manager/app/picture_service.py`).
Detail: docs/PICTURES.md, docs/CAMERA.md "One route for every picture"; tests: `tests/test_picture_question.cpp`,
`tests/test_picture_loader.cpp`, `tests/test_picture_fetch.cpp`, `tests/test_camera_view.cpp`.
A file the app has and a screen keeps (a sound it plays, docs/SOUNDS.md, `kept_sound.h`) goes beside them: `file_fetch.h` downloads it whole in a task of
its own, named by its content, from `/files/` on the same port; `http_get.h` is the link, head and socket every download
of the app shares. Detail: docs/SCREEN_FILES.md; tests: `tests/test_wav.cpp`, `tests/test_sounds.py`.

### 6. The capability record

`hw.h` holds what this screen can do in one record, `hw::caps()`: live video, speaker, microphone, echo cancellation, a
camera of its own, live tiles at once, the heaps. The build's half comes from the configuration (`hw_build.py` defines
`HW_*` when a component of that kind is built in); the boot's half from the running screen (the engine's limits,
`live_view::available`, the memory). The firmware, the hello to the app, the editor and the plugins all read this one
record, so nothing infers a capability from a board. Detail: docs/PLATFORM_PLAN.md 3.3; tests: `tests/test_hw.cpp`,
`tests/test_hw.py`.

The record also says what kind of glass this is. `inks` is how many inks the panel prints with: 0 on a glass that is
lit and shows colours, 2 for black and white, 4 for four greys (`glass_kind::inks()`). `still` is true on
a glass of ink: a change there is a print that takes a part of a second, so nothing on it runs by itself, and it has
no `motion` whatever else the build has. The firmware asks it in one place, `screen_motion::still()`, and the hello
carries `inks`. Detail: docs/PAPER.md, "A still glass".

### 7. The governor

`pressure.h` is what a busy screen gives up first, so the glass and the voice never do. The order, from what never
waits to what waits first:

```
GLASS > VOICE > DOORBELL > LIVE_TILES > OWN_CAMERA > SENSING > BACKGROUND
```

Signs of trouble: the panel ran dry (a glass miss), the main loop held up ("took a long time"), the wake word's ring
buffer reset. A sign climbs one step (a burst within two seconds is one sign); ten seconds of rest steps back down. A
wake word reset climbs straight to the step that squeezes the tiles. A finger on the glass steps the camera, sensing
and background down before any sign; a drag the tiles too; a second after release, all back. While someone hears the
screen's microphone (a plugin's `capturing(SOUND)`, 0.23: its video watched with its sound, a call) the live tiles
stay at half at least whatever else: a conversation goes before the tiles on the sending side too (PLATFORM_PLAN 5.1). Each work reads its level
on its own task (`level_of`); plugins read it as `tessera::squeeze` (API 0.21). Home Assistant sees it as the
diagnostic sensor "Pressure". Detail: docs/PLATFORM_PLAN.md 4.10; test: `tests/test_pressure.cpp`.

### 8. The audio owner

`audio_owner.h`: one speaker, one microphone, several claimants. Every one of them claims a side (OUT, IN, BOTH) in a
role, like an audio session on a phone: DOORBELL > CALL > VOICE > CAMERA_SOUND > MEDIA. A higher role takes the side and
hands it back afterwards to whoever asked to have it back; a plugin's short sounds and announcements mix over whatever
plays and never claim. A live camera's sound claims through `live_view.h`'s `SoundClaim` and reaches the speaker through
its `SoundPump`. Detail: docs/PLATFORM_PLAN.md 3.4, docs/P4_AUDIO.md; tests: `tests/test_audio_owner.cpp`,
`tests/test_live_sound.cpp`. Who plays louder than the screen's volume (a call's ring, a plugin's alarm) is apart from
who holds the speaker: each lifts it through `volume_lift.h`, the one place that keeps the screen's volume and puts it
back when the last lift comes down, and stores nothing (docs/SOUNDS.md, "Louder than the screen";
`tests/test_volume_lift.cpp`).

### 9. The top bar, the doorbell, the modules

`header_bar.h` draws what the add-on decides to show and counts its own clocks; an item may carry an end (`until`), so
a missed doorbell ring leaves the bar after the minutes its automation chose (`keep_minutes`, default 30 for new
automations, 0 or absent means until someone opens it). `module_doorbell` opens a camera live with a chime on a ring
and has its keys; Talk sends the screen's voice to the camera (`talk_uplink`, the add-on's `talk_bridge`). Detail: docs/DOORBELL.md, docs/CALLS.md; tests:
`tests/test_header_bar.cpp`, `tests/test_doorbell.py`.

The keyboard is a part the modules share, not a module: `keyboard.h` plans it from what its caller asks (a layout, a
hint, suggestions, the send key, the most bytes and characters, the fewest it sends, a masked field, the field itself or not, the cursor) and
`keyboard_lvgl.h` shows it and hears the finger, telling the caller through callbacks. Both are headers, so a board
carries it only when a module it compiles uses it (today the to-do card and a text's field, docs/TEXT_ENTITY.md). Detail: docs/KEYBOARD.md; tests: `tests/test_keyboard.cpp`, `tests/test_keyboard_glyphs.py`.

### 10. Plugins

`plugin_api.h` is what a component of someone else may use: tile types, cards, top bar items, settings rows, questions
to the app, audio through the owner, `squeeze` (0.21) and the screen's own camera's frames for a tile of its own
(0.22). The core keeps a list and names no plugin; a tile type the screen lacks draws as a plain card, never an error.
Tessera's own plugins move with the API in the same release, no compatibility layer, and the API keeps one form for
each thing (0.24 took away `on_touch`, the key and value form of `action`, `saver:picture` and `memory: {bytes}`);
its history is the plugins repository's, not the header's. Detail: docs/PLUGINS.md;
the plugins repository's docs/FIRMWARE_API.md.

### 11. Watchers and records

What the screen keeps about itself, so a crash or a stall is read instead of guessed: `loop_record.h` (the main loop's
stack at a task watchdog, kept across the reset), `ppa_trace.h` (the last PPA calls), `heap_watch` (the lowest internal
RAM with its time), `screen_diagnostics.h` (what the troubleshooting report and the API log carry: pictures a second,
glass waits, misses, pressure), and Debug mode (quiet by default; a report switches it on). Detail: docs/REPORTS.md,
docs/TROUBLESHOOTING.md.

### 12. The binder and its parts

`runtime_tiles.h` is the binder: the model's glue, a tile's widgets, the pass that renders a tile (`render_slot`), the
pages and the loop. What draws one kind of thing with LVGL stands in a file of its own beside it, named after the plain
rules it draws from: `media_card.h` holds what a media card is and is tested on a PC (`tests/test_media_card.cpp`),
`media_card_lvgl.h` draws it. There are thirty-four such parts: the cards that open from a tile (weather, select,
vacuum, cover, the remote, light and fan, climate, the alarm panel, the lock, history, media, the colour card) with
opening a card (`detail_show_lvgl.h`), the open card's own keys and sliders (`detail_lvgl.h`) and what several cards
share, before the first of them (`card_parts_lvgl.h`: a card's frame and words, its shapes, words that fit their room,
the segmented control, the status line and the round key); what a tile itself
is made of and draws (its widgets, its tap and hold, its icon and words, its direct controls, the clock, the weather);
the optimistic wish and a cover's travel stripe; the pictures (the camera's state, the store, a tile's own, the rounds,
the full view, what an answer with a picture does); the live view and the live spots; the governor; the page
pictures; and the screensaver with its state. Three more files have the same ending and are headers of their own,
outside the binder: the keyboard (`keyboard_lvgl.h`), the still glass's pass (`still_glass_lvgl.h`) and touch
feedback (`touch_feedback_lvgl.h`).

A `*_lvgl.h` part is not a header on its own. It belongs to the binder's translation unit and is included there in its
place, after what it uses, so there is one copy of every inline function and one order of definitions, as when all of
it was one file of 14,333 lines (until 2026-11-16). That is also why the split could be proven to change nothing: the
parts read back in their places give the old file line for line, and the tests that read the firmware's source read
it that way (`tests/firmware_sources.py`).

When you add to a card, add to its part, and put a rule that needs no LVGL in the plain header beside it, with a test.
A part that grows past about a thousand lines wants a second plain header, not a second part. What is still in the
binder and wants cutting next is in docs/open-issues/binder-still-large.md.

### 13. The standby

`screen_standby.h` holds whether the glass is lit or in standby, and every rule around it: the standby time running
out, a standby someone asks for by hand (Home Assistant's Sleep, the board's key, the home key held), which wake
lights the screen and which one waits for the room to go quiet, Back to page 1, and the order in which a standby closes
what is open, goes to page 1 and shows its screensaver. It is free of LVGL and ESPHome, and
`tests/test_screen_standby.cpp` runs each rule on a glass that writes down what it was told, with a clock the test
moves.

`packages/core.yaml` binds that glass at boot (`screen_standby::the().glass`): the backlight's script, the wake overlay, the
screensaver, closing the cards, page 1, and what holds the screen lit (a calibration, an alert, a doorbell's ring). Its
scripts `wake_display`, `wake_from`, `standby_key`, `standby_by_hand` and `go_home` are one call each, the names a
board's key and a feature use. One script, `standby_wait`, is the timer of every wait in it (the loop's next pass, the
power saving of a dark screen): the file keeps the moments and asks for the soonest.

Change a rule of the standby in that file, with its case in the test. The state is private to it: the YAML asks
(`screen_standby::the().in_standby()`) and calls a function. The kinds of wake that are no finger are one named list
there (`Wake`), with one line that says which of them waits for the quiet after a standby by hand.

A glass that keeps its picture without a light (paper, `Glass::keeps`) has no dark: its standby is rest. With a
screensaver set it shows that one. Without one the page stays in a calm look (`Glass::calm`): what tells something
stays, and what a finger works and the page bar are gone, so the standby is seen. Either way a finger or a key wakes
it as on any screen: the first press brings the page back and does nothing more (a board's key asks `act()`, which is
false while the screen is in standby, and the wake takes that press). The saving of a screen at rest starts either
way (`at_rest()`), and on paper LVGL keeps drawing through it, so the page follows the house. Detail: docs/PAPER.md,
"Standby is rest".

What a screen at rest saves is `screen_power.h`'s: it is told that the screen went to rest and that it wakes, and
says when the drawing pauses (a glass that goes dark), when the radio dozes and, on a board that can, when the chip
itself may sleep (`sleepy`). How the chip sleeps is not its business: `chip_sleep.h` is the one switch on ESP-IDF's
light sleep, a lock that keeps the chip awake at full speed and is let go only while the screen rests, and
`packages/features/sleeps-at-rest.yaml` turns ESPHome's power management on for a board on a battery and binds the
two at boot. The rule: when is `screen_power.h`'s, how is `chip_sleep.h`'s and the feature file's, and neither a
card nor a board file decides either. A screen that is awake never sleeps, so a finger never waits for a chip.
Detail: docs/BATTERY.md, "A dark screen saves power" and "A screen that rests"; test:
`tests/test_screen_power.cpp`.

### 14. An alert's life

`alert_life.h` holds when the card of `show_alert` and `show_alert_choice` is up and what ends it: its OK, its second
button, its time running out, `dismiss_alert` or a standby by hand, and a new alert over it. It decides the backlight's
blinks for an alert that flashes, what Home Assistant hears of each ending (the event `esphome.screen_alert`; an alert
of the screen's own reports nothing), and how an alert meets the standby: it lights the screen, holds it lit while it
is up, and starts the standby time again when it ends. Like the standby it is free of LVGL and ESPHome, its state is
private, and `tests/test_alert_life.cpp` runs every rule, with a real standby bound to it.

What the card says and where its parts stand is not its business: `alert_overlay.h` makes the card's words and layout,
and `packages/core.yaml` binds the glass (`alert_life::the().glass`): making and filling the card, revealing it, the
backlight's script, the event, and the standby's wake. What draws on the card hangs on that glass and only asks: the
camera's picture (`alert_prepare`, `alert_clear`) and a plugin's `on_alert`. How often the backlight blinks is the
board's number (`ALERT_BLINKS`: 4, and 0 where the backlight must never go dark). The scripts `alert_show`,
`alert_dismiss`, `alert_flash`, `alert_timeout` and `alert_report` are one call each; `alert_wait` is its timer and
`alert_event` sends the event.

The standby and the alert each keep their waits on one script through `one_timer.h`: a module stores the moment of
each wait and asks its timer for the soonest.

### 15. An action's line in the logbook

Home Assistant runs an action that comes from an ESPHome device without a sender. Its ESPHome integration calls the
action with no user and no device, so the changed entity's own row in the logbook can only name the domain of the
action: nothing a device sends along changes that, and no setting does. A screen therefore writes a line of its own.
Next to every action that goes out for a finger it calls `logbook.log` on the same entity, and the entity's logbook
reads, for example, "operated on Hall screen, page Living room, tile Thermostat".

`action_log.h` holds the two rules: repeats on one entity within five seconds fold into one line (a slider's steps, a
volume key held down, a remote's keys), and the message names the screen, the page on the glass and the tile of the
entity on that page, or the screen and the page alone when no tile there shows the entity (a card's key that acts on
another entity, a plugin). It is free of ESPHome and the model, and `tests/test_action_log.cpp` runs it.
`runtime_tiles::log_action` hands it the names and sends the call, from `send_action` and `step_action`, the two doors
every action of a tile, a card and a plugin leaves through. The line's words are two screen texts (`status.logbook_tile`,
`status.logbook_page`), in the screen's language.

The line costs one small message per action and asks for no answer, so it takes none of the four places a tap's
answer waits in. It needs what the action itself needs: that the screen may perform actions in Home Assistant. A Home
Assistant without the logbook integration writes an error in its own log for the call and the action still runs. The
app has no part in it, so the line is there while the app is stopped, and an older app needs nothing new. Requests the
screen makes of the app (events such as `esphome.screen_history`) are no actions and leave no line.

## The hard rules, and the measurement behind each

- **Nothing in the shared code reads a board, a chip or a pin.** The engine table, the modules table and `hw::caps` are
  the three places a difference between boards is written. A board file holds hardware and sizes only (AGENTS.md).
- **A dim over the whole glass is laid on the frame buffer, not drawn** (`glass::veil`, behind `screen_motion.h`, docs/MOTION.md:
  the Dock, alerts and plugin popups). LVGL keeps no picture of what it drew, so a dim through LVGL draws every tile again. The veil's mix is
  LVGL's own to the bit, LVGL learns the new dim with its invalidation off, and it never runs over an armed room. It takes
  36 ms on an 800 x 1280 P4, on one core or two (2026-11-10): the memory is the limit, so it goes through the glass in four
  passes of every fourth row, and what shows on the way is a dim that deepens evenly.
- **Nothing writes the glass past LVGL at a page turn** (docs/KEPT_PAGES.md, "Nothing past LVGL at a turn"). Pictures
  of whole pages copied from the frame buffer and put back at a turn were tried and removed (November 2026): a copy read
  past the processor's cache threw away what LVGL had just drawn, and a card or a change of look reached the glass only
  in part. A turn is the kept cards and LVGL's own redraw.
- **One user of the 2D-DMA at a time, under the glass lock.** Two at once from different tasks hangs the P4
  (espressif/esp-idf #18999, #19108, #19096). Copies cannot leave the hold.
- **PSRAM shares its bus with the panel.** On a P4 the DSI panel scans PSRAM; on an S3 the RGB panel reads it through
  bounce buffers. Hot buffers in PSRAM cost blue frames on a P4 (measured 2026-10-25) and a sideways frame on an S3.
  Before any buffer moves, measure `glass::misses` on DSI; on RGB, look. Wi-Fi and lwIP stay in internal RAM on an S3.
- **Nothing of ours runs above the voice (priority 3) except the glass, audio and Wi-Fi.** Streams at 2, the writers'
  priority 5 only while holding the glass. Streams above the wake word cost a reTerminal D1001 644 resets an hour
  (2026-10-28); at 2, none.
- **The panel's DMA repeats its frame by itself** (`glass_dsi_refresh.cpp`). With ESP-IDF's restart from the end-of-frame
  interrupt a reTerminal D1001 with its own camera, live tiles and a video viewer showed 6 blue frames in 400 s, with the
  repeat none (2026-11-08, a camera on the glass).
- **A tile of the screen's own camera has its own pace**, at most 15 pictures a second (`hw::OWN_TILE_PPS`): every second
  frame of a 30 fps camera, because the PPA takes 50 to 60 ms to bring one down (2026-11-09,
  docs/open-issues/own-camera-tile-blit-cost.md). It gives way with the live tiles while someone hears the microphone.
- **A live tile shows at most 10 pictures a second, paced by time.** Four tiles at that limit reached 8 a second on a
  reTerminal D1001 with no wake word reset (2026-11-09); the same rate cost 51 resets in three minutes before (2026-10-28).
  Skipping decodes saves nothing on a pull link.
- **One PPA copy per tile picture.** Two copies (38 ms a picture) made four tiles wait on each other under the lock
  and froze a slider's frame blue; one copy took the picture's age on a D1001 from 1 s to 6 ms (2026-10-28).
- **The app delivers at card size and turned as the glass is.** The engine never scales or turns for a tile; a turned
  copy per picture is the class that stalled a Tab5 (docs/PLATFORM_PLAN.md 4.7).
- **Internal RAM never below 32 KB at rest.** The S3 engine's memory comes from PSRAM; an S3 runs one live tile
  because each tile's socket buffers cost about 11 KB of internal RAM (two tiles: 16 KB left, three: 3 KB; 2026-10-28).
  `live_view::open` holds it for every stream: no more at once than the engine's `streams` (an S3's 1, a full view and
  a stream still ending counted), and none that would leave less than 32 KB free (a tester's S3 aborted with a view
  beside a tile, 2026-10-30).
- **A text a card paints itself is copied by LVGL** (`draw_text::label`, `draw_text.h`). LVGL queues a label and draws it
  when it dispatches the layer, after the draw event has returned, from a pointer to the text. A text in a local of the
  draw code is gone by then: a meter's icon stood in one, and its ring showed an empty disc whenever other cards were
  drawn after it, as when a page came back, until the sensor's next value drew the card alone (a P4 with a 10.1 inch
  panel, 2026-11-15). `tests/test_draw_text.py` keeps every `lv_draw_label` of the component in that one file.
- **Limits are read, not inferred, in three places that agree.** The engine's `live_tiles`, the add-on's ceiling of
  eight streams over all screens (visible in the editor and the log), and the hello that carries both.
- **A card is painted in its own look, through one door** (`CardScope`, docs/THEME.md "A card's look"). The look every
  colour reads (`theme::dark`) is the screen's (`theme::screen_dark`) except inside a card's scope; a card holds its look
  and its ground relative to the screen's, set where it is placed. A card in a following section painted outside its
  scope took the screen's look for a part of it.
- **The loop's stack: no page is built at the bottom of an API call, and no message pays another's frame.** The loop
  task runs LVGL, every card, the API and the page's build on 16 KB (`loop_task_stack_size`, packages/hardware/esp-idf.yaml).
  On a Guition 10.1 with a large layout a layout's commit left 40 bytes, and a page of live tiles then overflowed it
  (2026-11-16): the parser was one function of 9,456 bytes for every message (a tile's Extra alone is 1,284), and the
  commit built the page and its cards on top of it, inside the API's call. Now each message type is its own function
  (`noinline`, page_receiver.cpp), a tile's Extra lives on the heap while its tile is redrawn, and a page asked for by the
  app or Home Assistant (a layout's commit, `show_page`, `open_settings`, Sleep with Back to page 1 on standby) is built
  on the loop's next pass (`show_tile_page_soon` and `open_page` start with `delay: 0ms`; the way home and a standby
  wait their pass in `screen_standby.h`). `tools/stack_chains.py <board>` builds a board
  with the compiler's frame sizes and prints the chains: a message's deepest path is 9.7 KB on a P4 and an S3 and 8.2 KB
  on the CYD, a page from the loop 5.6 to 5.9 KB, with LVGL's own depth on top. Under 2 KB left at any time the health
  line warns (`loop_stack.h`) and every screen reports it as "Loop Stack Free". An S3 and a classic ESP32 have no
  hardware stack guard: an overflow there corrupts memory without a word, so their margin counts as much as a P4's.
- **On paper an area is rastered by its place, an edge is cut, and nothing prints under a finger** (docs/PAPER.md). On
  a reTerminal Sticky (an SSD1677, 800 x 480, ESPHome 2026.11.0, 2026-11-27) a whole refresh takes 1.8 to 2.0 s and a
  partial one 0.70 s, longer than a tap, so the look of a press is never printed and a tap is one refresh. The
  driver's cut at half brightness left greys of 25, 50 and 75 % as white, white and black and lost a word at 40 %;
  the ordered raster kept all four. Rastered soft edges frayed into loose dots, and a glyph on a ground of raster fell
  away into it: an edge prints as the nearer ink, letters are built without soft edges, and a ground that carries a
  glyph is paper with a rim of ink.
- **Measure, keep what works.** A change that measures nothing is not taken (the L2 cache size, esp_hosted's internal
  build, PERF optimisation was taken because it measured). Tests on a device run an hour at most.

## Where the add-on meets these layers

| firmware | add-on (`screen_manager/app/`) |
|---|---|
| the hello, `hw::caps`, `picture_turn` | `core.py`, `picture_service.py` |
| the question (`picture_question.h`) | `picture_service.py`, `picture_links.py`, `live_pictures.py` (turning, sizes, the fallback to upright) |
| the streams (`live_view.cpp`) | `live_stream.py` (the pull link, `X-Made`, `X-Turn`, the ceiling, `LiveFeed`), `camera_source.py` (WebRTC, snapshots) |
| the doorbell (`module_doorbell`, `header_bar`) | `doorbell.py` (the wizard, `keep_minutes`) |
| plugins (`plugin_api.h`) | `plugins.py`, `plugin_manifest.py` |

Detail: docs/PICTURE_ARCHITECTURE.md section 4; the add-on's tests are under `tests/` with the others (`tools/check.sh --app`).

## What is built and what is still a plan

docs/PLATFORM_PLAN.md is the plan with its measurements. Its sections 3.1 to 3.4 (the P4 core file, the chip facts
behind the seam, the capability record, the audio owner), 4.1 (the cap three places share), 4.4a (the PSRAM bus rule),
4.7 (what the PPA still turns), 4.10 (the governor), 4.11 (the own camera's tile) and 4.12 (pictures turned by the app)
are built and described above; 3.2 has its second engine, the S3. Open: a second S3 tile (Wi-Fi buffers in PSRAM,
measured against the panel bus), the D1001's video over Wi-Fi (4.8), the sensor's binned mode (4.6).
