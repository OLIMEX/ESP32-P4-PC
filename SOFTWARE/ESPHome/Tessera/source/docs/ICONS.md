# Icons: the fixed set and a screen's own

Every screen carries a fixed set of Material Design icons, compiled into its firmware (`screen_manager/app/tile_icons.py`,
written into `packages/core.yaml` by `tools/generate_icons.py`). A screen with more than 4 MB of flash can take more,
chosen per screen in the editor: Screen settings, Icons, up to 500 icons in all.

## What it costs

An icon is a bitmap in the firmware, once for each font that carries it, so it costs more on a sharper screen. The fonts
are sized by the glass's density. One hundred extra icons, in the three fonts below, take about 95 KB on a Guition 4848S040
and more than 250 KB on a Tab5. A board with 4 MB of flash is close to its budget (docs/RELEASING.md, step 2), so it has no room for its own icons and shows a sentence instead of the list.

500 is a limit of its own choice, so the flash stays free for what comes next: it fits every board with 8 MB or more. The
fixed set counts towards it (`tile_icons.MOST_ICONS`, `tile_icons.room()`).

## An icon in the fixed set

The set is one list, `screen_manager/app/tile_icons.py`, and everything else is written from it. An icon goes into one
of its three parts by what it is for:

- `GROUPS`: an icon the editor's picker offers, with its group and an English label. Its label is also a text of the
  editor: a key under `addon.icons.names` in `screen_manager/translations/en.json`, named by `tile_icons.label_key`
  (docs/TRANSLATING.md).
- `FIXED`: an icon the firmware draws by itself (a key, a state, the weather), which the picker does not offer.
- `HA_DEFAULTS`: one of Home Assistant's own default icons for a domain, so a tile shows the icon Home Assistant
  shows (AGENTS.md, "Home Assistant is the reference"). Read the name from Home Assistant's `icons.json` of that domain.

The name and the codepoint are the font's: `fonts/materialdesignicons-webfont.ttf` is the font every board is built
from, and the generator refuses a name whose codepoint is not the font's, or a codepoint the set has twice. A domain's
own icon, the one a tile shows without a choice (`DEFAULTS`), also goes into the big font of a full-page card
(`BIG_GLYPHS`, made from `DEFAULTS` and a few more).

Then `tools/generate_icons.py` writes what follows from the list, and `--check` fails while any of it is out of date
(`tools/check.sh` runs it):

- `packages/core.yaml`: the glyphs of every board's icon fonts (the card font as the anchor `&tile_icons`, the smaller
  sizes reusing it, the big font its own `&tile_icons_big`);
- `components/smart_display/tile_icon_names.h`: the firmware's table of names, by which a Home Assistant action (an
  alert's `icon: doorbell`) names an icon;
- `web/src/assets/tile-icons.woff` and `web/src/model/icon-ink.json`: the editor's font of the set and each glyph's
  outline, where the browser draws it;
- `web/src/model/icon-glyphs.json`: the box ESPHome builds around each glyph of the set at every board's icon face and
  keys' face, so the mockup sizes and places an icon in its circle as the screen does (below, "An icon in its circle");
- `screen_manager/app/mdi_icons.json` and `web/src/assets/mdi-all.woff`: every icon of the font, for a screen's own
  icons, and `screen_manager/app/mdi_glyphs.json`, their boxes at the faces of the boards that take icons of their own;
  they change only with the font, a board's faces or the add-on's ESPHome.

`tests/test_tile_icons.py` holds the set to the fonts of every board (each glyph once, every icon font carrying it, the
big font its subset) and every icon the firmware draws by its codepoint to the set; when a domain's own icon or a
built-in tile's changed it also asks for `tests/fixtures/tile-icons.json`, which the editor's preview reads the firmware's cards against. The
editor's font is part of its build, so run `cd web && npm test && npm run build` and commit `screen_manager/app/static`
with it.

