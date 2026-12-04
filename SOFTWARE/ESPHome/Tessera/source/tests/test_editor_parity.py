"""The editor's mockup measures what the screen draws with the firmware's own numbers, ported by hand.

The editor (web/) draws an HTML picture of a screen, and the sizes in it are the firmware's, written a second time in
TypeScript: ui::px and the look (ui_scale.h) in web/src/model/ui-scale.ts, the -/+ pill and the thermostat's mode bar
(runtime_tiles panel_metrics, stepper_keys, climate_tile::bar_room) there too, the top bar (header_bar.h and the look's
fonts) in topbar.ts, a tile's size (page_protocol.h, core.py) in sizes.ts, a card's colour (Tile::active,
tile_controls::accent) in tile-palette.ts, a thermostat's modes (tile_controls::climate_bar_keys) in tall-controls.ts, and
a cover card's layout and its slats (cover_tile.h) in cover-tile.ts, a sensor's graph on a card (render_graph, smooth(),
graph_side, theme::fill_opacity()) in history-preview.ts, the words a card writes where the firmware has a rule for them (tile_controls::temperature_text, humidity_text,
reading_text, status_text, binary_state_text) in tile-text.ts, and what a tap does (tile_controls::tap_route) in
layout.ts's ACTS_ON_TAP and SWITCHES_ON_TAP.
The editor does not read these numbers from the firmware; this test keeps the two the same, the way
tests/test_alert_layout.py does for the alert: it compiles the C++ (the real headers, and the few lines of
runtime_tiles.h that hold the panel's sizes, cut out of it as they stand), runs the real TypeScript through vite-node,
and compares every number on every board's glass, lying down and standing up. Where the firmware decides with LVGL's
own grid (a card's width, the height of a cell), the WebAssembly build of runtime_tiles.h answers (web/wasm).

The firmware is the truth: a difference is fixed in the TypeScript.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import core  # noqa: E402
import header_bar  # noqa: E402
import profiles  # noqa: E402
from firmware_sources import runtime_source  # noqa: E402

WEB = ROOT / 'web'
VITE_NODE = WEB / 'node_modules/.bin/vite-node'
WASM = WEB / 'src/wasm/firmware_preview.wasm'
# A tile's panel is compiled on its own (tile_panel.cpp): read with the header, as it was part of it.
TILES = runtime_source() + (ROOT / 'components/smart_display/tile_panel.cpp').read_text()


def need(found, what):
    """A tool the test needs: skipped without it on a laptop, a failure in CI, where a skip would prove nothing."""
    if found:
        return found
    if os.environ.get('CI'):
        raise AssertionError(f'{what} is missing, and CI must run the editor parity test')
    raise unittest.SkipTest(f'{what} is missing')


def compiler():
    return need(shutil.which(os.environ.get('CXX', 'clang++')) or shutil.which('g++'), 'a C++ compiler')


def node():
    """vite-node from web/node_modules. Without them the test waits for them: tools/check.sh runs the Python tests before
    its npm ci, and this test again after it with EDITOR_PARITY set, where they must be there (CI included)."""
    need(shutil.which('node'), 'node')
    if VITE_NODE.exists():
        return VITE_NODE
    if os.environ.get('EDITOR_PARITY'):
        raise AssertionError('web/node_modules is missing: cd web && npm ci')
    raise unittest.SkipTest('web/node_modules is missing (cd web && npm ci); tools/check.sh runs this test after its npm ci')


def shapes():
    """Every board's shape as the add-on hands it to the editor (core.board_shape), lying down and standing up; one of
    each distinct glass, grid, density, look, fonts and spacing."""
    seen, out = set(), []
    for key, board in core.SHAPES.items():
        if '/' in key:
            continue
        for way in board['orientations']:
            shape = core.board_shape(board, way)
            ident = json.dumps({k: shape.get(k) for k in ('width', 'height', 'columns', 'rows', 'dpi', 'look', 'fonts', 'spacing')},
                               sort_keys=True)
            if ident not in seen:
                seen.add(ident)
                out.append((f'{key}-{way}', key, shape))
    return out


SHAPES = shapes()
PX = list(range(-40, 1301))
REACHES = list(range(0, 1400, 7))
MODES = range(0, 8)
PLACES = ('row', 'tall', 'full')


def cut(pattern, text, what):
    """A piece of runtime_tiles.h as it stands; a firmware that moved it fails here, saying what to update."""
    found = re.search(pattern, text, re.S)
    if not found:
        raise AssertionError(f'runtime_tiles.h: {what} not found; update tests/test_editor_parity.py to where it went')
    return found.group(1) if found.groups() else found.group(0)


def panel_source():
    """The panel's sizes from runtime_tiles.h (LVGL around them, plain arithmetic inside): PanelMetrics, panel_metrics,
    panel_metrics_full, bar_metrics, the inset of a stepper's keys, the finger of a taller card, and render_tall's keys and
    their gap."""
    parts = [cut(r'struct PanelMetrics \{[^}]*\};', TILES, 'struct PanelMetrics'),
             cut(r'inline climate_tile::Metrics bar_metrics\(.*?\n\}', TILES, 'bar_metrics'),
             cut(r'inline PanelMetrics panel_metrics\(bool large\) \{.*?\n\}', TILES, 'panel_metrics'),
             cut(r'inline PanelMetrics panel_metrics_full\(bool big\) \{.*?\n\}', TILES, 'panel_metrics_full')]
    inset = cut(r'inline void stepper_keys\(.*?\)\{\s*const int in=(.*?),d=std::max', TILES, "stepper_keys' inset")
    taller = cut(r'if\(taller\)\{\s*m\.key_h=(.*?);m\.key_w=m\.key_h;', TILES, "a taller card's key")
    # The keys of a card two rows high or more and their gap (render_tall: a cover's keys and slats among them).
    tall_gap = cut(r'inline bool render_tall\(.*?const int gap=(.*?);', TILES, "render_tall's gap")
    tall_touch = cut(r'inline bool render_tall\(.*?const int touch=(.*?);', TILES, "render_tall's touch")
    return ('namespace runtime_tiles {\n' + '\n'.join(parts) +
            f'\ninline int stepper_inset() {{ return {inset}; }}\ninline int taller_key(bool large) {{ return {taller}; }}\n'
            f'inline int tall_gap(bool large) {{ return {tall_gap}; }}\ninline int tall_touch(bool large) {{ return {tall_touch}; }}\n}}\n')


def build_and_run(source, tmp):
    path = Path(tmp) / 'parity.cpp'
    path.write_text(source)
    binary = Path(tmp) / 'parity'
    subprocess.run([compiler(), '-std=c++17', f'-I{ROOT}', f'-I{ROOT / "tests"}', str(path), '-o', str(binary)], check=True)
    return subprocess.run([str(binary)], check=True, capture_output=True, text=True).stdout


def run_ts(body, data, tmp):
    """`body` with the editor's model modules imported, run by vite-node with the editor's own config (its virtual
    modules: the firmware's theme, the texts); `data` is DATA there, and what it prints comes back as JSON."""
    model = WEB / 'src/model'
    (Path(tmp) / 'data.json').write_text(json.dumps(data))
    script = Path(tmp) / 'parity.ts'
    script.write_text(f'''import {{ readFileSync }} from "node:fs";
import {{ cardContent, cardHeight, restContent, modeBar, pillMetrics, tallKeys, uiScale, watchCard, watchPadding, widestSetpoint }} from "{model / 'ui-scale'}";
import {{ barGaps, barLayout, barMetricsFor }} from "{model / 'topbar'}";
import {{ sizeColumns, sizeFor, sizeRows, sizesOn, spanOf, spanOffered }} from "{model / 'sizes'}";
import {{ accent, tileActive }} from "{model / 'tile-palette'}";
import {{ barKeys }} from "{model / 'tall-controls'}";
import {{ ACTS_ON_TAP, SWITCHES_ON_TAP }} from "{model / 'layout'}";
import {{ coverLayout, slats }} from "{model / 'cover-tile'}";
import {{ humidityText, readingText, stateText, temperatureText }} from "{model / 'tile-text'}";
import {{ cardHead, cardLook, cardPanel, cardRoom, circleIcon, inkBox }} from "{model / 'card-layout'}";
import {{ climateLayout, tallAction, tallLayout }} from "{model / 'tall-layout'}";
import {{ mediaLayout }} from "{model / 'media-layout'}";
import {{ vacuumLayout, vacuumMetrics }} from "{model / 'vacuum-tile'}";
import {{ hsRgb, kelvinRgb, levelShown, luminosity, presetSizes, row as presetRow, shows }} from "{model / 'light-presets'}";
import {{ insideMargins, sectionMetrics }} from "{model / 'sections'}";
import {{ cardPoints, GRAPH_FILL, GRAPH_SIDE }} from "{model / 'history-preview'}";
const DATA = JSON.parse(readFileSync("{Path(tmp) / 'data.json'}", "utf8"));
{body}
''')
    out = subprocess.run([str(node()), '--config', 'vitest.config.ts', str(script)], cwd=WEB, check=True, capture_output=True,
                         text=True).stdout
    return json.loads(out.strip().splitlines()[-1])


def cpp_strings(values):
    return ', '.join(json.dumps(v) for v in values)


class Sizes(unittest.TestCase):
    """ui::px and the look, the -/+ pill and the mode bar, on every board's glass."""

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
const out = DATA.shapes.map((shape: any) => {
  const { px, large } = uiScale(shape);
  const bars: Record<string, any> = {};
  for (const place of ["row", "tall", "full"] as const)
    bars[place] = DATA.reaches.map((reach: number) => DATA.modes.map((modes: number) => modeBar(shape, place, reach, modes)));
  return { px: DATA.px.map(px), large, pill: pillMetrics(shape), tall: tallKeys(shape), bars };
});
console.log(JSON.stringify(out));''', {'shapes': [s for _, _, s in SHAPES], 'px': PX, 'reaches': REACHES, 'modes': list(MODES)}, tmp)
            looks = ',\n'.join(f'  {{{shape["dpi"]}, "{shape["look"]}"}}' for _, _, shape in SHAPES)
            cls.cpp = build_and_run(f'''#include "screen_text_en.h"
#define THEME_TEST
#include "components/smart_display/ui_scale.h"
#include "components/smart_display/climate_tile.h"
#include <cstdio>
#include <string>
{panel_source()}
struct Look {{ int dpi; const char *look; }};
static const Look LOOKS[] = {{
{looks}
}};
static const int PX[] = {{{', '.join(map(str, PX))}}};
static const int REACHES[] = {{{', '.join(map(str, REACHES))}}};
using namespace runtime_tiles;
int main() {{
  for (const auto &l : LOOKS) {{
    ui::configure(l.dpi, l.look);
    std::printf("look %d %d %d %d %d", ui::large() ? 1 : 0, ui::touch_min(), ui::control_max_width(), ui::column_gap(), ui::cell_height());
    for (int mm = 0; mm <= 40; ++mm) std::printf(" %d", ui::mm(mm));
    std::printf("\\npx");
    for (int n : PX) std::printf(" %d", ui::px(n));
    // The pill of a wide card's -/+ (layout_panel: m.key_h + 2) and its round keys (stepper_keys).
    const int height = panel_metrics(ui::large()).key_h + 2, in = stepper_inset();
    std::printf("\\npill %d %d %d\\n", height, in, std::max(1, height - 2 * in));
    std::printf("tall %d %d\\n", tall_touch(ui::large()), tall_gap(ui::large()));
    // The mode bar's finger: the panel's key on a card of one row, a taller card's key, the full card's (by its cell).
    PanelMetrics row = panel_metrics(ui::large()), tall = row;
    tall.key_h = taller_key(ui::large());
    const climate_tile::Metrics fingers[] = {{bar_metrics(row, ui::large()), bar_metrics(tall, ui::large()),
                                              bar_metrics(panel_metrics_full(false), ui::large()), bar_metrics(panel_metrics_full(true), ui::large())}};
    const char *names[] = {{"row", "tall", "full_small", "full_big"}};
    for (int f = 0; f < 4; ++f) {{
      std::printf("bar %s %d %d", names[f], fingers[f].touch, fingers[f].inset());
      for (int reach : REACHES)
        for (int modes = 0; modes < {len(MODES)}; ++modes) {{
          const int r = std::min(reach, ui::control_max_width());
          const int room = climate_tile::bar_room(fingers[f], r, modes);
          std::printf(" %d:%d", room, climate_tile::bar_width(fingers[f], r, room, f != 0));
        }}
      std::printf("\\n");
    }}
  }}
}}
''', tmp)

    def firmware(self):
        """{shape index: {'look': [...], 'px': [...], 'pill': [...], 'bar': {name: (finger, inset, [(room, width)])}}}."""
        out = []
        for line in self.cpp.splitlines():
            tag, *rest = line.split()
            if tag == 'look':
                out.append({'look': [int(v) for v in rest], 'bar': {}})
            elif tag == 'px':
                out[-1]['px'] = [int(v) for v in rest]
            elif tag == 'pill':
                out[-1]['pill'] = [int(v) for v in rest]
            elif tag == 'tall':
                out[-1]['tall'] = [int(v) for v in rest]
            elif tag == 'bar':
                name, finger, inset, *cells = rest
                out[-1]['bar'][name] = (int(finger), int(inset), [tuple(int(v) for v in cell.split(':')) for cell in cells])
        self.assertEqual(len(out), len(SHAPES))
        return out

    def test_px_and_the_look_are_ui_scale(self):
        for (key, _, shape), fw, ts in zip(SHAPES, self.firmware(), self.ts):
            self.assertEqual(ts['px'], fw['px'], f'{key}: uiScale().px is not ui::px')
            self.assertEqual(ts['large'], bool(fw['look'][0]), f'{key}: uiScale().large is not ui::large()')

    def test_the_pill_of_a_wide_cards_stepper(self):
        for (key, _, shape), fw, ts in zip(SHAPES, self.firmware(), self.ts):
            pill = ts['pill']
            self.assertEqual([pill['height'], pill['inset'], pill['key']], fw['pill'], f'{key}: pillMetrics')

    def test_a_taller_cards_keys_are_render_talls(self):
        # A cover's keys and slats on a card two rows high or more (CoverTilePreview), and their gap.
        for (key, _, shape), fw, ts in zip(SHAPES, self.firmware(), self.ts):
            self.assertEqual([ts['tall']['touch'], ts['tall']['gap']], fw['tall'], f'{key}: tallKeys')

    def test_the_mode_bar_fits_as_many_modes_as_climate_tile(self):
        for (key, _, shape), fw, ts in zip(SHAPES, self.firmware(), self.ts):
            for place, name in (('row', 'row'), ('tall', 'tall')):
                finger, inset, cells = fw['bar'][name]
                mine = [bar for row in ts['bars'][place] for bar in row]
                self.assertEqual({(b['finger'], b['inset']) for b in mine}, {(finger, inset)}, f'{key} {place}: finger and inset')
                self.assertEqual([(b['room'], b['width']) for b in mine], cells, f'{key} {place}: room and width')
            # A card over the whole page takes the full card's keys by its cell's height (layout_panel:
            # panel_metrics_full(w.base_height>80)); which one that is, the grid of the firmware says
            # (Grid.test_a_full_cards_finger_follows_its_cell). Here both match the same rule.
            mine = [bar for row in ts['bars']['full'] for bar in row]
            fingers = {fw['bar'][n][0]: n for n in ('full_small', 'full_big')}
            self.assertIn(mine[0]['finger'], fingers, f'{key} full: the finger is neither of panel_metrics_full')
            finger, inset, cells = fw['bar'][fingers[mine[0]['finger']]]
            self.assertEqual([(b['room'], b['width']) for b in mine], cells, f'{key} full: room and width')
            self.assertEqual({b['inset'] for b in mine}, {inset}, f'{key} full: inset')

    def test_the_touch_minimum_is_seven_millimetres(self):
        # modeBar's taller finger works ui::touch_min() out itself; the C++ does so with ui::mm(7).
        for (key, _, shape), fw in zip(SHAPES, self.firmware()):
            self.assertEqual(fw['look'][1], (shape['dpi'] * 7 + 12) // 25, key)
            self.assertEqual(fw['look'][1], fw['look'][5 + 7], key)


class Grid(unittest.TestCase):
    """What LVGL's grid makes of a card (runtime_tiles rest_content_width, base_height), from the WebAssembly build."""

    @classmethod
    def setUpClass(cls):
        need(shutil.which('node'), 'node')
        need(WASM if WASM.exists() else None, 'web/src/wasm/firmware_preview.wasm')
        screens = []
        for key, _, shape in SHAPES:
            tiles = lambda size: [{'entity': 'switch.parity', 'name': 'Lamp', 'state': 'on', 'a': {}, 'slot': 0,
                                   'o': core.screen_options({'entity': 'switch.parity', 'options': {'size': size}}, {}, 'on') or {}}]
            sizes = ['single', 'full'] + (['wide'] if shape['columns'] >= 2 else [])
            screens.append({'key': key, 'width': shape['width'], 'height': shape['height'], 'columns': shape['columns'],
                            'rows': shape['rows'], 'dpi': shape['dpi'], 'layouts': [{'key': size, 'tiles': tiles(size)} for size in sizes]})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screens.json'
            path.write_text(json.dumps(screens))
            out = subprocess.run(['node', str(WEB / 'wasm/layout_audit.mjs'), str(path)], check=True, capture_output=True, text=True).stdout
        cls.cards = {}
        for report in json.loads(out):
            if 'error' in report:
                raise AssertionError(f"{report['screen']}: {report['error']}")
            objects = {o['id']: o for o in report['objects']}
            box = objects[report['cards'][0]['object']]
            cls.cards[(report['screen'], report['layout'])] = (box['x2'] - box['x1'] + 1, box['y2'] - box['y1'] + 1)
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
console.log(JSON.stringify(DATA.shapes.map((shape: any) => ({
  content: Array.from({ length: shape.columns }, (_, i) => cardContent(shape, shape.columns, i + 1)),
  last: cardContent(shape, shape.columns, 1, shape.columns - 1), rest: shape.columns >= 2 ? restContent(shape, shape.columns, 2) : null,
  full: modeBar(shape, "full", 400, 4).finger, px: [uiScale(shape).px(44), uiScale(shape).px(84)] }))));''',
                            {'shapes': [s for _, _, s in SHAPES]}, tmp)

    def test_a_cards_room_is_its_cells(self):
        for (key, _, shape), ts in zip(SHAPES, self.ts):
            edges = 2 * shape['spacing']['tile_pad'] + 2   # the card's padding and its border of one pixel
            columns = shape['columns']
            # The cards LVGL's grid lays out: one cell, a wide card of two and the whole page (cardContent).
            self.assertEqual(ts['content'][0] + edges, self.cards[(key, 'single')][0], f'{key}: cardContent of one cell')
            if columns >= 2:
                self.assertEqual(ts['content'][1] + edges, self.cards[(key, 'wide')][0], f'{key}: cardContent of a wide card')
            full = self.cards[(key, 'full')][0]
            self.assertEqual(ts['content'][-1] + edges, full, f'{key}: cardContent of the whole page')
            # And the room a wide card's controls fill (rest_content_width): the card less one cell of the page, rounded
            # down, the gap after it, a card's padding and border.
            if columns >= 2:
                wide, gap = self.cards[(key, 'wide')][0], shape['spacing']['gap']
                cell = (full - (columns - 1) * gap) // columns
                self.assertEqual(ts['rest'], wide - cell - gap - edges, f'{key}: restContent')

    # A card over the whole page takes its keys by the height of a cell (layout_panel: panel_metrics_full(w.base_height
    # > 80)), and the editor knows no cell heights: its mockup takes them by the look (modeBar "full"), which is the same
    # answer on every board but the Hosyond, whose compact look has cells of 88 and 105 pixels. Known, and kept here so
    # a fix shows up: the editor needs the board's cell height for it (the top bar's band and the page bar), which
    # boards.json does not carry yet.
    KNOWN = {'hosyond40-landscape', 'hosyond40-portrait'}

    def test_a_full_cards_finger_follows_its_cell(self):
        for (key, _, shape), ts in zip(SHAPES, self.ts):
            big = self.cards[(key, 'single')][1] > 80
            if key in self.KNOWN:
                self.assertNotEqual(ts['full'], ts['px'][1 if big else 0], f'{key} is fixed: take it out of Grid.KNOWN')
                continue
            self.assertEqual(ts['full'], ts['px'][1 if big else 0], f'{key}: the full card keys are panel_metrics_full({big})')


