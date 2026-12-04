"""The box ESPHome builds around an icon's ink, which the screen sizes and centres an icon in its circle by.

runtime_tiles center_icon steps an icon down to the keys' smaller face when the corners of its ink reach past 78 % of
its circle, and centres the icon on that ink (docs/ICONS.md, "An icon in its circle"). The ink is the glyph's box as
ESPHome built it into the firmware: FreeType's rendering of the Material Design Icons font at the font's size
(auto-hinted, since the font brings no instructions of its own), reduced to the font's bits a pixel and, since ESPHome
2026.11, cropped to the pixels that are set. Nothing here works that out a second time: every box is what ESPHome's own
`glyph_to_glyphinfo` makes of the glyph, so the editor's mockup (web/src/model/card-layout.ts) holds what the screen
holds.

tools/generate_icons.py asks ESPHome (`table`, which needs ESPHome and the FreeType it brings) and writes two tables:
the fixed set at every face a board draws an icon in a circle with, for the editor (web/src/model/icon-glyphs.json),
and every icon of the font at the faces of the boards that take icons of their own, for this app
(mdi_glyphs.json). The app's image has ESPHome but not the font file, so the app does not ask ESPHome itself: it hands
the editor the part of that table a screen's own icons need (`part`), and the editor estimates a box from the glyph's
outline for a face the table does not hold.

The form: {'esphome': version, 'codes': [codepoint, ...], 'faces': {'<size>/<bpp>': text}}. A face's text holds two
characters per codepoint, in the order of `codes`: the box's width and its height, each the character whose code is 48
(`ZERO`) more than the number. Its place in the circle follows from those two alone (center_icon puts the box's left
edge at half the circle less half the box, whatever the glyph's offsets), so the offsets are left out.
"""
import functools
import json
from pathlib import Path

# The font, in a checkout of the repository: the generator and the tests ask ESPHome with it. In the app's image this
# file is /app/glyph_boxes.py, with no font and no folder two above it: the path names nothing there and nobody asks.
# Climbed a parent at a time, which stops at the root, where `parents[2]` raised and the app did not start
# (2026-11-28, a home Home Assistant on dev).
TTF = Path(__file__).resolve().parent.parent.parent / 'fonts/materialdesignicons-webfont.ttf'
EVERY = Path(__file__).with_name('mdi_glyphs.json')
# A number n is the character of code ZERO + n: '0' is 0, 'J' is 26. A box is never less than 0.
ZERO = 48


def faces_of(shapes):
    """{(size, bpp)} of every face a board draws an icon in a circle with: its card's icon face and the keys' smaller one
    it steps down to (boards.json `fonts.icon`, `fonts.icon_mini`, `icon_bpp`)."""
    found = set()
    for shape in shapes:
        fonts, bpp = (shape or {}).get('fonts') or {}, (shape or {}).get('icon_bpp')
        if bpp:
            found.update((fonts[name], bpp) for name in ('icon', 'icon_mini') if fonts.get(name))
    return found


# ---- asking ESPHome (the generator) ----
def esphome_version():
    from esphome.const import __version__
    return __version__


@functools.lru_cache(maxsize=None)
def _face(path):
    import freetype
    return freetype.Face(path)


def box(code, size, bpp, path=str(TTF)):
    """(width, height) of one glyph (a hex codepoint) as ESPHome builds it into a font of this size and bits a pixel."""
    from esphome.components.font import glyph_to_glyphinfo
    info = glyph_to_glyphinfo(chr(int(code, 16)), _face(path), size, bpp)
    return info.width, info.height


def _face_text(job):
    codes, size, bpp, path = job
    return ''.join(chr(ZERO + n) for code in codes for n in box(code, size, bpp, path))


def table(codes, faces, path=TTF, workers=None):
    """The boxes of these codepoints (hex, as tile_icons writes them) at these (size, bpp) faces, in the form above. With
    `workers`, the faces are rendered in that many processes (every icon of the font is some 190,000 glyphs)."""
    codes, faces = sorted({code.upper() for code in codes}), sorted(faces)
    jobs = [(codes, size, bpp, str(path)) for size, bpp in faces]
    if workers:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(workers) as pool:
            texts = list(pool.map(_face_text, jobs))
    else:
        texts = [_face_text(job) for job in jobs]
    return {'esphome': esphome_version(), 'codes': codes, 'faces': {f'{size}/{bpp}': text for (size, bpp), text in zip(faces, texts)}}


# ---- this app ----
@functools.lru_cache(maxsize=1)
def every():
    """mdi_glyphs.json: every icon of the font at the faces of the boards that take icons of their own."""
    return json.loads(EVERY.read_text())


def part(source, codes, faces):
    """The part of a table these codepoints and faces need, in the same form; None when it holds none of the faces."""
    index = {code: i for i, code in enumerate(source['codes'])}
    codes = sorted({code.upper() for code in codes if code.upper() in index})
    held = sorted(f'{size}/{bpp}' for size, bpp in faces if f'{size}/{bpp}' in source['faces'])
    if not codes or not held:
        return None
    return {'esphome': source['esphome'], 'codes': codes,
            'faces': {face: ''.join(source['faces'][face][2 * index[code]:2 * index[code] + 2] for code in codes) for face in held}}
