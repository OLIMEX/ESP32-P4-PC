# One firmware, any board: how the screens fit their glass

Since app 0.2.94 (firmware 0.2.80) a board says what its glass is and the firmware, the add-on and the editor
follow: the tile grid, the size of everything drawn, the cards a tap opens. The CYD and the Guition were the
first two boards and render as they did before; the Waveshare ESP32-S3-Touch-LCD-4.3 (800 x 480, three by
three) was the first board added this way. The rule for every change here: the two first boards keep their
pixels, and nothing is written that knows a board by its name.

## The idea

A screen hangs on a wall and is used from arm's length whatever its size. So a tile, a letter and a
key keep their **physical size**; a larger or sharper panel does not get bigger tiles, it gets **more
tiles**. Everything the firmware draws is therefore defined in a *look* (millimetres, expressed as the
pixels of a reference board) and scaled to the board's pixel density.

## What a board declares

In its board file under `packages/boards/`, next to its hardware:

| Substitution | Meaning |
|---|---|
| `PANEL_W`, `PANEL_H` | the panel's own pixels; the display block always drives it at this size |
| `ROTATION_LANDSCAPE` | the LVGL angle that lays that panel out lying down (a CYD 90, a Waveshare 0) |
| `LVGL_ROTATION` | which way this screen hangs when it starts; Tessera writes it when the screen is set up, and since firmware 0.53.0 the editor stands it up or lays it down later ("The grid a screen is given") |
| `DISPLAY_DPI` | diagonal pixels / diagonal inches (the CYD 2.8″: 143, the Guition 4.0″: 170) |
| the look (`packages/looks/`) | `standard` (the Guition's sizes) or `compact` (the CYD's, for glass too small for the standard); the board file includes one |
| `GRID_COLS`, `GRID_ROWS` | the cells of a page lying down a screen starts with: the best for this glass, the one New screen suggests |
| `GRID_COLS_PORTRAIT`, `GRID_ROWS_PORTRAIT` | the same standing up (a square board repeats the first pair) |
| `GRID_MARGIN`, `GRID_GAP_X`, `GRID_GAP_Y` | the margin to the glass and the gaps between cells, worked out by the look (see "One margin" below) |
| the sizes (`TILE_ICON_SIZE`, `FONT_*_SIZE`, …) | worked out by the look at this board's density; a board states one only when its glass asks for another |

A board states no size that follows from its canvas. The tile area, the cells, the page keys, the strip that
opens the settings, the crosses of the touch test and the alert card are all measured at boot from the canvas
LVGL hands the screen, which is why one firmware serves a board either way round.

`tools/propose_grid.py` proposes the grid from the resolution and the diagonal: as many cells as hold a
standard tile of about 33 × 16 mm, never smaller than 30 × 12 mm. `tools/new_board.py` writes a board file
for a new panel from the nearest real board; its sizes come from the look (docs/ADDING_A_BOARD.md).

## One margin for the whole page

