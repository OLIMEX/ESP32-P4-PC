# The reTerminal E1001's panel and ESPHome's driver for it

## The symptom

Not seen here yet: the board is built (dev 2026-11-28) and no unit has run it. An ESPHome issue opened on 2026-11-27,
esphome/esphome#23367, reports that on ESPHome 2026.11.1 none of the refresh modes of the `epaper_spi` model
`Seeed-reTerminal-E1001` gave a right picture on that unit: a plain whole refresh showed grey noise, a fast whole
refresh had black and white the other way round, and a partial refresh was shifted sideways and wrapped at the edge.

## What we know

- The paper glass drives the panel with the driver's partial refresh and a fast whole refresh between
  (`full_update_every: 255`, `request_full_update`), the two modes the issue calls inverted and shifted.
- Another project (a weather display on the same board, public on GitHub) uses the same model with a partial refresh
  every minute and a fast whole one every hour, with a patch that only keeps the panel out of its own deep sleep, and
  reports a right picture.
- The issue's reporter saw the old `waveshare_epaper` models (`7.50inv2`, `7.50inv2p`) not drive the panel at all.

## Candidates

- The units differ (a panel revision), and one of the two reports holds for each.
- The issue's setup differs in something the paper glass does not share (its SPI speed, its own lambda).

## The deciding experiment

The first unit on this firmware, with the three checks of docs/RETERMINAL_E1001.md "What is still unknown": the first
page prints the right way round, a page turned with a key stands where it should, and the traces after a few turns.
A photo of each.

## 2026-11-28: a first report from a large panel without touch

A tester on dev with a large panel of e-paper and no touch turned from a page with a weather tile over the whole glass
to a page with the energy flow, and the page before stayed half visible in the new one. The report came by word, with
no photo and without the board's name; the E1001 is the one board here that fits it. If it is that board, its pages
print and a page turns, so the noise, the inverted and the shifted picture of the ESPHome issue did not show as far
as this report goes, and a partial refresh leaves traces too strong for a turn of the page.

What changed for it the same day: a turn of the page, and everything else that takes the whole glass, is one whole
print (docs/PAPER.md, "Printing", "What replaces the whole glass prints whole"). Not seen on a panel. Still wanted
from that unit: a photo after a page turned on the new firmware, and whether the fast whole refresh the paper glass
asks for clears the glass or shows it the wrong way round, which is the mode the ESPHome issue calls inverted.

## 2026-11-29: two drivers, and this one is the one a screen starts with

The board has a setting Greys now (docs/PAPER.md, "Four greys"). Off, as a screen starts, the glass prints through
the driver this file is about, ESPHome's `Seeed-reTerminal-E1001`, with its partial refresh and a fast whole one
between, as before. On, it prints through the paper glass's driver of four greys on the same pins, every print
whole. So a unit on which this driver's modes fail has a second way to a picture, and a unit shows two more things
nobody has seen: the greys, and the change from one driver to the other (each resets the panel and sends its whole
setup at every update; the first print on the other driver is a whole one). Both drivers on one set of pins build
and pass ESPHome's validation; neither the greys nor the change has run on a controller.

## Pointers

docs/RETERMINAL_E1001.md, `packages/hardware/seeed-reterminal-e1001.yaml`, `components/paper_glass/`, ESPHome's
`epaper_spi_uc8179.cpp`.
