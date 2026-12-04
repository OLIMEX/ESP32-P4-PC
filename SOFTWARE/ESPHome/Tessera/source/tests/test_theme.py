"""Colours live in one place, and Dark mode reaches every screen (app 0.2.63 / firmware 0.2.54).

components/smart_display/theme.h holds every colour the firmware chooses: roles with a light and a dark value, the named
card colours and Home Assistant's state colours. The board profiles name paints (shared LVGL styles theme.h fills) and
the firmware asks theme.h for roles, so a new look is a refill of a few styles plus one redraw. These tests keep it that
way: no colour written anywhere else, every paint defined and filled, and the look applied at boot and after
every settings change. tests/test_theme.cpp checks the values themselves.
"""
from firmware_sources import runtime_source
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import profiles  # noqa: E402
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
from core import DARK_MODE_MIN_FIRMWARE, FIRMWARE_VERSION, SETTING_ENTITIES, SETTING_RULES, SETTINGS_BESIDE_BLOCK  # noqa: E402

COMPONENT = ROOT / 'components/smart_display'
THEME = (COMPONENT / 'theme.h').read_text()
# What a change of look draws again, as the firmware preview binds it (web/wasm/firmware_preview.cpp, theme::redraw).
_PREVIEW = (ROOT / 'web/wasm/firmware_preview.cpp').read_text()
PREVIEW_REDRAW = re.findall(r'(\w+::\w*restyle)\(\);', _PREVIEW.split('theme::redraw = [] {', 1)[1].split('};', 1)[0])
PROFILES = list(profiles.NAMES)
HEX = re.compile(r'0x[0-9A-Fa-f]{6}\b')
# What may still carry a number that looks like a colour: the light's colour picker shows the colours a light can take,
# a mask and a codepoint check are no colours, and the value card's colour key is a wheel of fixed hues.
ALLOWED_IN_FIRMWARE = {
    'light_controls.h': ('constexpr uint32_t WARM = 0xFF9C32, COOL = 0xC6E6FF;',
                         'inline constexpr uint32_t RAINBOW[] = {0xFF0000, 0xFFFF00, 0x00FF00, 0x00FFFF, 0x0000FF, 0xFF00FF, 0xFF0000};'),
    'tile_icon.h': ('if (cp < 0x10000 || cp > 0x10FFFF) return {};',),
    'runtime_tiles.h': ('accent=lv_color_to_u32(lv_color_hsv_to_rgb(t.hue%360,t.saturation<40?40:t.saturation,100))&0xFFFFFF;',),
    'picture_question.h': ('snprintf(out, sizeof(out), "%06X", (unsigned) (colour & 0xFFFFFF));',),
    # Masks that keep the colour of a number, the alpha off: an energy flow's dots take their line's paint, and the
    # colours of a media card's palette and of a detail's keys come as numbers from the app.
    'energy_view.cpp': ('for (size_t i = 0; i < view.dots.size(); ++i) view.dots[i].color = lv_color_to_u32(paint(view.scene.flows[i].paint)) & 0xFFFFFF;',
                        'view.dots[i].color = lv_color_to_u32(paint(view.scene.flows[i].paint)) & 0xFFFFFF;'),
    'page_receiver.cpp': ('for (JsonVariant c : options["colors"].as<JsonArray>()) { if (i == 3) break; m->colors[i++] = (c | 0u) & 0xFFFFFF; }',
                          'd->colors.push_back(k[0].is<uint32_t>() ? (k[0].as<uint32_t>() & 0xFFFFFF) : 0);'),
}
# LVGL's own white and black are colours written outside theme.h as much as a number is. What may still use them, and
# how often: a shade laid over what is under it (black at a part strength, the same share on any ground), the light
# the glass makes, and the still pass, which is the layer. A new use is a role of theme.h, or a line here with its
# reason.
WHITE_OR_BLACK = re.compile(r'\blv_color_(?:white|black)\s*\(')
LVGL_WHITE_AND_BLACK = {
    'keyboard_lvgl.h': (1, 'the key under a finger: black at a tenth (a third in dark) over the key, darker by the same share on any key'),
    'group_page.h': (1, 'the faint edge of a colour slider\'s knob: black at a fifth, which lifts its white ring off a pale end of the track'),
    'light_controls.h': (1, 'the same faint edge of the knob, on the light card\'s colour sliders'),
    'module_light_presets.h': (1, 'a preset under a finger: its own colour an eighth of the way to black, as a tile is'),
    'live_spots_lvgl.h': (2, 'the chip on a live picture left out: black at 60 % over the picture with a white glyph, as on the camera\'s own dark page'),
    'runtime_tiles.h': (2, 'the swipe\'s glow: the light the glass makes, white in both looks, and never drawn on a still glass'),
    'still_glass_lvgl.h': (1, 'the still pass (docs/GLASS_KINDS.md): a dark see-through ground is solid black on a glass of ink'),
}
# The eight hues of the rainbow key the brightness overlay carried, until firmware 0.2.80 removed it. Kept as a
# reminder of what a profile is no longer allowed to write; the colour card draws its wheel from theme.h.
COLOUR_WHEEL = {'0xFF3B30', '0xFF9500', '0xFFD60A', '0x30D158', '0x32D6FF', '0x0A84FF', '0x5856D6', '0xBF5AF2'}