Since firmware 0.14.0 the page keeps one margin all round. The top bar keeps `GRID_MARGIN` from the sides of the
glass and from its top edge (measured to the home key, the bar's tallest ink), the cards keep it from the sides, and
the page keys put the ink of their chevrons on it (`runtime_tiles::nav_align`). The page bar is the look's own
height but never more than 7 mm, the least a finger needs (`ui::touch_min`).

Since firmware 0.15.0 (GitHub #90) everything in the top bar shares the home key's middle line: the page's name by
its capitals, the items on the right by their digits, and their icons and the analog dial by their own middle, all
measured from the fonts on the screen (`page_header::Renderer`). The bar's band (`BAR_BAND`) is the key, or the name
centred on it with the tails of g, p, y and commas below, whichever reaches lower; it follows from the font sizes,
so it does not change from one page name or language to the next. The tiles start `BAR_SPACE` below that band: one
row gap, but never less than 1.5 mm. `SCROLL_Y` is `GRID_MARGIN` + `BAR_BAND` + `BAR_SPACE`, and the screen's self
test fails a page where the tail of a g in the name would reach the tile area.

The margin and the gaps keep their size in millimetres on every glass, but never take more pixels than the look
gives them at its own density (16, 12 and 12 in the standard look, 9, 8 and 4 in the compact one). A denser glass
therefore keeps the pixels it had and a less dense one gets the same millimetres in fewer pixels, so no board's
tiles get smaller than before. A look states a size made of other sizes only after those sizes, because ESPHome
works the substitutions of a file out in their order; tests/test_layout.py checks this.

## The cards are cells of an LVGL grid

`packages/core.yaml` gives the tile area (`tile_scroll`) an LVGL grid layout; `runtime_tiles::grid_bind` fills in
the board's columns and rows as free units (`lv_obj_set_grid_dsc_array`), so LVGL divides the area over the cells
and keeps the gaps (`pad_row`, `pad_column`) and the side margin (the container's padding). `place_page` says only
which cell a card takes and how many it spans: `lv_obj_set_grid_cell(tile, STRETCH, column, columns, STRETCH, row, rows)`,
a wide card two columns, the 0.3.1 taller cards two rows, and a full card the whole page. No coordinate is computed in C++ any more, and the cards grow
by themselves when the page bar goes (the container then reaches the bottom edge, keeping the side margin).

A page with sections (docs/PAGES.md "Sections") keeps the same rows: a section's title and padding come out of its own
cards as margins (`section_layout.h inside`, `module_sections.h place`), so no tile outside it changes. The editor's
card room takes the same margins (`inner`, `margin` in `card-layout.ts`), so its cards are as high as the glass makes
them.

The cards themselves are made in C++ at boot (firmware 0.53.0+): `runtime_tiles::make_cells` builds one per cell of
the grid the screen runs on, in the four card styles of `packages/core.yaml` and with the board's `TILE_ICON_SIZE`,
and `make_card` builds the cards of a kept page the same way. Before, they were YAML widgets, one file per number of
cells under `packages/cells/`, which tied a screen to the grid it was built with.

## The grid a screen is given

A board states the grid a screen starts with (`GRID_COLS` x `GRID_ROWS` lying down, the `_PORTRAIT` pair standing up).
Since firmware 0.53.0 (app 0.4.85) that is only where it starts: the owner chooses columns and rows beside the mockup in
the editor, and the screen keeps what it was given. Nothing is built for it.

- **The range.** A screen takes from one column and one row up to as many as its glass holds at the look's smallest
  cell, `GRID_CELL_MIN_W_MM` x `GRID_CELL_MIN_H_MM` (20 x 8 mm in the standard look, 15 x 6.5 mm in the compact one),
  and never more than eight either way (the editor's preview holds eight by eight). `packages/looks/shared/grid.yaml` works that out as `GRID_MAX_COLUMNS` and
  `GRID_MAX_ROWS` (and their `_PORTRAIT` twins) from the tile area: the canvas less the margins, the top bar and the
  page bar. The smallest cell is wide on purpose: a grid too fine to read well is the owner's to see and to change back,
  not the firmware's to forbid. Every value there comes from the board, its look or the file itself, because ESPHome
  works a board's substitutions out before `packages/core.yaml` joins (`tests/test_layout.py` keeps that true).
- **An override moves it.** A screen's own YAML may state `GRID_MAX_ROWS`, `GRID_MIN_COLUMNS` or a smaller
  `GRID_CELL_MIN_H_MM` (docs/EASY_SETUP.md, "Hardware-specific YAML overrides"); the firmware sizes its tables for the
  most it allows (`runtime_model.h`, `GRID_RANGES` and `CELLS_MAX`).
- **The screen says what it takes.** Every answer to ESP Screens carries `grids`: for lying down and standing up the
  grid it keeps and its least and most, and which way it hangs now. ESP Screens keeps the last ones it heard
  (`page_capabilities`), so a grid can be chosen while the screen is offline and goes out when it is back.
- **The grid travels with the layout.** The saved layout keeps the grid it is counted on (`sourceGrid`), and a screen
  that takes another gets it in `begin` (`"grid": [columns, rows]`). The screen changes to it before the tiles come:
  every card goes, the kept pages' too, as each was measured in a cell of the old grid, and the cards of the new grid
  are made (`runtime_tiles::regrid`), all under the loading screen the layout brings. It keeps the grid in its
  preferences for the next start and reports it in the Screen layout sensor at once. A grid the way its glass hangs
  does not take is refused whole (`Error: grid`), and ESP Screens says so before it sends anything.
- **The cards cost what the grid shows.** `make_cells` makes the cards of the grid in use, not of the most. The table
  of cards is sized for the most cells (about 700 bytes a cell); a board with PSRAM keeps it there, as it keeps the kept
  pages' sets, so a wide range takes nothing from the memory inside the chip.
- **The finest grid is laid out too.** The layout audit (`tests/test_layout_audit.py`) lays every card out on each
  board's own grids and on the finest it offers each way. On the board's grids every rule holds; on the finest only what
  must never happen (every card drawn, none off the glass or over another). A text cut short or a key under its touch
  floor there is what the owner sees and changes the grid back for.
- **A smaller grid moves tiles on, never out.** The editor lays the draft out on the new grid at once (`adaptGrid` in
  `web/src/model/pages.ts`): every tile keeps its page and, where the new grid still has it free, its place; a tile
  keeps its size where the grid takes it, else the largest part of it the grid holds. What no longer fits on its page
  moves, in reading order, to a new page right after it with the same top bar, so a page's tiles stay together. A change
  that needs more pages than the screen takes is refused before anything changes, with the number it would need. Going
  back to the old grid does not merge the added pages again: that is the owner's to do.
- **Firmware before 0.53.0** says no `grids`: it keeps the grid it was built with, the editor says to update it, and
  ESP Screens counts its layout on the grid it reports, as before.

## One set of fonts

Every board builds the same sixteen fonts, by id (firmware 0.17.0+): four text steps and the large value (`sublabel`,
`label`, `sublabel_big`, `headline`, `watch_value`), four digit steps (`clock_digits`, `setpoint_digits`,
`display_digits`, `bedside_digits`), six icon fonts (five sizes and the top bar's status font) and the brand
wordmark, all in `packages/core.yaml`; `tests/test_font_set.py` holds the set. The text, digit and wordmark fonts take
their bits from `FONT_TEXT_BPP`: 4, and 1 on a glass of ink (`packages/features/paper.yaml`), whose panel shows no
soft edge. The icon fonts take theirs from the look (`FONT_ICON_BPP`): 4 in the standard look, 2 in the compact one,
which halves their flash on the boards with 4 MB, and 1 on paper; `boards.json` carries them as `icon_bpp`, by which
the editor measures an icon as ESPHome builds it (docs/ICONS.md, "An icon in its circle"). The tile titles (`label`) take their weight from the look too
(`TILE_NAME_FONT_FILE`): bold in the standard look, medium in the compact one, where bold at 11 px ran its letters
together on a small, cheap glass. Medium keeps the width and the same glyphs, so it costs no flash; a pixel of letter
spacing was tried and cut names short. `tools/font_metrics.py` `font_file` reads such a file with the board's values,
and `boards.json` carries the weight as `label_weight`, which the editor's mockup draws its names in (`labelWeight`).
Their pixel sizes are the look's (`FONT_*_SIZE` in `packages/looks/standard.yaml` and `compact.yaml`, each a design
size times `LOOK_SCALE`, the board's density over the look's own), and the two large digit steps are worked out from
the glass in `packages/looks/shared/digits.yaml`. A new card takes the largest step that fits (for digits
`runtime_tiles::largest_digits`) and never brings a font or a size of its own: every font is compiled into every
board's flash, the 4 MB boards have no room to spare, and the CYD runs close to its budget (docs/RELEASING.md).
`tests/test_font_set.py` fails on a font that slips in with a feature, so adding one is a deliberate change to that
set. `tools/font_metrics.py` reads a font's line height from the TrueType file, for a check that needs the height LVGL
will get without building. Code asks for a font by its role, never by looking at another card: the tile's icon font is
`runtime_tiles::tile_icon_font()`, fixed at boot (`materialdesign_icons`, handed to `make_cells`), so a card drawn while
another page's cards are bound measures the same font.

The five text fonts carry the same characters (firmware 0.36.0+): every printable ASCII character, the letters European
languages write with, and three hearts (♡ ♥ ❤) from `fonts/NotoSansSymbols2-hearts.ttf` through ESPHome's `extras:`,
as Roboto has none. The add-on's `header_bar.GLYPHS` is the same set (`tests/test_header_bar.py`; the set itself is
`GLYPHS` in `screen_manager/app/drawn_text.py`), so a new character goes into all five lists and `GLYPHS` together.

LVGL draws a box for a character a font lacks, so the add-on sends none. A text that is only shown (a tile's name, a
sensor's state, an event's title, place and notes, a track's title and artist, a room, a to-do item, the top bar) goes
through `core.words` (`drawn_text.py`), which keeps the characters of the set, folds a letter with an accent the fonts
lack to the letter they have, turns a known emoji into the icon that stands for it (docs/ICONS.md, "An icon in a
text"), and leaves out the rest, with the space it leaves doubled or at an end: "🎂 Anna" without an icon is "Anna".
A word the screen sends back to Home Assistant as it got it (a select's option, a light's effect, a player's source, a
text entity's value) goes through `core.short`, which only cuts it and drops the invisible characters an emoji
carries: taking a character out of such a word would send Home Assistant a word it does not know, so there a
character outside the set still shows as a box.

## What the firmware does with it

- `ui::configure(dpi, look)` at boot (`components/smart_display/ui_scale.h`): one scale for every
  size the C++ decides itself, `ui::px(n)`, where `n` is in the reference look's pixels. On the CYD
  and the Guition the scale is exactly 100.
- `ui::large()`: the class of cards and pages is the look's, never a cell's momentary height. (A class
  that flipped when the rows grew reused a clock's numeral labels as tick lines: the lab's crash.)
- `GRID_COLS`/`GRID_ROWS` reach the C++ as build flags, with the range a screen may be given (`GRID_MIN_*`,
  `GRID_MAX_*`); the grid in use is `runtime_tiles::grid`, the board's or the one ESP Screens gave it. Every grid has all of a
  screen's pages (firmware 0.18.0+): eight and 64 tiles over them, or what a board with PSRAM states as
  `SCREEN_MAX_PAGES` and `SCREEN_MAX_TILES` (firmware 0.34.0+, [TILE_MEMORY.md](TILE_MEMORY.md)), so a page need not
  be full; before, the pages were capped at as many as 64 tiles fill (seven of nine, four of sixteen), and a grid
  that grew lost the pages of a saved layout. `runtime_tiles::widgets` holds an entry for every cell of the finest grid the
  screen may be given (`CELLS_MAX`, in PSRAM where there is PSRAM), and the grid in use takes one per cell. The add-on (`core.Grid`) and
  the editor (`createLayout` in `web/src/model/layout.ts`) count with the same rule, so a page, a slot and a tile limit mean the same in
  all three.
- A card's head (the icon circle, the name and the state beside it) is one computed row on every board
  (`runtime_tiles::head_row`): centred on the cell the card really got, whether that is two rows or three on
  the same glass. The circle keeps `TILE_ICON_SIZE` while it leaves a few pixels to the card's border, standing a
  little into the padding for that, and shrinks only on a cell shorter than that; the two lines keep the look's
  spacing. A full-page card's head is one cell of the look (`ui::cell_height()`), never more than 30 % of the
  card, not one row of the board. A strip card (a slider or a graph under the head) keeps its two lines while
  the value's letters stay above the strip; when the strip would cover them, the name and the value share one
  line, the value at the right. A card without a strip does the same when its room is too low for the two lines
  (`head_shares_line`): the second line may hang into the card's padding, and where it would end past it, the
  card's foot would cut its letters, so the two share one line. That is a card in a section one row high, whose
  title takes its room from that one row (docs/PAGES.md, "Sections"); a card of a full row always holds its two
  lines. The strip and the head are laid out for the look's cell (`ui::cell_height()`);
  a taller cell has surplus, and a graph, the card's picture rather than a control, takes all of it: on the
  10.1-inch Guition (162 px where the look wants 108) the name and the value keep the look's place at the top
  and the graph runs under them to the bottom of the card, instead of standing thin under a head centred in the
  air. A slider keeps its thumb-thick strip and its head stands in the room that is left. A big-value card (`display: watch`) keeps its icon and
  name above the number while the three fit; on a shorter cell the number stands big in the middle and the name
  small in the top-left corner. On a cell with room to spare the number takes the setpoint's digits, the largest
  face a board carries, when they fit under the name and beside the unit and the value has no letter that face
  lacks (a word keeps the value's own face); a 4-inch Guition has no such room and keeps its face. A cell at
  least twice the look's cell height stacks the icon above the name and state.
- **A control that fills its room takes every cell after the first** (`runtime_tiles::rest_content_width`). The
  first cell of a wide card holds its icon, name and state, as a card of one cell does, and the control fills the
  cells beside it as if they were one card, a card's padding inside each edge. A double-width card's slider, its
  - / + pill and a player's volume with its mute key take the second cell; on a card of three cells they take the
  second and the third. Their edges stand where the cards in the rows above and below have theirs. A row of keys
  divides that same room between three of them, never above the key size the look gives and never under
  `ui::touch_min()`; a switch and a run key keep their own size against the same edge. The look's numbers in
  `panel_metrics` are what one cell of a CYD and a 4-inch Guition measures, give or take two pixels, which is why
  writing them as a rule changes nothing there, and why a board whose grid divides its glass differently needs it:
  on the Waveshare's three columns that number was a slider of 251 px on a card of 478, leaving the name 28 % of
  the card where a Guition leaves it 36 %.
- What does not fit is left out: the forecast shows as many day columns as the width holds (seven at
  most, none below two), a single clock card drops its date when it has no room beside the dial, a
  wide card gets a control panel only when the panel, the icon and some name fit.
- The weather tile and its card draw the week (`weather_week.h` plans it, `weather_chart.h` draws it) as day columns in
  a light grid, in fixed tiers: a card of one row shows each day's name, icon and high and low on one line beside the
  weather now; a taller one the high and the low on rows of their own (1), the temperature as a line through the week
  (2), the rain as flat bars hung from a line with the amount under them (3), and the chance of rain (4). A card takes
  the highest tier that fits at the smallest face, then the largest face that keeps it, and every day the forecast
  has comes before either. A wide, low card puts the weather now in a column beside the week. Where the week fits in
  no tier, the tile keeps the older forms of `forecast_tile.h`. The columns are the forecast's own days: a list that
  starts tomorrow (Buienradar in the evening) counts the line's hours from tomorrow's midnight
  (`first_day_from_today`, GitHub #280), so today's hours never stand under tomorrow's column.
- A weather tile set to the next hours (display `hourly`, for an entity with Home Assistant's hourly forecast) keeps
  the same head and draws the card's Hourly view under it where `weather_chart::hours_fit` holds: the curve, the
  rain per hour and the time axis. Where it does not (a card of one row), the hours become columns
  (`weather_week::hour_columns`): from the running hour, each with its time, its icon and its temperature alone, in
  the week's form of one line only (`plan(..., one_line)`). A card too low even for that (the CYD's double card) takes
  the forms of `forecast_tile.h` with the same columns and no pill. The card a tap opens starts on Hourly.
- A thermostat tile of more than one row (`climate_tile.h`) has two groups: the number between - and +, and a
  bar with one segment per mode. Off is not on the bar; the tile's circle switches the thermostat on and off.
  With room the number stands large with the bar under it; otherwise the stepper and the bar share one row, or
  on a narrow card the bar goes under the stepper. The bar shows heat and cool first and always the mode the
  thermostat is in; what does not fit is behind "…".
- The icon circle's size is `TILE_ICON_SIZE`, the only size of the head a board states; the forecast's
  weather now uses that circle as every other card does.

## Overlays: one frame for every card

`components/smart_display/overlay_card.h` is the frame a card a tap opens gets, and it holds two rules on every
board:

- **The content is never wider than a hand spans** (`ui::control_max_width`, 110 mm of the reference look). A
  thermostat whose − and + sit at the far edges of a ten-inch panel takes two hands. On a CYD and a Guition the
  glass is narrower than the cap, so nothing changes there.
- **What is capped, is centred**: left to right by `overlay_card::frame`, top to bottom by
  `overlay_card::centre(root, pinned)`, which leaves the first `pinned` children (the back key and the name)
  where they are: the card's top bar stays at the top, the content under it sits in the middle. A page that
  places itself rather than hanging on `centre` keeps the same rule in its own arithmetic and the same
  condition, "only when more than a finger is left over": the effects page in `place()`, the colour card in
  `light_controls::place`. One behaviour, one rule, wherever it is written.

A card that is a *picture* or a *graph* asks for `overlay_card::picture` or `overlay_card::graph` and is not
capped: the media card's cover art, a camera's image and a day of a sensor are nicer the bigger they are, and
none of them is worked with a finger across its whole width. What such a card *does* work with a finger keeps a
hand's width all the same and stands in the middle of the card: `overlay_card::reach(card_width, room)` gives
back the x and the width for that row. So on a ten-inch panel the graph runs from edge to edge while the range
keys under it, the volume slider of a player and the words of a track stay within one hand.

A picture has a second ceiling that a drawing does not: what the add-on will hand over. A media player's cover is
cut, rounded and resized by the app to exactly the size the card asked for, and the screen draws what comes back one
to one, so a square larger than `picture_legacy.COVER_SIZES[1]` stays empty - the app answers such a request with
nothing at all, and an add-on older than the firmware never grows its ceiling. `media_card::Metrics::cover_max()`
holds the same number and `tests/test_media_card.py` keeps the two equal; raising it is a change in both, the app
first.

A full-screen backdrop behind a card keeps the page covered, and it **takes every press**: LVGL looks on under
an overlay that takes none, so a tap in the room a narrow card leaves would reach the tiles and the page keys
behind it. The effects page and the colour card do the same on their own roots.

Anything a finger must hit keeps at least `ui::touch_min()` (7 mm of glass, from the board's density) as its
touch area, however thin it is drawn: `overlay_card::touchable(object, drawn_thickness)` grows the click area
instead of the drawing, so a blind's slider on a small panel stays usable. A key in the last row of a card that
fills the glass also takes the strip between it and the glass's bottom edge (`detail_reach_down`): a finger aimed
that low lands on the strip as often as on the key, and a touch panel reads a press near its edge a few pixels
further out. The history card's range keys do this.

## Designing a card or a page here

Every card is drawn on glass we have never seen: 2.8 to 10 inches, 143 to 294 dpi, landscape, portrait
and everything between. A design that was drawn for one panel and then patched for the next is how the
climate card ended up as six tables of pixels, and how a light's effects page pushed its sliders off a
800 x 480 screen. These are the rules that keep that from happening again. They are about **how to
think about a design**, not about which pixel goes where.

**Build a component, not a screen.** A card is two parts: a header of pure arithmetic that says where
everything goes (`media_card.h`, `climate_card.h`, `effects_page.h`'s `place()`), and a draw step in
`runtime_tiles.h` that hangs LVGL objects on those numbers. The arithmetic knows nothing about LVGL or
ESPHome, so `tests/test_*_card.cpp` can check every shape on a PC in a second. If you cannot test a
layout without a board, it is not a component yet.

**Ask the area, never the board.** The only things a layout may read are the width and height it was
given, the density and the look (`ui::`), and the content itself. There is no `if (board == guition)`,
no `if (width == 480)`, and no substitution in a board file that positions something the shared tree
draws. A board file says what the hardware is and how dense it is; everything else is derived.

**Sizes are physical.** `ui::px(n)` is a design size in the reference look's pixels, scaled to this
panel. `ui::mm(n)` is for anything the human body decides: `ui::touch_min()` (7 mm) for what a finger
must hit, `ui::column_gap()` between two columns, `ui::control_max_width()` (110 mm) for a row of
controls that must stay inside one hand's reach. A number that is neither a design size nor a physical
one is usually a mistake.

**More pixels is not more room.** A denser panel draws the same design larger, so what a card has to
work with is what is left after that scaling, not what the resolution suggests. The Waveshare's
800 x 480 is *shorter* than a Guition's 480 x 480: 55 mm of glass against 71, with every letter, key and
icon 28 % bigger. A stack drawn on the Guition and moved over therefore ran out of height on the
board that sounds bigger, and the weather card's coming days came out 51 px tall with five rows in
them (2026-09-21). Ask the area for its height, and try the *shortest* glass first, never the widest.

**Say what may give, and in what order.** A stack that must fit calls `ui::shrink({...}, over)` with
its blocks, each with the least it can be and how much of the stack one of its pixels is worth. The
*order is the design decision*, and every card makes its own: a robot gives up its portrait before its
keys, a thermostat its status word before its modes, the effects page its rows before its sliders.
And the concessions are **states, not a ratchet**: a card that has given up a whole block has room for
the small things again. So write the states down in the order you would like them, try them in turn and
take the first that holds everything, instead of giving one thing after another and never taking
anything back. The weather card turns the order around: its arrangements go from the richest (the attributes as tiles)
to the barest (the Daily | Hourly key in the top card), and it takes the richest whose forecast still reaches
its rain row. Write the order down in a comment with the reason. Nothing may ever be drawn past the glass: if the
cascade runs out, the last resort is scrolling or leaving content out, never overflow.

**Every page a tap opens has one top bar.** A tile's card, the effects page, a light group, the media library, the
settings page, a plugin's card and a camera build their back key, their name and their keys at the right with
`detail_bar.h` (`detail_bar::make`, or `detail_bar::place` for parts declared in the core). The bar stands on the glass,
not on the card: a card of controls is only a hand wide on wide glass, but its back key keeps the glass's top left
corner, so a finger going a page deeper and back finds it where it was. A key of a card's own in the bar (a power key,
a battery) takes `detail_bar::right_slot`, never a position of its own.

**Does a list not fit? Then it gets a pager, the way the settings page has one.** A stack of items that
is one too long is not a reason to squeeze the items: a row that falls under the height of its own
letters is unreadable on every board, and one drawn over the next is worse than one a tap away. So a
list of items that repeat (settings rows, the effects of a light) shows as many as
fit at their honest minimum and puts the rest on a next page, with the same chevrons-and-dots pager as
the tile pages: one component, `page_bar.h`, always across the foot of the glass where the tile pages have it
(`page_bar::make`, `settings_screen::fitting_rows`).
Reserve the pager's room only when there is really a second page, so a list that just fits keeps its
one page. And when a page turns, make only the rows again, not the card around them.

**Let the shape choose the form.** Screens differ more in *proportion* than in size. A card that is one
column on a square panel should stand in two on wide glass, because the height it lacks is width it
has: the cover card's sliders, the effects page's speed and intensity, the media card's art beside its
texts. Decide on the ratio of the area (`width * 2 >= height * 3`), never on a pixel count or a board
name, and keep one code path that both forms come out of.

**Prefer LVGL's own layout where it fits.** The tile grid is an LVGL grid (`lv_obj_set_grid_dsc_array`),
so LVGL divides the page and we only say which cell a card takes. Flex rows with `flex_grow` and
`min_width`/`max_width` in `ui::px()` do the same for a row inside a card. Computed coordinates are for
what LVGL cannot express, not for what is easier to write today. Watch the cost, though: a widget that
clips its children to a rounded corner makes LVGL allocate a layer of tens of kilobytes on every
redraw, which a board without PSRAM cannot pay. And asking LVGL where something ended up
(`lv_obj_update_layout`) lays out every object on the screen, so a card that can say where its parts go
by arithmetic should: compute it once, place the parts, and when something changes make only those
objects again - the day rows of a page, not the cards around them.

**Reuse the frame.** Anything a tap opens goes through `overlay_card`: the padding, the cap, the
centring, the two-column split and `touchable()` are there so that a new card inherits the rules
instead of restating them. A fix that belongs to all cards belongs in that file, once.

**Text is not a fixed width.** The firmware speaks ten languages, and a German or Polish label is
often half again as long as its English original ("Standby" against "Bereitschaftsmodus"). So: never
size a column to an English word, ask the font for the line height instead of assuming one
(`lv_font_get_line_height`), give every label a long mode (dots or scroll) and enough room that the
dots are rare, and prefer a layout that can take a longer word over one that looks perfect in English.
Check a card in English and in one long language before calling it done. The words themselves come
from `screen_text` (`docs/TRANSLATING.md`); state words, units and entity names come from Home
Assistant and are never composed in the firmware.

**Prove it before you flash it.** A new card ships with a test that walks every shape it can land on
(zero to six rows, one to three columns, 240 x 320 to 1024 x 600) and asserts that nothing leaves the
area and nothing a finger needs falls under `ui::touch_min()`. Then render it on every board, lying down and
standing up (`tools/render/run.py`, docs/ADDING_A_BOARD.md step 5), and look at it. A test says it fits; only the
render says it is worth looking at.

## What the screen tells the add-on

A screen reports two diagnostic sensors (firmware 0.2.80+): **Screen layout**, `800x480 3x3 217dpi standard`
(the canvas after rotation, the grid, the density, the look), and **Screen board**, the key of its board file. Since
firmware 0.53.0 its answers also carry the grids it takes ("The grid a screen is given" above), and the grid of its saved
layout is the one it runs on once that layout reached it.
The add-on (`core.shape_of`, `core.grid_of`) takes what the screen says first, then the board the screen's
profile YAML builds from (`screen_manager/app/boards.json`, written from the board files by
`tools/generate_board_shapes.py`), and the smallest screen there is when it knows nothing. Firmware from
before the sensors says nothing, and every screen that ran it is a two by three board. The editor draws the
mockup at that aspect with that grid and the top bar at that density, and places tiles on it; a save, a tile
event and the layout sensor count rows, columns and pages the same way. The mockup's page has the glass's
proportions: the top bar down to where the tile area starts (`SCROLL_Y`), the grid's margins and gaps, and the
page bar (`PAGE_BAR_H`) once the layout has more than one page, all from `boards.json`, so a card is as high
against its page as on the screen (`cardHeight` in `web/src/model/ui-scale.ts`).
The page is never wider than the editor's room for it on a narrow page (`cap` in `stores/canvas.ts`, the full editor on
a phone): a wider page made an iPhone's Home Assistant app draw the whole editor smaller.

Inside a card the mockup draws in the glass's own pixels too, scaled by the page's zoom: the board's corner
(`TILE_RADIUS`), padding, icon circle and fonts from `boards.json` (`fonts.icon` is the card's icon face,
`spacing.radius` its corner), written in the screens' Roboto at the firmware's weights (a name is 700, a line 400),
and every part where the firmware puts it. `web/src/model/card-layout.ts` ports a card of one row (`head_row`,
`name_font`, `center_icon`, which steps an icon down to the keys' face where its ink does not fit its circle and
centres it on that ink, by the box ESPHome built at the board's face and bits a pixel (docs/ICONS.md, "An icon in its
circle"), and the control at a wide card's right, `layout_panel`); `tall-layout.ts` a card more than a row high
(`tall_tile.h`, `climate_tile.h` and `render_tall`); `media-layout.ts` a player over a whole page (`media_card.h`). A name too long
for its room is cut with the three dots LVGL writes, measured in Roboto. `tests/test_editor_parity.py` holds the
heads to the WebAssembly build on every board (`CardHead`) and the tall, thermostat and media layouts to the C++ on a
sweep of rooms (`TallGeometry`). A card carried in a drag keeps all of it: it is carried in a copy of its glass.

## What is still open, and the way it becomes durable

- The sizes in `runtime_tiles.h` and the metric tables of the settings, effects, media and light cards go
  through `ui::px()` one by one. The durable form is LVGL's own: flex rows and columns with `flex_grow`,
  `min_width`/`max_width` in `ui::px()`, and `LV_EVENT_SIZE_CHANGED` for a card that changes shape with
  its width. The first component to rebuild that way is the tile row (circle | text column | panel); the
  forecast strip and the clock follow.
- The light and fan card was the first of these to go: since 0.2.94 it is `light_card.h` with the standing
  slider, and its eight sizes left every board file (with the five of the colour key it carried). The alert is
  laid out on the glass (`screen_alert::layout`, firmware 0.2.103+), and the touch test takes its few sizes from the
  look (`TOUCH_TEST_*` in `packages/looks/`) and places its crosses from the corners of the canvas, so neither reads
  a pixel from the board file.
- A card with two groups (the colour card: brightness and colour; climate: setpoint, modes, fan) could stand in
  two columns on wide glass instead of one capped column. Same components, another flex flow.
- Which way a screen hangs when it starts is chosen when it is set up (firmware 0.2.92+). Tessera writes one
  substitution into the profile, `LVGL_ROTATION`, the way it writes the language: `ROTATION_LANDSCAPE` for a screen
  lying down and a quarter further for one standing up. Since firmware 0.53.0 the editor stands a screen whose glass
  is not square up or lays it down later: the layout's `begin` says `upright`, the screen keeps the way in its
  preferences and starts again once (`runtime_tiles::hang`), because every size it measures from its canvas is
  measured at its start, and at that start it turns to that way before anything is measured (`hang_at_boot`). The
  app keeps which way each screen is to hang (`screen_manager/app/screen_hang.py`) and sends it with every layout, so
  a screen whose preferences were wiped is turned back. The screen picks the grid of the way it hangs at boot
  (`runtime_tiles::grid_select`).
- The calibration wizard of a resistive panel (the CYD; capacitive glass reports absolute coordinates and is
  never calibrated) works on the canvas the person is looking at, and measures rather than derives. Every tap
  gives it two numbers: the panel's raw reading, and the point the screen itself reported for that same touch
  through ESPHome's own turn. Five taps say what the whole chain does, so the wizard never has to work out what
  a rotation, a mirror or a swapped axis did, which is an arithmetic that was right lying down and upside down
  standing up. The correction it fits describes the panel, so one made standing up is within about ten pixels
  lying down, measured on the bench.
- Turning with the Rotation setting follows the shape (firmware 0.2.80+): a half turn keeps the canvas, the grid
  and the whole size table, so every board offers it; a quarter turn only a square screen
  (`settings_screen::quarter_turns`, set from `PANEL_W == PANEL_H` at boot). A quarter turn on other glass is a
  different grid, and a layout made for six cells does not fit four, so that is the editor's standing up or lying
  down above, which lays the layout out on the other way's grid first, and never the screen's own setting. The shared
  tree applies the angle on top of the way the screen hangs (`runtime_tiles::base_turn`), and each board's Rotation
  select offers the angles its glass allows.
- The lab boards (`packages/boards/lab-*.yaml`) are generated and disposable; a real board gets a hardware
  section checked on glass and an entry in `boards.yaml`.


### A cover's controls by its room

A cover tile with its slats chosen (and, on a screen that says `cover_rows` in its hello, a cover tile one row high or
of one cell with any control chosen) lays its controls out by the room its card has. `cover_tile::layout` takes the
richest tier that fits, measured in the look's finger (`ui::touch_min`, 7 mm) and fonts, never a board's name:

| Tier | What the card draws | Where it fits |
| --- | --- | --- |
| `COLUMNS_KEYS` | position and slats standing side by side, open/stop/close in a row under them | a tall card with room for a row of keys too |
| `COLUMNS_SIDE` | the same, the keys stacked beside the sliders | a card wider than tall |
| `COLUMNS` | the two standing sliders (or key stacks), a caption under each | a card two sliders high |
| `ROWS` | each group lying in a row of its own: bars, as Home Assistant stacks its tile features | a low card two rows high |
| `SWAP` | one row and a key that turns it from the primary control to the slats and back | a card one row high |

A bar or a key may be drawn at 85 % of a finger (`cover_tile::bar_height`, the size of the tile's own bars) where a
whole finger does not fit; its touch area keeps the finger's size. A card one row high lays its controls only (two thin
standing sliders beside a name read worse than two bars). A card at least twice as wide as high puts its heading at the
left where that gives the controls a richer tier and the whole name fits the left half. Where nothing fits, the card is
the one it is without them, and the cover's card keeps every control. Open, stop and close come with a positional blind
only where the room holds them too. A tile that grows by its edge gets the slats suggested where the blind has them
(docs/CATALOGUE.md, "A tile that grows"), and the tip beside it lets the user keep, change or drop them.

The slats of a tilt slider are drawn at the angle the blind stands at (`cover_tile::slats`, `cover_paint::slats_draw`):
flat when open, nearly upright and overlapping when closed, in a pale tint behind the slider's accent handle. The
slider draws them itself, so they turn with every value without objects of their own; the tile, the cover's card and a
cover group's page share the one drawing (`cover_paint.h`). The editor lays the card out with `model/cover-tile.ts`, a
port that `tests/test_editor_parity.py` compares with the C++ on a sweep of rooms.

The tile and the card share `cover_slider`, `cover_bar`, `cover_tilt_keys` and `cover_position_action`. A standing
position slider fills the closed part of the blind, and so does a lying one, from the left, as Home Assistant's
cover-position feature does (its slider is `inverted`); a lying tilt bar has its open end at the left for the same
reason. A cover group's page draws its covers' bars the same way, and its covers take the group tile's `tilt_open`. The tile uses the existing
captured slider lifecycle, so a lost press cannot send an action. Capability and pending checks run again when an
interaction commits.
