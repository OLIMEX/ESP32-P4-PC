"""The board catalog (app 0.2.129): boards.yaml says what the hardware files cannot, and everything else is worked out.

boards.yaml names each board, says what is printed on it and how far it has been tried, and lists the choices made
when a screen of it is built. tools/generate_board_shapes.py adds what the board's own files say (the size of its
glass in inches, its touch controller, whether it asks for a touch calibration) and writes it into boards.json, which
the add-on reads. New screen and the screen list draw every board from that, so a board is added in the catalog and
its files, never in the editor or its translations. These checks keep that promise.
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'screen_manager' / 'app'))
import profiles  # noqa: E402
import core  # noqa: E402
import firmware as firmware_module  # noqa: E402

SHAPES = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())


class Catalog(unittest.TestCase):
    def test_every_board_of_the_catalog_has_its_files(self):
        self.assertEqual(list(profiles.CATALOG), list(profiles.BOARDS))
        for board, entry in profiles.CATALOG.items():
            self.assertTrue((ROOT / 'packages/boards' / entry['file']).is_file(), board)
            self.assertTrue((ROOT / 'packages' / f'{board}.yaml').is_file(), board)
            self.assertTrue((ROOT / 'checkout' / f'{board}.yaml').is_file(), board)
            self.assertEqual(profiles.board_values(board)['BOARD_ID'].strip('"'), board, 'the word its firmware reports')

    def test_a_board_of_e_paper_says_its_inks_to_new_screen_and_to_its_screens(self):
        # The editor's Preview prints a board of e-paper in its inks (docs/PAPER.md, "In the editor's Preview"): a
        # preview screen takes them from New screen's board choice, a screen from its shape. A board whose glass is lit
        # says 0, so the Preview stays in colour.
        # Both boards of e-paper print black and white or four greys by the board's own setting Greys (docs/PAPER.md
        # "Four greys"): `inks` is the glass with Greys off, `greys` what the setting turns on. What a new screen
        # starts with is the board file's (PAPER_GREYS_AT_FIRST, boards.json `greys_at_first`): the Sticky, whose
        # greys cost no whole refresh, with Greys on, the E1001 with Greys off.
        for board, at_first in (('reterminale1001', 2), ('reterminalsticky', 4)):
            shape = core.SHAPES[board]
            self.assertEqual(shape.get('inks'), 2, board)
            self.assertEqual(shape.get('greys'), 4, board)
            self.assertEqual(bool(shape.get('greys_at_first')), at_first == 4, board)
            self.assertEqual(core.inks_at_first(shape), at_first, board)
            # New screen's board choice, of which a preview screen is made, says what a new screen prints with.
            self.assertEqual(firmware_module.BOARD_CHOICES[board]['inks'], at_first, board)
            self.assertIn('greys', shape['catalog']['settings'], board)
            self.assertEqual(core.shape_of({'board': board}).get('inks'), 2, board)
            # A screen that reports its own canvas keeps its board's inks.
            reported = core.board_shape(shape)
            self.assertEqual(core.shape_of({'board': board, 'shape': {k: reported[k] for k in ('width', 'height', 'columns', 'rows')}}).get('inks'), 2, board)
            # The inks of a screen are its own (core.inks_of): one that is not installed yet, is offline or runs a
            # firmware that says nothing prints what its board starts with; one that says its features decides
            # for itself, `greys` or not, on either board.
            self.assertEqual(core.inks_of({'board': board}), at_first, board)
            self.assertEqual(core.inks_of({'board': board, 'features': 'not a list of features!'}), at_first, board)
            self.assertEqual(core.inks_of({'board': board, 'features': 'standby paper battery'}), 2, board)
            self.assertEqual(core.inks_of({'board': board, 'features': 'standby paper greys battery'}), 4, board)
        # The board file is where it is said, and nowhere else: the switch takes its start from the same name.
        self.assertEqual(profiles.board_values('reterminalsticky')['PAPER_GREYS_AT_FIRST'], 'RESTORE_DEFAULT_ON')
        self.assertEqual(profiles.board_values('reterminale1001')['PAPER_GREYS_AT_FIRST'], 'RESTORE_DEFAULT_OFF')
        # A board without the setting starts with its own inks, whatever else it says.
        self.assertEqual(core.inks_at_first({'inks': 2}), 2)
        self.assertEqual(core.inks_at_first({'inks': 2, 'greys': 4}), 2)
        self.assertEqual(core.inks_at_first({'inks': 2, 'greys_at_first': True}), 2)
        self.assertEqual(core.inks_at_first({}), 0)
        # The word needs `paper` beside it, and means four on a board this app has no greys for.
        self.assertEqual(core.inks_of({'board': 'guition', 'features': 'dimmable standby greys'}), 0)
        self.assertEqual(core.inks_of({'board': 'a board this app never heard of', 'features': 'standby paper greys'}), 4)
        self.assertEqual(core.inks_of({'board': 'a board this app never heard of', 'features': 'standby paper'}), 2)
        for board in ('cyd', 'guition', 'jc8012p4a1'):
            self.assertEqual(firmware_module.BOARD_CHOICES[board]['inks'], 0, board)
            self.assertFalse(core.shape_of({'board': board}).get('inks'), board)

    def test_the_add_on_offers_the_catalog_in_its_order(self):
        self.assertEqual(list(core.BOARD_KEYS), list(profiles.CATALOG))
        self.assertEqual(list(firmware_module.BOARD_CHOICES), list(profiles.CATALOG))
        cyd = firmware_module.BOARD_CHOICES['cyd']
        self.assertEqual((cyd['name'], cyd['model'], cyd['inch'], cyd['touch'], cyd['calibrate'], cyd['camera']),
                         ('CYD', 'ESP32-2432S028', 2.8, 'XPT2046', True, False))
        big = firmware_module.BOARD_CHOICES['jc8012p4a1']
        self.assertEqual((big['name'], big['inch'], big['touch'], big['status'], big['calibrate']),
                         ('Guition', 10.1, 'GSL3670', 'new', False))
        tab5 = firmware_module.BOARD_CHOICES['tab5']
        self.assertEqual((tab5['name'], tab5['model'], tab5['inch'], tab5['touch'], tab5['status'], tab5['calibrate'],
                          tab5['camera']),
                         ('M5Stack Tab5', 'Tab5', 5.0, 'ST7121/ST7123', 'new', False, True))
        # Two controllers under one name (GitHub #79, #240): New screen asks, and the ST7121 stays the default.
        # The board file's own value comes first (every board, below), and its display reads the choice
        # (tests/test_override_contract.py, KNOBS); the two models and the touch they share are docs/TAB5.md.
        self.assertEqual(tab5['choices'], {'DISPLAY_MODEL': ['ST7121', 'ST7123']})

    def test_a_board_is_offered_only_when_this_app_can_build_it(self):
        # A board file may ask for a newer ESPHome than the app ships (`esphome: min_version`; the reTerminal Sticky's
        # e-paper driver came with 2026.11.0). boards.json carries that floor, and New screen leaves such a board out
        # rather than offer a build that ends in ESPHome's refusal.
        self.assertEqual(SHAPES['reterminalsticky']['esphome'], '2026.11.0')
        core_floor = re.search(r'(?m)^  min_version: (\S+)', profiles.CORE.read_text()).group(1)
        self.assertEqual(SHAPES['guition']['esphome'], core_floor)
        older, newer = firmware_module.offered('2026.9.1'), firmware_module.offered('2026.11.0')
        self.assertNotIn('reterminalsticky', older)
        # Every ESP32-P4 board asks for 2026.9.1, the first ESPHome whose display driver starts a chip of revision 3
        # (docs/CHIP_REVISIONS.md, tests/test_p4_core.py): the ESPHome before it is offered none of them.
        p4 = [board for board in profiles.CATALOG if SHAPES[board]['esphome'] == '2026.9.1']
        self.assertEqual(len(p4), 14)
        self.assertFalse(set(p4) & set(firmware_module.offered('2026.9.0')))
        # The paper boards: the reTerminal Sticky, and the reTerminal E1001 whose paper glass needs the same driver.
        self.assertEqual([board for board in profiles.CATALOG if board not in older], ['reterminalsticky', 'reterminale1001'])
        self.assertEqual(list(newer), list(profiles.CATALOG))
        self.assertEqual(list(firmware_module.offered('2027.1.0')), list(profiles.CATALOG))
        # Nobody can say which ESPHome this is (a test, a development run): every board.
        self.assertEqual(list(firmware_module.offered('')), list(profiles.CATALOG))

    def test_what_the_files_say_is_worked_out_not_written(self):
        for board in profiles.CATALOG:
            catalog, values = SHAPES[board]['catalog'], profiles.board_values(board)
            # The glass: its diagonal in pixels over its density.
            side = SHAPES[board]['orientations']['landscape']
            self.assertAlmostEqual(catalog['inch'], (side['width'] ** 2 + side['height'] ** 2) ** 0.5 / float(values['DISPLAY_DPI']),
                                   delta=0.05, msg=board)
            # A resistive panel is measured on the glass on the first start; a capacitive one reports pixels.
            chain = [path.name for path in profiles.chain(profiles.BOARDS[board])]
            self.assertEqual(catalog['calibrate'], 'resistive-touch.yaml' in chain, board)
            self.assertIn(catalog['status'], ('stable', 'new', 'experimental'), board)
            # Only a stable board is recommended, the pick New screen shows first (boards.yaml `recommended`).
            self.assertIs(type(catalog['recommended']), bool, board)
            if catalog['recommended']:
                self.assertEqual(catalog['status'], 'stable', board)
            for key, options in catalog['choices'].items():
                self.assertEqual(options[0], values[key].strip('"'), f'{board} {key}: the board file\'s own value first')

    def test_a_board_with_psram_states_the_ceilings_of_one(self):
        """docs/TILE_MEMORY.md: twelve top bar items and more than 64 tiles on every board with PSRAM, six and 64 without.
        The Tab5 had none of them (GitHub #247), so it held six items, 64 tiles and eight pages."""
        for board, path in sorted(profiles.BOARDS.items()):
            with self.subTest(board=board):
                psram = any(re.search(r'(?m)^psram:', file.read_text()) for file in profiles.chain(path))
                values = {key: int(str(profiles.board_values(board)[key]).strip('"'))
                          for key in ('SCREEN_MAX_BAR_ITEMS', 'SCREEN_MAX_TILES', 'SCREEN_MAX_PAGES')}
                if psram:
                    self.assertEqual(values['SCREEN_MAX_BAR_ITEMS'], 12)
                    self.assertGreater(values['SCREEN_MAX_TILES'], 64)
                else:
                    self.assertEqual(values, {'SCREEN_MAX_BAR_ITEMS': 6, 'SCREEN_MAX_TILES': 64, 'SCREEN_MAX_PAGES': 8})

    def test_a_battery_level_is_a_percentage_the_firmware_can_find(self):
        """docs/BATTERY.md: the firmware takes the first sensor in the `battery` device class as the level, in percent, and
        the editor offers the top bar's battery on the boards whose files have one (profiles.battery). The Tab5's INA226,
        its address and its pack's curve are docs/TAB5.md and docs/BATTERY.md, "The M5Stack Tab5"."""
        for board in profiles.BOARDS:
            text = profiles.resolved(f'packages/{board}.yaml')
            levels = [block for block in re.split(r'(?m)^  - platform: ', text)
                      if re.search(r'(?m)^\s+device_class: battery\s*$', block)]
            with self.subTest(board=board):
                self.assertEqual(bool(levels), SHAPES[board]['battery'],
                                 'boards.json `battery` follows a sensor in the battery device class (generate_board_shapes.py)')
                for block in levels:
                    self.assertRegex(block, r'(?m)^\s+unit_of_measurement: "?%"?\s*$',
                                     'a battery level is in percent: give it unit_of_measurement "%"')
                    self.assertRegex(block, r'(?m)^\s+state_class: measurement\s*$',
                                     'a battery level is a measurement: give it state_class measurement')


class Choices(unittest.TestCase):
    def profile(self, **extra):
        return core.installation_yaml({'board': 'cyd', 'name': 'hall', 'friendly_name': 'Hall', **extra})

    def test_a_choice_other_than_the_board_files_own_is_a_line_of_the_screens_substitutions(self):
        text = self.profile(choices={'DISPLAY_MODEL': 'ST7789V'})
        substitutions = re.search(r'(?ms)^substitutions:\n(.*?)\n\n', text)[1]
        self.assertIn('  DISPLAY_MODEL: "ST7789V"', substitutions.split('\n'))
        # The board file's own value writes nothing, as lying down does: the profile reads as it did before this choice.
        same = lambda text: re.sub(r'(?m)^(\s+(?:key|password)): ".*"$', r'\1: ""', text)  # noqa: E731 (random keys)
        self.assertEqual(same(self.profile(choices={'DISPLAY_MODEL': 'ILI9341'})), same(self.profile()))
        self.assertNotIn('DISPLAY_MODEL', self.profile())

    def test_another_grid_from_new_screen_is_lines_in_the_screens_yaml(self):
        # New screen's Advanced (app 0.4.85): the grid a screen starts with, within the range of the way it hangs, as
        # lines of its own YAML; the board's own grid writes nothing. The editor changes it later without a build.
        def subs(text): return re.search(r'(?ms)^substitutions:\n(.*?)\n\n', text)[1].split('\n')
        best = core.installation_yaml({'board': 'guition', 'name': 'hall', 'friendly_name': 'Hall', 'grid': {'columns': 2, 'rows': 3}})
        self.assertNotIn('GRID_', best)
        four = core.installation_yaml({'board': 'guition', 'name': 'hall', 'friendly_name': 'Hall', 'grid': {'columns': 2, 'rows': 4}})
        self.assertIn('  GRID_ROWS: "4"', subs(four))
        self.assertNotIn('GRID_COLS', four)
        # Standing up on glass that is not square: that way's lines, and the angle.
        tall = core.installation_yaml({'board': 'cyd', 'name': 'hall', 'friendly_name': 'Hall', 'orientation': 'portrait',
                                       'grid': {'columns': 2, 'rows': 5}})
        self.assertIn('  GRID_COLS_PORTRAIT: "2"', subs(tall))
        self.assertIn('  GRID_ROWS_PORTRAIT: "5"', subs(tall))
        self.assertIn(f'  LVGL_ROTATION: "{SHAPES["cyd"]["orientations"]["portrait"]["rotation"]}"', subs(tall))
        # Past what that way takes, or not a grid at all: refused.
        for grid in ({'columns': 4, 'rows': 3}, {'columns': 0, 'rows': 3}, {'columns': 2}, {'columns': '2', 'rows': 3}, [2, 3]):
            with self.assertRaises(ValueError, msg=grid):
                core.installation_yaml({'board': 'cyd', 'name': 'hall', 'friendly_name': 'Hall', 'grid': grid})
        # A name with " or \ would break the C++ strings it goes into (#453): refused before a build.
        for name in ('Guition 4"', 'Hall \\ kitchen'):
            with self.assertRaises(ValueError, msg=name):
                core.installation_yaml({'board': 'cyd', 'name': 'hall', 'friendly_name': name})
        # Offline, the screen's own YAML says the grid it starts with, the way it hangs: the app counts its cells on it.
        import firmware
        self.assertEqual(firmware.profile_meta(four)['built_grid'], {'rows': 4})
        self.assertEqual(firmware.profile_meta(best)['built_grid'], {})
        self.assertEqual(firmware.profile_meta(tall)['built_grid'], {'columns_portrait': 2, 'rows_portrait': 5})
        self.assertEqual(core.grid_of({'board': 'guition', 'built_grid': {'rows': 4}}), core.Grid(2, 4))
        self.assertEqual(core.grid_of({'board': 'guition', 'built_grid': {}}), core.Grid(2, 3))
        self.assertEqual(core.grid_of({'board': 'cyd', 'orientation': 'portrait', 'built_grid': {'columns_portrait': 2, 'rows_portrait': 5}}),
                         core.Grid(2, 5))
        # What the screen reports itself still wins.
        reported = {'width': 480, 'height': 480, 'columns': 2, 'rows': 3, 'dpi': 170, 'look': 'standard'}
        self.assertEqual(core.grid_of({'board': 'guition', 'built_grid': {'rows': 4}, 'shape': reported}), core.Grid(2, 3))

    def test_no_board_offers_its_grid_as_a_choice_any_more(self):
        # The grid is every screen's to choose within its range (app 0.4.85), not a choice of a few boards (app 0.4.31).
        for board, shape in SHAPES.items():
            if board.startswith(('checkout/', 'packages/')):
                continue
            self.assertNotIn('GRID_ROWS', (shape.get('catalog') or {}).get('choices') or {}, board)
            for way in ('landscape', 'portrait'):
                side = shape['orientations'][way]
                self.assertTrue(side['min'][0] <= side['columns'] <= side['max'][0] and side['min'][1] <= side['rows'] <= side['max'][1], board)
        # The 64 tiles of a screen without PSRAM fill a grid of any size the same way.
        for rows in (3, 4):
            grid = core.grid_of({'board': 'tab5', 'built_grid': {'rows': rows}})
            self.assertEqual((grid.pages, grid.max_tiles), (8, 64))
            tiles = [{'entity': f'light.tab5_{n}', 'name': ''} for n in range(64)]
            self.assertEqual(len(core.validate_layout({'title': 'Tab5', 'tiles': tiles}, grid=grid)['tiles']), 64)

    def test_a_choice_the_board_does_not_offer_is_refused(self):
        for choices in ({'DISPLAY_MODEL': 'GC9A01'}, {'DISPLAY_DATA_RATE': '20MHz'}, ['DISPLAY_MODEL'], 'ST7789V'):
            with self.assertRaises(ValueError, msg=choices):
                self.profile(choices=choices)
        with self.assertRaises(ValueError):
            core.installation_yaml({'board': 'guition', 'name': 'hall', 'friendly_name': 'Hall', 'choices': {'DISPLAY_MODEL': 'ST7789V'}})
        with self.assertRaises(ValueError):
            core.installation_yaml({'board': 'lab-thing', 'name': 'hall', 'friendly_name': 'Hall'})


class ChoiceAndOverride(unittest.TestCase):
    def test_the_override_may_not_set_what_the_screens_own_yaml_chose(self):
        # The screen's own substitutions win over the override (a package), so the same line there would quietly lose.
        with tempfile.TemporaryDirectory() as tmp:
            firmware = firmware_module.Firmware(tmp, Path(tmp) / 'data')
            for name, choices in (('st.yaml', {'DISPLAY_MODEL': 'ST7789V'}), ('ili.yaml', {})):
                (Path(tmp) / name).write_text(core.installation_yaml({'board': 'cyd', 'name': name[:-5], 'friendly_name': name,
                                                                      'choices': choices}))
            with self.assertRaises(ValueError) as refused:
                firmware.save_override('st.yaml', 'substitutions:\n  DISPLAY_MODEL: "ILI9341"\n')
            self.assertIn('DISPLAY_MODEL', str(refused.exception))
            # Anything else the board offers, and the same line on a screen that chose nothing, are the override's.
            firmware.save_override('st.yaml', 'substitutions:\n  DISPLAY_DATA_RATE: "20MHz"\n')
            firmware.save_override('ili.yaml', 'substitutions:\n  DISPLAY_MODEL: "ST7789V"\n')


    def test_the_yellow_guition_7_turns_its_touch_and_takes_its_audio_pins(self):
        # The JC1060P470 on the yellow board without a case (GitHub #289): its GT911 reports the corners half a turn round,
        # and its audio has the 10.1-inch's pins. The board in the black case keeps what it had.
        base = {**profiles.raw_substitutions(profiles.CORE), **profiles.raw_substitutions(profiles.BOARDS['jc1060p470'])}
        for variant, want in (('black', ('false', 'false', 'GPIO48', 'GPIO11')), ('yellow', ('true', 'true', 'GPIO11', 'GPIO20'))):
            values = profiles.evaluate({**base, 'BOARD_VARIANT': variant})
            self.assertEqual(tuple(values[key] for key in ('TOUCH_MIRROR_X', 'TOUCH_MIRROR_Y', 'AUDIO_DIN_PIN',
                                                            'AUDIO_AMPLIFIER_PIN')), want, variant)

class NoBoardInTheEditor(unittest.TestCase):
    def test_every_choice_has_its_words_in_new_screen(self):
        # NameStep.vue names a choice by editor.installer.choice.<KEY>, says when to take another under choice_hint, and
        # names a value by choice_option.<KEY>.<value> where it has words of its own (all of them, then), else as it is.
        installer = json.loads((ROOT / 'screen_manager/translations/en.json').read_text())['editor']['installer']
        for board, entry in profiles.CATALOG.items():
            for key, options in (entry.get('choices') or {}).items():
                self.assertIn(key, installer['choice'], f'{board}: editor.installer.choice.{key}')
                self.assertIn(key, installer['choice_hint'], f'{board}: editor.installer.choice_hint.{key}')
                named = installer.get('choice_option', {}).get(key)
                if named is not None:
                    self.assertEqual(set(named), {str(option) for option in options}, f'{board}: choice_option.{key}')

    def test_new_screen_and_the_screen_list_name_no_board(self):
        words = [board for board in profiles.CATALOG] + sorted({entry['name'] for entry in profiles.CATALOG.values()})
        # New screen is every file of components/install/ (one step a file since app 0.4.103, so the list follows the
        # folder rather than naming the steps of the day), with the view, the composable and the models behind it.
        install = sorted(f'components/install/{path.name}' for path in (ROOT / 'web/src/components/install').glob('*.vue'))
        self.assertGreaterEqual(len(install), 5)
        for name in ['components/InstallerView.vue', *install, 'composables/useInstaller.ts',
                     'components/Sidebar.vue', 'model/boards.ts', 'model/installer.ts']:
            text = (ROOT / 'web/src' / name).read_text()
            for word in words:
                self.assertIsNone(re.search(rf'["\'`]{re.escape(word)}["\'`]|\b{re.escape(word)}\b(?=\s*[:=])', text, re.I),
                                  f'{name} names {word}')

    def test_the_translations_have_no_text_per_board(self):
        for path in (ROOT / 'screen_manager/translations').glob('*.json'):
            installer = json.loads(path.read_text()).get('editor', {}).get('installer', {})
            for key in installer:
                self.assertFalse(any(board in key for board in profiles.CATALOG), f'{path.name}: editor.installer.{key}')


if __name__ == '__main__':
    unittest.main()
