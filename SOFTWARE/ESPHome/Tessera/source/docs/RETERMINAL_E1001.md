# Seeed reTerminal E1001

A 7.5-inch 800 x 480 panel of e-paper, black and white or four greys as its owner sets it, without touch, on an ESP32-S3 with 32 MB of flash and 8 MB of
octal PSRAM, running on a 2000 mAh battery. Its glass is paper as the reTerminal Sticky's (docs/PAPER.md), and it is
the first board that takes no finger: its pages turn with the three keys on its top. Board key `reterminale1001`,
status experimental, board file `packages/boards/seeed-reterminal-e1001.yaml`. The pins come from Seeed's wiki for the
board: its getting started page and its ESPHome cookbooks for the display, the keys and the battery, and the clock, the
card and the microphone.

The board is built and its firmware compiles. It has not been tried on a unit of the project's own yet: everything
under "On the glass" is what the firmware does on the Sticky's paper, not what has been seen on this panel.

The board needs ESPHome 2026.11.0 or later, and its hardware file `packages/hardware/seeed-reterminal-e1001.yaml` says
so (`min_version`): the paper glass asks the panel for a whole refresh between partial ones, which ESPHome's e-paper
driver has from that version.

## Black and white, or four greys

As a screen starts, the panel prints black and white with ESPHome's own driver for it and its partial refresh: a
change is a short refresh of the part that changed, and the whole panel refreshes with its flash at a turn of the
page, a new layout and as the screen comes to rest (docs/PAPER.md, "Printing"). The page is a light ground of fine
dots and a tile is white on it, with a line of ink. In four greys the page is an even light grey, and a tile is
white on it with a fine line of that grey.

**Greys**, off at first, under Screen settings in the app and in Home Assistant (the screen's own Extras page needs
a finger), prints four greys instead: black, a dark and a light grey, and white (docs/PAPER.md, "Four greys"). It takes effect
at once, without an install. The waveform of greys, which a driver of the paper glass loads into the panel (not
every batch has one of its own), has no partial refresh, so with Greys on every print is a whole one of a few
seconds, and the glass changes on the turn of the minute, with the clock: what Home Assistant changed in the minute
is printed together then. A key's page turn, an alert and a ring at the door print at once. The reTerminal
Sticky's driver makes greys in a partial refresh and that board starts with Greys on; this board's does not, so
here the rule of whole prints stays and Greys starts off.

The two are two drivers on the same pins, of which one prints at a time (`packages/hardware/seeed-reterminal-e1001.yaml`).
Neither has been seen on a unit of the project's own, and the change from one to the other has not either.

What to look for on a unit, with a photo of each. With Greys off, the three checks under "What is still unknown",
and how the page's ground of fine dots reads on a panel of 124 dpi. Turning Greys on and off: one whole print in
the other inks each time, and that the panel still answers a partial refresh after a print in greys. With Greys on:

- the theme's two greys (the area under a graph's line, a tile that waits) as even greys, the light one lighter
  than the dark one. The other way round means the driver's two planes are swapped (`plane_byte` in
  `components/paper_glass/epaper_uc8179_gray4.cpp`);
- a photo or a cover in four greys;
- one print a minute, at second 0 and a little after: the log says `Greys on: four greys, every print whole, on the
  minute` when the switch turns, and `Inks now: 4` under the paper glass;