def paint_names():
    block = re.search(r'enum class Paint : uint8_t \{(.*?)\};', THEME, re.S)[1]
    return [name.strip() for name in block.replace('\n', ' ').split(',') if name.strip() and name.strip() != 'COUNT']


class OnePlace(unittest.TestCase):
    def test_no_source_writes_a_colour_of_its_own(self):
        # The theme is theme.h, the table, and theme_lit.h, the lit stylesheet, which mixes a colour towards white
        # and black as theme.h did before the parts moved there (docs/GLASS_KINDS.md). The ink stylesheet
        # (theme_ink.h) and the parts (theme_parts.h) write no colour: ink names tones. Headers and sources alike: a
        # module's .cpp draws as much as a header does.
        sources = sorted([*COMPONENT.glob('*.h'), *COMPONENT.glob('*.cpp')])
        self.assertGreater(sum(path.suffix == '.cpp' for path in sources), 30, 'the component\'s sources are read')
        for path in sources:
            if path.name in ('theme.h', 'theme_lit.h'):
                continue
            uses = 0
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if HEX.search(line):
                    self.assertIn(line.strip(), ALLOWED_IN_FIRMWARE.get(path.name, ()), f'{path.name}:{number}: a colour outside theme.h')
                if WHITE_OR_BLACK.search(line.split('//', 1)[0]):
                    uses += 1
                    self.assertIn(path.name, LVGL_WHITE_AND_BLACK, f'{path.name}:{number}: LVGL\'s white or black is a colour outside '
                                                                  'theme.h: ask for a role, or name the use in LVGL_WHITE_AND_BLACK with its reason')
            if path.name in LVGL_WHITE_AND_BLACK:
                self.assertEqual(uses, LVGL_WHITE_AND_BLACK[path.name][0], f'{path.name}: its uses of LVGL\'s white and black, as '
                                                                           'LVGL_WHITE_AND_BLACK counts them')

    def test_no_profile_writes_a_colour_of_its_own(self):
        for path in PROFILES:
            text = profiles.text(path)
            # Since firmware 0.2.80 there is no fixed hue left in a profile at all: the rainbow key of the old
            # brightness overlay carried the last eight (COLOUR_WHEEL), and it went with that overlay. Every
            # colour a screen draws now comes from theme.h, which is what this test was always driving at.
            self.assertEqual(HEX.findall(text), [], f'{path}: a colour outside theme.h')
            self.assertNotIn('BG_TOP_COLOR', text)
            self.assertNotIn('ACCENT_AUTO', text)
            self.assertNotRegex(text, r'^\s+(bg|text|border|bg_grad|line|outline|shadow)_color:', path)

    def test_every_role_has_a_light_and_a_dark_value(self):
        roles = re.search(r'enum Role : uint8_t \{(.*?)ROLE_COUNT', THEME, re.S)[1]
        names = re.findall(r'^\s+([A-Z][A-Z0-9_]*),', roles, re.M)
        values = re.findall(r'/\* (\w+) \*/\s+\{0x([0-9A-F]{6}), 0x([0-9A-F]{6})\}', THEME)
        self.assertEqual(names, [name for name, _, _ in values], 'the table follows the enum, one row per role')
        self.assertGreater(len(names), 40)


