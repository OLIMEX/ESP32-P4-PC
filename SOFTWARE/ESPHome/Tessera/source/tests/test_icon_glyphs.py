"""An icon in its circle on every board, the editor against the screen (docs/ICONS.md, "An icon in its circle").

For every glyph of the fixed set, at every board's icon face, keys' face and bits a pixel, in the circles a card
draws it in:

- the screen: runtime_tiles' own icon_ink and center_icon, cut out of runtime_tiles.h as they stand and compiled with a
  few lines that stand in for LVGL: a font that answers with the glyph as ESPHome built it (glyph_to_glyphinfo, asked
  here, not read from the editor's table, and the descriptor ESPHome's font.cpp makes of it), and LVGL's centring of a
  child in its parent, `pw / 2 - w / 2` plus the offset (lv_obj_pos.c, lv_obj_refr_pos);
- the editor: model/card-layout.ts circleIcon, run as it is by vite-node (tests/test_editor_parity.py run_ts), with the
  table it ships (web/src/model/icon-glyphs.json).

Both must take the same face and put a box of the same size at the same place. The editor's table holds what ESPHome
builds at the add-on's version (tools/generate_icons.py refuses another), so this test needs that ESPHome; CI installs
it. Before this test the editor estimated the box from the glyph's outline, and took another face than the screen for
1 to 42 icons a board (the E1001 42, the D1001 30, the CYD 27).
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_editor_parity import TILES, core, cut, need, run_ts  # noqa: E402
import tile_icons  # noqa: E402

DOCKERFILE = ROOT / 'screen_manager/Dockerfile'
CODES = sorted({code.upper() for code in tile_icons.GLYPHS.values()})


def esphome():
    """ESPHome's glyph_to_glyphinfo and pt_to_px at the add-on's version, and the font's FreeType face."""
    wanted = re.search(r'^FROM ghcr\.io/esphome/esphome:(\S+)', DOCKERFILE.read_text(), re.M)[1]
    try:
        from esphome.components.font import glyph_to_glyphinfo, pt_to_px
        from esphome.const import __version__
        import glyph_boxes
    except ImportError:
        need(None, f'ESPHome {wanted} (pip install esphome=={wanted})')
    if __version__ != wanted:
        need(None, f'ESPHome {wanted}, the add-on\'s (this is {__version__})')
    return glyph_to_glyphinfo, pt_to_px, glyph_boxes._face(str(glyph_boxes.TTF))