What it costs: every board carries the whole set, in each font, so an icon costs flash on every screen, the 4 MB boards
too (above, "What it costs"); their budget is the firmware check's at a release (docs/RELEASING.md, "Flash budget of the
CYD and every 4 MB board"), and an icon that a few screens want is better one of their own. The set also counts towards
`tile_icons.MOST_ICONS`: each icon in it is one fewer a screen may choose of its own (`tile_icons.room()`).

The places an icon in the set touches:

- `screen_manager/app/tile_icons.py` (`GROUPS`, `FIXED` or `HA_DEFAULTS`; `DEFAULTS` and `BIG_GLYPHS` for a domain's own)
- `screen_manager/translations/en.json` (`addon.icons.names` for a pickable icon, and its group's under
  `addon.icons.groups` when the group is new)
- what `tools/generate_icons.py` writes: `packages/core.yaml`, `components/smart_display/tile_icon_names.h`,
  `web/src/assets/tile-icons.woff`, `web/src/model/icon-ink.json`, `web/src/model/icon-glyphs.json`
- `tests/fixtures/tile-icons.json`, when a domain's own icon or a built-in tile's changed
- the editor's build, `screen_manager/app/static`

## An icon in its circle

A card's icon stands in a circle, and the screen decides two things about it there (`center_icon` in
`components/smart_display/runtime_tiles.h`). Where the corners of the icon's ink reach past 78 % of the circle, it
takes the keys' smaller icon face instead (an air conditioner fills its whole box, a thermometer does not). And it
stands on the middle of its ink, not of its letter box: LVGL centres the label in the circle and `center_icon` moves it
by the middle of the ink, so the ink's left edge stands at half the circle less half the ink (a play triangle a sixth
of its width to the right, as every player shows it).

The ink is the glyph's box as ESPHome built it into the firmware, and nothing else gives that box: FreeType hints the
Material Design Icons font by itself (the font brings no instructions), a font of 1 or 2 bits a pixel sets fewer
pixels than one of 4, and since ESPHome 2026.11 a glyph is cropped to the pixels it sets. The box around the glyph's
outline was a pixel or two apart from it for a third or more of the icons on every board, and for 1 to 42 icons a
board the editor took another face than the screen. So the box is asked of ESPHome itself:
`screen_manager/app/glyph_boxes.py` calls ESPHome's `glyph_to_glyphinfo` with the font, the face's size and its bits a
pixel, and nothing in the repository works it out a second time.

- `tools/generate_icons.py` writes the boxes of the fixed set at every face a board draws an icon in a circle with
  (`fonts.icon` and `fonts.icon_mini` of `boards.json`, at the board's `icon_bpp`, which `tools/generate_board_shapes.py`
  reads from `FONT_ICON_BPP`) into `web/src/model/icon-glyphs.json`, and every icon of the font at the faces of the
  boards that take icons of their own into `screen_manager/app/mdi_glyphs.json`. A box is two characters, its width
  and its height: the fixed set adds about 23 KB to the editor (13 KB gzipped), the add-on's table is about 440 KB.
- It needs ESPHome at the add-on's version (`screen_manager/Dockerfile`) and refuses another, because another version
  builds some boxes a pixel apart: `pip install esphome==<that version>` brings the `freetype-py` it renders with.
  With 10 cores it takes under a minute, `--check` too. CI's checks job installs that ESPHome.
- The editor (`circleIcon` in `web/src/model/card-layout.ts`) reads the box for the board's face and bits, takes the
  face `center_icon` takes and puts the ink where it puts it; the browser draws the glyph from its outline
  (`icon-ink.json`) and moves it by the difference. For a face the tables do not hold (a shape stored by an older app
  without its fonts or bits, a board this app has no shape of) it estimates the box from the glyph's outline, and says
  so (`built` false).