class Sections(unittest.TestCase):
    """The room a section takes from the tiles in it (docs/PAGES.md "Sections"): the firmware works its header out from
    its fonts as it runs (module_sections.h header, title_top, inset), tools/generate_board_shapes.py works the same out
    with Pillow for boards.json, and the editor draws from that (model/sections.ts sectionMetrics, insideMargins). Here
    the firmware preview lays a card out in a section on every board shape that draws sections, and the editor's
    numbers must put the card on the same pixels."""

    @classmethod
    def setUpClass(cls):
        need(shutil.which('node'), 'node')
        need(WASM if WASM.exists() else None, 'web/src/wasm/firmware_preview.wasm')
        cls.shapes = [(key, board, shape) for key, board, shape in SHAPES
                      if 'sections' in core.SHAPES[board].get('modules', ()) and shape['columns'] >= 2]
        tile = [{'entity': 'switch.parity', 'name': 'Lamp', 'state': 'on', 'a': {}, 'slot': 0,
                 'o': core.screen_options({'entity': 'switch.parity', 'options': {}}, {}, 'on') or {}}]
        screens = []
        for key, _, shape in cls.shapes:
            # The same card loose, in a section of one row, and in the first row of a section of two.
            layouts = [{'key': 'loose', 'tiles': tile}, {'key': 'rows1', 'tiles': tile, 'sections': [[0, 0, 2, 1, '', 'Lights', '', 0]]}]
            if shape['rows'] >= 2:
                layouts.append({'key': 'rows2', 'tiles': tile, 'sections': [[0, 0, 2, 2, '', 'Lights', '', 0]]})
            screens.append({'key': key, 'width': shape['width'], 'height': shape['height'], 'columns': shape['columns'],
                            'rows': shape['rows'], 'dpi': shape['dpi'], 'layouts': layouts})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screens.json'
            path.write_text(json.dumps(screens))
            out = subprocess.run(['node', str(WEB / 'wasm/layout_audit.mjs'), str(path)], check=True, capture_output=True, text=True).stdout
        cls.cards, cls.heads = {}, {}
        for report in json.loads(out):
            if 'error' in report:
                raise AssertionError(f"{report['screen']}: {report['error']}")
            objects = {o['id']: o for o in report['objects']}
            root = report['cards'][0]['object']
            box = objects[root]
            cls.cards[(report['screen'], report['layout'])] = (box['x1'], box['y1'], box['x2'], box['y2'])
            labels = [o for o in report['objects'] if o['card'] == 0 and o['parent'] == root and o['type'] == 'label' and not o['icon']]
            cls.heads[(report['screen'], report['layout'])] = {'box': box, 'title': labels[0], 'value': labels[1]}
        # The head's faces are the preview's: one look per density, with the frame and fonts of the first board that has
        # them (CardHead below), so the editor gets the same for the head's own numbers.
        sys.path.insert(0, str(WEB / 'wasm'))
        import preview_profiles  # noqa: E402
        drawn = {(dpi, look): core.SHAPES[entry] for dpi, look, entry in preview_profiles.variants()}
        looks = [{**shape, 'fonts': drawn[(shape['dpi'], shape['look'])]['fonts'], 'spacing': drawn[(shape['dpi'], shape['look'])]['spacing'],
                  'icon_bpp': drawn[(shape['dpi'], shape['look'])]['icon_bpp']} for _, _, shape in cls.shapes]
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
console.log(JSON.stringify(DATA.shapes.map((shape: any, i: number) => {
  const m = sectionMetrics(shape), low = insideMargins(m, 1, 0, 0), s = DATA.looks[i];
  const place = { across: s.columns, down: s.rows, column: 0, row: 0, columns: 1, rows: 1, paged: false };
  const head = (room: any) => ({ room, head: cardHead(s, cardLook(s), room, 0, "F0335", true, false, true, "On") });
  return { left: m.pad, rows1: low, rows2: insideMargins(m, 2, 0, 0),
    heads: { loose: head(cardRoom(s, place)), rows1: head(cardRoom(s, { ...place, inner: -(low.top + low.bottom), margin: m.pad })) } };
})));''', {'shapes': [shape for _, _, shape in cls.shapes], 'looks': looks}, tmp)

    def test_every_board_that_draws_sections_is_here(self):
        self.assertGreater(len(self.shapes), 10)
        for key, board, shape in self.shapes:
            self.assertIn('section', shape, f'{key}: boards.json has no section numbers for it, so the editor would guess')

    # The preview has one look per density (web/wasm/preview_profiles.py), made from the first board that has it. The
    # experimental 4.3-inch JC4880P443 shares 217 dpi with the Waveshare 4.3-inch, whose rows stand 13 pixels apart where
    # its own stand 12, so the preview draws this board's rows a pixel further apart than its glass does. That is the
    # preview's, not the editor's: the editor's numbers are the board's own. Kept here so a fix shows up.
    KNOWN = {'jc4880p443-landscape'}

    def test_a_card_in_a_section_stands_where_the_firmware_puts_it(self):
        for (key, _, shape), ts in zip(self.shapes, self.ts):
            loose = self.cards[(key, 'loose')]
            for rows in ('rows1', 'rows2'):
                if (key, rows) not in self.cards:
                    continue
                x1, y1, _, y2 = self.cards[(key, rows)]
                if key in self.KNOWN:
                    self.assertNotEqual((x1 - loose[0], y1 - loose[1], loose[3] - y2), (ts['left'], ts[rows]['top'], ts[rows]['bottom']),
                                        f'{key} is fixed: take it out of Sections.KNOWN')
                    continue
                # The card's left edge moves in by the section's padding, its top down by the room above it (the header
                # for the first row), and its bottom by the room below it, which is negative where a later row gives
                # some of its own (insideMargins shares the header evenly over the section's rows).
                with self.subTest(shape=key, section=rows):
                    self.assertEqual((x1 - loose[0], y1 - loose[1], loose[3] - y2), (ts['left'], ts[rows]['top'], ts[rows]['bottom']),
                                     f'{key} {rows}: the padding at the section\'s side, the room above the card (its header) '
                                     'and the room below it: the firmware preview first, the editor second')

    def test_a_card_too_low_for_two_lines_shares_one(self):
        """A section one row high takes its header from that one row. Where the room left is too low for the name and the
        state as two lines, they share one line, the state at the right (tile_widgets_lvgl.h head_shares_line,
        runtime_tiles one_line; model/card-layout.ts headSharesLine, cardHead): on the same boards in the firmware
        preview and the editor, at the same height, and nowhere does the state's line end past the card's padding,
        where the card's foot cut its letters in half (a reTerminal D1001, 2026-11-29)."""
        shares = 0
        for (key, _, shape), ts in zip(self.shapes, self.ts):
            if key in self.KNOWN:
                continue
            for rows in ('loose', 'rows1'):
                fw, mine = self.heads[(key, rows)], ts['heads'][rows]
                room, head = mine['room'], mine['head']
                x0, y0 = fw['box']['x1'] + 1 + room['pad'], fw['box']['y1'] + 1 + room['padY']
                title, value = fw['title'], fw['value']
                one = value['y1'] < title['y2'] and value['x1'] > title['x1']  # beside the name, not under it
                shares += one
                with self.subTest(shape=key, section=rows):
                    self.assertEqual(bool(head['value'].get('right')), one,
                                     f'{key} {rows}: whether the name and the state share one line: the editor first, the firmware preview second')
                    self.assertEqual([head['title']['x'], head['title']['y'], head['title']['line']],
                                     [title['x1'] - x0, title['y1'] - y0, title['line_height']], f'{key} {rows}: the name')
                    self.assertEqual([head['value']['y'], head['value']['x'] + head['value']['width'], head['value']['line']],
                                     [value['y1'] - y0, value['x2'] + 1 - x0, value['line_height']],
                                     f'{key} {rows}: the state\'s line and where it ends at the right')
                    self.assertLessEqual(value['y2'], fw['box']['y2'] - 1, f'{key} {rows}: the state\'s line ends inside the card\'s border')
                    if not one:
                        self.assertLessEqual(value['y2'] - (fw['box']['y1'] + 1 + room['padY']) + 1, room['height'] + room['padY'],
                                             f'{key} {rows}: two lines stand only where the second ends in the card\'s padding at most')
        self.assertGreater(shares, 0, 'no board has a card too low for two lines in a section of one row: the case this test holds is gone')


class WatchCard(unittest.TestCase):
    """A Big number card (display "watch"), from the WebAssembly build: the height LVGL's grid gives a card (cardHeight,
    with and without the page bar), and where the card's icon, name, number and unit stand (watchCard, runtime_tiles):
    whether the head stands above the number, the face of each line and its place from the top of the card. GitHub
    #167: the mockup's own sizes cut the number off at its middle on a 4-inch Guition with three rows and three pages.
    The widths are the firmware's own measure of its glyphs, so where a unit or a number stands across is not compared;
    the faces the firmware picks by a width are, with values that fit or miss by far. The WebAssembly build is one per
    density and look (web/wasm/preview_profiles.py), with the frame and fonts of the first board that has them and that
    board's own density (preview_profiles.density), so the editor's numbers are compared on that board's frame; a
    board's own comes from the same board files its firmware builds from (boards.json)."""

    VALUES = (('217', 'mg/dl'), ('21.4', '°C'), ('rising slightly', ''))

    @classmethod
    def setUpClass(cls):
        need(shutil.which('node'), 'node')
        need(WASM if WASM.exists() else None, 'web/src/wasm/firmware_preview.wasm')
        sys.path.insert(0, str(WEB / 'wasm'))
        import preview_profiles  # noqa: E402
        drawn = {(dpi, look): core.SHAPES[entry] for dpi, look, entry in preview_profiles.variants()}
        cls.cases, screens = [], []
        for key, board, shape in SHAPES:
            profile = drawn[(shape['dpi'], shape['look'])]
            mine = {**shape, 'fonts': profile['fonts'], 'spacing': profile['spacing'], 'icon_bpp': profile['icon_bpp']}
            # The rows it is built with, and the most it may be given that way on its own columns (firmware 0.53.0+):
            # the mockup follows the firmware on the finest grid too.
            downs = sorted({shape['rows'], *([shape['max'][1]] if shape.get('max') else [])})
            for down in downs:
                layouts = []
                for pages in (1, 3):
                    for size, columns in (('single', 1), ('wide', 2)):
                        if columns > shape['columns']:
                            continue
                        for row in sorted({0, down - 1}):
                            for value, unit in cls.VALUES:
                                case = {'key': f'{key} {down} rows, {pages} pages, {size} in row {row}: {value} {unit}'.strip(),
                                        'shape': mine, 'down': down, 'pages': pages, 'size': size, 'columns': columns,
                                        'row': row, 'value': value, 'unit': unit}
                                attrs = {'unit_of_measurement': unit} if unit else {}
                                tiles = [{'entity': 'sensor.parity', 'name': 'Glucose', 'state': value, 'a': attrs,
                                          'slot': row * shape['columns'],
                                          'o': core.screen_options({'entity': 'sensor.parity', 'options': {'display': 'watch', 'size': size}},
                                                                   attrs, value) or {}}]
                                # A second page holds a card of its own, so the layout has the pages it says.
                                if pages > 1:
                                    tiles.append({'entity': 'switch.parity', 'name': 'Lamp', 'state': 'on', 'a': {}, 'o': {},
                                                  'slot': shape['columns'] * down})
                                layouts.append({'key': str(len(cls.cases)), 'pages': pages, 'tiles': tiles})
                                cls.cases.append(case)
                screens.append({'key': f'{key}-{down}', 'width': shape['width'], 'height': shape['height'],
                                'columns': shape['columns'], 'rows': down, 'dpi': shape['dpi'], 'layouts': layouts})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screens.json'
            path.write_text(json.dumps(screens))
            out = subprocess.run(['node', str(WEB / 'wasm/layout_audit.mjs'), str(path)], check=True, capture_output=True, text=True).stdout
        cls.firmware = {}
        for report in json.loads(out):
            if 'error' in report:
                raise AssertionError(f"{report['screen']}: {report['error']}")
            objects = [o for o in report['objects'] if o['card'] == 0]
            box = next(o for o in objects if o['id'] == report['cards'][0]['object'])
            case = cls.cases[int(report['layout'])]
            labels = {o['text']: o for o in objects if o['type'] == 'label' and not o['icon']}
            circle = next((o for o in objects if o['type'] == 'object' and o['radius'] >= 999 and o['id'] != box['id']), None)
            name = labels.get('Glucose')
            number = next((o for text, o in labels.items() if text not in ('Glucose', case['unit'])), None)
            unit = labels.get(case['unit']) if case['unit'] else None
            cls.firmware[int(report['layout'])] = {'box': box, 'circle': circle, 'name': name, 'number': number, 'unit': unit}
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
console.log(JSON.stringify(DATA.cases.map((c: any) => {
  const s = c.shape, pad = watchPadding(s, c.down), height = cardHeight(s, c.down, 1, c.row, c.pages > 1);
  const width = cardContent(s, s.columns, c.columns, 0);
  return { height, pad, card: watchCard(s, width, height - 2 * (pad + 1), c.value, c.unit, pad) };
})));''', {'cases': cls.cases}, tmp)

    def test_a_card_is_as_high_as_its_cell(self):
        for i, case in enumerate(self.cases):
            box = self.firmware[i]['box']
            self.assertEqual(self.ts[i]['height'], box['y2'] - box['y1'] + 1, f"{case['key']}: cardHeight")

    def test_the_head_the_number_and_the_unit_stand_where_the_firmware_puts_them(self):
        for i, case in enumerate(self.cases):
            fw, ts = self.firmware[i], self.ts[i]
            card, top = ts['card'], fw['box']['y1'] + ts['pad'] + 1
            where = case['key']
            self.assertEqual(card['stacked'], fw['circle'] is not None, f'{where}: the icon and the name above the number')
            if card['stacked']:
                circle = fw['circle']
                self.assertEqual(card['circle']['size'], circle['x2'] - circle['x1'] + 1, f'{where}: the circle')
                self.assertEqual(card['circle']['y'], circle['y1'] - top, f'{where}: the circle from the top')
            for part, label in (('title', fw['name']), ('value', fw['number']), ('unit', fw['unit'])):
                mine = card[part]
                if label is None or mine is None:
                    self.assertEqual(mine is None, label is None, f'{where}: whether the {part} is drawn')
                    continue
                self.assertEqual(mine['line'], label['line_height'], f'{where}: the face of the {part}')
                self.assertEqual(mine['y'], label['y1'] - top, f'{where}: the {part} from the top')


