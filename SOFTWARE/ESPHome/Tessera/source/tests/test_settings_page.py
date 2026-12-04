"""The settings page on the screen itself (app 0.2.52, firmware 0.2.44).

Two halves have to agree without ever seeing each other: the row table in settings_screen.h writes keys
that only mean something if ESP Screens knows them, and the eleven-key `settings` block older firmware
insists on may never grow. Both are checked here, against the real files.
"""
import importlib.util
import itertools
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import profiles  # noqa: E402
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import test_portal
from core import (BUILTIN, PAPER_KEYS, SETTING_RULES, SETTINGS_BESIDE_BLOCK, SETTINGS_BLOCK, STANDBY_KEYS, entity_id,
                  min_firmware, validate_layout, validate_settings)

SCREEN = (ROOT / 'components/smart_display/settings_screen.h').read_text()
BLOCK = (ROOT / 'components/smart_display/screen_settings.h').read_text()
# The keys the firmware's own block still carries (core.SETTINGS_BLOCK); everything newer travels as its own key.
FROZEN = set(SETTINGS_BLOCK)


# Where `shown` stands among a row builder's arguments (settings_screen.h: toggle, number, duration, moment, choice).
SHOWN_AT = {'toggle': 3, 'number': 8, 'duration': 6, 'moment': 4, 'choice': 5}


def arguments(text):
    """A call's arguments, split at its own commas (not those inside a lambda, a call or a string)."""
    parts, depth, quote, part = [], 0, False, ''
    for char in text:
        if char == '"':
            quote = not quote
        elif not quote and char in '([{':
            depth += 1
        elif not quote and char in ')]}':
            depth -= 1
        if char == ',' and depth == 0 and not quote:
            parts.append(part.strip())
            part = ''
        else:
            part += char
    return parts + [part.strip()] if part.strip() else parts


def rows_shown():
    """[(key, shown)] for every row of the light, night and screen groups that writes a key: `shown` as a Python
    function of the board's facts (dimmable, can_standby, lit, quarter_turns), always True for a row without one."""
    found = []
    for group in ('light_rows', 'night_rows', 'screen_rows'):
        body = re.search(rf'inline constexpr Row {group}\[\] = \{{(.*?)\n\}};', SCREEN, re.S)[1]
        body = '\n'.join(line for line in body.splitlines() if not line.strip().startswith('//')) + '\n'
        calls = re.findall(r'\b(toggle|number|duration|moment|choice)\((.*?)\),\n', body, re.S)
        assert len(calls) == body.count('set("'), f'{group}: a row the parse did not find'
        for kind, call in calls:
            args = arguments(call)
            key = re.search(r'set\("(\w+)"', args[2])[1]
            shown = args[SHOWN_AT[kind]] if len(args) > SHOWN_AT[kind] else '[] { return true; }'
            code = re.fullmatch(r'\[\] \{ return (.*); \}', shown)[1]
            code = code.replace('&&', ' and ').replace('||', ' or ').replace('!', ' not ')
            found.append((key, eval('lambda dimmable, can_standby, lit, quarter_turns: ' + code, {'true': True, 'false': False})))
    return found


def keys_on(dimmable=True, can_standby=True, lit=True):
    """The keys the settings page has a row for on a board of these facts, turning either way."""
    return {key for key, shown in rows_shown() for turns in (False, True) if shown(dimmable, can_standby, lit, turns)}


