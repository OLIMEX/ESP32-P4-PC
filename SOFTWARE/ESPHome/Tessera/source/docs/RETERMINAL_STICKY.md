# Seeed reTerminal Sticky

A 3.97-inch 800 x 480 panel of e-paper with GT911 capacitive touch, on an ESP32-S3R8 with 32 MB of flash and 8 MB of
octal PSRAM, running on a 750 mAh battery. It is the first board whose glass is paper: it prints in four greys, or in black and white
when its owner turns Greys off, keeps its page without a light, and takes a part of a second to a few seconds
to change (docs/PAPER.md has how the firmware treats such
a glass). Board key `reterminalsticky`, status experimental, board file `packages/boards/seeed-reterminal-sticky.yaml`.
The pins come from Seeed's hardware overview and its ESPHome example for the board.

## Which board

Seeed ships the reTerminal Sticky with one of two panel controllers. This board file drives the **SSD1677** panel,
and that is the panel the project tried. Its `epaper_spi` model is `seeed-reterminal-sticky-grey-parts`: ESPHome's
own model of the board in four greys, `Seeed-reTerminal-Sticky-Gray4`, with a driver class of the paper glass on
it that keeps and makes greys in a partial refresh (docs/PAPER.md, "Four greys"). The other controller, an
**SSD2677**, is not driven by ESPHome yet: a unit with that panel is not covered.

The board needs ESPHome 2026.11.0 or later, and its board file says so (`min_version`): that version has the
model of four greys and the fuel gauge's component.

## What it has, and where Tessera configures it

| Part | Chip, pins | In Tessera |
|---|---|---|
| Panel | SSD1677 over SPI: clock GPIO13, MOSI GPIO14, MISO GPIO12; its other pins come with ESPHome's model | `epaper_spi` as `paper_panel`, under the paper glass of `features/paper.yaml`; `features/paper-greys.yaml` for the switch Greys, with `PAPER_GREY_PARTS` for greys in a partial refresh |
| Touch | GT911 at 0x5D on `touch_bus` (SCL GPIO2, SDA GPIO3, 400 kHz), interrupt GPIO21, reset GPIO41, supply GPIO42 | `features/capacitive-touch.yaml`, with `TOUCH_SWAP_XY` |
| Power hold | GPIO45 and GPIO46, both held high | the board file |
| Charger | BQ25616, charging while GPIO39 is low | the board file switches it on |
| Battery | BQ27220 fuel gauge on `board_bus` (SCL GPIO0, SDA GPIO1, 400 kHz) | level, voltage and current every 30 s; the level is what the top bar shows (docs/BATTERY.md) |
| Sleep | the chip's own light sleep | `features/sleeps-at-rest.yaml`: the chip sleeps between its work while the screen rests ("At rest" below) |
| Keys | three: GPIO5, GPIO6 and GPIO4, each low while pressed | `features/page-keys.yaml`: the page before, the next page, standby (held: the first page) |
| Buzzer | GPIO48 | `features/buzzer.yaml`: a tick under a finger and a key |
| Temperature, humidity | SHT40 at 0x44 on `board_bus` | two sensors in Home Assistant, every 60 s |
| Motion | LSM6DS3TR-C on `board_bus`, read every 100 ms | Wake when moved, `features/wake-when-moved.yaml`, with its switch under Extras |
| USB | a CH343 bridge on UART0 | the log, and how the board is flashed |
| Clock | PCF8563 on `board_bus` | not used |
| Microphone | | not used |
| microSD slot | on the panel's SPI bus | not used |

## Things to know

- **Strapping pins carry buses and power.** GPIO0 and GPIO3 are strapping pins of the ESP32-S3 and are wired to the
  two I2C buses on this board, GPIO45 and GPIO46 to its power latch. The board file tells ESPHome so
  (`ignore_strapping_warning`); the pins only decide how the chip starts and are free after that.
- **The power hold.** On its battery the board stays on only while GPIO45 and GPIO46 are high. The board file sets
  both before anything else is set up (`setup_priority: 1100`).
- **The touch panel needs its supply before its bus is set up.** Without power the GT911 holds its bus low, and a bus
  set up then finds no chip. The supply on GPIO42 goes high with the power hold, before the buses.