- how long a print takes, how the panel flashes, and the picture in the cold (the waveform follows the temperature
  it is told, not the room's).

## What it has, and where Tessera configures it

| Part | Chip, pins | In Tessera |
|---|---|---|
| Panel | UC8179 over SPI: clock GPIO7, MOSI GPIO9, MISO GPIO8; CS GPIO10, DC GPIO11, reset GPIO12, busy GPIO13 come with ESPHome's model | `epaper_spi` twice on those pins: ESPHome's `Seeed-reTerminal-E1001` as `paper_panel` (black and white, partial refresh) and `seeed-reterminal-e1001-gray4` as `paper_grey_panel` (the paper glass's, docs/PAPER.md "Four greys"), under the paper glass of `features/paper.yaml`; `features/paper-greys.yaml` for the switch Greys |
| Touch | none | `features/no-touch.yaml`, a touchscreen of the platform `no_touch` that never reports |
| Keys | three on the top: left GPIO5, right GPIO4, green GPIO3, each low while pressed | `features/page-keys.yaml`: the page before, the next page, standby (held: the first page) |
| Buzzer | GPIO45 | `features/buzzer.yaml`: a tick under a key |
| Battery | its voltage on GPIO1 through a divider of two, read while GPIO21 is high | `features/battery-adc.yaml` and `features/battery-voltage.yaml`, every 60 s; the level is what the top bar shows (docs/BATTERY.md) |
| Temperature, humidity | SHT40 at 0x44 on `touch_bus` (SDA GPIO19, SCL GPIO20; named as every board's bus, though no touch panel is on it) | two sensors in Home Assistant, every 60 s |
| USB | a CH340K bridge on UART0 | the log, and how the board is flashed |
| Status LED | green, GPIO6 | not used |
| Clock | PCF8563 at 0x51 on `touch_bus` | not used |
| Microphone | PDM: power GPIO38, clock GPIO42, data GPIO41 | not used |
| microSD slot | on the panel's SPI bus, power GPIO16, card detect GPIO15 | not used, its power stays off |

## A screen without a finger

Everything the firmware draws is the same as on every other board. What needs a finger is not there:

- **The keys turn the pages.** The left key is the page before, the right key the next. The green key is the
  standby: pressed, it sends the screen to standby (the page at rest, or the screensaver where one is set) and
  wakes it again; held for 0.7 s it brings the first page with everything closed. In standby the first press of a
  page key only wakes the screen. Each key is also a binary sensor in Home Assistant (Key previous, Key next,
  Key home, the green key's name from when it was the home key), for an automation of its own.
- **A tile shows and is not pressed.** A lamp, a thermostat or a player is changed in Home Assistant, in the app or on
  another screen, and the tile follows.
- **The settings are changed in the app and in Home Assistant.** The hold on the top bar that opens the screen's own
  settings page needs a finger. Every setting is under Screen settings in the app and an entity in Home Assistant.
- **Tap sound** turns the buzzer's tick off, and **Greys** turns four greys on, under Screen settings in the app
  and in Home Assistant.

## Things to know

- **Strapping pins.** GPIO3 (the green key) and GPIO45 (the buzzer) are strapping pins of the ESP32-S3. ESPHome warns
  about them at a build; the pins only decide how the chip starts and are free after that.
- **The log goes over UART0** (`logger: hardware_uart: UART0`). The ESP32-S3's own USB would take GPIO19 and GPIO20,
  the board's I2C bus.
- **The battery's voltage** reaches its pin only while GPIO21 is high, so the hardware file holds it high from the start.
  The level is a straight line from 3.3 V to 4.15 V. A lithium cell is not straight, so the level reads low in the
  middle until a curve measured on this battery replaces it (docs/BATTERY.md).
- **A microSD card in the slot may disturb the panel's bus**, as Seeed's own cookbook says. Test without a card.
- **The power switch** on the back turns the board off. Flash it with the switch on: Seeed's wiki says a board that
  sleeps or is off cannot be flashed.
- **32 MB of flash** needs ESP-IDF's experimental features for its update slots, which the hardware file enables.

## What is still unknown

ESPHome's driver for this panel is new. An ESPHome issue opened on 2026-11-27 (esphome/esphome#23367) reports that on
ESPHome 2026.11.1 none of its refresh modes gave a right picture on that unit: a plain whole refresh showed grey noise,
a fast whole refresh had black and white the other way round, and a partial refresh was shifted sideways and wrapped
at the edge. Another project drives the same panel with the same driver and its partial refresh without such
complaints. With Greys off, as a screen starts, the paper glass uses that driver's partial refresh with a fast whole
one between, so the first test on a unit says which of the two holds (Greys on prints through the other driver, and
is a way to a picture if this one fails):

1. Does the first page print at all, and the right way round (black ink on white paper)?
2. A page turn with the right key: does the new page stand where it should, or is it shifted sideways?
3. After a few page turns, what traces stay, and does the whole refresh as the screen goes to standby take them off?

If the colours are the other way round or the picture is shifted, it is the driver, not the layout: report it with a
photo. docs/open-issues/reterminal-e1001-refresh.md keeps what is known.

## How it hangs

Lying down, the panel is 800 wide and 480 high: four columns of four cells, the grid of the other 7-inch 800 x 480
glass. On Seeed's stand it stays lying down. Standing up is a quarter turn: two columns of seven cells.

## What to report while testing

1. That it boots, joins Home Assistant and takes a layout from the app.
2. The three checks under "What is still unknown", with a photo of the glass.
3. The three keys and the tick of the buzzer.
4. The battery's level against the voltage, and how long a charge lasts.

Do not publish Wi-Fi passwords or API/OTA keys with logs.