class Paints(unittest.TestCase):
    def test_every_paint_is_defined_adopted_and_used_in_every_profile(self):
        paints = paint_names()
        for path in PROFILES:
            text = profiles.merged(path)
            defined = re.findall(r'^    - id: (paint_\w+)$', text, re.M)
            used = set(re.findall(r'styles: (paint_\w+)$', text, re.M))
            # A paint the core gives a widget through a substitution (TOUCH_TEST_PAGE_PAINT) is the core's, even on a
            # board whose feature gives that widget another (the CYD's calibration paint).
            used |= set(re.findall(r'^  \w+_PAINT: "(paint_\w+)"', profiles.CORE.read_text(), re.M))
            filling = text.split('theme::paints = []() {', 1)[1].split('\n          };', 1)[0]
            explicit = re.findall(r'theme::fill\(id\((\w+)\), Paint::(\w+)\);', filling)
            listed = re.search(r'for \(auto \*style : \{([^}]*)\}\) theme::fill\(style, Paint::(\w+)\);', filling)
            looped = [(name, listed[2]) for name in re.findall(r'id\((\w+)\)', listed[1])]
            adopted = dict(explicit + looped)
            self.assertEqual(len(adopted), len(explicit) + len(looped), f'{path}: every style is filled once')
            self.assertEqual(text.count('theme::fill('), len(explicit) + 1, f'{path}: styles are filled in theme::paints only')
            self.assertEqual(set(defined), used, f'{path}: every paint style is used, every used one defined')
            for style in defined + ['style_page', 'style_tile', 'style_icon_circle', 'style_room', 'style_time', 'style_title',
                                    'style_value', 'style_value_big']:
                self.assertIn(style, adopted, f'{path}: {style} takes its colours from theme.h')
                self.assertIn(adopted[style], paints, f'{path}: {style}')
            for style, paint in adopted.items():
                if style.startswith('paint_'):
                    self.assertEqual(style, f'paint_{paint}', f'{path}: a paint style is named after its paint')
            # The styles that carry colours have none written down.
            styles = re.search(r'^  style_definitions:\n(.*?)^  # ---------- ALERT', text, re.M | re.S)[1]
            self.assertNotRegex(styles, r'_color:', path)

    def test_the_look_is_applied_at_boot_after_a_change_and_drawn_again(self):
        for path in PROFILES:
            text = profiles.text(path)
            boot = text.split('runtime_tiles::load_settings();', 1)[1].split('runtime_tiles::settings_changed', 1)[0]
            self.assertIn('theme::paints();\n          theme::set_dark(settings_screen::dark_mode != 0);', boot,
                          f'{path}: the paints filled, then the saved look, before the first frame')
            apply = text.split('  - id: apply_screen_settings\n', 1)[1].split('\n  - id: ', 1)[0]
            self.assertIn('theme::set_dark(settings_screen::dark_mode != 0);', apply, f'{path}: a change of the setting')
            # Rule: the shared core redraws what the preview redraws (web/wasm/firmware_preview.cpp binds the same), and
            # the preview proves it draws a switched screen as one that booted dark (web/wasm/test_dark_switch.mjs).
            redraw = text.split('theme::redraw = []() {', 1)[1].split('};', 1)[0]
            self.assertEqual(re.findall(r'(\w+::\w*restyle)\(\);', redraw), PREVIEW_REDRAW,
                             f'{path}: theme::redraw calls what the preview\'s does, in its order')
            # The alert card is no part of the preview: core.yaml paints it again itself.
            self.assertIn('theme::surface(alert_life::the().color())', redraw, f'{path}: the alert card is painted again')
            # The colour it is painted in again is the one the alert that is up named (alert_life.h keeps it), and the
            # card got when it was filled.
            self.assertIn('lv_color_hex(theme::surface(card.color))', text)

    def test_the_firmware_draws_long_lived_parts_with_paints(self):
        # Rule: a part that lives across a change of look wears a paint, which theme.h fills again, never a colour.
        tiles = runtime_source()
        for needle in ('lv_obj_add_style(w.slider,theme::style(theme::Paint::knob),LV_PART_KNOB);',
                       'lv_obj_add_style(w.busy,theme::style(theme::Paint::veil),0);',
                       'lv_obj_add_style(spinner, theme::style(theme::Paint::spinner), LV_PART_MAIN);'):
            self.assertIn(needle, tiles, f'a long-lived part wears its paint: {needle}')
        self.assertIn('lv_obj_add_style(part, theme::style(theme::Paint::slate), 0);',
                      (COMPONENT / 'page_header.h').read_text(), 'the page header wears the slate paint')
        # Rule: Dark mode is kept in a preference of its own, next to the others outside the frozen settings block.
        self.assertIn('make_preference<uint32_t>(0x44524B31)', tiles, "Dark mode's preference key never changes")


class RedrawnTheSame(unittest.TestCase):
    """A change of look draws again what was drawn: web/wasm/test_dark_switch.mjs compares a screen switched to Dark mode
    with one that booted in it, pixel for pixel, on a page of computed cards (the sun path keeps its sunny fill) and on
    the settings page with its switches (their knobs follow the size they were given)."""

    def test_only_the_sun_path_and_the_palette_set_a_cards_fill(self):
        # Rule: a card's fill is the palette's, but for the sun path's own; a third writer would be lost on a change.
        self.assertEqual(len(re.findall(r'\bw\.fill_color=', runtime_source())), 2, 'the sun path and the palette are the only two')


class Setting(unittest.TestCase):
    def test_dark_mode_is_a_setting_the_screen_owns(self):
        self.assertEqual(SETTING_RULES['dark_mode'], (False, None, None))
        self.assertIn('dark_mode', SETTINGS_BESIDE_BLOCK, 'never inside the eleven-key block older firmware insists on')
        self.assertEqual(SETTING_ENTITIES['dark_mode'], ('switch', 'Dark mode'))
        self.assertEqual(DARK_MODE_MIN_FIRMWARE, '0.2.54')
        self.assertLessEqual(tuple(map(int, DARK_MODE_MIN_FIRMWARE.split('.'))), tuple(map(int, FIRMWARE_VERSION.split('.'))))
        # The screen's row and its key: tests/test_settings_screen.cpp; the editor's row under Brightness:
        # web/tests/settings.spec.ts.
        texts = json.loads((ROOT / 'screen_manager/translations/en.json').read_text(encoding='utf-8'))['editor']
        self.assertEqual(texts['screen_settings']['rows']['dark_mode'], 'Dark mode')


if __name__ == '__main__':
    unittest.main()