# The few lines of LVGL center_icon asks for, and its two functions as runtime_tiles.h has them.
HOST = r'''
#include "screen_text_en.h"
#define THEME_TEST
#include "../components/smart_display/header_bar.h"
#include "../components/smart_display/tile_controls.h"
#include <cstdio>
#include <cstring>
#include <map>
struct lv_font_glyph_dsc_t { uint16_t adv_w = 0, box_w = 0, box_h = 0; int16_t ofs_x = 0, ofs_y = 0; };
struct lv_font_t { int32_t line_height = 0, base_line = 0; std::map<uint32_t, lv_font_glyph_dsc_t> glyphs; };
struct lv_obj_t { lv_obj_t *parent = nullptr; int32_t w = 0, h = 0; const lv_font_t *font = nullptr; std::string text; int32_t dx = 0, dy = 0; };
enum { LV_PART_MAIN = 0, LV_ALIGN_CENTER = 9 };
inline const lv_font_t *lv_obj_get_style_text_font(lv_obj_t *o, int) { return o->font; }
inline void lv_obj_set_style_text_font(lv_obj_t *o, const lv_font_t *f, int) { o->font = f; }
inline lv_obj_t *lv_obj_get_parent(lv_obj_t *o) { return o->parent; }
inline int32_t lv_obj_get_style_width(lv_obj_t *o, int) { return o->w; }
inline int32_t lv_obj_get_style_height(lv_obj_t *o, int) { return o->h; }
inline const char *lv_label_get_text(lv_obj_t *o) { return o->text.c_str(); }
inline bool lv_font_get_glyph_dsc(const lv_font_t *f, lv_font_glyph_dsc_t *g, uint32_t cp, uint32_t) {
  auto it = f->glyphs.find(cp);
  if (it == f->glyphs.end()) return false;
  *g = it->second;
  return true;
}
inline void lv_obj_align(lv_obj_t *o, int, int32_t dx, int32_t dy) { o->dx = dx; o->dy = dy; }
namespace runtime_tiles {
inline const lv_font_t *mini_icon_font = nullptr;
%s
}
static std::string utf8(uint32_t c) {
  return {char(0xF0 | (c >> 18)), char(0x80 | ((c >> 12) & 0x3F)), char(0x80 | ((c >> 6) & 0x3F)), char(0x80 | (c & 0x3F))};
}
// One font as ESPHome's font.cpp hands it to LVGL: its line, its baseline from the bottom, and the glyph's descriptor.
static void font_of(lv_font_t &f, uint32_t code, int line, int ascent, int w, int h, int ox, int oy, int adv) {
  f.line_height = line; f.base_line = line - ascent;
  lv_font_glyph_dsc_t g; g.adv_w = adv; g.box_w = w; g.box_h = h; g.ofs_x = ox; g.ofs_y = line - h - oy - f.base_line;
  f.glyphs[code] = g;
}
int main() {
  unsigned code; int side, a[7], b[7];
  while (std::scanf("%%x %%d %%d %%d %%d %%d %%d %%d %%d %%d %%d %%d %%d %%d %%d %%d", &code, &side, &a[0], &a[1], &a[2], &a[3], &a[4], &a[5],
                    &a[6], &b[0], &b[1], &b[2], &b[3], &b[4], &b[5], &b[6]) == 16) {
    lv_font_t face, mini;
    font_of(face, code, a[0], a[1], a[2], a[3], a[4], a[5], a[6]);
    font_of(mini, code, b[0], b[1], b[2], b[3], b[4], b[5], b[6]);
    runtime_tiles::mini_icon_font = &mini;
    lv_obj_t circle, icon;
    circle.w = circle.h = side; icon.parent = &circle; icon.font = &face; icon.text = utf8(code);
    runtime_tiles::center_icon(&icon);
    // LVGL centres the label, as wide as its glyph's advance and a line high, and moves it by center_icon's offset.
    lv_font_glyph_dsc_t g; lv_font_get_glyph_dsc(icon.font, &g, code, 0);
    const int x = side / 2 - g.adv_w / 2 + icon.dx, y = side / 2 - icon.font->line_height / 2 + icon.dy;
    const int top = (icon.font->line_height - icon.font->base_line) - g.box_h - g.ofs_y;
    std::printf("%%d %%d %%d %%d %%d\n", icon.font == &mini ? 1 : 0, x + g.ofs_x, y + top, g.box_w, g.box_h);
  }
}
'''


def center_icon_source():
    return '\n'.join([cut(r'inline bool icon_ink\(lv_obj_t \*icon,.*?\n\}', TILES, 'icon_ink'),
                      cut(r'inline void center_icon\(lv_obj_t \*icon\)\{.*?\n\}', TILES, 'center_icon')])