class TopBar(unittest.TestCase):
    """The top bar: the look's fonts and margin scaled to each board as the build scales them, the gaps, and which items
    fit beside the name (header_bar.h)."""

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        cls.boards = [(f'{key}-{way}', key, core.board_shape(board, way)) for key, board in core.SHAPES.items() if '/' not in key
                      for way in board['orientations']]
        texts = ['21.5 °C', 'Away', '7:12 PM', 'Sa 19 Sep', '1,249 W', 'A long text that runs on', '5 min ago', '']
        scenarios = []
        for i, (key, _, shape) in enumerate(cls.boards):
            for n in range(0, 7):
                for start in range(0, len(texts), 3):
                    items = [{'text': texts[(start + k) % len(texts)], 'icon': 'F0599' if (start + k) % 2 else None,
                              'shown': (start + k) % 5 != 4} for k in range(n)]
                    for name in ('Hall', 'The living room downstairs by the window'):
                        for home, back in ((False, False), (True, False), (False, True)):
                            scenarios.append({'shape': i, 'items': items, 'name': name, 'home': home, 'back': back})
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
// A canvas that measures in whole pixels, so the C++ gets the same integer widths the mockup placed by.
const context = { font: "", measureText(text: string) {
  const size = Number(/(\\d+(?:\\.\\d+)?)px/.exec(this.font)?.[1] || 14), advance = [...text].length * Math.round(size * 0.6);
  return { width: advance, actualBoundingBoxLeft: 0, actualBoundingBoxRight: advance, actualBoundingBoxAscent: Math.round(size * 0.72),
           actualBoundingBoxDescent: 0 };
} };
(globalThis as any).document = { createElement: () => ({ getContext: () => context }) };
const metrics = DATA.shapes.map((shape: any) => barMetricsFor(shape));
const gaps = Array.from({ length: 121 }, (_, cap) => barGaps(cap));
const places = DATA.scenarios.map((s: any) => {
  const views = s.items.map((item: any) => ({ text: item.text || undefined, icon: item.icon, shown: item.shown }));
  const items = s.items.map((_: any, i: number) => ({ type: "text", id: String(i) }));
  const bar = barLayout(items, metrics[s.shape], s.name, (item: any) => views[Number(item.id)], s.home, s.back);
  const shown = bar.parts.filter((p) => p.shown);
  return { widths: shown.map((p) => p.width), cap: bar.cap, width: bar.metrics.width - bar.homeShift, natural: bar.natural,
           shift: bar.homeShift, first: bar.dropped.size, xs: bar.placed.map((p) => p.x), room: bar.nameRoom };
});
console.log(JSON.stringify({ metrics, gaps, places }));''', {'shapes': [s for _, _, s in cls.boards], 'scenarios': scenarios}, tmp)
            rows = ',\n'.join(f'  {{{p["cap"]}, {p["width"]}, {p["natural"]}, {len(p["widths"])}, {{{", ".join(map(str, p["widths"])) or "0"}}}}}'
                              for p in cls.ts['places'])
            cls.cpp = build_and_run(f'''#include "screen_text_en.h"
