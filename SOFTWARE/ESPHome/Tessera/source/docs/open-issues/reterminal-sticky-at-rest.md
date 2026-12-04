# What a resting reTerminal Sticky still spends

## The symptom

A reTerminal Sticky at rest under its clock, with its chip in light sleep and nothing drawing for nobody, still reads
about 0.2 on its fuel gauge's current. Nobody knows what that is spent on, nor how long a charge of its 750 mAh
cell lasts that way. No charge has been run down and timed.

A second thing is open on the same board since the same day: the greys its driver makes in a partial refresh
(docs/PAPER.md, "Four greys") are a little less even than those of a whole refresh, and their pulses were found on
one unit at room temperature.

## What we know

Measured on one unit at rest under its clock, on the gauge's Battery Current (a BQ27220, read every 30 s),
2026-11-30. The numbers are the gauge's readings as they came. Their unit is not known for certain, so they compare
the steps and say nothing certain about the current itself.

| Step | Reading |
|---|---|
| Before: the radio dozing between beacons, the chip awake | about 0.55 |
| Light sleep (`features/sleeps-at-rest.yaml`, `chip_sleep.h`) | about 0.32 |
| The radio sleeping over several beacons (`long_doze`) and ESPHome's loop five times a second | about 0.29 |
| The screensaver's clock drawn once for each minute, not twice | about 0.20 |

Three things that drew or printed for nobody on a resting screen were taken out the same day:

- the screensaver's clock drawn again when Home Assistant's time arrived, a second print in the same minute;
- the page under a clock that covers the whole glass drawn again for every changed value (`saver_cover` in
  `saver_lvgl.h`): four or five rounds of drawing a minute;
- a round of LVGL that drew nothing handed to the printer, which printed an unchanged glass
  (`PaperGlass::update`).

The first is the last row of the table. The last two changed nothing that could be measured on the gauge.

The paper glass logs every round that drew and every print (docs/PAPER.md, "In the log"), so the log of a resting
screen shows whether anything still draws.

On the greys: five frames from white met the panel's own light grey (81 % of the paper's white against 79 %), and
four frames from black the dark one, within a frame (`grey_parts.h`, `LIGHT_FRAMES` and `DARK_FRAMES`). The next
whole refresh makes the greys the panel's own again.

## Ruled out

- More drawing or printing for nobody as the cost that is left: taking the last two of the three out changed
  nothing that could be measured.

## Candidates

None of these has been measured.

- **The motion sensor**, an LSM6DS3TR-C read ten times a second for Wake when moved (`update_interval: 100ms` in
  the board file, `features/wake-when-moved.yaml`): every reading wakes the chip and runs the I2C bus. ESPHome's
  driver for it has no interrupt, and whether the sensor's interrupt pin is wired to the chip on this board is not
  known.
- **The Wi-Fi connection itself**: the radio wakes for beacons and keeps the link to Home Assistant, however long
  it sleeps between them.
- **The touch panel**, a GT911 that stays powered at rest (its supply on GPIO42).
- **The gyroscope** of the motion sensor, powered at rest beside the accelerometer.

On the greys: the temperature. How far a pulse moves a pixel of e-paper depends on how warm the panel is, and this
driver's pulses have one fixed length. Nobody has checked them cold or warm.

## The deciding experiment

One candidate off at a time, an hour each, on a screen at rest under its clock, read by the fall of the battery's
level over the hour and not by the current's reading alone: Wake when moved off with the sensor's reads stopped,
the touch panel's supply off, the gyroscope off, and Wi-Fi off for the hour. The candidate whose hour falls
clearly less is the one to build for. A charge run down once at rest, from full to empty, gives the number an
owner asks for.

For the greys: the ladder of patches again, photographed against the panel's own greys, on a cold panel and on a
warm one, and a page after an hour of partial refreshes in greys beside the same page after a whole refresh.

## Pointers

`packages/features/sleeps-at-rest.yaml`, `components/smart_display/chip_sleep.h`,
`components/smart_display/screen_power.h` (`sleepy`, `long_doze`), `components/smart_display/saver_lvgl.h`
(`saver_cover`, `saver_minute`), `components/paper_glass/paper_glass.cpp` (the log's lines),
`components/paper_glass/grey_parts.h`, `packages/boards/seeed-reterminal-sticky.yaml`,
`packages/features/wake-when-moved.yaml`, docs/BATTERY.md ("A screen that rests"), docs/RETERMINAL_STICKY.md
("At rest"), docs/PAPER.md ("Four greys").