class IconInItsCircle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        glyph_to_glyphinfo, pt_to_px, face = esphome()
        # Every board's faces and circles, once each: the card's circle, and the smaller one of a small card (two thirds).
        boards = {}
        for key, board in core.SHAPES.items():
            if '/' in key:
                continue
            fonts, side = board['fonts'], board['spacing']['circle']
            ident = (fonts['icon'], fonts['icon_mini'], board['icon_bpp'], side)
            boards.setdefault(ident, key)
        glyphs = {}

        def glyph(code, size, bpp):
            if (code, size, bpp) not in glyphs:
                info = glyph_to_glyphinfo(chr(int(code, 16)), face, size, bpp)
                glyphs[code, size, bpp] = [pt_to_px(face.size.height), pt_to_px(face.size.ascender), info.width, info.height,
                                           info.offset_x, info.offset_y, info.advance]
            return glyphs[code, size, bpp]
        cls.cases, lines, shapes = [], [], {}
        for (icon, mini, bpp, circle), key in sorted(boards.items(), key=lambda item: item[1]):
            shapes[key] = {name: core.SHAPES[key][name] for name in ('dpi', 'look', 'fonts', 'spacing', 'icon_bpp')}
            for side in sorted({circle, circle * 2 // 3}):
                for code in CODES:
                    cls.cases.append({'board': key, 'side': side, 'code': code, 'sizes': [icon, mini]})
                    lines.append(' '.join(str(n) for n in [code, side, *glyph(code, icon, bpp), *glyph(code, mini, bpp)]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'center_icon.cpp'
            path.write_text(HOST % center_icon_source())
            binary = Path(tmp) / 'center_icon'
            build_and_run_binary(path, binary)
            out = subprocess.run([str(binary)], input='\n'.join(lines) + '\n', check=True, capture_output=True, text=True).stdout
        cls.screen = [[int(n) for n in line.split()] for line in out.splitlines()]
        with tempfile.TemporaryDirectory() as tmp:
            cls.editor = run_ts('''
const looks = new Map<string, ReturnType<typeof cardLook>>();
console.log(JSON.stringify(DATA.cases.map((c: any) => {
  if (!looks.has(c.board)) looks.set(c.board, cardLook(DATA.shapes[c.board]));
  const placed = circleIcon(looks.get(c.board)!, c.code, c.side);
  return [placed.icon, placed.ink?.x, placed.ink?.y, placed.ink?.w, placed.ink?.h, placed.ink?.built];
})));''', {'cases': [{k: c[k] for k in ('board', 'side', 'code')} for c in cls.cases], 'shapes': shapes}, tmp)

    def test_every_icon_takes_the_face_center_icon_gives_it(self):
        wrong = [f"{c['board']} {c['code']} in {c['side']}: the editor {mine[0]}, the screen {c['sizes'][fw[0]]}"
                 for c, fw, mine in zip(self.cases, self.screen, self.editor) if mine[0] != c['sizes'][fw[0]]]
        self.assertEqual(len(self.screen), len(self.cases))
        if wrong:
            self.fail(f'{len(wrong)} icons take another face in the editor than on the screen:\n' + '\n'.join(wrong[:40]))

    def test_every_icon_stands_where_center_icon_puts_it(self):
        # [left, top, width, height] of the ink in the circle.
        wrong = [f"{c['board']} {c['code']} in {c['side']}: the editor {mine[1:5]}, the screen {fw[1:]}"
                 for c, fw, mine in zip(self.cases, self.screen, self.editor) if mine[1:5] != fw[1:]]
        if wrong:
            self.fail(f'{len(wrong)} icons stand elsewhere in the editor than on the screen:\n' + '\n'.join(wrong[:40]))

    def test_the_editor_knows_every_box_it_draws(self):
        missing = sorted({f"{c['board']} at {mine[0]} px" for c, mine in zip(self.cases, self.editor) if not mine[5]})
        if missing:
            self.fail('icon-glyphs.json lacks these faces; run tools/generate_icons.py:\n' + '\n'.join(missing))


def build_and_run_binary(source, binary):
    """The host program, compiled as test_editor_parity compiles its own (its compiler, the repository's includes)."""
    from test_editor_parity import compiler
    subprocess.run([compiler(), '-std=c++17', f'-I{ROOT}', f'-I{ROOT / "tests"}', str(source), '-o', str(binary)], check=True)


class TheAppsOwnIcons(unittest.TestCase):
    """A screen's own icons (screen_icons.py): the add-on hands the editor their boxes from mdi_glyphs.json, the same
    ESPHome made for every icon of the font, and nothing where it has none, which the editor then estimates."""

    def test_a_screens_own_icons_get_the_boxes_esphome_built(self):
        glyph_to_glyphinfo, _, face = esphome()
        import screen_icons
        board = core.SHAPES['guition']
        codes = ['F04CF', 'F1A6C']
        table = screen_icons.ScreenIcons.glyphs({'board': 'guition'}, codes)
        self.assertEqual(sorted(table['faces']), sorted(f"{board['fonts'][n]}/{board['icon_bpp']}" for n in ('icon', 'icon_mini')))
        for name, text in table['faces'].items():
            size, bpp = map(int, name.split('/'))
            for i, code in enumerate(table['codes']):
                info = glyph_to_glyphinfo(chr(int(code, 16)), face, size, bpp)
                self.assertEqual([ord(text[2 * i]) - 48, ord(text[2 * i + 1]) - 48], [info.width, info.height], f'{code} at {name}')


if __name__ == '__main__':
    unittest.main()