#include "components/smart_display/header_bar.h"
#include <cstdio>
struct Case {{ int cap, width, natural; size_t count; int widths[6]; }};
static const Case CASES[] = {{
{rows}
}};
int main() {{
  for (int cap = 0; cap <= 120; ++cap) {{ const auto g = header_bar::gaps(cap); std::printf("gaps %d %d %d\\n", g.icon, g.item, g.name); }}
  for (const auto &c : CASES) {{
    const auto p = header_bar::place(c.widths, c.count, header_bar::gaps(c.cap), c.width, c.natural);
    std::printf("place %zu %d", p.first, p.name_room);
    for (size_t i = p.first; i < c.count; ++i) std::printf(" %d", p.x[i]);
    std::printf("\\n");
  }}
}}
''', tmp)

    def test_the_bar_is_the_looks_fonts_at_the_boards_density(self):
        # barMetricsFor scales the look's sizes by the density in the editor; the build works each board's own out in
        # packages/looks/ from DISPLAY_DPI (FONT_HEADLINE_SIZE, FONT_SUBLABEL_BIG_SIZE, FONT_ICON_MINI_SIZE, HEADER_INSET,
        # and the Tessera mark at 17/24 of FONT_ICON_HOME_SIZE, as packages/core.yaml resizes it).
        values = {}
        for (key, board, shape), bar in zip(self.boards, self.ts['metrics']):
            v = values.setdefault(board, profiles.board_values(board))
            inset = int(v['HEADER_INSET'])
            wanted = {'name': int(v['FONT_HEADLINE_SIZE']), 'text': int(v['FONT_SUBLABEL_BIG_SIZE']), 'icon': int(v['FONT_ICON_MINI_SIZE']),
                      'inset': inset, 'mark': round(int(v['FONT_ICON_HOME_SIZE']) * 17 / 24), 'width': shape['width'] - 2 * inset}
            self.assertEqual({k: bar[k] for k in wanted}, wanted, key)

    def test_the_gaps_are_header_bar_gaps(self):
        firmware = [[int(v) for v in line.split()[1:]] for line in self.cpp.splitlines() if line.startswith('gaps ')]
        self.assertEqual([[g['icon'], g['item'], g['name']] for g in self.ts['gaps']], firmware)

    def test_the_items_that_fit_are_header_bar_place(self):
        firmware = [[int(v) for v in line.split()[1:]] for line in self.cpp.splitlines() if line.startswith('place ')]
        self.assertEqual(len(firmware), len(self.ts['places']))
        for mine, (first, room, *xs) in zip(self.ts['places'], firmware):
            # The firmware places beside the home key (page_header.h: `left += shift; width -= shift`); the mockup from
            # the bar's own left edge.
            self.assertEqual((mine['first'], mine['room'], mine['xs']), (first, room, [x + mine['shift'] for x in xs]), mine)


class TileSizes(unittest.TestCase):
    """A tile's size: sizes.ts, page_protocol.h and core.py."""

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        cls.names = ['single', 'wide', 'tall', 'square', 'full', '', 'huge', '3x2', '2x3', '1x9', '9x1', '0x1', '1x0', '10x2',
                     '3x22', '3X2', '3*2', ' 3x2', '3x2 ', 'x', '3x', 'x2', 'ax2'] + [f'{c}x{r}' for c in range(1, 10) for r in range(1, 10)]
        cls.grids = sorted({(s['columns'], s['rows']) for _, _, s in SHAPES} | {(c, r) for c in range(1, 9) for r in range(1, 9)})
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
const grids = DATA.grids.map(([columns, rows]: number[]) => ({ columns, rows }));
console.log(JSON.stringify({
  spans: DATA.names.map((name: string) => spanOf(name)),
  rows: DATA.names.map((name: string) => sizeRows(name)), columns: DATA.names.map((name: string) => sizeColumns(name)),
  offered: grids.map((g: any) => DATA.rect.map(([c, r]: number[]) => spanOffered(c, r, g))),
  sizes: grids.map((g: any) => DATA.rect.map(([c, r]: number[]) => sizeFor(c, r, g))),
  hello: grids.map((g: any) => sizesOn(g)),
}));''', {'names': cls.names, 'grids': cls.grids, 'rect': [[c, r] for c in range(1, 10) for r in range(1, 10)]}, tmp)
            names = cpp_strings(cls.names)
            grids = ', '.join(f'{{{c}, {r}}}' for c, r in cls.grids)
            cls.cpp = build_and_run(f'''#include "components/smart_display/page_protocol.h"
#include <cstdio>
static const char *NAMES[] = {{{names}}};
static const unsigned GRIDS[][2] = {{{grids}}};
int main() {{
  for (const char *name : NAMES) {{
    unsigned c = 0, r = 0;
    const bool span = page_protocol::span_of(name, c, r);
    std::printf("span %d %u %u\\n", span ? 1 : 0, span ? c : 0, span ? r : 0);
  }}
  for (const auto &g : GRIDS) {{
    std::printf("offered");
    for (unsigned c = 1; c <= 9; ++c) for (unsigned r = 1; r <= 9; ++r) std::printf(" %d", page_protocol::span_offered(c, r, g[0], g[1]) ? 1 : 0);
    std::printf("\\naccepts");
    for (const char *name : NAMES) std::printf(" %d", page_protocol::accepts_size(name, g[0], g[1]) ? 1 : 0);
    // What the hello says it takes (tile_sizes, packages/core.yaml): the names that fit, then the spans.
    std::printf("\\nhello");
    for (const auto &size : page_protocol::TILE_SIZES) if (size.fits(g[0], g[1])) std::printf(" %s", size.name);
    for (unsigned c = 1; c <= g[0]; ++c) for (unsigned r = 1; r <= g[1]; ++r)
      if (page_protocol::span_offered(c, r, g[0], g[1])) std::printf(" %ux%u", c, r);
    std::printf("\\n");
  }}
}}
''', tmp)
        cls.firmware = {tag: [line.split()[1:] for line in cls.cpp.splitlines() if line.startswith(tag + ' ')] for tag in ('span', 'offered', 'accepts', 'hello')}

    def test_a_span_is_read_alike(self):
        for name, mine, (found, c, r) in zip(self.names, self.ts['spans'], self.firmware['span']):
            firmware = (int(c), int(r)) if found == '1' else None
            self.assertEqual(firmware, core.span_of(name), f'{name!r}: page_protocol::span_of and core.span_of')
            self.assertEqual(None if mine is None else (mine['columns'], mine['rows']), firmware, f'{name!r}: spanOf')

    def test_rows_and_columns_of_a_size(self):
        for name, rows, columns in zip(self.names, self.ts['rows'], self.ts['columns']):
            if name and name not in ('huge',) and core.is_size(name):
                self.assertEqual((rows, columns), (core.size_rows(name), core.size_columns(name)), name)

    def test_a_grid_offers_the_same_spans(self):
        rect = [(c, r) for c in range(1, 10) for r in range(1, 10)]
        for (gc, gr), mine, firmware in zip(self.grids, self.ts['offered'], self.firmware['offered']):
            python = [core.span_offered(c, r, core.Grid(gc, gr)) if gc * gr <= 64 else None for c, r in rect]
            self.assertEqual(mine, [v == '1' for v in firmware], f'{gc}x{gr}: spanOffered and page_protocol::span_offered')
            if gc * gr <= 64:
                self.assertEqual(mine, python, f'{gc}x{gr}: spanOffered and core.span_offered')

    def test_the_sizes_of_a_grid_are_those_its_hello_names(self):
        """A screen given another grid (firmware 0.53.0+) takes that grid's sizes, which its hello does not name yet: the
        add-on (core.sizes_on) and the editor (sizesOn) work them out as the hello would."""
        for (gc, gr), mine, firmware in zip(self.grids, self.ts['hello'], self.firmware['hello']):
            self.assertEqual(sorted(mine), sorted(firmware), f'{gc}x{gr}: sizesOn and the hello')
            if gc * gr <= 64:
                self.assertEqual(sorted(core.sizes_on(core.Grid(gc, gr))), sorted(firmware), f'{gc}x{gr}: core.sizes_on and the hello')

    def test_every_rectangle_the_editor_names_the_screen_takes(self):
        rect = [(c, r) for c in range(1, 10) for r in range(1, 10)]
        for (gc, gr), sizes, accepts in zip(self.grids, self.ts['sizes'], self.firmware['accepts']):
            accepted = {name for name, ok in zip(self.names, accepts) if ok == '1'}
            for (c, r), size in zip(rect, sizes):
                if size is None:
                    continue
                self.assertIn(size, accepted, f'{gc}x{gr}: sizeFor({c}, {r}) = {size}, which the screen refuses')
                if gc * gr <= 64:
                    self.assertEqual(core.Grid(gc, gr).dimensions(size), (c, r), f'{gc}x{gr}: {size} is not {c}x{r} in core')
            # And every span the screen takes is the size the editor gives its rectangle.
            for name in accepted:
                span = core.span_of(name)
                if span and span[0] <= 9 and span[1] <= 9:
                    self.assertEqual(sizes[rect.index(span)], name, f'{gc}x{gr}: {name}')


# Every type of the catalogue, and the types Home Assistant has that a screen can meet without a tile for them (in the
# top bar, or as a tile saved before its type went): the firmware and the editor answer alike for those too. Read from
# the catalogue, so a new type is compared without a line here.
DOMAINS = sorted(set(core.DOMAINS) | {'device_tracker', 'event', 'update', 'water_heater', 'valve', 'lawn_mower', 'siren'})
STATES = ['', 'on', 'off', 'unknown', 'unavailable', 'open', 'closed', 'opening', 'closing', 'home', 'not_home', 'Office',
          'playing', 'standby', 'paused', 'idle', 'docked', 'cleaning', 'error', 'returning', 'active', 'streaming',
          'recording', 'disarmed', 'armed_away', 'triggered', 'arming', 'pending', 'disarming', 'locked', 'unlocked',
          'locking', 'unlocking', 'jammed', 'heat', 'cool', 'heat_cool', 'auto', 'dry', 'fan_only', 'sunny', 'clear-night',
          'partlycloudy', 'cloudy', 'fog', 'rainy', 'pouring', 'snowy', 'snowy-rainy', 'hail', 'lightning',
          'lightning-rainy', 'windy', 'windy-variant', 'exceptional', 'above_horizon', 'below_horizon',
          '2026-09-30T10:00:00+00:00', '21.5', '85', '70', '69.9', '30', '29', '0', '-3', 'abc', '12abc']
CLASSES = ['', 'battery', 'smoke', 'door', 'temperature', 'moisture', 'tamper', 'carbon_monoxide']
UNITS = ['', '°C', '°F', 'lx', 'kWh', 'Wh', '%', 'W']
HUES = [None, (0, 100), (30, 50), (200, 9.6), (200, 9.4), (359.6, 80), (120, 5), (45.5, 72.3), (275, 40), (300, 100),
        (60, 25), (17, 63), (240, 100), (181, 33.3)] + [(h, s) for h in range(0, 361, 15) for s in (10, 45, 77, 100)]


def palette_cases():
    cases = []
    for domain in DOMAINS:
        for state in STATES:
            if domain in ('sensor', 'binary_sensor'):
                cases += [{'entity': f'{domain}.x', 'state': state, 'a': {'device_class': dc, 'unit_of_measurement': unit}}
                          for dc in CLASSES for unit in UNITS]
            elif domain == 'light':
                cases += [{'entity': 'light.x', 'state': state, 'a': {} if hs is None else {'hs_color': list(hs)}} for hs in HUES]
            elif domain == 'automation':
                cases += [{'entity': 'automation.x', 'state': state, 'a': {'current': current}, 'runs': runs}
                          for current in (0, 1) for runs in (False, True)]
            else:
                cases.append({'entity': 'screen.clock' if domain == 'screen' else f'{domain}.x', 'state': state, 'a': {}})
    return cases


class Colours(unittest.TestCase):
    """A card's colour: tile-palette.ts tileActive and accent against Tile::active and tile_controls::accent, with a
    lamp's own colour through tile_controls::lamp_color while it is on (runtime_tiles: the tile's palette). And the top
    bar's: header_bar.accent, the colour of an entity there, is tile_controls::accent wherever the bar shows one."""

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        cls.cases = palette_cases()
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
console.log(JSON.stringify(DATA.cases.map((c: any) => {
  const value = { state: c.state, a: c.a };
  return [tileActive(c.entity, value, Boolean(c.runs)), accent(c.entity, value)];
})));''', {'cases': cls.cases}, tmp)
            rows = []
            for c in cls.cases:
                a = c['a']
                hs = a.get('hs_color')
                # page_receiver.cpp: std::lround of the value clamped to its range.
                hue = math.floor(min(max(hs[0], 0), 360) + 0.5) if hs else 0
                saturation = math.floor(min(max(hs[1], 0), 100) + 0.5) if hs else 0
                rows.append(f'  {{{json.dumps(c["entity"])}, {json.dumps(c["state"])}, {json.dumps(a.get("device_class", ""))}, '
                            f'{json.dumps(a.get("unit_of_measurement", ""))}, {int(bool(c.get("runs")))}, {int(a.get("current", 0) > 0)}, '
                            f'{int(bool(hs))}, {hue}, {saturation}}}')
            cls.cpp = build_and_run('''#include "screen_text_en.h"
#define THEME_TEST
#include "components/smart_display/tile_controls.h"
#include <cstdio>
struct Case { const char *entity, *state, *device_class, *unit; int runs, running, hs, hue, saturation; };
static const Case CASES[] = {
''' + ',\n'.join(rows) + '''
};
int main() {
  for (const auto &c : CASES) {
    runtime_tiles::Tile t;
    t.entity = c.entity; t.state = c.state; t.received = true; t.device_class = c.device_class; t.unit = c.unit;
    if (c.runs) t.tap = "run";
    t.running = c.running; t.has_hs_color = c.hs; t.hue = c.hue; t.saturation = c.saturation;
    const bool on = t.active();
    const uint32_t plain = tile_controls::accent(t);
    uint32_t colour = plain;
    if (t.domain() == "light" && on && t.has_hs_color) colour = tile_controls::lamp_color(t.hue, t.saturation);
    std::printf("%d %u %u\\n", on ? 1 : 0, colour, plain);
  }
}
''', tmp)

    def test_active_and_accent_per_domain_and_state(self):
        firmware = [line.split() for line in self.cpp.splitlines()]
        self.assertEqual(len(firmware), len(self.cases))
        wrong = [(c, mine, (bool(int(on)), int(colour))) for c, mine, (on, colour, _) in zip(self.cases, self.ts, firmware)
                 if (mine[0], mine[1]) != (bool(int(on)), int(colour))]
        self.assertEqual(wrong[:10], [], f'{len(wrong)} of {len(self.cases)} cases differ')

    def test_the_top_bar_colours_an_entity_as_its_tile(self):
        # The bar keeps its calm grey for what is off (None) and a light's amber, not its lamp's colour. A type the
        # screen has no tile for (a device tracker, at home green as in Home Assistant) is the bar's alone.
        wrong, coloured = [], 0
        for c, line in zip(self.cases, self.cpp.splitlines()):
            if c['entity'].split('.')[0] not in core.DOMAINS:
                continue
            bar = header_bar.accent(c['entity'], {'state': c['state'], 'attributes': c['a']})
            if bar is None:
                continue
            coloured += 1
            if int(bar, 16) != int(line.split()[2]):
                wrong.append((c['entity'], c['state'], c['a'], bar, f'{int(line.split()[2]):06X}'))
        self.assertEqual(wrong[:10], [], f'{len(wrong)} of {coloured} coloured cases differ')
        self.assertGreater(coloured, 100)


class Taps(unittest.TestCase):
    """What a tap does, as the inspector says it (layout.ts ACTS_ON_TAP and SWITCHES_ON_TAP, tile-options.ts tapHint),
    against tile_controls::tap_route for every type of the catalogue: the types whose Automatic tap does something other
    than open a card, and those among them that switch, which stop switching when the tile is set to open its card. An
    automation has its own words in the editor (tapChoices, tapHint: a tap switches it, holding runs it) and is held to
    the firmware's apart. What happens before tap_route (a camera's full screen, a person's map, a calendar's or a
    to-do list's own tap: tile_tap_lvgl.h) is no part of these lists."""

    ROUTES = ('NONE', 'ACTION', 'CARD', 'OVERLAY', 'CUSTOM', 'LOCK')

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        cls.domains = [d for d in core.DOMAINS if d != 'screen']
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('console.log(JSON.stringify({ acts: ACTS_ON_TAP, switches: SWITCHES_ON_TAP }));', {}, tmp)
            cls.cpp = build_and_run('''#include "screen_text_en.h"
