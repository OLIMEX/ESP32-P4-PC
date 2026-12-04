# A glass of e-paper

A panel of e-paper is a glass that prints. It has a few inks instead of sixty thousand colours, it takes a part of a
second to several seconds to change, and it keeps its picture without a light and without power. The firmware treats
it as one more kind of panel: the pages, the tiles, the cards, the settings and the plugins are the same code as on a
lit glass, and what differs is written in the few places this page names. The first board with such a glass is the
Seeed reTerminal Sticky (docs/RETERMINAL_STICKY.md); the Seeed reTerminal E1001 (docs/RETERMINAL_E1001.md) is the
second, with a glass that takes no finger.

## Why a layer

LVGL draws as if every frame were free. On a lit glass that is true: a pressed card darkens for a moment, a slider
follows the finger, a spinner turns, and sixty frames a second hide every step on the way. On paper each of those is a
refresh the eye sees, the panel is busy for as long as it lasts, and a partial refresh leaves a faint trace of what
stood there. ESPHome's own e-paper driver also cuts every colour to the nearest ink, so a pale tint and a word at
40 % simply vanish.

So paper gets a layer of its own between LVGL and the driver, which turns colours into inks and decides when the panel
refreshes, and three small rules above it: the theme names tones instead of colours, LVGL's own widgets take a form
that needs no motion, and the standby is rest instead of dark. Nothing that makes a tile or a card asks which glass it
is on: docs/GLASS_KINDS.md is the map of where a glass that is lit and a glass of ink part, the parts a card asks
for instead, and the tests that hold it.

## The three seams

Paper uses seams the firmware already had (docs/ARCHITECTURE.md), and adds no fourth.

- **The kind of glass.** `glass_kind.h` reads the panel's inks from the paper glass and names what follows, each for
  the part that depends on it: `ink` (the theme), `still` (motion), `keeps` (standby), `lit` (the settings), `greys`
  (the theme's two tones between, and the word the screen says to the app). No other file asks which glass this is
  (`tests/test_glass_kinds.py`), and in a build without a paper glass every answer is a constant, so a lit board
  carries none of the ink. The inks are a fact of the moment: a panel whose greys are a setting
  changes them while it runs ("Four greys"), and everything above reads them when it draws.

- **The glass, per panel kind.** `components/paper_glass/` is a display platform, `paper_glass`: the display LVGL draws
  on (`my_display`), wrapped around a display of ESPHome's `epaper_spi`, which stays ESPHome's own, untouched: its
  models, its partial refresh, its busy pin. A build whose display is that platform gets the software picture engine on
  any chip, no direct glass and no streams (`engine_build.py`, `picture_engine(..., paper=True)`;
  `tests/test_live_view.py`).
- **The capability record.** `hw::caps()` carries `inks` (0 on a glass that is lit and shows colours, 2 for black and
  white, 4 for four greys) and `still`, for the app and the plugins. A glass of ink has no `motion`, whatever else
  the build has. The hello to the app carries the `inks` of that moment (`hw.cpp`; `tests/test_hw.cpp`).
- **Theme, motion and standby.** `theme.h` has an ink table beside its colour table, and every part a card is made
  of has a form for each glass (`theme_parts.h`, with `theme_lit.h` and `theme_ink.h`). `screen_motion.h`, which
  does the plain thing on a glass without motion as it does on a CYD, also holds the other end of its rule: on a
  still glass nothing moves (`still()`, `start()`). And `screen_standby.h` knows a glass that keeps its picture.

```
  ┌──────────────────────────────────────────────────────────────┐
  │ the binder, the cards, the settings, plugins: as on any glass │
  │   theme.h, theme_ink.h: tones of ink, every part in ink       │
  │   still_glass_lvgl.h: a slider is a level, nothing runs       │
  ├──────────────────────────────────────────────────────────────┤
  │ LVGL: draws while the panel is free, turns picture and touch  │
  │                          │  a flush of RGB565                 │
  │                          ▼                                    │
  │ paper glass (components/paper_glass, the display my_display)  │
  │   paper_ink.h: every pixel to an ink, by its place            │
  │   paper_print.h: when the panel refreshes, a part or whole    │
  │                          │  pixels that are inks, update()    │
  │                          ▼                                    │
  │ ESPHome's epaper_spi (the display paper_panel): the model,    │
  │   the partial refresh, the busy pin                           │
  │                          │  SPI                               │
  │                          ▼                                    │
  │ the panel                                                     │
  └──────────────────────────────────────────────────────────────┘
```

To LVGL the paper glass is an ordinary display that is busy while its panel refreshes: ESPHome's
`update_when_display_idle` holds LVGL's drawing for exactly that long and calls the glass after every round of
drawing. To the driver the paper glass is the only one that draws on it and the only one that updates it. The panel is
never turned: LVGL turns what it draws and what a finger touches together, as on every other board, so there is one
way of turning for every glass.

The firmware around the glass reaches it through `paper.h` (this screen's inks and its one printer) and never through
the component, and only `components/smart_display/glass_kind.h` includes that file. It gives the shared code the
moments it says to its glass (`glass_moment`: a finger, a key, news, rest, a layout on its way, a change of the
whole look) as calls that reach the printer on a glass of ink and are empty on every other, so the binder, the
standby and `packages/core.yaml` say that a finger lifted or a key was pressed without asking which glass they are on.

## Ink

`paper_ink.h` is what a pixel LVGL drew becomes on the panel. It is free of LVGL and ESPHome, the paper glass runs it
at every flush, and `tests/test_paper_ink.cpp` walks it.

- **An ink stays an ink.** A colour near enough one of the panel's inks prints as that ink alone (`NEAR`: 20 of the
  255 steps between two inks). RGB565 and LVGL's mixing lose a few steps, and a page that is white but for one dot in
  sixteen reads as dirt.
- **An area between two inks is a raster.** A see-through layer, a tint, a picture: everything else between two inks
  prints as a fixed pattern of the two, so a grey is its share of dots and nothing the UI draws vanishes. Measured on
  a reTerminal Sticky (2026-11-27): greys of 25, 50 and 75 % and a word at 40 % read as rasters where the driver's own
  cut at half brightness left white, white, black and no word.
- **The raster is ordered and hangs on the pixel's place.** It is a 4 x 4 Bayer matrix read at the pixel's own x and y
  on the glass, never at what was drawn around it or before it. A part LVGL draws again prints the same dots it printed
  last time, so a partial refresh, which moves only the pixels that changed, has nothing to move in a raster that
  stayed. An error-diffusing dither spreads each pixel's rest over its neighbours: its dots would shift with every
  redraw and the area would shimmer at each partial refresh.
- **An edge is cut.** The soft pixels LVGL draws along a rounded corner, a slanted line or a letter are a step between
  the ink on one side and the ink on the other, not an area. Rastered they frayed into loose dots on the Sticky's
  glass (the corners of a card, 2026-11-27). So a pixel with one neighbour clearly darker and one clearly lighter (40
  steps or more, `EDGE`) prints as the nearer ink, and only a pixel in an even stretch of its own tone gets the
  raster. A word at 40 % over white is no edge: its pixels have white beside them and nothing darker.
- **The driver reads the same ink.** The lightness is Rec. 601 luma, the weights ESPHome's e-paper drivers cut on, and
  what the step writes is the middle of the band the driver reads as that ink: black and white for two inks, and for
  four the middles of ESPHome's four bands (under 32, 32 to 95, 96 to 159, 160 and up).

The paper glass makes the ink a band of sixteen rows at a time, so a flush of any shape reaches the driver in pieces
and the band costs a few tens of KB whatever the panel (25.6 KB on 800 x 480).

Every pixel LVGL draws passes through this step, a whole glass at a turn of a page, so it is written for speed: a row
is walked with one pointer, a luma that is an ink is read from a table (`PLAIN2`, `PLAIN4`) and only a pixel between
two inks looks around itself, and `paper_glass.cpp` is built for speed where the rest of a firmware is built for size.
The glass logs what a page's worth of pixels took, as ink and into the driver. On a reTerminal Sticky (384 000 pixels,
2026-11-27) the first version took 280 ms as ink and 100 ms into the driver's buffer of each turn; this one takes
93 ms as ink.

### Pictures

A camera's still, a cover and a map reach a paper screen the way they reach every screen without a picture engine, as
a picture of exactly the size they are drawn at. For a glass of ink the app makes that picture in the screen's inks
before it sends it (`picture_paint.inked`, `core.inks_of`; `tests/test_picture_paint.py`): its tones are spread from
black to white, and then every pixel becomes one of the inks, with what it lost handed on to its neighbours
(Floyd-Steinberg). A photo keeps its shades as grain that way. The screen's own raster is made for a tint under a
word and would lay its pattern over a face, and the app is where the whole picture is known. The screen prints an ink
as that ink, so what the app made is what stands on the glass, and whatever LVGL draws over a picture (a name on a
shade) still goes through the ink step.

