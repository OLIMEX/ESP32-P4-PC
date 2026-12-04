"""The firmware preview's profiles (web/wasm/preview_profiles.py) against the boards they stand for.

The preview is built once per density and look, with the fonts of one board of them (variants), and draws every board
of that density and look with those fonts. A font's glyphs are what ESPHome builds at the board's bits a pixel: a glass
of ink builds its letters and icons at 1 (packages/features/paper.yaml), the compact look its icons at 2. A board that
shares a profile with one of other bits would be drawn in glyphs it does not have, and the editor, which measures an
icon by the box ESPHome built at the board's own bits (docs/ICONS.md, "An icon in its circle"), would no longer agree
with its preview. Today no two boards of a profile differ; the day one does, the profile's key takes the bits too
(variants, the generated folders, profiles.h's dispatch and model/preview.ts's match), and the preview is built again.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web/wasm'))
import preview_profiles  # noqa: E402

SHAPES = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())


class Profiles(unittest.TestCase):
    def test_every_board_of_a_profile_has_its_fonts_bits(self):
        drawn = {(dpi, look): entry for dpi, look, entry in preview_profiles.variants()}
        for entry, shape in SHAPES.items():
            if not entry.startswith('checkout/'):
                continue
            profile = SHAPES[drawn[(shape['dpi'], shape['look'])]]
            self.assertEqual(shape['icon_bpp'], profile['icon_bpp'],
                             f"{shape['board']} is drawn with the fonts of {profile['board']} ({shape['dpi']} dpi, {shape['look']}), "
                             f"whose icons have {profile['icon_bpp']} bits a pixel and its own {shape['icon_bpp']}: "
                             'give the preview profile its bits (this file says where)')

    def test_a_glass_of_ink_has_profiles_of_its_own(self):
        # The two paper boards have densities no lit board has, which is why they draw with their own fonts today.
        paper = {(s['dpi'], s['look']) for e, s in SHAPES.items() if e.startswith('checkout/') and s.get('inks')}
        lit = {(s['dpi'], s['look']) for e, s in SHAPES.items() if e.startswith('checkout/') and not s.get('inks')}
        self.assertTrue(paper)
        self.assertFalse(paper & lit, 'a paper board and a lit board share a preview profile; see the head of this file')


if __name__ == '__main__':
    unittest.main()