- A screen's own icons get their boxes from the add-on: the icons page's view (`screen_icons.py`, `glyphs`) carries the
  part of `mdi_glyphs.json` the screen's board needs, and `web/src/stores/screenIcons.ts` hands it to the editor
  (`knowGlyphs`). The app's image has ESPHome but not the font file, so the app reads the table and never renders.
- `tests/test_icon_glyphs.py` holds it: every glyph of the set, on every board's faces and bits, in the board's circle
  and a small card's, takes the same face and stands at the same place in the editor as in runtime_tiles' own
  `center_icon`, compiled against a font that answers with the glyph ESPHome builds. `tests/test_editor_parity.py`
  (`CardHead`) holds the face and the box of the bulb to the WebAssembly preview on every board.

A screen built with another ESPHome than the add-on's (a Device Builder of its own, a build server) can have a box a
pixel apart, and the editor shows the add-on's.

The places a change of this touches: `glyph_boxes.py`, `tools/generate_icons.py` and what it writes (above),
`circleIcon` in `card-layout.ts`, `tests/test_icon_glyphs.py`, and the editor's build, `screen_manager/app/static`.

## An icon in a text

The text fonts carry letters and no pictures, so an emoji in a text (a birthdays calendar writes "🎂 Anna") was an empty
box on the screen. Two rules now hold for every text the add-on sends a screen to show:

1. A known emoji becomes an icon of the fixed set.
2. A character the screen cannot draw and that no icon stands for is left out, with the space it leaves.

No font and no glyph was added for it. The parts:

- **The firmware draws.** `components/smart_display/text_icons.h` hangs an icon font behind each of the five text fonts
  as LVGL's own `fallback`, once at boot and the same for every board (`text_icons::bind` in the boot lambda of
  `packages/core.yaml`). LVGL asks the fallback for a character the text font lacks, and ESPHome's font engine draws
  the glyph of the font that had it, on the text's own baseline. Each text font gets the tallest of the three icon
  fonts that carry the whole set (`materialdesign_icons`, `materialdesign_icons_mini`, `watch_icon`) that is not
  taller than its line, so an icon never reaches out of its line. LVGL has no offset for a fallback's glyphs: the icon
  stands where the icon font's own metrics put it, which is on the baseline with its top about at the height of a
  capital. `tests/test_text_icons.cpp` holds the choice.
- **The screen says so.** A firmware that does this says `text_icons`, in its Screen features sensor
  (`settings_screen::features`) and in its hello's features, which is what the add-on reads while the screen is
  connected (`core.draws_text_icons`).
- **The add-on does the mapping.** `screen_manager/app/drawn_text.py` holds the one table, `EMOJI`: an emoji and the
  name of the icon that stands for it. `core.words` writes that icon's own character (its codepoint, U+F0000 and up)
  in place of the emoji when the screen being written for says `text_icons` and carries the icon
  (`tile_icons.carried`), and leaves the emoji out otherwise. An older firmware therefore gets the text without the
  emoji, and nothing else changes for it. The hearts the fonts lack become the heart they have.
- **Every icon of the table is in the fixed set**, which every board carries, so a text reads the same on a board with
  4 MB as on any other (`tests/test_drawn_text.py`). Four icons joined the set for it (a cake, a gift, a party popper
  and a star, under `FIXED`), which is their bitmaps in the icon fonts of every board. A firmware that says
  `text_icons` carries the set as it was when it was built, so an icon that joins the set later for the table is sent
  only to a firmware that has it: give that a word of its own beside `text_icons`, or the older firmware draws a box.

The table is small on purpose: the emoji people write in calendar titles and in names. To add one, add the emoji to
the line of its icon in `EMOJI`, and pick an icon of the fixed set.

What it does not reach: a word the screen sends back to Home Assistant (docs/RESPONSIVE.md, "Fonts"), the titles in a
player's library, a speaker's name, a plugin's own texts, and a text Home Assistant sends the screen itself (an
alert's title from an automation). The editor's mock-up draws a name as the browser does, with the emoji; the firmware
preview draws it as a screen does.