#define THEME_TEST
#include "components/smart_display/tile_controls.h"
#include <cstdio>
static const char *DOMAINS[] = {''' + cpp_strings(cls.domains) + '''};
int main() {
  for (const char *d : DOMAINS) {
    for (const char *tap : {"auto", "detail"}) for (int hold = 0; hold < 2; ++hold) {
      runtime_tiles::Tile t; t.entity = std::string(d) + ".x"; t.state = "off"; t.received = true; t.tap = tap;
      const auto route = tile_controls::tap_route(t, hold);
      std::printf("%s %s %d %d %s\\n", d, tap, hold, static_cast<int>(route.route), route.service.empty() ? "-" : route.service.c_str());
    }
  }
}
''', tmp)
        cls.routes = {}
        for line in cls.cpp.splitlines():
            domain, tap, hold, route, service = line.split()
            cls.routes[(domain, tap, hold == '1')] = (cls.ROUTES[int(route)], service)

    def acts(self, domain):
        """Whether a short Automatic tap does something of its own, not a card."""
        return self.routes[(domain, 'auto', False)][0] in ('ACTION', 'LOCK', 'CUSTOM')

    def test_the_types_whose_tap_acts_are_tap_routes(self):
        firmware = {d for d in self.domains if self.acts(d)}
        self.assertIn('automation', firmware)
        self.assertEqual(sorted(set(self.ts['acts'])), sorted(firmware - {'automation'}))

    def test_the_types_whose_tap_switches_are_tap_routes(self):
        firmware = {d for d in self.domains if self.acts(d) and self.routes[(d, 'auto', False)][1] == f'{d}.toggle'}
        self.assertEqual(sorted(set(self.ts['switches'])), sorted(firmware - {'automation'}))
        # Set to open its card, a tile that switched opens it instead, and so does holding it.
        for domain in self.ts['switches']:
            self.assertIn(self.routes[(domain, 'detail', False)][0], ('CARD', 'OVERLAY'), domain)
            self.assertIn(self.routes[(domain, 'auto', True)][0], ('CARD', 'OVERLAY'), domain)

    def test_an_automation_switches_on_a_tap_and_runs_when_held(self):
        self.assertEqual(self.routes[('automation', 'auto', False)], ('ACTION', 'automation.toggle'))
        self.assertEqual(self.routes[('automation', 'auto', True)], ('ACTION', 'automation.trigger'))


class Thermostat(unittest.TestCase):
    """A thermostat's modes (barKeys, tile_controls::climate_bar_keys) and the widest temperature its -/+ measures
    (widestSetpoint, tile_controls::widest_setpoint)."""

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        lists = [[], ['off'], ['off', 'heat'], ['heat', 'cool'], ['off', 'heat', 'cool', 'auto'], ['cool', 'HEAT', 'dry'],
                 ['off', 'heat', 'cool', 'heat_cool', 'auto', 'dry', 'fan_only'], ['fan_only', 'dry', 'auto', 'heat_cool', 'cool', 'heat'],
                 ['heat', 'cool', 'heat_cool', 'auto', 'dry', 'fan_only', 'eco', 'boost', 'away']]
        cls.bars = [{'modes': modes, 'state': state, 'room': room} for modes in lists
                    for state in ('off', 'heat', 'cool', 'dry', 'fan_only', 'Auto', 'eco') for room in range(0, 9)]
        cls.setpoints = [{'min': lo, 'max': hi, 'step': step} for lo in (7, 5, -20, 45, 0.5, -0.5, 10, 100)
                         for hi in (35, 30, 95, 110, 9.5, 1000) for step in (0.5, 1, 0.1, 0.25, 2, 5)]
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
console.log(JSON.stringify({
  bars: DATA.bars.map((b: any) => barKeys({ hvac_modes: b.modes }, b.state, b.room).map((k) => k.mode ?? "more")),
  setpoints: DATA.setpoints.map((s: any) => widestSetpoint({ min_temp: s.min, max_temp: s.max, target_temp_step: s.step })),
}));''', {'bars': cls.bars, 'setpoints': cls.setpoints}, tmp)
            bars = ',\n'.join(f'  {{{json.dumps(json.dumps(b["modes"]))}, {json.dumps(b["state"])}, {b["room"]}}}' for b in cls.bars)
            setpoints = ',\n'.join(f'  {{{float(s["min"])}f, {float(s["max"])}f, {float(s["step"])}f}}' for s in cls.setpoints)
            cls.cpp = build_and_run(f'''#include "screen_text_en.h"
#define THEME_TEST
#include "components/smart_display/tile_controls.h"
#include <cstdio>
struct Bar {{ const char *modes, *state; unsigned room; }};
static const Bar BARS[] = {{
{bars}
}};
struct Setpoint {{ float minimum, maximum, step; }};
static const Setpoint SETPOINTS[] = {{
{setpoints}
}};
int main() {{
  for (const auto &b : BARS) {{
    runtime_tiles::Tile t; t.entity = "climate.x"; t.state = b.state; t.received = true; t.edit_extra().hvac_modes = b.modes;
    std::array<tile_controls::Key, 6> keys;
    const unsigned n = tile_controls::climate_bar_keys(t, keys, b.room);
    std::printf("bar");
    for (unsigned i = 0; i < n; ++i) std::printf(" %s", keys[i].arg.empty() ? "more" : keys[i].arg.c_str());
    std::printf("\\n");
  }}
  for (const auto &s : SETPOINTS) {{
    runtime_tiles::Tile t; t.entity = "climate.x"; t.minimum = s.minimum; t.maximum = s.maximum; t.step = s.step;
    std::printf("widest %s\\n", tile_controls::widest_setpoint(t).c_str());
  }}
}}
''', tmp)

    def test_the_modes_on_the_bar(self):
        firmware = [line.split()[1:] for line in self.cpp.splitlines() if line.startswith('bar')]
        for bar, mine, theirs in zip(self.bars, self.ts['bars'], firmware):
            self.assertEqual(mine, theirs, bar)

    def test_the_widest_temperature(self):
        firmware = [line.split(' ', 1)[1] for line in self.cpp.splitlines() if line.startswith('widest ')]
        for setpoint, mine, theirs in zip(self.setpoints, self.ts['setpoints'], firmware):
            self.assertEqual(mine, theirs, setpoint)


# Home Assistant's own words for what these report (climate HVACMode and HVACAction, humidifier HumidifierAction,
# binary_sensor BinarySensorDeviceClass), and one it does not have.
HVAC_MODES = ('off', 'heat', 'cool', 'heat_cool', 'auto', 'dry', 'fan_only')
HVAC_ACTIONS = (None, 'heating', 'cooling', 'idle', 'off', 'drying', 'fan', 'preheating', 'defrosting')
HUMIDIFIER_ACTIONS = (None, 'humidifying', 'drying', 'idle', 'off')
BINARY_CLASSES = ('', 'battery', 'battery_charging', 'carbon_monoxide', 'cold', 'connectivity', 'door', 'garage_door', 'gas', 'heat',
                  'light', 'lock', 'moisture', 'motion', 'moving', 'occupancy', 'opening', 'plug', 'power', 'presence', 'problem',
                  'running', 'safety', 'smoke', 'sound', 'tamper', 'update', 'vibration', 'window', 'made_up')
TEMPERATURES = (0, 7, 20, 20.25, 20.333, 21.37, 21.5, 21.999, 22.05, -0.5, -3.25, -12.345, 35, 72.8, 99.99, 0.004, 19.95, 100.125)
HUMIDITIES = (0, 30, 41.5, 41.25, 41.75, 45.04, 45.05, 45.06, 45.95, 46.04, 50, 55.55, 99.96, 100, -2.5)


def number(value):
    return 'NAN' if value is None else f'{float(value)!r}f'


class TileText(unittest.TestCase):
    """The words a card writes where the firmware has a rule for them (tile-text.ts): a temperature (temperature_text), a
    humidity (humidity_text), what a thermostat measures (reading_text), a thermostat's own line (climate_tile_line, with
    the parts its tile chose) and a humidifier's beside its controls (status_text: climate_card_status brief) and a binary sensor's state by its class (binary_state_text),
    in English, on the values Home Assistant sends."""

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        cls.climates = [{'state': state, 'action': action, 'current': current} for state in HVAC_MODES for action in HVAC_ACTIONS
                        for current in (None, 20.25, 21, 19.5)]
        # A thermostat's own line (firmware 0.68.0): the temperature it is set to, the parts its tile chose and whether
        # its -/+ stands on the card, each walking its own round so every pair of them meets.
        for i, case in enumerate(cls.climates):
            case.update(target=(None, 19, 21.5)[i % 3], sub=('auto', 'show:action,now', 'show:target', 'show:', 'show:mode,action,target,now')[i % 5],
                        stepper=bool(i % 2))
        cls.humidifiers = [{'state': state, 'action': action, 'current': current} for state in ('on', 'off') for action in HUMIDIFIER_ACTIONS
                           for current in (None, 41.5, 45, 41.25)]
        cls.binaries = [{'device_class': dc, 'state': state} for dc in BINARY_CLASSES for state in ('on', 'off')]
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
const words = { locale: "en", marks: { decimal: ".", group: ",", from: 4 } };
const live = (state: string, a: Record<string, any>) => ({ state, a });
console.log(JSON.stringify({
  temperatures: DATA.temperatures.map((v: number) => temperatureText(v, words)),
  humidities: DATA.humidities.map((v: number) => humidityText(v, words)),
  readings: DATA.temperatures.flatMap((v: number) => [readingText("climate", v, words), readingText("humidifier", v, words)]),
  climates: DATA.climates.map((c: any) => stateText("climate.x", live(c.state, { ...(c.action ? { hvac_action: c.action } : {}),
    ...(c.current !== null ? { current_temperature: c.current } : {}), ...(c.target !== null ? { temperature: c.target, supported_features: 1 } : {}) }),
    { controlled: true, sub: c.sub, stepper: c.stepper }, words)),
  humidifiers: DATA.humidifiers.map((c: any) => stateText("humidifier.x", live(c.state, { ...(c.action ? { action: c.action } : {}),
    ...(c.current !== null ? { current_humidity: c.current } : {}) }), { controlled: true }, words)),
  binaries: DATA.binaries.map((b: any) => stateText("binary_sensor.x", live(b.state, { device_class: b.device_class }), {}, words)),
}));''', {'temperatures': TEMPERATURES, 'humidities': HUMIDITIES, 'climates': cls.climates, 'humidifiers': cls.humidifiers,
                 'binaries': cls.binaries}, tmp)
            thermostats = ',\n'.join(f'  {{{json.dumps(domain)}, {json.dumps(c["state"])}, {json.dumps(c["action"] or "")}, {number(c["current"])}, '
                                     f'{number(c.get("target"))}, {json.dumps(c.get("sub", ""))}, {int(c.get("stepper", False))}}}'
                                     for domain, cases in (('climate.x', cls.climates), ('humidifier.x', cls.humidifiers)) for c in cases)
            binaries = ',\n'.join(f'  {{{json.dumps(b["device_class"])}, {int(b["state"] == "on")}}}' for b in cls.binaries)
            cls.cpp = build_and_run(f'''#include "screen_text_en.h"
#define THEME_TEST
#include "components/smart_display/tile_controls.h"
#include <cstdio>
struct Thermostat {{ const char *entity, *state, *action; float current, target; const char *sub; int stepper; }};
static const Thermostat THERMOSTATS[] = {{
{thermostats}
}};
struct Binary {{ const char *device_class; int on; }};
static const Binary BINARIES[] = {{
{binaries}
}};
static const float TEMPERATURES[] = {{{', '.join(number(v) for v in TEMPERATURES)}}};
static const float HUMIDITIES[] = {{{', '.join(number(v) for v in HUMIDITIES)}}};
int main() {{
  runtime_tiles::Tile climate, humidifier;
  climate.entity = "climate.x"; humidifier.entity = "humidifier.x";
  for (float v : TEMPERATURES) std::printf("temperature %s\\n", tile_controls::temperature_text(v).c_str());
  for (float v : HUMIDITIES) std::printf("humidity %s\\n", tile_controls::humidity_text(v).c_str());
  for (float v : TEMPERATURES)
    std::printf("reading %s\\nreading %s\\n", tile_controls::reading_text(climate, v).c_str(), tile_controls::reading_text(humidifier, v).c_str());
  for (const auto &c : THERMOSTATS) {{
    runtime_tiles::Tile t; t.entity = c.entity; t.state = c.state; t.received = true; t.current = c.current;
    t.edit_extra().hvac_action = c.action;
    if (t.domain() == "climate") {{
      t.target = c.target; t.supported = std::isfinite(c.target) ? 1 : 0;
      std::printf("status %s\\n", tile_controls::climate_tile_line(t, tile_controls::climate_parts(c.sub), c.stepper).c_str());
    }} else std::printf("status %s\\n", tile_controls::status_text(t).c_str());
  }}
  for (const auto &b : BINARIES) std::printf("binary %s\\n", tile_controls::binary_state_text(b.device_class, b.on));
}}
''', tmp)

    def lines(self, tag):
        return [line[len(tag) + 1:] for line in self.cpp.splitlines() if line.startswith(tag + ' ')]

    def same(self, cases, mine, theirs, what):
        self.assertEqual(len(mine), len(theirs), what)
        wrong = [(case, a, b) for case, a, b in zip(cases, mine, theirs) if a != b]
        self.assertEqual(wrong[:10], [], f'{what}: {len(wrong)} of {len(cases)} differ (case, tile-text.ts, firmware)')

    def test_a_temperature_and_a_humidity(self):
        self.same(TEMPERATURES, self.ts['temperatures'], self.lines('temperature'), 'temperatureText is not temperature_text')
        self.same(HUMIDITIES, self.ts['humidities'], self.lines('humidity'), 'humidityText is not humidity_text')

    def test_what_a_thermostat_measures(self):
        cases = [(domain, v) for v in TEMPERATURES for domain in ('climate', 'humidifier')]
        self.same(cases, self.ts['readings'], self.lines('reading'), 'readingText is not reading_text')

    def test_a_thermostats_line_beside_its_controls(self):
        theirs = self.lines('status')
        self.same(self.climates, self.ts['climates'], theirs[:len(self.climates)], 'a climate: stateText is not climate_tile_line')
        self.same(self.humidifiers, self.ts['humidifiers'], theirs[len(self.climates):], 'a humidifier: stateText is not status_text')

    def test_a_binary_sensors_state(self):
        self.same(self.binaries, self.ts['binaries'], self.lines('binary'), 'stateText is not binary_state_text')


class CoverLayout(unittest.TestCase):
    """A cover card's layout by its room and the slats of its tilt slider (cover_tile.h, firmware 0.57.0) in
    cover-tile.ts: the tier and every rectangle, on a sweep of rooms, fingers and chosen controls."""

    CASES = [(touch, w, h, position, keys, tilt, tilt_keys, extra, standing)
             for touch in (34, 41, 48, 61) for w in range(40, 760, 37) for h in range(24, 520, 29) for standing in (1, 0)
             for position, keys, tilt, tilt_keys, extra in ((True, 0, True, 0, 3), (True, 0, True, 0, 0), (False, 3, True, 0, 0),
                                                            (False, 3, False, 3, 0), (True, 0, False, 0, 0), (False, 2, False, 0, 0),
                                                            (False, 0, True, 0, 0))]
    # The last of each: a blind open at 50 (the tile's tilt_open option), closed at 0 and at 100.
    SLATS = [(w, h, tilt, half) for w in (30, 64, 96, 300) for h in (36, 80, 240, 500) for tilt in (0, 33, 45, 50, 70, 100) for half in (0, 1)]

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
const r = (x: any) => [x.x, x.y, x.w, x.h];
const layouts = DATA.cases.map((c: any) => { const l = coverLayout({ x: 3, y: 5, w: c[1], h: c[2] }, c[0], 8, 16, 2 * c[0], !!c[3], c[4], !!c[5], c[6], c[7], !!c[8]);
  return [l.tier, ...l.groups.flatMap((g: any) => [...r(g.area), ...r(g.control), ...r(g.caption), g.keys, +g.slider, +g.horizontal, +g.lying]), ...r(l.swap)].join(" "); });
const slat = DATA.slats.map((c: any) => slats(c[0], c[1], c[2], 18, 7, !!c[3]).map((s: any) => [s.x1, s.y1, s.x2, s.y2].map((v: number) => v.toFixed(1)).join(",")).join(" "));
console.log(JSON.stringify({ layouts, slat }));''', {'cases': cls.CASES, 'slats': cls.SLATS}, tmp)
            cases = ',\n'.join('{%d,%d,%d,%d,%d,%d,%d,%d,%d}' % c for c in cls.CASES)
            slat_cases = ',\n'.join('{%d,%d,%d,%d}' % c for c in cls.SLATS)
            cls.cpp = build_and_run(f'''#include "components/smart_display/cover_tile.h"
#include <cstdio>
struct C {{ int touch, w, h, position, keys, tilt, tilt_keys, extra, standing; }};
static const C CASES[] = {{
{cases}
}};
struct S {{ int w, h, tilt, half; }};
static const S SLATS[] = {{
{slat_cases}
}};
static void r(const tall_tile::Rect &x) {{ std::printf(" %d %d %d %d", x.x, x.y, x.w, x.h); }}
int main() {{
  for (const auto &c : CASES) {{
    const auto l = cover_tile::layout({{3, 5, c.w, c.h}}, c.touch, 8, 16, 2 * c.touch, c.position, c.keys, c.tilt, c.tilt_keys, c.extra, c.standing);
    std::printf("layout %d", (int) l.tier);
    for (const auto &g : l.groups) {{ r(g.area); r(g.control); r(g.caption); std::printf(" %d %d %d %d", g.keys, g.slider ? 1 : 0, g.horizontal ? 1 : 0, g.lying ? 1 : 0); }}
    r(l.swap); std::printf("\\n");
  }}
  for (const auto &c : SLATS) {{
    const auto s = cover_tile::slats(c.w, c.h, (float) c.tilt, 18, 7, c.half != 0);
    std::printf("slats");
    for (int i = 0; i < s.count; ++i) std::printf("%s%.1f,%.1f,%.1f,%.1f", i ? " " : " ", s.slat[i].x1, s.slat[i].y1, s.slat[i].x2, s.slat[i].y2);
    std::printf("\\n");
  }}
}}
''', tmp)

    def lines(self, tag):
        return [line[len(tag):].strip() for line in self.cpp.splitlines() if line.startswith(tag)]

    def test_a_cover_cards_layout_is_cover_tiles(self):
        fw = self.lines('layout')
        self.assertEqual((len(fw), len(self.ts['layouts'])), (len(self.CASES), len(self.CASES)))
        self.assertGreater(len({line.split()[0] for line in fw}), 5)   # every tier, NONE included, is met
        wrong = [(case, ts, c) for case, ts, c in zip(self.CASES, self.ts['layouts'], fw) if ts != c]
        self.assertEqual(wrong[:5], [], f'coverLayout is not cover_tile::layout in {len(wrong)} of {len(fw)} rooms')

    def test_the_slats_are_cover_tiles(self):
        fw = self.lines('slats')
        self.assertEqual((len(fw), len(self.ts['slat'])), (len(self.SLATS), len(self.SLATS)))
        wrong = []
        for case, ts, c in zip(self.SLATS, self.ts['slat'], fw):
            a, b = ts.split(), c.split()
            close = len(a) == len(b) and all(abs(float(x) - float(y)) <= 0.15 for p, q in zip(a, b) for x, y in zip(p.split(','), q.split(',')))
            if not close:
                wrong.append((case, ts, c))
        self.assertEqual(wrong[:5], [], 'slats() is not cover_tile::slats')