- **The touch panel's axes are swapped against the panel's.** The touch chip counts its x along the panel's short
  side and its y along the long one, with no mirror: a tap in the corner at the panel's (800, 0) read (11, 788) in the
  chip's own numbers. The board file states it once (`TOUCH_SWAP_XY`); do not add a second correction in an Override
  YAML. A test tile on the diagonal hides a swap, so try a tap in each corner.
- **The panel is never turned.** LVGL turns the picture and the touch together, as on every other board, and the
  e-paper driver is left as it lies.
- **LVGL draws the whole glass into one buffer** in PSRAM (`LVGL_BUFFER_SIZE: "100%"`), so a refresh of the panel is
  one picture and never a row of strips.
- **Flashing.** The board is flashed through its USB port, over the CH343 bridge. It works at 460800 baud.
- **The battery.** The fuel gauge works out the level itself. Battery Charging is on while the gauge sees more than
  20 mA flow into the battery. Battery Voltage and Battery Current are diagnostic sensors.
- **The air sensor reads a little warm while the board charges.**
- **32 MB of flash** needs ESP-IDF's experimental features for its update slots, which the board file enables.

## How it hangs

Lying down, the panel is 800 wide and 480 high: two columns of two cells. Standing up, with
the USB port below, is a quarter turn: one column of four cells. The way a screen hangs is chosen in New screen or
with Grid beside the pages in the editor, as on every board whose glass is not square, and the touch turns with the
picture.

## The keys and the buzzer