class SettingsPage(unittest.TestCase):
    def test_the_keys_a_board_lacks_are_the_rows_it_does_not_show(self):
        # core.STANDBY_KEYS and PAPER_KEYS leave out of the app's settings panel what the screen's own page does not
        # show (`shown` of its rows in settings_screen.h): a board that cannot go dark has no standby and no night, a
        # glass of ink (docs/PAPER.md: no light, so its backlight never dims either) no brightness and no night.
        every = keys_on()
        self.assertEqual(every, set(SETTING_RULES) - {'show_clock', 'clock_24h'})
        self.assertEqual(set(STANDBY_KEYS), every - keys_on(can_standby=False))
        self.assertEqual(set(PAPER_KEYS), every - keys_on(dimmable=False, lit=False))
        # A backlight without levels loses the normal brightness alone: standby and night become switches of the same
        # keys (server.settings_view, `switches`).
        self.assertEqual(every - keys_on(dimmable=False), {'brightness'})
        # The three together, as server.settings_view leaves them out, on every kind of board there is.
        for dimmable, can_standby, lit in itertools.product((True, False), repeat=3):
            if lit or not dimmable:
                with self.subTest(dimmable=dimmable, can_standby=can_standby, lit=lit):
                    lacks = (set() if dimmable else {'brightness'}) | (set() if can_standby else set(STANDBY_KEYS)) \
                        | (set() if lit else set(PAPER_KEYS))
                    self.assertEqual(keys_on(dimmable, can_standby, lit), every - lacks)

    def test_every_key_the_screen_reports_is_a_setting_the_app_knows(self):
        # Rows write through set(key, value) (firmware 0.2.49+), which reports the key it was given.
        rows = set(re.findall(r'\bset\("(\w+)"', SCREEN))
        self.assertTrue(rows, 'no rows found in settings_screen.h')
        self.assertLessEqual(rows, set(SETTING_RULES), 'the screen writes a key ESP Screens would drop')
        handled = set(re.findall(r'key == "(\w+)"', SCREEN))
        self.assertLessEqual(rows, handled, 'a row writes a key set() does not handle')
        self.assertEqual(handled, set(SETTING_RULES) - {'show_clock'}, 'set() handles every setting the app knows')

    def test_the_frozen_settings_block_keeps_exactly_eleven_keys(self):
        # Firmware before 0.2.44 refuses a `settings` object of any other size; that is why the newer
        # settings travel as their own keys.
        self.assertEqual(SETTINGS_BLOCK, ('standby_enabled', 'standby_seconds', 'brightness', 'standby_brightness',
                                          'night_enabled', 'night_start', 'night_end', 'night_brightness', 'show_clock',
                                          'clock_24h', 'home_on_standby'), 'the block never changes')
        # The screen's preference record is the same eleven values (screen_settings::Settings, after its version).
        record = re.search(r'struct Settings \{\n  uint32_t version = 1;\n(.*?)\n  bool valid', BLOCK, re.S)[1]
        self.assertEqual(tuple(re.findall(r'(\w+) = -?\d+', record)), SETTINGS_BLOCK)
        # Every other setting rides beside it, worked out from SETTING_RULES rather than listed.
        self.assertEqual(set(SETTINGS_BESIDE_BLOCK), set(SETTING_RULES) - FROZEN)
        self.assertIn('dark_mode', SETTINGS_BESIDE_BLOCK)
        # Legacy delivery stays in the add-on, never as a second decoder on the screen (AGENTS.md, "Compatibility").
        for path in sorted((ROOT / 'components/smart_display').rglob('*')):
            if path.suffix in ('.h', '.cpp', '.py'):
                self.assertNotIn('parse_settings(', path.read_text(), f'{path.name}: the firmware has no legacy settings decoder')
        self.assertEqual(FROZEN, set(SETTING_RULES) & FROZEN)

    def test_new_settings_default_and_validate(self):
        clean = validate_settings({})
        self.assertEqual(clean['auto_home'], True)
        self.assertEqual(clean['auto_home_seconds'], 120)
        self.assertEqual(validate_settings({'auto_home_seconds': 30})['auto_home_seconds'], 30)
        for bad in ({'auto_home_seconds': 29}, {'auto_home_seconds': 3601}, {'auto_home': 1},
                    {'auto_home_seconds': True}):
            with self.assertRaises(ValueError):
                validate_settings(bad)

    def test_the_settings_tile_is_a_builtin_that_needs_new_firmware(self):
        self.assertIn('screen.settings', BUILTIN)
        self.assertTrue(entity_id('screen.settings'))
        self.assertEqual(min_firmware({'tiles': [{'entity': 'screen.settings'}]}), (0, 2, 44))
        self.assertLess(min_firmware({'tiles': [{'entity': 'screen.clock'}]}), (0, 2, 44))
        layout = validate_layout({'title': 'Home', 'tiles': [{'entity': 'screen.settings', 'name': 'Settings'}]})
        self.assertEqual(layout['tiles'][0]['entity'], 'screen.settings')


@unittest.skipUnless(importlib.util.find_spec('aiohttp'), 'Run using .venv-portal/bin/python for server tests')
class LayoutMessage(unittest.IsolatedAsyncioTestCase):
    async def test_the_new_keys_ride_beside_the_frozen_block(self):
        with tempfile.TemporaryDirectory() as temp:
            manager = test_portal.ManagerTests().setup_manager(Path(temp) / 'screens.json')
            layout = {'title': 'Home', 'tiles': [{'entity': 'light.a'}],
                      'settings': validate_settings({'auto_home': False, 'auto_home_seconds': 600})}
            manager.save('text.screen', layout)
            message = manager.layout_message('text.screen', manager.layouts['text.screen'], {})
            self.assertEqual(set(message['settings']), FROZEN, 'older firmware refuses any other size')
            self.assertEqual(message['auto_home'], False)
            self.assertEqual(message['auto_home_seconds'], 600)
            # A screen that never stored settings still gets the defaults, not a missing key.
            plain = manager.layout_message('text.screen', {**manager.layouts['text.screen'],
                                                           'settings': validate_settings({})}, {})
            self.assertEqual((plain['auto_home'], plain['auto_home_seconds']), (True, 120))
            self.assertLess(len(json.dumps(message)), 4096, 'the screen refuses a message over 4 KB')