`tools/render/run.py --only emoji` renders a calendar and plain tiles with such titles on a board, for a look at where
the icons stand.

The places a change of this touches: `drawn_text.py` (`EMOJI`), `text_icons.h`, the boot lambda and the hello in
`packages/core.yaml`, `settings_screen::features`, `tests/test_drawn_text.py`, `tests/test_text_icons.cpp`.

## How a chosen icon reaches the screen

Icons are in the firmware, so a change means a build. Three lists per screen (`screen_manager/app/screen_icons.py`, in
`screen_icons.json` in the app's data):

| List | What it says |
|---|---|
| `chosen` | What the person picked. Changes at once. |
| `written` | What the screen's plugins file says, so what its next build brings. |
| `built` | What went onto the screen. What a screen is sent follows this. |

The editor says which is which: a chosen icon that is not on the glass yet waits for a build, and the page has the one
button that does it. A screen shows a chosen icon that it does not have yet as its automatic icon, so nothing is ever
blank. Save, the tile and the layout do not depend on a build.

The icons travel in the screen's plugins file, `<name>.plugins.yaml` (docs/PLUGINS.md), the file this app already writes
and attaches. It gets a `font:` part that extends the three fonts carrying the whole fixed set:

```yaml
font:
  - id: !extend materialdesign_icons
    glyphs: &own_icons
      - "\U000F04CF" # star-circle
  - id: !extend materialdesign_icons_mini
    glyphs: *own_icons
  - id: !extend watch_icon
    glyphs: *own_icons
```

A screen without icons of its own has no such part and builds as it always did. The big font of a full-page card keeps
its short list: a card falls back to the regular icon size there, as it does for any chosen icon.

Four things to keep in mind when you change this:

- ESPHome stops at a glyph it finds twice in a font, so an icon of the fixed set must never be in the file. The list is
  taken against the set whenever it is written, and the file is written again right before every build
  (`ScreenIcons.before_build`), because a release can move an icon into the set.
- A board's own packages can add icons to these fonts too: a board with sound brings a call's keys in
  `packages/features/audio-player.yaml`, to the card font and the small one. `tools/generate_board_shapes.py` reads
  them into `boards.json` (`added_icons`, per font), and the file leaves such an icon out of the fonts that already
  have it and adds it to the others, so the screen can still use it everywhere. A package that extends one of the
  three fonts needs nothing more: the generator finds it, and `tests/test_screen_icons.py` holds the two together.
- The three font ids in `screen_icons.FONTS` are part of a file that lives on people's machines. Don't rename them.
  `tests/test_screen_icons.py` checks they exist.
- A build that fails puts the file back to `built`, so a later update of that screen does not fail on the same list.

The build itself is a build of kind `icons` in the one line (docs/BUILDS.md). **Put on every screen** copies the list to
every screen with room and builds those that differ, as one round: a build that fails ends the ones that still wait, and
a screen that is off keeps its list chosen for later.

A screen built from its own YAML gets the file and the line to add, as for plugins, and that counts as on the screen.

## The editor

`web/src/stores/screenIcons.ts` asks the add-on for the open screen's lists. `web/src/components/ScreenIconsPanel.vue` is
the page (`#/screens/<id>/icons`). The picker of a tile lists the screen's own icons first, then the set, then what every
screen carries beyond the set's groups, on a screen with room for icons of its own.

The list of all icons is `screen_manager/app/mdi_icons.json`, written by `tools/generate_icons.py`, and the page's font is
`web/src/assets/mdi-all.woff`, a fallback behind the set's own font that a browser downloads only for an icon the set lacks.

The firmware preview in the editor uses the fonts it was built with, so it shows a screen's own icon as the automatic
icon, also after the build. The icon picker and the screen itself are right. Alerts that Home Assistant sends keep to the
fixed set, because the firmware looks those up in a table of its own (`tile_icon_names.h`).