### The theme's ink table

On paper a role of `theme.h` is no shade of grey or blue but one of four tones (`theme::Ink`): `PAPER`, `INK`, and two
between them, `SOFT` (the lighter) and `FIRM` (the darker), which a panel of two inks prints as a raster and one of
four as a grey. Dark mode trades paper and ink, as it trades white and graphite on a lit glass. The theme reads the
kind of glass itself (`theme::inked()`, from `glass_kind.h`), which is known before the first paint: on a glass of
ink `theme::hex()` answers in tones, and every part of `theme_parts.h` comes from the ink stylesheet (`theme_ink.h`,
docs/GLASS_KINDS.md). A role takes the tone the table `INKS` names for it, and a role the table does not name takes the tone
nearest its colour, where near white is clean paper and near black is ink.

What the table says, and why:

- **Only ink is a line.** What sets a card or a key off from the page is a pale line on a lit glass; on paper it is
  ink (`LINE`, `RAISED_LINE`).
- **The page is a light ground, and a card is paper on it.** As on a lit glass, the page (`PAGE`, `PAGE_SOFT`,
  `PAGE_PRESSED`) is one tone a little darker than a card, everywhere: under the top bar, the tiles and the page
  bar. What the ground is depends on the inks the glass prints with at that moment:
  - **In two inks it is the speck** (`Ink::SPECK`): two dots of ink in sixteen, which the ink step prints as a fixed
    raster that hangs on each pixel's place, so a partial refresh has nothing to move in it. In the dark look it is
    two dots of paper in sixteen of ink. A card on it is paper with its line of ink, so a tile stands out twice.
    Two dots and not one: both were rendered on the reTerminal Sticky's look book (2026-11-29) and judged there,
    not on glass. One dot in sixteen is a square grid of loose dots four pixels apart, which read as single dots
    and not as a tone, the more so at the 124 dpi of the larger panel, and no neutral grey can ask for it: the band
    of lumas that prints one dot is two steps wide, and RGB565 has no grey in it. Two dots lie in a diagonal
    pattern less than three pixels apart, the pattern of a printed halftone, which the eye takes for a tone sooner.
  - **In four greys it is the light grey, even** (`Ink::SOFT`, `theme::greys()`): the grey next to the paper, with
    no raster in it. On a panel that grey is light, about four fifths of the paper's white (a reTerminal Sticky,
    2026-11-30), so a card of paper stands off it and a word of ink reads on it. The page was a raster at first,
    one pixel of that grey in four of paper: on a panel that could not be told from the paper. A card's line
    (`theme::outline`) is the same light grey, an even hairline one pixel wide: on the page it is one with the
    ground, and the card's paper against the grey is its shape; on a section's panel of paper it is what makes a
    card of paper a shape. The area under a graph's line or the sun's arc is the light grey, even (`theme::area`),
    where a share of the line's colour printed as dots.

  Keys keep their paper and their rim of ink wherever they stand. A word on the page (the top bar's title, a tile
  with no card, a starting screen) stands on the ground. In two inks that ground is a raster, the one raster the
  ink audit lets a word of ink stand on (docs/GLASS_KINDS.md, "The audit"); in four greys it is an ink, and no
  raster at all. `tools/render/run.py <variant> --only pager` draws a page of cards and a page with two sections
  in both looks, and with `--greys` in four greys.
  The speck is drawn and checked on the host render and **not yet judged on a real panel**: how it reads at a
  panel's dot size beside its paper, whether the dots around a letter of ink trouble its edges on glass, and what
  a partial refresh leaves in a page of it are open.
- **Words and glyphs are ink**, whatever grey ranks them on a lit glass: a raster through a letter breaks it.
- **The accent is ink, and what stands on it is paper**: a chosen segment, a toggle that is on, a key that acts.
- **What carries a glyph, a word or a knob is paper with a rim of ink**, never a raster. A glyph on a ground of raster
  fell away into it on the Sticky's glass (the - and + of a thermostat, a power key, 2026-11-27). Such a ground would
  be no shape on a page of paper, so it takes a line of ink around it, two pixels (`PAPER_RIM`). `theme::rimmed()`
  lists them: a key, a track, an empty toggle, a knob, the mark of a chosen row. `theme::ground()` sets a ground's
  colour and its rim together, `theme::rim()` puts the rim on or takes it off, and a paint whose ground is rimmed
  takes the rim with it unless it names a line of its own.
- **A key shows where a finger taps it.** A key is a shade away from its card on a lit glass and the card's own paper
  here, so every key has its rim, or is one of the keys a rimmed shape is made of: the two keys of a stepper in its
  pill, a half of a switch between two views, a row of a list in its card, a mode on its rail. A thermostat tile's
  minus and plus beside its big number each have a ring, its mode bar is a rimmed rail with the mode in use as a
  pill of ink, the round keys at the top of a card are rings, a robot's room keys and routines are rimmed tiles, an
  alert's quieter key is a rimmed pill, and the alarm keypad's dark OK key on the red ground has a rim of paper. A
  maker that sets a key's ground by its colour alone leaves a glyph standing loose: the ink audit names such a key
  and fails the picture (docs/GLASS_KINDS.md, "The audit").
