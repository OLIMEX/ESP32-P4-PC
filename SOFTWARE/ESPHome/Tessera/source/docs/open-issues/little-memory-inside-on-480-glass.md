# The 4-inch boards with a 480 x 480 glass run on 35 to 55 KB inside the chip, and the editor calls a normal layout too full

## The symptom

The editor's memory pill says "Too full" on a 4-inch Guition with an everyday layout, while its owner sees nothing wrong
on the glass. One report asked whether 227 % at 26 of 128 tiles could be right (TR-8Y184A). A layout at twice the room
the screen reports still runs, as the pill's own text says it may.

## What we know (2026-11-28)

The pill is honest about its numbers and misleading about their cause. The room a screen reports is what is free
inside the chip, plus what its tiles take, less a reserve of 40 KB (docs/TILE_MEMORY.md). On these boards about 35 to
55 KB is free inside the chip whatever the layout, so the room is a few KB and any layout fills it. The tiles are not
what takes the memory: 24 tiles on nine pages cost 13 KB there.

Five screens, each as it reported itself (the reports' `memory` and heap sensors, and one screen read over its own
API):

| Board | Firmware | Plugins | Tiles | Free inside | Lowest since boot | Room | Tiles take |
|---|---|---|---|---|---|---|---|
| Guition 4 inch | 0.68.0, ESPHome 2026.11.1 | 3 | 24 | 33 to 38 KB | 22.6 KB | 4.9 to 12.7 KB | 13.2 KB |
| Guition 4 inch (TR-8Y184A) | 0.64.0, ESPHome 2026.9.0 | none | 26 | 37 KB | 4.2 KB | 3.1 KB | 6.9 KB |
| Guition 4 inch (TR-E3G9FP) | 0.68.0 | 1 | 8 | 45 KB | 33 KB | 13.3 KB | 9.4 KB |
| Guition 4 inch (TR-48NNV6) | 0.58.0 | 5 | 39 | 55 KB | 55 KB, three minutes after a boot | 14.4 KB | 38.2 KB |
| Waveshare 4B (TR-R79PZY) | 0.59.0 | none | 47 | 50 KB | 12.4 KB | 33.5 KB | 24.3 KB |

**What takes the memory is LVGL's draw buffer.** These board files ask for a quarter of the glass
(`LVGL_BUFFER_SIZE: "25%"`): 480 x 480 pixels of two bytes, divided by four, is 115,200 bytes. ESPHome asks the chip's
own memory first for a quarter or an eighth (`lvgl_esphome.cpp`: "for small buffers, try to allocate in internal memory
first"), and at boot a block that size is free there. The chip's own heap is 280 KB on this board (the screen's
`internal_kb`), so the buffer is 41 % of it, beside the Wi-Fi link, the API and the panel's bounce buffers.
docs/ADDING_A_BOARD.md has the rule this board predates: read the free heap with a full layout, and under 40 KB is too
little.

**What it costs, as far as seen:**

- A live camera tile gets no stream. The first screen's log, each time its camera page opened: `internal RAM 34 KB: too
  little for a stream's connection (11 KB with 32 KB left), the stills stay`. The tile shows a still every few seconds
  where it would stream (`live_view::open`, docs/ARCHITECTURE.md "Internal RAM never below 32 KB at rest").
- Two of the five screens had been below the low water of 16 KB since their boot (4.2 KB and 12.4 KB), where tiles off
  the glass give up their extras and a tile can show less for a while.
- The pill and the pop-up before one more tile tell the owner of a screen that works that it is too full. The first
  screen's room is about 12 KB whatever is on it, which some twenty everyday tiles fill, on a board that states 128.

**What is not seen:** a restart or a failed allocation that this caused. The owner of the first screen reports that it
runs well, also with a layout at twice its room.

## The experiment (2026-11-28)

The first screen, same layout, with `LVGL_BUFFER_SIZE: "12%"` in its Override YAML: an eighth of the glass, 57,600
bytes. Read over the screen's own API with its page turned from Home Assistant every three seconds.