class Firmware(unittest.TestCase):
    """The board profiles have to carry the page, its way in, and the timer that closes it."""

    def setUp(self):
        self.profiles = {name: profiles.text(name) for name in profiles.PROFILES}

    def test_every_board_wires_the_page_and_its_gesture(self):
        # The page, its hold, its report, the Home timer and the colour card in C++ come from packages/core.yaml and reach
        # every board (the version each builds is test_updates.py's rule).
        for name, text in self.profiles.items():
            for wiring in ('settings_screen::attach_hold', 'settings_screen::report', 'settings_screen::may_open',
                           '- action: open_settings', '- id: go_home', 'runtime_tiles::auto_home'):
                self.assertIn(wiring, text, f'{name}: {wiring} of packages/core.yaml does not reach it')
            self.assertNotIn('color_detail_overlay', text, f'{name}: the colour card is made in C++ since app 0.4.86, not in YAML')

    def test_every_plain_setting_is_loaded_at_boot_and_saved_with_the_rest(self):
        # glass: change each of these settings on the screen, restart it, and see the setting kept (load_settings and
        # persist_settings run on the device's flash; the preview keeps no preferences across a start).
        # The home button (0.2.122) got its set() branch, its row and its entity but no preference, so a screen that
        # restarted showed it again and reported it on (GitHub #319, firmware 0.60.0). Each of the values beside the
        # frozen block has a record of its own in load_settings() and persist_settings() (docs/SETTINGS.md).
        tiles = (ROOT / 'components/smart_display/runtime_tiles.h').read_text()
        load = tiles[tiles.index('inline void load_settings()'):tiles.index('inline void persist_settings()')]
        save = tiles[tiles.index('inline void persist_settings()'):tiles.index('// One page of a picker')]
        for preference in ('swipe', 'home', 'dark', 'buttons', 'loop', 'home_button', 'debug', 'rotation'):
            with self.subTest(preference=preference):
                self.assertIn(f'{preference}_preference.load(&', load)
                self.assertIn(f'{preference}_preference.save(&', save)
        self.assertIn('make_preference<uint32_t>(0x48425431)', load)
        self.assertRegex(load, r'if\(home_button_preference\.load\(&house_saved\)\)settings_screen::home_button=house_saved!=0;')

    def test_the_hold_strip_covers_the_top_bar_and_no_more(self):
        """The strip is as wide as the glass less the band it starts in on each side, measured on the live canvas
        (overlay_card::screen_width), so it is right whichever way the screen was built to hang."""
        # The strip on the glass (the top bar less the side bands, under every card) is web/wasm/test_settings_hold.mjs;
        # here every board's numbers leave it room.
        for name, text in self.profiles.items():
            values = profiles.substitutions(name)
            # The narrowest canvas this board can be built with: the shorter side of its panel.
            width, scroll = min(int(values['PANEL_W']), int(values['PANEL_H'])), int(values['SCROLL_Y'])
            x = int(values['SETTINGS_HOLD_X'])
            self.assertGreater(width - 2 * x, 0, f'{name}: the two bands leave no strip')
            self.assertGreater(scroll, 20, name)
            # The page swipe owns both side bands; the hold may not start there. Resistive glass has only the bands
            # along the top and the bottom (firmware 0.28.0+) and turns its pages by a flick anywhere: its hold keeps
            # the whole strip.
            if 'EDGE_SWIPE_BAND_PX' in values and 'without_sides()' not in values.get('BOOT_TOUCH', ''):
                self.assertGreaterEqual(x, int(values['EDGE_SWIPE_BAND_PX']), name)

    def test_the_wake_overlay_lies_over_the_page_controls(self):
        # glass: let the screen go to standby, tap a page key: the screen wakes and stays on its page.
        # (That the hold strip lies under every card is web/wasm/test_settings_hold.mjs.)
        for name, text in self.profiles.items():
            page = text[text.index('- id: home_page'):]
            self.assertLess(page.index('id: page_next\n'), page.index('id: dim_wake_overlay\n'), f'{name}: the page controls stay under the wake overlay')


if __name__ == '__main__':
    unittest.main()