- **`SOFT` is for lines and arcs with nothing on them** (a grid, an empty history, the track of an arc, the area
  under a graph's line) and the pale share of a state's colour where nothing stands on it (`theme::tint`). **`FIRM`
  is for what is not there**: a tick, a field of a picture. Never a glyph or a word: a tile that cannot be reached
  shows its glyph in ink without its ring, beside the word that says so.
- **The pale ground under a glyph or under words is paper** (`theme::field`): a module's own disc, a badge, a
  calendar's event. On a lit glass it is the tint; on paper the glyph stands alone, or in a rim where its maker
  gives the ground one. `theme::key_on`, the shade of a key on a card of any colour, is the card's own paper there
  too, and the key gets its rim (`style_panel`).
- **A switch that is off is a rimmed pill with a knob of ink** (`theme::toggle`): a pill of paper with a knob of paper
  was no switch at all.
- **Colour carries no state; a shape does.** A state's colour is ink for any state and the tone of what is not there
  for "off" (`theme::state`). A tile that is on is a disc of ink with its glyph left open in it; a tile that is off
  is its glyph in ink inside a ring (`theme::disc`, `theme::on_disc`, and the rim in `render_slot`). The same pair
  says it wherever a disc carries a state: a key tile, the alarm's and the lock's big disc (armed and locked are the
  disc of ink), the thermostat's mode in use, a round key that is on (`KEY_ON`, `KEY_ON_ICON`). A chosen segment of
  a row, a chosen name and the alarm's chosen mode are ink with their words left open; what is not chosen is its
  word alone, and the row has the rim.
- **The page on the glass is a pill among dots.** A pager's dots are all ink, and the dot of the page on the glass is
  three dots wide (`theme::pager_dot`, `theme::pager_span`): the page bar's row and the vacuum card's pager stay
  centred with it. A pale dot would be three pixels of raster, and a ring for the other pages said nothing: a dot is
  6 px on a panel of 124 dpi, so a rim of 2 px leaves a hole of 2 px and the ring reads as the disc beside it. The
  Dock's dots were a short bar for the view on the glass on every glass, and stay so. `tools/render/run.py <variant>
  --only pager` draws the page bar with two, five and eight pages in both looks.
- **A card of a colour of its own is a card.** A pastel would be a raster under every word on it
  (`theme::surface`, `theme::outline`).
- **A press has no shade** (`theme::pressed`): nothing prints under a finger, and a shade drawn for nobody would only
  be a second refresh.
- **Nothing is faded.** A part at half its strength is a raster through its words. The pass holds it for every
  widget (`still_glass_lvgl.h`): a part at part strength keeps its ink whole, switched off or not, and words at less
  than their whole strength are whole. A card's keys are switched off for the moment a command is on its way; taken
  away instead, they would go and come back at every tap, two prints, where whole in both states they are none.
  What must not look as if it works is taken away by its maker: a page key that leads nowhere, a stepper's key at
  its end on the settings page, whose row keeps its ink when its switch is off.
- **A drawing in lines** (the robot seen from above, a battery's outline) has a body of paper and lines of ink, and
  what a state's colour marks on it (the robot's light bar, the dot before its state) is ink in every state: the
  word says which.
- **A picture is no ground for words.** An album's cover, dimmed and in two inks, leaves the name on it hard to read:
  a favourite and a cover tile are ordinary tiles on paper, the glyph in its disc and the words beside it
  (`render_favorite_card`, `tile_picture_place`).
- **A scene's own colours** (the calendar's, the to-do list's and the keyboard's share one painter,
  `calendar_paint.h`): a calendar's colour is ink where it marks and paper where it carries words, a colour its giver
  already made paper stays paper and gets a rim (the keyboard's special keys, a list's disc), and every line is ink.

`tests/test_theme.cpp` holds each of these in both looks.

A panel of coloured inks would join in the same two places, with nothing above them changing. In `paper_ink.h` it is
a palette: the nearest ink first, then the same raster between the two nearest. In the theme it is more tones with a
name for what each is for (an accent, a warning), because the roles already say what a colour means and not what it
looks like.

## Printing

`paper_print.h` decides when the panel refreshes and whether it refreshes only what changed or all of itself. It
knows no LVGL, no driver and no clock of its own: the paper glass tells it what happened with the time it happened at
(a round of drawing and how much of the glass it changed, a finger, a refresh that ended) and does what it is told.
Every rule has its case in `tests/test_paper_print.cpp`.

What it was measured against: on a reTerminal Sticky (an SSD1677, 800 x 480) with ESPHome 2026.11.0 a whole refresh
takes 1.8 to 2.0 s and a partial one 0.70 s.

| Rule | Its number in `Rules` |
|---|---|
| A change waits a short quiet for more of them | `quiet_ms`, 350 ms |
| and never longer than a most from the first of them | `most_ms`, 1.5 s |
| What comes by itself prints no sooner than this after the last print ended | `stream_ms`, 5 s |
| What is drawn soon after a finger lifted or a key was pressed is its answer | `finger_ms`, within 1.2 s |
| An answer prints once the drawing has stood still | `finger_quiet_ms`, 80 ms |
| and never later than a most after the finger | `finger_most_ms`, 400 ms |
| A finger that stays down is shown where it is | `down_most_ms`, after 1.5 s |
| A hold lets go by itself | `hold_most_ms`, after 10 s |
| Past this the next print is whole, rest or no rest | `must_area`, thirty glasses |
| An answer that drew this much of the glass in one round is printed whole | `view_area`, nine tenths |
| A panel without a partial refresh gathers longer | `poster()`: a quiet of 3 s, a most of 15 s |
| A glass that prints on the minute keeps what comes by itself for the turn of the minute | `minutely`, `on_the_minute()`; the turn's print waits at most `minute_settle_ms`, 1.5 s, for the clock |
| A glass may take other rules while it runs | `Printer::take()`: what waited is forgotten, the next print is whole |

- **A burst is one print.** Four values from Home Assistant within a second, a card's parts, a page's tiles: each
  restarts the quiet, and one refresh shows all of them. A stream that never leaves a quiet prints at the most.
- **A stream takes its turn.** What comes by itself and keeps coming, a meter's watts or a clock, prints no sooner
  than a few seconds after the last print ended: a value every second would be a refresh every second, on a glass
  that wears a little with each. A finger's answer does not wait for that turn, nor does news the screen was told
  to show (`glass_moment::news`: an alert, a ring at the door, a call, a page Home Assistant asked for), nor a whole
  refresh that was asked for.
- **Nothing prints under a finger.** What LVGL draws while a finger lies on the glass is the look of a press, which is
  gone again when it lifts. A refresh takes longer than a tap, so printing it would show the press after the fact and
  make every tap two refreshes. A finger that stays (a hold, a drag) is shown after a most of its own.
- **A finger's answer does not wait for the quiet of a burst.** It prints as soon as the drawing has stood still for a
  few frames, so a short fade ends before its print and never is one. Home Assistant's confirmation a moment after the
  tap is still the finger's. A key's press counts as a finger that lifted.
- **Nothing prints while the panel refreshes.** What is drawn meanwhile waits and prints once the panel is free.
- **Something that is only whole at its end prints once.** While a hold is on (a layout on its way, a page being
  built) nothing prints; a hold that never ends lets go by itself.
- **The first print after a start is a whole one.** The panel still shows what it showed before the restart, which no
  partial refresh can take off cleanly.
- **Traces are tidied where it bothers nobody.** A partial refresh leaves a trace of what stood there, and a whole
  refresh takes the traces off. But a whole refresh flashes the whole panel black and white, which draws the eye from
  across a room: every few minutes, as the first rule had it on a page with a camera, was far too often for the owner
  of the first paper screen (2026-11-27), and so was a whole refresh on any clock. So the glass refreshes whole by
  itself at one moment only: as the screen comes to rest, its standby, when nobody has touched it for the whole
  standby time. Beyond that a whole refresh comes only with something that takes the whole glass anyway (a start, a
  new layout, a change of look, the screensaver as it comes, and what the next rule names), and only when the count
  of traces runs far past enough does a print that changes the glass become the whole one. The screensaver asks
  once, as it comes: the standby says every minute it lasts that its screensaver is to show, and a whole refresh
  with each of those flashed a resting screen once a minute (a reTerminal Sticky under its clock, 2026-11-30).
- **What replaces the whole glass prints whole.** On a large panel a page printed as a part still shows the page
  before it: a weather page stood half visible in the energy page that followed it on a 7.5-inch panel (2026-11-28).
  The eye is on the glass at that moment anyway, so the flash costs nothing there. A turn of the page asks for it,
  whoever turned it (a finger, a key, Home Assistant, Back to page 1 by itself), and so does a card that opens or
  closes. Everything else that takes the whole glass under a finger, a key or news needs no call of its own: the
  printer makes an answer whole when one round of its drawing covered the glass (`view_area`), which is a page of
  settings, a colour card, an alert that comes or goes, the Dock. Once for each finger: a card that builds itself
  again when its data arrives a moment later prints as a part. By its size alone nothing is whole, since a picture
  that fills the glass and comes again by itself is a stream, and a flash every time it comes is what the rule above
  is there to prevent.
- **An answer keeps its place while the panel is busy.** A whole refresh takes two seconds. What a finger asked for
  meanwhile (a tile tapped right after a page turned) is drawn at once and prints the moment the panel is free; it
  does not wait for a stream's turn.
- **A panel that cannot refresh a part** prints every time whole, after a longer quiet.
- **A round that drew nothing prints nothing.** LVGL ends every round of drawing with a call to the glass, also a
  round whose changes were hidden or lay under something that covers them. The paper glass tells the printer only
  of a round that drew pixels (`PaperGlass::update`): told of the empty ones, it printed an unchanged glass four or
  five times a minute on a screen at rest (a reTerminal Sticky, 2026-11-30).
- **A glass that prints on the minute changes with the clock.** Where every print is a whole one of seconds (a panel
  in four greys whose waveform of greys has no partial form and whose driver makes no greys in a part, the
  reTerminal E1001), a print for every value from Home Assistant would flash the panel all day. So `minutely` keeps what comes by itself for the turn of the clock's minute: once the
  minute turned (`glass_moment::minute`, from the time's `on_time` at second 0 in `packages/core.yaml`) and what the
  turn draws, the clock first of all, stood still for a few frames, one whole print shows everything that changed
  in the minute. A turn with nothing to show prints nothing. A key's answer, news and a whole refresh that was
  asked for do not wait for it, nor does the first print after a start. Before a turn was heard, or when none came
  for a minute and two seconds (no clock), it prints as a poster does.
- **A glass may change its rules while it runs.** A panel that prints black and white and, when its owner asks,
  four greys prints by the rules of the one chosen ("Four greys"): the board's own without greys, and with them
  the rules the panel states for its greys (`paper::Panel::grey_rules`). Those are the rules of a glass that prints
  on the minute where every print in greys is whole, and the rules of a panel with a partial refresh where the
  driver keeps greys in a part. At the change (`paper::greys`, `Printer::take`) what waited to be printed is
  forgotten, since it was drawn in the other inks and the theme draws the whole glass again, and the first print
  by the new rules is a whole one.

How the firmware tells it: the board's touch listener says when a finger lands and lifts and a page key says it was
pressed (`glass_moment::finger`, `glass_moment::key`, in `packages/core.yaml` and `features/page-keys.yaml`), and the
paper glass says after every round of LVGL's drawing that drew something how many per mille of the glass it changed.
The standby says
whether the screen is at rest (`glass_moment::rest`, once a second from `packages/core.yaml`). `glass_moment::hold`
is on while a layout's pages are being built (`prepare_start` to `prepare_done` in `runtime_tiles.h`), so the first
page is one print, and `glass_moment::whole` asks for a whole refresh where something else takes the whole glass or
it stays long: that first page, a turn of the page (`show_page`), a card that opens or closes (`show_detail`,
`hide_detail`), a change of look (`restyle`), and the screensaver a glass shows while it rests, once, as it comes
(`glass.saver` in `packages/core.yaml`).
`glass_moment::minute` says the clock's minute turned, for a glass that prints on the minute, and
`glass_moment::greys` that the owner turned the board's setting Greys on or off.

### In the log

The paper glass writes what it does to the screen's log, under the tag `paper_glass`, and that log is the first
place to look when a paper screen prints more often than its page changes:

- `Drawn: 1200 pixels from 40,16 to 119,45`: what one round of LVGL drew, and the box it lies in. A round that
  drew nothing has no line. The same small box every few seconds is something that draws for nobody.
- `Print: a part (12 parts and 3 wholes before it)` or `Print: whole (...)`: one line for each print, with the
  count of both kinds since the start.
- `384000 pixels: 93 ms as ink, 100 ms into the driver`: the cost of a round that drew half the glass or more.
- `Greys laid over the part in 400 ms`, under the tag `epaper_spi.grey_parts`: the second step of a partial
  refresh in greys, where the driver has one ("Four greys").

The numbers in these lines are examples of their form, not measurements.

## A still glass

A change on paper is a print that takes a part of a second. So nothing there can follow a finger, and nothing runs
by itself: no hand that steps each second, no bar that creeps, no ring that turns, no dot that travels. The kind of
glass says which glass that is (`glass_kind::still()`), `screen_motion::still()` is the one place the firmware asks it,
and three files hold what follows from it.

### The pass: LVGL's own widgets

`still_glass_lvgl.h` is one pass over the objects on the glass (the page, the top layer and the system layer), before
each round of drawing. It gives every widget of a kind its still form wherever it was made: a tile, a card, the
settings, a plugin's card. A widget that is hidden is dressed when it shows.

- **A slider is a level** (next section). It stays the `lv_slider` it was, with its range, its value and every
  listener it had; only what it draws and what a finger's place means are replaced.
- **A spinner stands still**, where one was made at all: the firmware's own (`spinner_create`) makes none on a still
  glass, since a spinner says "busy" by turning and one that stands is a grey ring. The words beside it say what the
  screen waits for.
- **A label that would roll its words is cut with dots.**
- **A dark ground that lets what is under it through is solid black** (an alert's scrim, a key over a picture): mixed
  with what lies under it, it is a grey, and a grey is a raster in which a word or a glyph is lost. It applies to a
  ground at least 4 mm each way, at 30 % or more, in its state at rest. A pale wash and anything as small as a dot
  keep their raster: the first is how a tile says it waits. What a module draws itself follows the same rule in its
  own paint (`calendar_paint.h`).
- **A list that is let go stops where the finger left it.** Gliding on and springing back would be a row of prints,
  so the pass takes both off anything that scrolls.

`still_glass::watch()` starts the pass once at boot on a glass of ink (`packages/core.yaml`). On every other screen it
is an empty call: a lit glass keeps the slider it had, and a build without a paper glass does not carry the rest of
the file.

### What moves

An animation is started with `screen_motion::start()` in place of LVGL's own call. On a glass that is lit it is LVGL's
own. On a still glass it does not run:

- one that would run for ever (a heartbeat, a ring that turns) is left standing as it was made;
- one that would end stands at its end at once, with its last call made, so whatever the end hides or opens still
  happens;
- one that goes there and back rests where it began.

An animation that keeps time for something, such as a key held long enough, is not motion and is started with LVGL's
own call. Whatever else draws again by itself, once a frame or once a second, asks `screen_motion::still()` and leaves
it: a clock's second hand, the dots that travel on the energy card, the stripe of a cover on its way, a screensaver's
photo that moves and the drift of its clock face, the glow at the edge of a page, the bars of a doorbell's Talk, and
the fade of a card after a press, which is its own colour again at once.

### What counts time

`still_glass.h` holds the sums, free of LVGL, with `tests/test_still_glass.cpp`. What counts time counts it in steps a
print can keep up with, and says a time that is true at the moment it is printed.

- **A time that counts down** (`counted()`) shows whole minutes while more than one is left and steps of ten seconds
  inside the last. It is rounded up, so the glass never says less than there is, and it is exact at the moment it
  changes: "5:00" stands from 5:00 down to 4:01, "0:50" from fifty seconds to forty-one. A timer's tile and an alarm's
  delay are drawn when their step changes, not each second.
- **What a lit glass does each second, a still glass does each minute**: the bar of a track that plays, and the tick
  every plugin card gets.
- **A picture that is fetched again and again** (`picture_every()`), a camera's still, comes every ten seconds at most,
  where a lit glass takes one every few: each is a print of a part of the glass. A tile set to a slower pace in the
  editor keeps its own. A glass of ink streams nothing, so a camera tile set to Live shows stills at that pace. The
  one place that asks is `runtime_tiles::picture_pace`, which the camera's full view and a tile's own picture take
  their pace through (`tests/test_still_glass.cpp` holds the rule).
- **What a page tells again and again**, the network and the links on the settings page's This screen, is told every
  thirty seconds, where a lit glass tells it every two.

### The rule for whoever makes a control

Make it as on any screen. Never check the board, the chip or the kind of glass to draw something else
(`tests/test_glass_kinds.py` fails on it): a colour or a ground comes from a part of `theme_parts.h`. A widget of LVGL's
that needs a still form gets it in the pass, an animation goes through `screen_motion::start()`, something that draws
by itself asks `screen_motion::still()`, and a rule that needs no LVGL goes into a plain header beside it with a test,
as `level_bar.h` and `still_glass.h` do.

Because the glass answers a part of a second after a tap, a board may answer at once another way:
`features/buzzer.yaml` ticks a buzzer on a pin the moment a finger lands on something that takes it or a key is
pressed (`touch_feedback.h` says when), with a switch Tap sound in Home Assistant, on the screen's own settings page
and under Screen settings in the app (a board's own setting, docs/SETTINGS.md).

## A level

A refresh takes longer than a drag, so a knob that slides shows nothing while the finger moves and jumps when it
lifts. On a still glass a slider is a level: one shape that fills in steps up to the value, with a short mark where
each step ends, and where the control is thick enough for a finger, a key at each end. It is what e-readers and
watches do with a value on a slow glass: fixed steps, set by a tap, a key at each side for one step. It fills as the
slider of a lit glass fills, so the two read as one control. `level_bar.h` holds the rules, free of LVGL, with
`tests/test_level_bar.cpp`; `still_glass_lvgl.h` draws them and hears the finger.

The form was chosen from four drawn side by side at the glass's own pixels (2026-11-27): loose blocks between round
keys stood apart from each other, one capsule with blocks in it was heavier, and blocks that grow was busier. The
filled column is one calm shape, which is what a glass of ink is best at.

- **The steps of a range.** Ten, or one for each whole value of a range that spans twelve or fewer: a fan of four
  speeds is four steps, not ten of which six mean nothing.
- **The real ends.** A slider's range often reaches a little past its real ends, so that its least fill is still a
  stub to hold (-40 to 1000, or a blind's past both ends). A level has no stub, so it counts between the real ends,
  nothing and a hundred or a thousand (`real_end()`), and its steps are whole tenths: a tap on the fourth is 40 %.
- **Keys.** A control at least 5 mm thick, and long enough for two keys and its steps, has a key at each end: minus
  at the left and plus at the right of one lying down, minus at the bottom and plus at the top of one standing up. A
  key is as thick as the control, so keys and room stand in one line with the same corners, and a sixth of the
  control's length, never less than a finger needs or more than the control is thick. A thin control, the slider
  under a tile's name, is the room alone. A range that counts down lies the other way round, as LVGL draws it.
- **What a tap picks.** A place in the room picks its step. The first quarter of the first step, and anything before
  it, picks none, so a control without keys can still be set to nothing. A finger that drifted off an end still means
  that end.
- **A value and its steps.** A value fills the nearest count of steps, and never none for a value above the range's
  start: a lamp at 3 % is on and shows one step. A slider whose maker draws neither its fill nor its knob (a lamp
  that is off keeps its last level under parts that are not shown) is an empty level.
- **A key takes one step**, to the next whole step that way and never past an end. From between two steps (Home
  Assistant says 71 %) up goes to 80 and down to 70, not past it to 60. The last step down is nothing. A key steps
  from the value the finger found, however long it is held.
- **What listeners hear.** The level's own values, never one between two steps, and never the same one twice. A value
  the firmware sets, from Home Assistant, shows as it is.
- **No end at the glass's edge.** A slider on a lit glass takes a finger let go near the edge of the glass for its
  end, because a drag cannot reach it (`screen_input::edge_snap`). A level is not dragged and its end there is a
  key, so a still glass has no such band: with it, every tap on minus or plus was the lowest or the highest (seen on
  the Sticky, 2026-11-27).

Each tap is one refresh. The room and the keys are drawn in the card's own look, ink on the card's ground with the
theme's rim; the marks are paper on the ink and ink on the paper, and the keys' minus and plus are bars, so they need
no font.

## A colour by its name

A level is right for a value that is more or less of something. A light's colour and its white shade are not: on a lit
glass they are two spectrums with a knob, and a spectrum in ink is a grey band that says nothing. So on a still glass
the colour card's first two rows are keys with names, and the key of what the light has now stands filled
(`light_choices.h`, free of LVGL, with `tests/test_light_choices.cpp`; `light_controls.h` draws them). The brightness
under them stays a slider, which that glass draws as a level like every other.

- **The colours** are eight around the wheel: red, orange, yellow, green, cyan, blue, purple, pink. A key sends its
  hue at full saturation, and the hue a light has belongs to the name it is nearest to, around the wheel (350 degrees
  is red).
- **The white shades** are warm, neutral and cool, as lamps are sold (2700 K, 4000 K, 6000 K), each held to the light's
  own range. A light whose range holds fewer than three of them gets the ends and the middle of what it has. Until Home
  Assistant names the range the row waits, as its slider does.
- **How the keys stand.** As many beside each other as the row's width has room for at the widest name in the
  screen's language, and then as few rows as that takes, evenly filled. Each row of the card is as high as what it
  holds; what the glass lacks in height the keys give up, down to their words.
- **The names are screen texts** (`light.color_red` and on, `light.shade_warm` and on), in every language file.

A lamp of a group on the group's page still has the two sliders, drawn as levels: ten steps of a hue mean little
there, and that page is next.

## Standby is rest

A glass that keeps its picture without a light has no dark (`screen_standby.h`, `Glass::keeps`, bound to
`glass_kind::keeps()` in `packages/core.yaml`). Its standby is rest, and it is seen:

- **With a screensaver set** it shows that one.
  A clock face there is paper with everything on it in ink, or the other way round in its dark look
  (`module_clock_faces.cpp`, `ink()`; the digital clock in `saver_lvgl.h`): a pale face would be a raster over the
  whole glass, and a white hand with a pale rim next to nothing. Its hands are solid with a rim of the face's tone,
  it has no seconds hand, and it does not drift. A face with hands starts without its minute hand here: it shows its
  hour hand alone and is printed again every ten minutes, not every minute (`still_glass.h`, `CLOCK_STEP_MINUTES`
  and `clock_minute`). That is the face's own option, Minute hand in the editor, which is off to start with on a
  glass of ink and on everywhere else (docs/SCREENSAVER.md); the clock in numbers keeps its minutes. On Bauhaus the school's black is ink, its cream paper and its
  three colours the two tones between, fields with nothing on them; the clock on them is ink alone.
  A screensaver over a picture (a player's cover, a camera) has its words and its keys on a band of black across the
  foot of the glass, and the picture ends where the band begins (`saver_words`): the shade the app paints into a
  picture's foot is a raster there, and white words fell away into it. A volume key is the band's black in a ring.
  A screensaver prints as seldom as it changes (docs/SCREENSAVER.md, "How it works"): the whole refresh comes once,
  as it comes; its clock is drawn once for each minute, or each ten without the minute hand; and the page under a
  clock that covers the whole glass is not drawn, so a value from Home Assistant that changes a tile there is no
  print.
- **Without one** the page stays in a calm look (`Glass::calm`, `runtime_tiles::calm`): every tile shows what it
  tells and nothing a finger works (no panel, no slider, no keys), and the page bar is gone, with its room kept so
  no tile moves when the screen wakes. The top bar stays as it is: a page without it sat out of balance.
- **A finger or a key wakes it as on every screen**: the sheet over it takes the waking tap, and that first press
  brings the page back and does nothing more. A key of the screensaver (a player's volume) acts without waking. The
  wake for a tap LVGL may have missed while it was paused is not for paper, where LVGL is never paused
  (`screen_power::wake` in `packages/core.yaml`): it woke the screen on a tap of such a key.
- **A board that feels being picked up may wake by itself**: `features/wake-when-moved.yaml` is on at first where
  the board says so (`WAKE_WHEN_MOVED_AT_FIRST`), as the reTerminal Sticky does.

The saving of a screen at rest starts as on a dark screen (`at_rest()`, `screen_power.h`): Wi-Fi dozes between the
router's beacons. LVGL is not paused there, so the page at rest follows the house. A board on a battery that
includes `features/sleeps-at-rest.yaml`, as the reTerminal Sticky does, also lets its chip sleep between the things
it has to do while the screen rests (docs/BATTERY.md, "A screen that rests"). There is no brightness, no night
level and no fade, and an alert does not blink. `tests/test_screen_standby.cpp` runs the rest with and without a
screensaver, by a finger and by a key.

The settings follow. A glass of ink has no light of its own (`settings_screen::lit`, false where `PAPER_INKS` is not
0), so its settings page has no row for a brightness or a night, in standby or out of it; Dark mode stays, as ink and
paper traded, and so do Standby and its time. Their page is called Display there, not Brightness, and Night, which
has no row left, is no page (`settings_screen::offered`). The screen says so with the word `paper` in its Screen features, the
app reads that word or the board's `inks` in `boards.json` (`core.is_paper`), and Screen settings in the editor leaves
the same rows out (`PAPER_KEYS`; `tests/test_settings_screen.cpp`, `tests/test_screen_owned_settings.py`).

## Seeing it without a screen

A design for paper is judged by eye, and a glass on a desk shows one page at a time, a part of a second after each
tap. So the host render (docs/TESTING.md, "3. Every board on this computer") builds a paper board on paper, and every
picture it takes is the panel's inks at the panel's own size. Look at the renders first, and at the glass for what
only a glass shows.

How it is the real thing:

- The program is the firmware's own C++ and LVGL with an SDL display in place of the panel. A paper board gets the
  paper glass as a key of its own (`paper_glass: {inks: 2}`, `components/paper_glass/__init__.py`): `paper.h` and the
  panel's inks, without the display that needs the e-paper driver. So the theme's ink table, the still glass's pass,
  the levels, the named colours, the calm page and the clock faces are what a screen runs, not a copy.
- The ink step, which on a screen runs at every flush, runs over each picture the render takes:
  `tools/render/paper_ink_tool.cpp` is `paper_ink.h` itself, compiled once into the render's work folder, and
  `Run.inked()` in `tools/render/run.py` pipes every picture through it. Pictures a screen asks for (a camera, a
  cover) are painted in the panel's inks, as the app paints them for such a screen.
- The tones of a picture are the panel's, not the driver's. The ink step writes each ink as the middle of the band
  the driver reads it in (`paper_ink::grey`: 0, 64, 128 and 255 for four greys), and a panel puts its two greys far
  from those middles. So the tool reads each pixel's ink back (`paper_ink::level_of`) and writes it as a panel
  shows it (`paper_ink::seen`): 0 and 255 for two inks, 0, 91, 204 and 255 for four. The two greys were measured
  on a reTerminal Sticky against its own paper, from a photograph of four bands (2026-11-30): the light grey at
  about 80 % of the paper's white, the dark one at about 36 %. The editor's Preview uses the same two functions.
- Fonts are the board's own, without soft edges, because the host build reads the same substitutions.

Run it with the ESPHome the board asks for (2026.11.0 for the reTerminal Sticky) and Pillow; uv brings both:

```
ESPHOME="uvx --python 3.13 --from esphome==2026.11.0 esphome" \
  uv run --no-project --python 3.13 --with esphome==2026.11.0 --with pillow \
  python tools/render/run.py reterminalsticky-portrait --only paper --grid 2x4 --out .esphome/render/paper/paper

uv run --no-project --python 3.13 --with pillow \
  python tools/render/sheets.py .esphome/render/paper/paper/reterminalsticky-portrait .esphome/render/paper/sheets
```

- **The variants** are `reterminalsticky` (lying down, two columns of two cells) and `reterminalsticky-portrait`
  (standing up, one column of four).
- **`--grid 2x4`** builds the screen with another grid than the board file's own, as New screen does when someone
  chooses one. Most rounds bring a layout that needs two columns, so on this board standing up, whose own grid is one
  column, they stop with "Invalid tile position" without it.
- **`--greys`** turns the board's setting Greys on as the program starts, as an owner does on a screen, and every
  picture is then the panel's four greys. Without it the run turns the setting off, and a board that has it is
  rendered in black and white, whatever the board starts with.
- **`--only paper` is the look book**: every page of the demo layout, the card a hold opens on every tile, the colour
  card's example, the alerts, the settings pages the screen has (its Extras as `settings-extras`), the page at rest,
  and every clock face as the screensaver, in both looks. One picture each and one check, the pages' own (below)
  (`Run.look_book`). What the screen
  logged meanwhile is `log.txt` beside the pictures, as after every round: the first place to look when a picture is
  not what it should be (the page at rest says "The page at rest" there, a settings page the screen lacks "no page"). The first build takes about a minute, the next ones a few
  seconds, and the look book itself a minute and a half.
- **Every other round renders in ink too**: `--only climate`, `media`, `mediatiles`, `alarm`, `lock`, `remote`,
  `bedside`, `humidifier`, `weather`, `calendar`, `todo`, `text`, `vacuum`, `vacuumtile`, `saver`, `bars`, `dock`,
  `automation`, `doorbell`. Each brings a layout of its own for one kind of card and takes its pictures on the way.
  Their checks were written for a glass that is lit (a colour read back from a card, a slider dragged), so a FAIL
  there is no verdict on paper: look at the pictures.
- **`tools/render/sheets.py`** puts a folder of renders on contact sheets, six to a sheet at two thirds of their size
  or four at full size, each with its name under it.

- **The pages' check** runs in the look book and in the round without `--only` (`Run.page_picture`,
  `Run.distinct_pages`): a page must still be on the glass once its picture is taken, and two pages with other tiles
  must not give the same picture. A board whose pages all showed page 1 passed the look book before it (a board
  without touch, whose standby clocks did not start at boot, 2026-11-29).
- **The ink audit** runs over every picture (docs/GLASS_KINDS.md, "The audit"): the host program says where each
  text stands, the ink step says where it printed a raster, and a glyph or a word on a raster or on a picture fails
  the round. `ink-audit.txt` beside the pictures lists each fault with its text and its place, or says how many
  texts it judged and found none. It is the check to read first; the sheets are for what an eye judges.

### In the editor's Preview

The editor's Preview (and every screen's picture on the overview) is the same firmware in the browser
(docs/EMULATOR_ARCHITECTURE.md), and a board of e-paper is shown there as its glass prints it:

- The editor hands the preview the screen's inks (a screen's shape, `inksOf` in `web/src/stores/screen.ts`) before
  it starts (`preview_inks` in `web/wasm/firmware_preview.cpp`), as a paper screen knows its inks before anything is
  drawn. They are the inks that screen prints with now (`core.inks_of`): four when it says the word `greys` in its
  Screen features, which is its setting Greys turned on, two when it says `paper` without it, and for a screen that has said nothing
  yet what its board starts with (`core.inks_at_first`: four on the reTerminal Sticky, two on the reTerminal
  E1001). A preview of a screen that is not installed yet takes the same, from New screen's board choice. The theme takes the ink stylesheet, every widget its still form
  (`still_glass::watch`), and the settings those of a glass without light, as packages/core.yaml's boot does.
- Every frame goes through `paper_ink::block()`, the paper glass's own ink step, cut to RGB565 as the glass is
  flushed: the canvas shows the panel's inks, the pixels the host render takes. An ink is read back as the render's
  ink tool reads it (`tools/render/paper_ink_tool.cpp`), so the canvas and a render have the same greys: 0 and 255 for
  two inks, 0, 91, 204 and 255 for four, the greys as a panel shows them (`paper_ink::seen`).
- The preview's profile of such a board is built from its own file, so its fonts are the board's, without soft edges.
- Its pictures come in the panel's inks: the preview asks with the inks (`preview_images.screen_of`), and the app paints
  them as for such a screen.

`web/wasm/test_paper.mjs` holds it: two inks give black and white only, in both looks, nothing moves by itself, there is
no Brightness to set, four inks give the panel's four greys and nothing between, in both looks and still, and a
glass that is lit is as it was. The page you build on
stays the editor's own drawing in colour.

What a render cannot show: when a refresh comes and how long it takes (the printer has no panel there and prints
nothing), the traces partial refreshes leave, how a raster reads at arm's length on real ink, and a finger on real
glass. Those are the glass's to show.

## What a board states

A board whose glass is e-paper includes `features/paper.yaml` in place of `features/backlight.yaml`, and its board
file names the panel:

```yaml
packages:
  paper: !include ../features/paper.yaml

display:
  - platform: epaper_spi
    id: paper_panel
    model: ...                 # ESPHome's model of the panel: its pins, its size, its init sequence
    full_update_every: 255     # the driver's partial refresh on; the paper glass asks for the whole ones
    update_interval: never
```

A board whose panel can print four greys as well includes `features/paper-greys.yaml` beside it, which brings the
switch Greys and states `PAPER_GREYS` ("Four greys"). A board that runs on a battery may include
`features/sleeps-at-rest.yaml`, which lets the chip sleep while the screen rests (docs/BATTERY.md, "A screen that
rests").

`features/paper.yaml` puts the paper glass on that panel as `my_display`, at the board's `PANEL_W` and `PANEL_H`, and
says once what follows from paper for every such board:

| Substitution | On paper | Why |
|---|---|---|
| `PAPER_INKS` | `"2"`; a board whose panel prints four greys and nothing else states `"4"` | the inks of the glass without the setting Greys, which the ink step and the capability record read |
| `PAPER_GREYS` | `"0"`; `"4"` from `features/paper-greys.yaml` | the inks with the board's setting Greys on (the platform's `greys`); `PAPER_INKS`, `PAPER_PARTIAL` and `PAPER_MINUTELY` say how the glass prints without them |
| `PAPER_GREYS_AT_FIRST` | `RESTORE_DEFAULT_OFF` from `features/paper-greys.yaml`; `RESTORE_DEFAULT_ON` on a board whose greys cost no whole refresh (the reTerminal Sticky) | how the switch Greys stands on a new screen; `boards.json` says it to the app as `greys_at_first` |
| `LVGL_WAITS_FOR_GLASS` | `"true"` | LVGL draws only while the panel is not refreshing (`update_when_display_idle`) |
| `FONT_TEXT_BPP`, `FONT_ICON_BPP` | `1` | letters and icons built without soft edges: two inks cannot show them, they cost a quarter of the flash, and on the Sticky's glass they read sharper (2026-11-27) |
| `SET_BACKLIGHT`, `BOOT_BACKLIGHT`, `OTA_BACKLIGHT` | empty | the three places the shared tree sets a light: a level over a time, the light at boot, the light for an update. `features/backlight.yaml` fills them, a glass without a light leaves them empty |
| `BACKLIGHT_DIMMABLE` | `"false"` | there is no brightness to set |
| `ALERT_BLINKS` | `"0"` | an alert does not blink |
| `PAPER_PARTIAL` | `"true"`; `"false"` for a panel without a partial refresh, or one whose greys only a whole refresh shows | the platform's `partial` |
| `PAPER_MINUTELY` | `"false"`; `"true"` prints what comes by itself on the turn of the minute | the platform's `minutely` |
| `PAPER_GREY_PARTS` | `"false"`; `"true"` for a panel whose driver keeps and makes greys in a partial refresh (the reTerminal Sticky) | the platform's `grey_parts`: with Greys on the glass then prints a part at a time, by the rules of a panel with a partial refresh, and not on the minute |

The board file itself adds what is the board's own: `LVGL_BUFFER_SIZE: "100%"` where it has the PSRAM, so a refresh of
the panel is one picture and never a row of strips; its touch panel's axes against the panel's own pixels
(`TOUCH_SWAP_XY` and the mirrors), measured with a tap in each corner, because the panel is never turned and LVGL turns
the picture and the touch together; and the ESPHome its panel needs as `esphome: min_version`. The Sticky states
2026.11.0, from which ESPHome drives its panel with a partial refresh that leaves the unchanged pixels alone. A board
file's `min_version` wins over the core's. `boards.json` carries the newest one of a board's files as `esphome`, and
New screen leaves out a board that asks for a newer ESPHome than the app runs (`firmware.offered`,
`tests/test_board_catalog.py`), so nobody starts a build that ends in ESPHome's refusal.

A board whose glass takes no finger at all, as the reTerminal E1001's, includes `features/no-touch.yaml` in place of a
touch file and names its touch panel with the platform `no_touch` (components/no_touch), which never reports a touch.
The shared tree stays as it is: LVGL has an input device that is never pressed, the pages turn with the board's keys,
and the settings are changed in the app and in Home Assistant.

A board with keys the chip can read includes `features/page-keys.yaml` (the page before, the next, and a third that
sends the screen to standby and wakes it, and held brings the first page) and names the three pins; one with a buzzer on a pin includes `features/buzzer.yaml`
and names `BUZZER_PIN`. Neither is tied to paper, but both answer where the glass is slow.

The platform's own options are in `components/paper_glass/display.py`: `panel`, `dimensions`, `inks` (2 or 4) and
`partial` (false for a panel without a partial refresh, which then prints by the poster's rules), `minutely`
(prints on the turn of the minute, "Printing"), `greys` (4 for a panel that prints four greys when its owner asks),
`grey_panel` (the display that prints those greys, where it is another driver than `panel`) and `grey_parts` (true
where the driver keeps and makes greys in a partial refresh, so the glass prints a part at a time with Greys on
too).

## Four greys

Both boards of e-paper have a panel that can print four greys. Printing them has a price: the waveform of greys a
panel carries or is given has no partial form on either panel, so a print with it is a whole refresh of seconds
that flashes the panel. So greys are the owner's choice. What the choice costs differs by board, because the two
drivers differ ("The drivers"), and so does what a new screen starts with:

- **On the reTerminal E1001** every print in greys is that whole refresh, and the glass prints on the minute. A
  new screen starts without greys.
- **On the reTerminal Sticky** the driver makes greys in a partial refresh too. With Greys on the glass prints a
  part at a time as it does without them, and a whole refresh comes only where the whole glass changes: a turn of
  the page, a card that opens or closes, a new layout, the screen coming to rest, the screensaver as it comes.
  Greys cost no whole refresh there, so a new screen starts with them.

### Greys, a setting of the board

`features/paper-greys.yaml` brings a switch, **Greys**, as one of the board's own settings (docs/SETTINGS.md, "A
board's own settings"): in Home Assistant, on the screen under Extras and in the app. It is kept over a restart.
How it stands on a new screen is the board's: off unless the board file states
`PAPER_GREYS_AT_FIRST: RESTORE_DEFAULT_ON`, as the reTerminal Sticky's does, and a screen whose switch was set
before keeps what it was set to. The app reads the same from `boards.json` (`greys_at_first`,
`core.inks_at_first`) for a screen that has not said its inks yet, so New screen and the Preview of a new
Sticky are in four greys and those of a new E1001 in black and white.

| | Greys off (as an E1001 starts) | Greys on (as a Sticky starts) |
|---|---|---|
| Inks | two: black and white, a tone between as the ink step's raster | four: black, a dark and a light grey, white |
| A print | the panel's partial refresh; a whole one where the printer asks for it (the first print, a new layout, a turn of the page, a card, the screen coming to rest, the count of traces) | on the E1001 every print whole; on the Sticky as with Greys off, a partial refresh that keeps and makes greys, and a whole one where the printer asks for it |
| What comes by itself | after the short quiet, a stream no sooner than five seconds after the last print | on the E1001 on the turn of the minute, with the clock; on the Sticky as with Greys off |
| The page | the speck, and a card with its line of ink | the light grey, even, and a card with a hairline of that grey |
| Pictures from the app | in two inks | in four greys |

Turning it takes effect at once, without an install. One call says it to the glass (`glass_moment::greys`, which is
`paper::greys` in `paper.h`), and everything else follows from the one fact it changes, the inks of the moment
(`paper::inks()`, `glass_kind::inks()`):

- **the ink step** reads the inks at every flush (`paper_glass.cpp`);
- **the printer** takes the other rules, the board's own without greys and the panel's rules for its greys with
  them (`paper::Panel::grey_rules`, which the paper glass states from its `grey_parts`: `on_the_minute()` where
  every print in greys is whole, the rules of a panel with a partial refresh where the driver keeps greys in a
  part), forgets what waited in the other inks and makes its next print a whole one (`Printer::take`, "Printing");
- **the theme** reads its tones again and draws the whole glass again (`theme::reink()`, which is what a change of
  look does plus the layers over the page), so `SOFT`, `FIRM` and the page's ground are greys or rasters by the
  inks of now. No card and no part of `theme_parts.h` asks about the setting: they ask `theme::greys()`, as before;
- **the app** learns it from the screen's own words: the screen says `greys` beside `paper` in its Screen features
  (`settings_screen::features`, told again at once), `core.inks_of` reads four for such a screen and two for a
  paper screen of these boards without the word (what the board starts with while a screen says nothing), and
  the pictures it sends (a cover, a camera's still, an icon) and the editor's Preview of that screen follow. The hello's `inks` says the same. A picture the screen already holds
  stays as it was sent until it is fetched again.

The switch restores before the glass is set up, and the glass starts in the inks it says (`paper::state`), so a
screen with Greys on boots in greys. Firmware from before the setting has no such switch and no such word, and the
eleven-key settings block is not involved: it is an entity of the board, as Wake when moved is.

`tests/test_paper_print.cpp` holds the change of rules both ways, `tests/test_glass_kind.cpp` the one call (before
and after the glass states its panel, on a panel with and without greys to offer), `tests/test_settings_screen.cpp`
the word, and `tests/test_board_catalog.py` what the app reads of it.

### The drivers

**The reTerminal Sticky** (an SSD1677) prints both through one driver: the model
`seeed-reterminal-sticky-grey-parts`, which is ESPHome's own model `Seeed-reTerminal-Sticky-Gray4` with a driver
class of the paper glass on it (`components/paper_glass/grey_parts.py`, `epaper_ssd1677_grey_parts.h`). It joins
`epaper_spi`'s models as the paper glass's platform loads, and is built only where a board names it
(`USE_EPAPER_SSD1677_GREY_PARTS`). The board states `monochrome_partial_updates: true` and `full_update_every: 255`,
and the paper glass asks for the whole updates.

ESPHome's class keeps two bits a pixel, sends them as the controller's two planes, and has two kinds of update: a
whole one with the waveform of four greys the panel carries in its memory, which drives every pixel and flashes the
panel, and a partial one in black and white. By itself that partial update leaves what changed black or white and
never grey: a grey band over which a square came and went kept a white patch (on a unit, 2026-11-30). The paper
glass's class keeps both updates and gives the partial one two steps:

1. **The black-and-white partial refresh**, ESPHome's, with one correction. It drives a pixel only where its light
   or dark half changed, so a light grey that becomes white, or a dark grey that becomes black, would stay as it
   is. For those pixels the frame the panel compares against is told the other half, and the refresh drives them
   (`grey_parts::other_half`).
2. **A pass of greys** with a waveform of the driver's own. The panel's two planes say one of four codes for each
   pixel, and the waveform drives each code its own way; code 0 is not driven at all. Only the pixels that changed
   and are to be grey get a code (`grey_parts::codes`) and with it a short pulse from the white or black the first
   step left them at: towards black for the light grey, towards white for the dark one. The rest of the panel is
   left alone, its greys included. A part that holds no grey needs no pass and gets none.

The driver keeps the frame that is on the panel, two bits a pixel, to know what changed. `grey_parts.h` holds the
rules and the waveform, free of the driver, with `tests/test_grey_parts.cpp`.

The lengths of the pulses were found on one unit at room temperature, against the greys of the panel's own
waveform (a ladder of patches, photographed, 2026-11-30): five frames from white for the light grey
(`LIGHT_FRAMES`), which read 81 % of the paper's white where the panel's own light grey read 79 %, and four frames
from black for the dark one (`DARK_FRAMES`), within a frame of the panel's own. The waveform's timing and voltages
are those of the open-x4-epaper community SDK's pass of greys for another panel on this controller (MIT). Greys
made this way are a little less even than a whole refresh's, and the next whole refresh makes them the panel's own
again. Nobody has checked the pulses on a cold or a warm panel
(docs/open-issues/reterminal-sticky-at-rest.md).

With Greys off the picture holds black and white only, and a whole print, where the printer asks for one, still
runs the waveform of four greys: the driver has no other whole update. How long that takes with a picture of two
inks, and how its flash looks beside the black and white driver's, is not measured.

**The reTerminal E1001** (a UC8179, the Waveshare 7.5-inch V2's) has two drivers on the same pins, and the paper
glass draws on and updates one of them at a time (`grey_panel` of the platform, `paper_glass.h`):

- Without greys it is ESPHome's own model `Seeed-reTerminal-E1001`, black and white, with its fast whole refresh
  and its partial refresh: the driver the board ran with before it had greys.
- With greys it is the paper glass's model `seeed-reterminal-e1001-gray4` (`components/paper_glass/gray4.py`), which
  joins `epaper_spi`'s models as the paper glass's platform loads. Its driver class (`epaper_uc8179_gray4.h`) keeps
  two bits a pixel, the same four bands the ink step writes the middles of, and sends them as the controller's two
  planes of one bit, the low bits (0x10) and the high ones (0x13), inverted: on an E1001 code 11 prints black and
  00 white (muse-gadget-sdk's E1001 driver, tested on a unit; Seeed_GFX sends the bits as they are). The waveform
  of greys is the driver's: it loads Seeed's five tables (Seeed_GFX2, MIT) into the panel's registers before each
  refresh. Only some batches of the panel carry a waveform of greys in their memory, which a temperature of 0x5F
  picks (Waveshare's `EPD_7IN5_V2_Init_4Gray`); Seeed's library reads which batch it has and loads the tables on
  every other one, and a panel without it, told 0x5F, printed black and white and left the greys a mess. It is
  built only where a board names the model (`USE_EPAPER_UC8179_GRAY4`).

Two drivers and not one class that does both: ESPHome's class for the panel in black and white is `final`, so the
grey driver cannot inherit its fast and partial refresh, and a copy of it would be ours to keep in step. Each
driver resets the panel and sends its whole setup at the start of every update, so neither leans on what the other
left in the controller; the pins state that they are used twice (`allow_other_uses`), only one driver updates at a
time, and the glass makes the first print on the other driver a whole one, which is where ESPHome's black and white
driver sends both of its planes again. Each keeps a picture of its own in PSRAM (48 KB and 96 KB).

The letters stay one bit a pixel in both.

**Seen on a panel, and not.** On a reTerminal Sticky (2026-11-30) the four greys were photographed and measured
against the paper, from the panel's own waveform and from the pass of greys in a partial refresh; the numbers
stand with the rules they decided, above and under "Seeing it without a screen". Not judged there yet: the greys
in the dark look, the time of a whole print, a page after hours of partial refreshes in greys, and a cold or a warm
panel. On the E1001 nobody has seen the greys on glass, nor the change from one driver to the other on a real
controller, nor that the panel answers the black and white driver's partial refresh after a print in greys.
docs/RETERMINAL_STICKY.md and docs/RETERMINAL_E1001.md say what to look for. On a computer both boards build, and
the host render draws every page in both states with the switch turned while the program runs; on the Sticky the
pictures of Greys on are pixel for pixel those of a program that started in four greys.

## What is not built yet

- **A picture in ink is as large as a picture in colour.** The app sends it in the format the screen asks for, three
  bytes or one a pixel; a glass of two inks needs one bit.
- **The editor's own mockup draws such a board in colour.** The page you build on is the editor's drawing of the
  cards, which knows no inks; the Preview and the overview show the board in ink ("In the editor's Preview").
- **A lamp of a group** (the group's page of a colour card) still has a hue and a white shade as sliders, which a
  still glass draws as levels of ten steps.
- **The entities of a light that is not there.** A paper screen still has Home Assistant's entities for a brightness
  and a night; only the screen's page and the app leave them out.
- **Deep sleep on a battery.** A screen at rest dozes its Wi-Fi, and on a board that includes
  `features/sleeps-at-rest.yaml` its chip sleeps between the things it has to do (light sleep, docs/BATTERY.md, "A
  screen that rests"), with Wi-Fi and Home Assistant connected. The panel would keep its page through a deep sleep
  too; nothing puts the chip there. What a resting reTerminal Sticky still spends is open
  (docs/open-issues/reterminal-sticky-at-rest.md).
- **Four greys on the E1001's glass.** The board prints them when its owner turns Greys on ("Four greys"); its
  panel has not been seen in greys yet, nor has the switch there.
- **Greys at rest, a part while in use, on a panel whose greys are whole prints.** On the reTerminal E1001 the
  owner chooses one or the other with Greys. A glass that does both by itself, black and white with a partial
  refresh while it is in use and its greys again as it comes to rest, is the same change of inks made by the
  standby instead of a switch (`paper::greys`); nothing does that yet, and it wants to be seen on glass first,
  since the page would change its look twice. The Sticky needs none of it: its driver makes greys in a part.
- **A picture after a change of inks.** A cover or an icon the screen already holds stays in the inks it was sent
  in until it is fetched again (a camera's still within seconds, a cover at the next track).
- **Letters with soft edges.** In four greys letters of two bits a pixel would keep a grey edge; the fonts of
  paper are one bit.
- **Coloured inks.** The ink step prints greys. The printer has the rules of a panel without a partial refresh
  (`poster()`), and `features/paper.yaml` says it with `PAPER_PARTIAL`.
- **Redraws that still run by themselves.** A plugin's own interval runs as on any screen, four times a second
  (`plugin_host::tick`, `on_interval`): a plugin that draws there prints as often as the printer lets it. The plugin
  API has no call yet for whether the glass is a still one, and the hello carries `inks` and not `still`.
- **A plugin's state by colour.** A `Tone` of the plugin API (busy, alert, good) is a colour on a lit glass and the
  same ink on a glass of ink (`theme::foreground`), so the three print alike. The cards of the firmware say a state
  by a part with a form in ink (docs/GLASS_KINDS.md, "Rules for a card"); the plugin API has no such part yet.

## Places a change touches

- `components/paper_glass/`: `display.py` (the platform), `paper_glass.h` and `paper_glass.cpp` (the display),
  `paper_ink.h`, `paper_print.h`, `paper.h`; a panel's driver of greys where the paper glass brings one (`gray4.py`
  with `epaper_uc8179_gray4.*`, `grey_parts.py` with `grey_parts.h` and `epaper_ssd1677_grey_parts.*`).
- `components/smart_display/`: `glass_kind.h` (the kind of glass and the moments, on every screen),
  `still_glass_lvgl.h` (the pass) with `level_bar.h`, `still_glass.h` (the sums) and `screen_motion.h` (`still()`,
  `start()`), `light_choices.h` and the still rows of `light_controls.h`, `settings_screen.h` (`lit`, the word
  `paper`), the ink table in `theme.h` and the ink stylesheet `theme_ink.h` (docs/GLASS_KINDS.md has the places a
  new part touches), `hw.h` and `hw.cpp` (`inks`, `still`, the hello), `engine_build.py` and `__init__.py` (the engine of a
  paper build), `screen_standby.h` (`keeps`, `resting`, `act`, `at_rest`).
- `packages/core.yaml`: `PAPER_INKS`, `LVGL_WAITS_FOR_GLASS`, `FONT_TEXT_BPP`, the three backlight hooks,
  `still_glass::watch`, the standby's `keeps`, the settings' `lit`, the power saving's `freeze`, the touch listener's
  `glass_moment::finger`.
- `packages/features/paper.yaml`, `paper-greys.yaml` for a board whose panel prints greys when asked (and
  `PAPER_GREY_PARTS` where its driver makes them in a part, `PAPER_GREYS_AT_FIRST` where a new screen starts with
  them), `page-keys.yaml` and `buzzer.yaml` for a board that
  has them, and `sleeps-at-rest.yaml` for one on a battery; the board file's `paper_panel`.
- `screen_manager/app/`: `boards.json` `inks`, `greys` and `greys_at_first` (from `PAPER_INKS`, `PAPER_GREYS` and
  `PAPER_GREYS_AT_FIRST`, `tools/generate_board_shapes.py`), `inks_at_first`, `inks_of`, `is_paper` and `PAPER_KEYS` in `core.py`, the settings view in `server.py`, the preview's inks in `preview_images.py`; the names of colours and shades in
  `screen_manager/translations/`.
- The editor's Preview: `web/wasm/firmware_preview.cpp` (`preview_inks`, the ink step in the flush), `inksOf` in
  `web/src/stores/screen.ts`, `FirmwarePreview.vue` and the views that show it, `web/wasm/test_paper.mjs`.
- `tests/test_paper_ink.cpp`, `tests/test_paper_print.cpp`, `tests/test_grey_parts.cpp`, `tests/test_level_bar.cpp`,
  `tests/test_still_glass.cpp`,
  `tests/test_light_choices.cpp`, and the paper cases in `tests/test_settings_screen.cpp`,
  `tests/test_screen_owned_settings.py`,
  `tests/test_theme.cpp`, `tests/test_hw.cpp`, `tests/test_screen_standby.cpp` and `tests/test_live_view.py`.
- This document, docs/ARCHITECTURE.md when a layer or a rule changes, docs/THEME.md for a role's tone, and the board's
  own document for what was seen on its glass. A measurement on real paper goes with the rule it decides.