| | A quarter, as shipped | An eighth |
|---|---|---|
| Free inside the chip | 33 to 38 KB | 92 to 95 KB |
| Lowest since boot | 22.6 KB | 82.7 KB |
| Largest free block | 20 to 26 KB | 47 KB |
| Room the screen reports | 4.9 to 12.7 KB | 60.7 to 69.6 KB |
| The layout's share of it | 104 to 270 % | 19 to 22 % |
| Live camera tile | refused, stills | streams, live 1.6 s after it started |
| Loops ESPHome called long | none in 32 turns | none in 12 turns |

The screen was put back to a quarter afterwards: nothing changed in the board file.

**Not measured:** how a page turn, a dragged slider or an opening card looks when LVGL draws the glass in eight strips
instead of four. The firmware logs no frame time, and nobody watched the glass during the run. The run with an eighth
also lost its link after 12 of its 32 turns, when the computer that read it left the network.

## Ruled out

- The tiles: 13 KB of them, and a screen with 8 tiles reads the same.
- Plugins: a screen with none has 37 KB free.
- ESPHome 2026.11.1 and the firmware of this week: screens on 0.58.0 to 0.64.0 with ESPHome 2026.9.0 read the same.

## The pill, solved (2026-11-29)

A pill at 200 % on a screen that runs well does not fit what happens, and a board that works is not changed for a
number. So the buffer stayed and the pill changed (candidate 2 below): the room is what is free at rest, plus what the
tiles take, less a reserve of 10 KB where it was 40 KB (docs/TILE_MEMORY.md, "What the room is measured from";
`tile_memory::RESERVE`). The first screen below, with 13.2 KB of tiles and 33 to 38 KB free at rest, reads 32 to 36 %.

That is the day's second answer. The first, which was on dev for some hours, measured the room from the screen's worst
moment: the lowest the memory inside the chip has been since the screen started, with what the tiles took then,
against a floor of 8 KB. Its readings follow, because they are what took it out again.

### The first answer: the lowest since the start

The first screen on that firmware (ESPHome 2026.11.1), same layout of 13.2 KB, read over its own API through one
night:

| When | Lowest since its start | The layout's share |
|---|---|---|
| Three minutes after a start | 29.2 KB | 38 % |
| After its nine pages were turned and all 24 cards opened, the camera's among them | 23.3 KB | 47 % |
| A quarter of an hour after that, by a step that was not found again (below) | 12.0 KB | 78 % |
| After a fresh start, with one test program reading its log beside Home Assistant | 18.4 KB | 56 % |
| With three test programs on its API at once | 5.9 KB | 121 % |
| By the old rule, any of these moments | | 104 to 270 %, "Too full" |

Its health line says what the room is made of: `free_8bit=35084 lowest=23316 tiles_then=13204 room=20136` (that room
was still counted against the low water, see below). No restart in those nine pages and 24 cards, and the pill in the
editor's head said Online, all saved.

**Why a floor and not the low water.** The first version measured against the low water of 16 KB, the line where a
screen starts to spare memory. With the low at 23.3 KB that read 66 %. Then the same screen went to 12.0 KB, under the
low water, and read 150 %, with nothing to see on it and its `short` flag never set: a screen passes the low water and
comes back. So the line became the floor, where a screen would stop working, and the same low reads 78 %.

**What takes it low is who talks to it, not what is on it.** After a fresh start, one step between two health lines,
with one test program on its API to read them (its low stood at 18.4 KB by then):

| Step | Lowest after it |
|---|---|
| Nothing for five minutes, the app restarted meanwhile | 18,448, no lower |
| All nine pages turned | 18,384, 64 bytes lower |
| The camera's card open for 20 s | no lower |
| The media player's card | no lower |
| The vacuum's card, with its map | no lower |
| The to-do list's card | no lower |
| A second test program connects, lists the entities and reads the states for 20 s | no lower |
| Two more do that at once | 5,856, which is 12.5 KB lower |

Three more clients at once left it 5.9 KB, without a restart: connections cost this board what its pages and cards do
not. The 12.0 KB of the first reading has no step to its name yet. In the fourteen minutes it fell in, the card sweep
ended, one test program connected to switch Debug mode off, another to read the sensors (one at a time, which did
nothing in the table above), and the editor was opened on the screen's page. Still to try: Debug mode switched while a
client listens, and the editor's page opened, each between two health lines. What rested free also went from 36.4 to
31.7 KB over those forty minutes of cards being opened; whether that comes back was not watched.