def line_of(size):
    """A Roboto face's line on the glass (the build's line_height): round(size * 1.172), as the editor's lineOf."""
    return round(size * 1.172)


class TallGeometry(unittest.TestCase):
    """A card more than a row high and a player over a whole page, as plain arithmetic on every board's look: the heading,
    body and control rows of tall_tile.h (layout, action), a thermostat's forms of climate_tile.h (layout) and the media
    card of media_card.h (layout), against model/tall-layout.ts and model/media-layout.ts (app 0.4.90) over a grid of
    rooms. The rooms are any the grid can give a card, and more."""

    WIDTHS = list(range(40, 1290, 61))
    HEIGHTS = list(range(30, 800, 43))
    MODES = (0, 2, 4)

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        looks, seen = [], set()
        for _, _, shape in SHAPES:
            ident = (shape['dpi'], shape['look'])
            if ident in seen:
                continue
            seen.add(ident)
            f = shape['fonts']
            looks.append({'dpi': shape['dpi'], 'look': shape['look'], 'name': line_of(f['label']), 'state': line_of(f['sublabel']),
                          'circle': shape['spacing']['circle'], 'faces': [line_of(f['setpoint']), line_of(f['watch_value']), line_of(f['sublabel_big'])],
                          'title': line_of(f['headline']), 'artist': line_of(f['sublabel_big']), 'small': line_of(f['sublabel'])})
        cls.looks = looks
        data = {'looks': looks, 'widths': cls.WIDTHS, 'heights': cls.HEIGHTS, 'modes': list(cls.MODES)}
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
const r = (b: any) => `${b.x},${b.y},${b.w},${b.h}`, out: string[] = [];
for (const look of DATA.looks) {
  const { px, large } = uiScale({ dpi: look.dpi, look: look.look });
  const gap = px(large ? 8 : 4), touch = Math.max(Math.floor((look.dpi * 7 + 12) / 25), px(large ? 48 : 34)), reach = px(large ? 740 : 620);
  for (const width of DATA.widths) for (const height of DATA.heights) {
    for (const rows of [[], [touch + 2], [touch + 2, touch + 2]]) {
      const l = tallLayout({ width, height, nameH: look.name, stateH: look.state, icon: look.circle, gap, touch: Math.floor((look.dpi * 7 + 12) / 25), reach, rows });
      out.push(`tall ${l ? `${l.state ? 1 : 0} ${r(l.header)} ${r(l.body)} ${l.rows.map(r).join(" ")}` : "none"}`);
    }
    const a = tallAction(width, height, look.circle, look.circle - 10, look.name, look.state, gap, Math.min(width, 2 * touch), touch);
    out.push(`action ${a ? `${r(a.icon)} ${r(a.title)} ${r(a.state)} ${r(a.control)}` : "none"}`);
    for (const modes of DATA.modes) for (const wide of [0, 60, 200]) {
      const c = climateLayout({ large, touch, gap, faceH: look.faces, faceW: [wide * 2, wide, Math.floor(wide / 2)], captionH: look.state, maxWidth: reach, px },
        width, Math.floor(height / 4), height, modes);
      out.push(`climate ${c.form} ${c.face} ${c.caption ? 1 : 0} ${r(c.stepper)} ${r(c.minus)} ${r(c.plus)} ${r(c.number)} ${r(c.captionBox)} ${r(c.bar)} ${c.room}`);
    }
    for (const art of [false, true]) for (const clockW of [0, 70]) {
      const m = mediaLayout({ large, art, clockW, titleH: look.title, artistH: look.artist, smallH: look.small, px }, width, height);
      out.push(`media ${m.wide ? 1 : 0} ${m.times ? 1 : 0} ${m.artist ? 1 : 0} ${[m.art, m.title, m.artistLine, m.bar, m.elapsed, m.total, m.prev, m.play, m.next, m.minus, m.volume, m.plus].map(r).join(" ")} ${m.artRadius}`);
    }
  }
}
console.log(JSON.stringify(out));''', data, tmp)
            entries = ',\n'.join(f'  {{{l["dpi"]}, "{l["look"]}", {l["name"]}, {l["state"]}, {l["circle"]}, {{{", ".join(map(str, l["faces"]))}}}, {l["title"]}, {l["artist"]}, {l["small"]}}}'
                                 for l in looks)
            cls.cpp = build_and_run(f'''#include "screen_text_en.h"