The two page keys turn one page, as a swipe from the edge does. The third key, the one that stands apart, is the
standby: pressed, it sends the screen to standby (the page at rest, or the screensaver where one is set) and wakes
it again; held for 0.7 s it brings the first page with everything closed. In standby the first press of a page key
only wakes the screen, as the first tap does, and so does the third key held. Each key is also a binary sensor in
Home Assistant (Key previous, Key next, Key home, the third key's name from when it was the home key), for an
automation of its own.

The buzzer answers before the glass can: a tick of 20 ms at 2700 Hz the moment a finger lands on something that takes
it or a key is pressed. The switch **Tap sound** turns it off: under Extras on the screen's own settings page, under
Screen settings in the app, and in Home Assistant. The buzzer sits on a bare pin and
only ticks; it is not the screen's speaker and plays none of the app's sounds.

## At rest

The board runs on its battery, so what it spends while nobody looks counts. A Sticky at rest, on its page or under
its screensaver:

- **dozes its radio** over several of the router's beacons, and **lets its chip sleep** between the things it has
  to do: a beacon, a reading of a sensor, a print (`features/sleeps-at-rest.yaml`; docs/BATTERY.md, "A screen that
  rests"). Wi-Fi and Home Assistant stay connected, and a key, a finger or the board being picked up wakes it at
  once. A screen that is awake never sleeps;
- **prints only what changes on the glass.** Under a clock that covers the glass the page beneath is not drawn,
  the clock is drawn once for each minute (once in ten without its minute hand, which is how a face with hands
  starts here), and the whole refresh with its flash comes once, as the screensaver comes
  (docs/SCREENSAVER.md, "How it works").

The log goes out over the board's USB bridge on UART0, not over the chip's own USB, so it stays readable while
the chip sleeps. The screen's log says `the chip may sleep` and `the chip stays awake` under the tag `power` as
the standby comes and goes, and one line for each print under `paper_glass` (docs/PAPER.md, "In the log").

Measured on the project's unit at rest under its clock, on the fuel gauge's Battery Current read every 30 s
(2026-11-30): about 0.55 before the chip slept, and about 0.20 with all of the above. Those are the gauge's
readings as they came; their unit is not known for certain, so take them as a ratio and not as an amount of
current. How long a charge lasts was not measured. What the board still spends at rest, and what is left to try,
is in docs/open-issues/reterminal-sticky-at-rest.md.

## On the glass

- With Greys off, pages print in black and white, a tone between as a pattern of dots, with the panel's partial refresh: a tap is
  answered in a part of a second, and the whole panel refreshes with its flash only at a turn of the page, a card
  that opens or closes, a new layout and as the screen comes to rest (docs/PAPER.md, "Printing"). The page is a
  light ground of fine dots and a tile is white on it, with a line of ink.
- **Greys** prints four greys instead: black, a dark and a light grey, and white (docs/PAPER.md, "Four greys"). It
  is on at first, since greys cost no whole refresh on this board (`PAPER_GREYS_AT_FIRST` in the board file), and
  a screen whose switch was set before keeps what it was set to. It is under Extras on the screen, under Screen
  settings in the app and in Home Assistant, and takes effect at once. With Greys on the glass still prints a part at a time: a black-and-white partial refresh, and
  then a short pass that lays the greys over the pixels that changed, with a waveform of the driver's own. The
  whole panel refreshes with its flash where it does without greys: a turn of the page, a card that opens or
  closes, a new layout, the screen coming to rest and the screensaver as it comes. The page is then an even light
  grey, and a tile is white on it with a fine line of that grey. Greys made in a partial refresh are a little less
  even than those of a whole refresh, and the next whole refresh makes them the panel's own again.
- A slider is one bar that fills in steps, with a minus and a plus at its ends (docs/PAPER.md, "A level").
- Nothing moves by itself (docs/PAPER.md, "A still glass"): a clock has no second hand, a timer counts down in whole
  minutes and in steps of ten seconds inside its last, and a camera tile takes a new still every ten
  seconds at most, or at the slower pace it is set to in the editor.
- There is no backlight: no brightness, no night level, and an alert does not blink. Standby is rest: the screensaver shows where one is
  set, a clock in ink, and without one the page stays in a calm look, what each tile tells without its sliders, keys
  and page bar (docs/PAPER.md, "Standby is rest"). The first tap or key only wakes it, and so does picking the board
  up: **Wake when moved** is on at first, under Extras, in the app and in Home Assistant.
- Pictures (camera tiles, an alert's snapshot, media artwork) come from the app in the inks the screen prints with,
  two or four, their shades between as grain (docs/PAPER.md, "Pictures").

## Tried on the glass

On the project's own unit with the SSD1677 panel, with ESPHome 2026.11.0: it boots, joins Home Assistant and takes a
layout from the app. Measured or seen on its glass, each behind a rule of docs/PAPER.md: the time of a whole and of a
partial refresh; greys of 25, 50 and 75 % and a word at 40 % as rasters; soft edges that frayed when rastered; a glyph
that fell away on a ground of raster; and a tap in each corner, read from the screen's own log, for the touch
panel's axes.

All of that was in black and white with a partial refresh, through ESPHome's black and white model of the panel.
The board now names a model of four greys, whose whole update always runs the panel's waveform of four greys, with
Greys off too.

In greys, on the same unit (2026-11-30), each behind a rule of docs/PAPER.md:

- the panel's two greys against its paper, from a photograph of four bands: the light grey at about 80 % of the
  paper's white, the dark one at about 36 %. The host render and the editor's Preview show them so;
- a page whose ground was a raster of the light grey in white could not be told from a white page, which is why the
  page in four greys is the light grey, even;
- with ESPHome's own class for the panel a partial refresh left what changed black or white: a grey band kept a
  white patch where a square had come and gone. The paper glass's driver lays the greys over what changed;
- the lengths of that driver's pulses, against the panel's own greys on a ladder of patches: five frames from
  white for the light grey, four from black for the dark one.

Not judged on a panel yet, each worth a photo:

- with Greys off: how long a whole print takes and how it flashes now that it is the waveform of greys with a
  picture of black and white, and how the page's ground of fine dots reads at arm's length, around a word most of
  all;
- the switch Greys, both ways: one whole print in the other inks, and no trace of the page before;
- with Greys on: the greys in the dark look (the theme's light grey lighter than its dark one), a page after an
  hour of partial refreshes in greys, and the greys on a cold and on a warm panel: the pulses were found on one
  unit at room temperature.

Not used: the microphone, the microSD slot and the clock. Not tried: a unit with the SSD2677 panel.

## What to report while testing

1. Which panel the unit has, a successful boot and appearance in Tessera.
2. A tap near each corner and in the middle, lying down and standing up.
3. The three keys, the tick of the buzzer, and Wake when moved.
4. How the page looks after an hour of use, with Greys off and on: traces that stay, greys that drift, and whether
   the whole refresh at rest takes them off.
5. The battery's level against what the board does, how long a charge lasts, and how far the level falls in an hour
   at rest.

Do not publish Wi-Fi passwords or API/OTA keys with logs.