### Why it was taken out: the start decides it

The same board was then flashed and restarted with a table in its firmware that kept the free memory and its lowest
since the start, a sample a second for two minutes and one every five seconds after:

| Start | Free as it starts | Lowest | When | At rest, tiles in place | What the pill said |
|---|---|---|---|---|---|
| The start before the table, twenty minutes earlier | | 29.6 KB | | 38.7 KB | 37 % |
| After the flash | 52.3 KB | 24.9 KB | second 7, a second before the tiles stood | 38.3 KB | 79 % |
| After a plain restart | 52.4 KB | 27.5 KB | in steps to second 118 | 38.4 KB | |

The same tiles, the same firmware, and 37 % against 79 %. The low falls while the layout arrives: in one start a
second before the tiles count, so it is taken as a low with no tiles on the screen, and in another after. The start
takes this board from 52 KB to 25 KB for a moment whatever its tiles are. So the lowest since a start says how the
start went.

With the tiles in place the same boot showed what a layout's own moments cost:

| Step, with 35.3 KB free at rest | Lowest after it |
|---|---|
| A new layout landed, twice (its first tile's name changed and changed back) | 24,944, no lower than the start left it: at most 10.4 KB under rest |
| A test program connected to its API beside Home Assistant and the app, with its log at debug level | 18,304: 17 KB under rest |
| All nine pages turned and all 24 cards opened by that program | no lower |

The other boards, each flashed and then restarted, were steady: a CYD went to 74.4 KB in both starts (82.2 KB at rest
with 16.8 KB of tiles), a Guition 10.1 inch to 274.2 KB in both (280.2 KB at rest), a reTerminal D1001 to 257.1 and
260.6 KB (277.1 KB at rest), where the low was still falling four minutes after the start.

So the reserve is a fixed one again, 10 KB: the room no longer moves with the luck of a start. It covers a new layout
with the tiles in place and not a log reader's 17 KB, which is a choice (docs/TILE_MEMORY.md says what it costs: from
about 85 % of its room this board rests under the low water).

What stays open is the board, not the pill: a live camera tile still gets no stream there (the same log line as above,
on the new firmware), and every API client beside Home Assistant costs it kilobytes it does not have. An ESPHome log
window, a troubleshooting report's 45 seconds of log and a second Home Assistant are such clients. The 12.0 KB of the
first night has no step to its name yet; a log reader that connects is now the nearest thing seen to it.

## Candidates

1. **An eighth for the boards with this glass** (`guition-4848s040.yaml`, `waveshare-esp32s3-4b.yaml`,
   `waveshare-esp32s3-4v4.yaml`), as the 800 x 480 boards have (96 KB there). It gives 57.6 KB back to every such
   screen. Open: how drawing looks, which only eyes on the glass decide, and the two Waveshare boards have no unit on
   the bench.
2. **Leave the buffer and change what the pill says.** Done 2026-11-29, above: a reserve of 10 KB.
3. Both.

The other boards whose quarter lands inside the chip are smaller (the JC3248W535 and the WT32-SC01 Plus, 76.8 KB each);
no reading of theirs was looked at.

## The deciding experiment

For the buffer, which is what is left: someone looks at a 4-inch Guition with an eighth beside what they know of it
with a quarter: page turns, a slider dragged, the Dock pulled up, a card opened, a camera tile live. No difference seen
means an eighth for these boards; a difference means the quarter stays and a live camera tile stays a row of stills
there.

## Pointers

`packages/boards/guition-4848s040.yaml` (`LVGL_BUFFER_SIZE`), ESPHome's `components/lvgl/lvgl_esphome.cpp`
(`lv_alloc_draw_buf`) and `__init__.py` (the rounding of the share), `components/smart_display/tile_memory.h`
(`room`, `RESERVE`, `LOW_WATER`), `live_view.cpp` (`INTERNAL_FLOOR_BYTES`), docs/ADDING_A_BOARD.md (the paragraph on
`LVGL_BUFFER_SIZE`), docs/TILE_MEMORY.md, `web/src/model/memory.ts` (`memoryUse`).