#define THEME_TEST
#include "components/smart_display/ui_scale.h"
#include "components/smart_display/tall_tile.h"
#include "components/smart_display/climate_tile.h"
#include "components/smart_display/media_card.h"
#include <array>
#include <cstdio>
struct Look {{ int dpi; const char *look; int name, state, circle; int faces[3]; int title, artist, small; }};
static const Look LOOKS[] = {{
{entries}
}};
static const int WIDTHS[] = {{{', '.join(map(str, cls.WIDTHS))}}};
static const int HEIGHTS[] = {{{', '.join(map(str, cls.HEIGHTS))}}};
static const int MODES[] = {{{', '.join(map(str, cls.MODES))}}};
template <class R> static void r(const R &b) {{ std::printf(" %d,%d,%d,%d", b.x, b.y, b.w, b.h); }}
int main() {{
  for (const auto &look : LOOKS) {{
    ui::configure(look.dpi, look.look);
    const bool large = ui::large();
    const int gap = ui::px(large ? 8 : 4), touch = std::max(ui::touch_min(), ui::px(large ? 48 : 34)), reach = ui::control_max_width();
    for (int width : WIDTHS) for (int height : HEIGHTS) {{
      for (int count = 0; count < 3; ++count) {{
        tall_tile::Metrics m{{width, height, look.name, look.state, look.circle, gap, ui::touch_min(), reach, {{touch + 2, touch + 2}}, count}};
        const auto l = tall_tile::layout(m);
        std::printf("tall");
        if (!l.fits) std::printf(" none");
        else {{ std::printf(" %d", l.state ? 1 : 0); r(l.header); r(l.body); for (int i = 0; i < l.count; ++i) r(l.rows[i]); }}
        std::printf("\\n");
      }}
      const auto a = tall_tile::action(width, height, look.circle, look.circle - 10, look.name, look.state, gap, std::min(width, 2 * touch), touch);
      std::printf("action");
      if (!a.fits) std::printf(" none"); else {{ r(a.icon); r(a.title); r(a.state); r(a.control); }}
      std::printf("\\n");
      for (int modes : MODES) for (int wide : {{0, 60, 200}}) {{
        climate_tile::Metrics cm;cm.large = large;cm.touch = touch;cm.gap = gap;cm.max_width = reach;cm.caption_h = look.state;
        for (int f = 0; f < 3; ++f) cm.face_h[f] = look.faces[f];
        cm.face_w = {{wide * 2, wide, wide / 2}};
        const auto c = climate_tile::layout(cm, width, height / 4, height, modes);
        const char *form = c.form == climate_tile::Form::big ? "big" : c.form == climate_tile::Form::row ? "row" : "none";
        std::printf("climate %s %d %d", form, c.face, c.caption ? 1 : 0);
        r(c.stepper); r(c.minus); r(c.plus); r(c.number); r(c.caption_box); r(c.bar); std::printf(" %d\\n", c.room);
      }}
      for (int art = 0; art < 2; ++art) for (int clock : {{0, 70}}) {{
        media_card::Metrics mm;mm.large = large;mm.art = art;mm.clock_w = clock;mm.title_h = look.title;mm.artist_h = look.artist;mm.small_h = look.small;
        const auto m = media_card::layout(mm, width, height);
        std::printf("media %d %d %d", m.wide ? 1 : 0, m.times ? 1 : 0, m.artist ? 1 : 0);
        for (const auto &b : {{m.art, m.title, m.artist_line, m.bar, m.elapsed, m.total, m.prev, m.play, m.next, m.minus, m.volume, m.plus}}) r(b);
        std::printf(" %d\\n", m.art_radius);
      }}
    }}
  }}
}}
''', tmp)

    def compare(self, tag):
        fw = [line for line in self.cpp.splitlines() if line.startswith(tag + ' ')]
        ts = [line for line in self.ts if line.startswith(tag + ' ')]
        self.assertEqual(len(fw), len(ts), f'{tag}: as many rooms')
        wrong = [(i, a, b) for i, (a, b) in enumerate(zip(ts, fw)) if a.split() != b.split()]
        self.assertEqual(wrong[:3], [], f'{tag}: the editor is not the firmware in {len(wrong)} of {len(fw)} rooms')
        return fw

    def test_a_tall_cards_heading_body_and_rows_are_tall_tiles(self):
        fw = self.compare('tall')
        self.assertTrue(any(line != 'tall none' for line in fw) and 'tall none' in fw)

    def test_one_centred_stack_is_tall_tiles_action(self):
        self.compare('action')

    def test_a_thermostats_forms_are_climate_tiles(self):
        fw = self.compare('climate')
        self.assertEqual({line.split()[1] for line in fw}, {'none', 'row', 'big'}, 'every form is met')

    def test_a_player_over_a_page_is_media_cards(self):
        fw = self.compare('media')
        self.assertEqual({line.split()[1] for line in fw}, {'0', '1'}, 'the wide and the stacked card are both met')


class CardHead(unittest.TestCase):
    """The head of a card of one row (app 0.4.90), from the WebAssembly build on every board's shape: where its circle,
    its name and its line stand (runtime_tiles head_row), the face of the name (name_font), which face its icon takes
    (center_icon) and the switch of a wide card at its right (layout_panel), against model/card-layout.ts. As in WatchCard,
    a density's build carries the frame and fonts of the first board that has them, and the editor gets the same."""

    @classmethod
    def setUpClass(cls):
        need(shutil.which('node'), 'node')
        need(WASM if WASM.exists() else None, 'web/src/wasm/firmware_preview.wasm')
        sys.path.insert(0, str(WEB / 'wasm'))
        import preview_profiles  # noqa: E402
        drawn = {(dpi, look): core.SHAPES[entry] for dpi, look, entry in preview_profiles.variants()}
        cls.cases, screens = [], []
        attrs = {'brightness': 128, 'supported_color_modes': ['brightness']}
        for key, board, shape in SHAPES:
            profile = drawn[(shape['dpi'], shape['look'])]
            mine = {**shape, 'fonts': profile['fonts'], 'spacing': profile['spacing'], 'icon_bpp': profile['icon_bpp']}
            layouts = []
            for size, columns in (('single', 1), ('wide', 2)):
                if columns > shape['columns']:
                    continue
                for name in ('Lamp', 'The lamp over the long table in the dining room'):
                    o = core.screen_options({'entity': 'light.parity', 'options': {'size': size, 'controls': 'toggle'}}, attrs, 'on') or {}
                    layouts.append({'key': str(len(cls.cases)), 'tiles': [{'entity': 'light.parity', 'name': name, 'state': 'on', 'a': attrs, 'slot': 0, 'o': o}]})
                    cls.cases.append({'key': f'{key} {size} {name[:8]}', 'shape': mine, 'columns': columns, 'name': name})
            screens.append({'key': key, 'width': shape['width'], 'height': shape['height'], 'columns': shape['columns'],
                            'rows': shape['rows'], 'dpi': shape['dpi'], 'layouts': layouts})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screens.json'
            path.write_text(json.dumps(screens))
            out = subprocess.run(['node', str(WEB / 'wasm/layout_audit.mjs'), str(path)], check=True, capture_output=True, text=True).stdout
        cls.firmware = {}
        for report in json.loads(out):
            if 'error' in report:
                raise AssertionError(f"{report['screen']}: {report['error']}")
            objects = [o for o in report['objects'] if o['card'] == 0]
            root = report['cards'][0]['object']
            box = next(o for o in objects if o['id'] == root)
            children = [o for o in objects if o['parent'] == root]
            circle = next(o for o in children if o['type'] == 'object' and o['radius'] >= 999)
            icon = next(o for o in objects if o['parent'] == circle['id'] and o['type'] == 'label')
            labels = [o for o in children if o['type'] == 'label' and not o['icon']]
            key = next((o for o in objects if o['radius'] == 32767 and any(p['id'] == o['parent'] and p['parent'] == root for p in objects)), None)
            panel = next((o for o in objects if key and o['id'] == key['parent']), None)
            cls.firmware[int(report['layout'])] = {'box': box, 'circle': circle, 'icon': icon, 'title': labels[0], 'value': labels[1], 'panel': panel}
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts('''
console.log(JSON.stringify(DATA.cases.map((c: any) => {
  const s = c.shape, room = cardRoom(s, { across: s.columns, down: s.rows, column: 0, row: 0, columns: c.columns, rows: 1, paged: false });
  const panel = c.columns > 1 ? cardPanel(s, "toggle", restContent(s, s.columns, c.columns), room) : null;
  return { room, panel, head: cardHead(s, cardLook(s), room, panel?.taken ?? 0, "F0335", true, c.columns > 1) };
})));''', {'cases': cls.cases}, tmp)

    def test_the_circle_the_name_and_the_line_stand_where_head_row_puts_them(self):
        for i, case in enumerate(self.cases):
            fw, ts, where = self.firmware[i], self.ts[i], self.cases[i]['key']
            room, head = ts['room'], ts['head']
            x0, y0 = fw['box']['x1'] + 1 + room['pad'], fw['box']['y1'] + 1 + room['padY']
            self.assertEqual(room['outer'], fw['box']['y2'] - fw['box']['y1'] + 1, f'{where}: the card\'s height')
            circle = fw['circle']
            self.assertEqual([head['circle']['x'], head['circle']['y'], head['circle']['size']],
                             [circle['x1'] - x0, circle['y1'] - y0, circle['x2'] - circle['x1'] + 1], f'{where}: the circle')
            self.assertEqual(head['circle']['icon'], fw['icon']['line_height'], f'{where}: the icon\'s face (center_icon)')
            for part in ('title', 'value'):
                label, mine = fw[part], head[part]
                self.assertEqual([mine['x'], mine['y'], mine['line'], mine['width']],
                                 [label['x1'] - x0, label['y1'] - y0, label['line_height'], label['x2'] - label['x1'] + 1], f'{where}: the {part}')

    def test_the_icon_is_measured_by_the_box_esphome_built(self):
        """The bulb's ink (docs/ICONS.md, "An icon in its circle"): the editor sizes it by the box ESPHome built at the
        face and bits a pixel the WebAssembly build draws it in, which its table holds for every profile
        (model/card-layout.ts circleIcon). Where it stands in its circle is center_icon's arithmetic, held on every
        icon by tests/test_icon_glyphs.py."""
        try:
            from esphome.components.font import glyph_to_glyphinfo
            import glyph_boxes
        except ImportError:
            need(None, 'ESPHome (pip install esphome at the version of screen_manager/Dockerfile)')
        for i, case in enumerate(self.cases):
            fw, circle, where = self.firmware[i], self.ts[i]['head']['circle'], case['key']
            info = glyph_to_glyphinfo(chr(0xF0335), glyph_boxes._face(str(glyph_boxes.TTF)), fw['icon']['line_height'], case['shape']['icon_bpp'])
            ink = circle['ink']
            self.assertTrue(ink['built'], f'{where}: the bulb at {circle["icon"]} px is not in icon-glyphs.json')
            self.assertEqual([ink['w'], ink['h']], [info.width, info.height], f'{where}: the box of the icon (center_icon)')

    def test_a_wide_cards_switch_stands_where_layout_panel_puts_it(self):
        for i, case in enumerate(self.cases):
            if case['columns'] < 2:
                continue
            fw, ts, where = self.firmware[i], self.ts[i], case['key']
            room, panel = ts['room'], ts['panel']
            x0, y0 = fw['box']['x1'] + 1 + room['pad'], fw['box']['y1'] + 1 + room['padY']
            p = fw['panel']
            self.assertEqual([panel['x'], panel['y'], panel['width'], panel['height']],
                             [p['x1'] - x0, p['y1'] - y0, p['x2'] - p['x1'] + 1, p['y2'] - p['y1'] + 1], f'{where}: the switch')


class VacuumTile(unittest.TestCase):
    """A robot vacuum's larger tile (vacuum_tile.h, docs/VACUUM.md "A larger tile") in model/vacuum-tile.ts: the line with
    its keys and the word that opens the rooms, the ground, the seam, the map, the rooms as icons or words with their
    "+N" and the routines, on every board's shape over a sweep of rooms, for each face and for robots that offer less.
    Both sides measure a text the same way (half a face's size per letter), so only the planning is compared."""

    ROOMS = ['Kitchen', 'Living room', 'Hallway', 'Bedroom', 'Office', 'Bathroom', 'Guest room', 'Laundry', 'Nursery', 'Garage']
    ROUTINES = ['After dinner', 'Daily clean', 'Deep clean', 'Empty the bin', 'Mop the kitchen']
    # (rooms, routines, pill, second, state, battery, a low card's padding over it, progress, radius, pad)
    ROBOTS = [(6, 5, 1, 0, 'docked', 100, 0, -1, 22, 12), (10, 2, 0, 0, 'cleaning', 64, 1, 42, 16, 8),
              (0, 1, 1, 1, 'error', 15, 0, -1, 22, 12), (3, 0, 1, 1, 'cleaning', -1, 0, 7, 12, 6)]
    FACES = ('map', 'rooms', 'routines', 'map_rooms')
    STATES = ('docked', 'cleaning', 'error')

    TS = '''
const b = (x: any) => x && x.w > 0 && x.h > 0 ? `${x.x},${x.y},${x.w},${x.h}` : "-";
const list = (v: any[]) => v.map((r: any) => `${b(r)}:${r.index}`).join("/") || "-";
const out: string[] = [];
const fonts: Record<string, any> = {};
for (const key of Object.keys(DATA.shapes)) fonts[key] = vacuumMetrics(DATA.shapes[key]).fonts;
for (const c of DATA.cases) {
  const s = DATA.shapes[c[0]];
  const l = vacuumLayout(s, { face: c[1], width: c[2], height: c[3], rooms: DATA.rooms.slice(0, c[4]), routines: DATA.routines.slice(0, c[5]),
    map: true, pill: c[6] ? "By area" : "", second: !!c[7], state: c[8], battery: c[9] < 0 ? null : c[9], progress: c[11] < 0 ? null : c[11],
    radius: c[12], pad: c[13], padTop: c[10] ? 2 : undefined, measure: (text: string, size: number) => Math.floor(text.length * size * 55 / 100) });
  out.push([b(l.foot), b(l.hero), l.seam ? `${b(l.seam)}=${l.seam.fill}` : "-", b(l.circle), b(l.text), +l.battery, b(l.pill), b(l.second), b(l.first),
    b(l.inner), b(l.map), list(l.rooms), +l.words, l.roomCircle, +l.bigIcons, l.more ? `${b(l.more)}+${l.more.count}` : "-", list(l.routines),
    l.routinesMore ? `${b(l.routinesMore)}+${l.routinesMore.count}` : "-"].join(" "));
}
console.log(JSON.stringify({ out, fonts }));'''

    CPP = r'''#include "components/smart_display/vacuum_tile.h"
#include <cstdio>
using namespace vacuum_tile;
struct C { int dpi; const char *look; int face, w, h, rooms, routines, pill, second, state, battery, charging, progress, radius, pad,
           label, small, mini, icon, watch, circle; };
static const C CASES[] = {
@CASES@
};
static const char *FACE_NAMES[] = {"map", "rooms", "routines", "map_rooms"};
static const char *STATES[] = {"docked", "cleaning", "error"};
static const std::vector<std::string> ROOMS = {@ROOMS@}, ROUTINES = {@ROUTINES@};
static std::string b(const Box &x) { return x.empty() ? "-" : std::to_string(x.x) + "," + std::to_string(x.y) + "," + std::to_string(x.w) + "," + std::to_string(x.h); }
template <class T> static std::string list(const std::vector<T> &v) {
  std::string o;
  for (const auto &p : v) o += (o.empty() ? "" : "/") + b(p) + ":" + std::to_string(p.index);
  return o.empty() ? "-" : o;
}
static std::string more(const More &m) { return m.empty() ? "-" : b(m) + "+" + std::to_string(m.count); }
int main() {
  for (const auto &c : CASES) {
    ui::configure(c.dpi, c.look);
    const int sizes[FACES] = {c.label, c.small, c.mini, c.icon, c.watch};
    Measure me;
    for (int i = 0; i < FACES; ++i) me.line[i] = (int) std::lround(sizes[i] * 1.172);
    me.circle = c.circle ? c.circle : ui::px(54);
    me.width = [&](Face f, const std::string &s) { return (int) (s.size() * sizes[f] * 55 / 100); };
    Input in;
    in.face = FACE_NAMES[c.face]; in.width = c.w; in.height = c.h;
    in.rooms.assign(ROOMS.begin(), ROOMS.begin() + c.rooms);
    in.routines.assign(ROUTINES.begin(), ROUTINES.begin() + c.routines);
    in.map = true; in.pill = c.pill ? "By area" : ""; in.second = c.second; in.state = STATES[c.state]; in.battery = c.battery;
    in.progress = c.progress; in.radius = c.radius; in.pad = c.pad; in.pad_top = c.charging ? 2 : -1;
    const Layout l = plan(me, in);
    const std::string seam = l.seam.empty() ? "-" : b(l.seam) + "=" + std::to_string(l.seam_fill);
    std::printf("plan %s %s %s %s %s %d %s %s %s %s %s %s %d %d %d %s %s %s\n", b(l.foot).c_str(), b(l.hero).c_str(), seam.c_str(),
                b(l.circle).c_str(), b(l.text).c_str(), l.battery ? 1 : 0, b(l.pill).c_str(), b(l.second).c_str(), b(l.first).c_str(),
                b(l.inner).c_str(), b(l.map).c_str(), list(l.rooms).c_str(), l.words ? 1 : 0, l.room_circle, l.big_icons ? 1 : 0,
                more(l.more).c_str(), list(l.routines).c_str(), more(l.routines_more).c_str());
  }
}
'''

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        cls.cases = [(key, shape, face, w, h, robot)
                     for key, _, shape in SHAPES
                     for w in range(140, min(shape['width'], 1100), 67)
                     for h in range(130, min(shape['height'], 760), 59)
                     for face in cls.FACES for robot in cls.ROBOTS]
        with tempfile.TemporaryDirectory() as tmp:
            data = {'shapes': {key: shape for key, _, shape in SHAPES}, 'rooms': cls.ROOMS, 'routines': cls.ROUTINES,
                    'cases': [[c[0], c[2], c[3], c[4], *c[5]] for c in cls.cases]}
            cls.ts = run_ts(cls.TS, data, tmp)
            rows = []
            for key, shape, face, w, h, robot in cls.cases:
                f = cls.ts['fonts'][key]
                rooms, routines, modes, second, state, battery, charging, progress, radius, pad = robot
                rows.append('{%d,%s,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d}' % (
                    shape.get('dpi') or 0, json.dumps(shape.get('look') or 'standard'), cls.FACES.index(face), w, h, rooms, routines, modes,
                    second, cls.STATES.index(state), battery, charging, progress, radius, pad,
                    f['label'], f['small'], f['mini'], f['icon'], f['watchIcon'], (shape.get('spacing') or {}).get('circle') or 0))
            source = (cls.CPP.replace('@CASES@', ',\n'.join(rows)).replace('@ROOMS@', cpp_strings(cls.ROOMS))
                      .replace('@ROUTINES@', cpp_strings(cls.ROUTINES)))
            cls.cpp = build_and_run(source, tmp)

    def test_the_editors_tile_is_the_firmwares_plan(self):
        fw = [line[5:] for line in self.cpp.splitlines() if line.startswith('plan ')]
        ts = self.ts['out']
        self.assertEqual((len(fw), len(ts)), (len(self.cases), len(self.cases)))
        # Every arrangement is met: a seam, the word, rooms as words and as icons with a last "+N", routines with theirs.
        self.assertTrue(any(line.split()[2] != '-' for line in fw))
        self.assertTrue(any(line.split()[6] != '-' for line in fw))
        self.assertTrue(any(line.split()[12] == '1' for line in fw) and any(line.split()[13] != '0' for line in fw))
        self.assertTrue(any(line.split()[15] != '-' for line in fw))
        self.assertTrue(any(line.split()[17] != '-' for line in fw))
        wrong = [(c[0], c[2], c[3], c[4], c[5], t, f) for c, t, f in zip(self.cases, ts, fw) if t != f]
        self.assertEqual(wrong[:3], [], f'vacuumLayout is not vacuum_tile::plan in {len(wrong)} of {len(fw)} rooms')


PRESETS_H = (ROOT / 'components/smart_display/module_light_presets.h').read_text()


class LightPresets(unittest.TestCase):
    """A light's presets (module_light_presets.h, docs/LIGHT_PRESETS.md) in model/light-presets.ts: the colour of a disc
    (Home Assistant's temperature2rgb and hs2rgb) and its luminance, whether a disc writes its brightness, which preset a
    light shows, the row the keys stand in, and their sizes on every board's glass."""

    ROWS = [(length, across, count, wanted, least, gap) for length in range(0, 330, 13) for across in (0, 18, 30, 41, 60)
            for count in range(0, 6) for wanted, least in ((41, 34), (28, 24), (36, 36)) for gap in (6, 10)]
    HUES = [(h, s) for h in range(0, 361, 7) for s in range(0, 101, 5)]
    # (level, kind: 0 a brightness alone, 1 white, 2 colour, kelvin, hue, saturation)
    PRESETS = [(80, 1, 2700, 0, 0), (60, 2, 0, 280, 41), (30, 0, 0, 0, 0), (50, 2, 0, 2, 97), (100, 1, 6500, 0, 0)]
    # (on, white, level, kelvin, hue, saturation)
    LIGHTS = [(on, white, level, kelvin, hue, sat) for on in (0, 1) for white in (0, 1) for level in (29, 30, 31, 32, 59, 61, 79, 82, 100)
              for kelvin in (2650, 2700, 2751, 6450) for hue in (0, 279, 283, 284, 358) for sat in (38, 41, 44, 100)]

    TS = '''
const preset = (p: number[]) => p[1] === 1 ? { b: p[0], k: p[2] } : p[1] === 2 ? { b: p[0], h: p[3], s: p[4] } : { b: p[0] };
const lum = (c: number) => Math.round(luminosity(c) * 1e6);
const kelvins: string[] = [];
for (let k = 1000; k <= 15000; k += 50) kelvins.push(`${kelvinRgb(k)} ${lum(kelvinRgb(k))}`);
console.log(JSON.stringify({
  size: DATA.shapes.map((shape: any) => { const z = presetSizes(shape); return [z.tileKey, z.least, z.gap, z.ringPad, z.ring].join(" "); }),
  row: DATA.rows.map((r: number[]) => { const o = presetRow(r[0], r[1], r[2], r[3], r[4], r[5]); return [o.count, o.size, o.gap, o.length].join(" "); }),
  kelvin: kelvins,
  hue: DATA.hues.map((x: number[]) => `${hsRgb(x[0], x[1])} ${lum(hsRgb(x[0], x[1]))}`),
  level: DATA.presets.map((p: number[]) => `${Number(levelShown(preset(p), false))} ${Number(levelShown(preset(p), true))}`),
  shows: DATA.lights.map((l: number[]) => DATA.presets.map((p: number[]) =>
    shows(preset(p), { on: !!l[0], white: !!l[1], level: l[2], kelvin: l[3], hue: l[4], saturation: l[5] }) ? 1 : 0).join("")),
}));'''

    CPP = r'''#define LIGHT_PRESETS_TEST
#include "components/smart_display/ui_scale.h"
#include "components/smart_display/module_light_presets.h"
#include <cmath>
#include <cstdio>
using namespace light_presets;
@SIZES@
struct Look { int dpi; const char *look; };
static const Look LOOKS[] = {
@LOOKS@
};
static const int ROWS[][6] = {
@ROWS@
};
static const int HUES[][2] = {
@HUES@
};
static const int PRESETS[][5] = {
@PRESETS@
};
static const int LIGHTS[][6] = {
@LIGHTS@
};
static Preset preset(const int *p) { return make(p[0], p[2], p[3], p[4], p[1] == 1, p[1] == 2); }
static long lum(uint32_t c) { return std::lround(luminosity(c) * 1e6); }
int main() {
  for (const auto &l : LOOKS) { ui::configure(l.dpi, l.look); std::printf("size %d %d %d %d %d\n", tile_key(), least(), gap(), ring_pad(), ring()); }
  for (const auto &r : ROWS) { const auto o = row(r[0], r[1], r[2], r[3], r[4], r[5]); std::printf("row %d %d %d %d\n", o.count, o.size, o.gap, o.length()); }
  for (int k = 1000; k <= 15000; k += 50) std::printf("kelvin %u %ld\n", kelvin_rgb(k), lum(kelvin_rgb(k)));
  for (const auto &h : HUES) std::printf("hue %u %ld\n", hs_rgb(h[0], h[1]), lum(hs_rgb(h[0], h[1])));
  for (const auto &p : PRESETS) {
    Presets off, on; on.levels = true; const auto x = preset(p);
    std::printf("level %d %d\n", off.label(x).empty() ? 0 : 1, on.label(x).empty() ? 0 : 1);
  }
  for (const auto &l : LIGHTS) {
    Light light; light.on = l[0]; light.white = l[1]; light.level = l[2]; light.kelvin = l[3]; light.hue = l[4]; light.saturation = l[5];
    std::printf("shows ");
    for (const auto &p : PRESETS) std::printf("%d", shows(preset(p), light) ? 1 : 0);
    std::printf("\n");
  }
}
'''

    @classmethod
    def setUpClass(cls):
        compiler(), node()
        # The keys' sizes as the module has them, cut out of it as they stand (they sit beside its LVGL drawing).
        sizes = '\n'.join(f'static int {name}() {{ return {cut(r"inline int " + name + r"\(\) \{ return (.*?); \}", PRESETS_H, name)}; }}'
                          for name in ('tile_key', 'least', 'gap', 'ring_pad', 'ring'))
        table = lambda rows: ',\n'.join('{' + ','.join(map(str, r)) + '}' for r in rows)
        with tempfile.TemporaryDirectory() as tmp:
            cls.ts = run_ts(cls.TS, {'shapes': [shape for _, _, shape in SHAPES], 'rows': cls.ROWS, 'hues': cls.HUES,
                                     'presets': cls.PRESETS, 'lights': cls.LIGHTS}, tmp)
            looks = ',\n'.join('{%d, %s}' % (shape.get('dpi') or 0, json.dumps(shape.get('look') or 'standard')) for _, _, shape in SHAPES)
            source = (cls.CPP.replace('@SIZES@', sizes).replace('@LOOKS@', looks).replace('@ROWS@', table(cls.ROWS))
                      .replace('@HUES@', table(cls.HUES)).replace('@PRESETS@', table(cls.PRESETS)).replace('@LIGHTS@', table(cls.LIGHTS)))
            cls.cpp = build_and_run(source, tmp)

    def firmware(self, tag):
        return [line[len(tag) + 1:] for line in self.cpp.splitlines() if line.startswith(tag + ' ')]

    def same(self, tag, cases=None):
        fw, ts = self.firmware(tag), self.ts[tag]
        self.assertEqual(len(fw), len(ts), tag)
        wrong = [(case, t, f) for case, t, f in zip(cases or fw, ts, fw) if t != f]
        self.assertEqual(wrong[:3], [], f'{tag}: the editor is not module_light_presets.h in {len(wrong)} of {len(fw)} cases')
        return fw

    def test_the_keys_sizes_are_the_modules(self):
        self.same('size', [key for key, _, _ in SHAPES])

    def test_the_row_is_light_presets_row(self):
        fw = self.same('row', self.ROWS)
        self.assertTrue(any(line.split()[0] not in ('0', '4') for line in fw))

    def test_the_colours_and_their_luminance_are_home_assistants(self):
        # A host compiler may fuse a multiply and an add (an FMA) that the glass and the browser round apart, so a channel
        # that lands on a half rounds one way or the other: a step of one is the same colour.
        for tag, cases in (('kelvin', None), ('hue', self.HUES)):
            fw, ts = self.firmware(tag), self.ts[tag]
            self.assertEqual(len(fw), len(ts), tag)
            def near(a, b):
                (ca, la), (cb, lb) = map(int, a.split()), map(int, b.split())
                return all(abs((ca >> s & 255) - (cb >> s & 255)) <= 1 for s in (0, 8, 16)) and abs(la - lb) <= 5000
            wrong = [(case, t, f) for case, t, f in zip(cases or fw, ts, fw) if not near(t, f)]
            self.assertEqual(wrong[:3], [], f'{tag}: the editor is not module_light_presets.h in {len(wrong)} of {len(fw)} cases')

    def test_a_disc_writes_its_brightness_as_the_module_does(self):
        self.same('level', self.PRESETS)

    def test_the_preset_a_light_shows_is_light_presets_shows(self):
        fw = self.same('shows', self.LIGHTS)
        self.assertTrue(any('1' in line for line in fw))


if __name__ == '__main__':
    unittest.main()


GRAPH_SERIES = [
    [20.0 + (i * 7 % 11) * 0.37 for i in range(24)],
    [230.0] * 19 + [229.5, 229.4, 229.6, 230.1, 230.3],
    [0.0, 2.0, None, 4.0] + [None] * 18 + [3.0, 1.0],
    [5.0, 5.0, 5.0],
    [12.5],
    [None, -3.0, -1.0, None, None, 8.0, 7.5, 7.0, 6.0, None, 2.0, 2.5, 3.0, 9.0, 1.0, 0.0, None, 4.0, 4.0, 4.0, 5.0, 6.0, 7.0, 8.0],
]
GRAPH_BOXES = [(200, 50, 2), (120, 40, 2), (331, 92, 3), (64, 18, 2), (600, 160, 3)]


class Graph(unittest.TestCase):
    """A sensor's graph on a card: render_graph's points through smooth(), the wide card's share and the fill."""

    def test_the_points_are_render_graphs(self):
        compiler(), node()
        graph = cut(r'inline void render_graph\(Widgets &w,const Tile &t,bool large,int x,int y,int width,int height\) \{\s*'
                    r'begin_extra\(w,"graph",x\+width,y\+height\);(.*?)unsigned count=smooth',
                    (ROOT / 'components/smart_display/weather_tile_lvgl.h').read_text(), 'render_graph')
        smooth = cut(r'inline unsigned smooth\(.*?\n\}', (ROOT / 'components/smart_display/tile_widgets_lvgl.h').read_text(), 'smooth()')
        cases = [(series, box) for series in GRAPH_SERIES for box in GRAPH_BOXES]
        rows = ',\n'.join('{{%s}, %d, %d, %d}' % (', '.join('NAN' if v is None else repr(float(v)) + 'f' for v in series), *box)
                           for series, box in cases)
        with tempfile.TemporaryDirectory() as tmp:
            out = build_and_run(f'''#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>
typedef int32_t lv_value_precise_t;
struct lv_point_precise_t {{ lv_value_precise_t x, y; }};
static const unsigned POINT_BUFFER = 256;
{smooth}
struct Tile {{ std::vector<float> history; }};
struct Case {{ std::vector<float> history; int width, height, stroke; }};
static const Case CASES[] = {{
{rows}
}};
int main() {{
  lv_point_precise_t points[POINT_BUFFER];
  for (const auto &c : CASES) {{
    const Tile t{{c.history}};const int width=c.width,height=c.height;
    // render_graph as it stands, its stroke the case's (ui::px(large?3:2) on the glass).
    struct {{ int px(int v) const {{ return v; }} }} ui_;
    const bool large=c.stroke==3;
    auto px=[&](int v){{ return v; }};
{graph.replace('ui::px', 'px')}
    unsigned count=smooth(raw,n,points,POINT_BUFFER,width,height);
    for (unsigned i = 0; i < count; ++i) std::printf("%d,%d ", (int)points[i].x, (int)points[i].y);
    std::printf("\\n");
  }}
}}
''', tmp)
            mine = run_ts('''
console.log(JSON.stringify(DATA.cases.map(([series, [w, h, stroke]]: any) => cardPoints(series, w, h, stroke).map((p) => `${p.x},${p.y}`).join(" "))));''',
                          {'cases': cases}, tmp)
        # The same points, each within a pixel: whether `a-b*c` is rounded once (a fused multiply-add) or twice is the
        # compiler's and the chip's choice (the S3 and the P4 have madd.s), and moves a cut to a whole pixel by one.
        for (series, box), fw, ts in zip(cases, out.splitlines(), mine):
            theirs = [tuple(map(int, p.split(','))) for p in fw.split()]
            ours = [tuple(map(int, p.split(','))) for p in ts.split()]
            self.assertEqual(len(ours), len(theirs), f'{box} {series}: cardPoints draws another number of points than smooth()')
            for a, b in zip(ours, theirs):
                self.assertLessEqual(max(abs(a[0] - b[0]), abs(a[1] - b[1])), 1, f'{box} {series}: {a} is not render_graph\'s {b}')

    def test_the_wide_cards_share_and_the_fill_are_the_firmwares(self):
        node()
        side = cut(r'int chart_w=graph_side\?content_w\*(\d+)/100', TILES, "graph_side's share")
        fill = cut(r'inline uint8_t fill_opacity\(\) \{ return dark \? \d+ : (\d+); \}',
                   (ROOT / 'components/smart_display/theme.h').read_text(), 'theme::fill_opacity()')
        with tempfile.TemporaryDirectory() as tmp:
            mine = run_ts('console.log(JSON.stringify([GRAPH_SIDE, GRAPH_FILL]));', {}, tmp)
        self.assertEqual(mine[0], int(side), 'GRAPH_SIDE is not graph_side\'s share')
        self.assertAlmostEqual(mine[1], int(fill) / 255, msg='GRAPH_FILL is not theme::fill_opacity() of a light card')
