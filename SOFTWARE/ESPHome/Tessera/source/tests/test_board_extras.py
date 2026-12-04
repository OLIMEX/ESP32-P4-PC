"""A board's own settings (docs/SETTINGS.md, "A board's own settings"): the settings a board lists in boards.yaml are
entities of its files, rows of the screen's settings page under Extras, and rows of the editor under Screen settings,
which change only those entities through Home Assistant."""
import asyncio
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
sys.path.insert(1, str(ROOT / 'tools'))
import core  # noqa: E402
import entity_settings  # noqa: E402
import profiles  # noqa: E402

SHAPES = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())
SCREEN_TEXT = json.loads((ROOT / 'screen_manager/translations/en.json').read_text())


class TheBoards(unittest.TestCase):
    def test_every_listed_setting_is_an_entity_a_screen_row_and_words(self):
        listed = {board: shape['catalog'].get('settings') or [] for board, shape in SHAPES.items()
                  if not board.startswith(('checkout/', 'packages/'))}
        self.assertEqual(listed['reterminald1001'], ['media_player', 'microphone', 'call_ringtone', 'do_not_disturb', 'call_voice_switching', 'wake_when_moved',
                          'echo_cancellation'])
        # The 4-inch Guition's backlight: its PWM (a choice) and its floor (a number), which differ between batches.
        self.assertEqual(listed['guition'], ['backlight_pwm', 'dimmest_level'])
        labels = SCREEN_TEXT['addon']['labels']['extras']
        for board, keys in listed.items():
            text = '\n'.join(path.read_text() for path in profiles.chain(profiles.BOARDS[board], all_variants=True))
            for key in keys:
                with self.subTest(board=board, key=key):
                    names = {entity_settings.object_id(n) for n in re.findall(r'(?m)^[ \t]+name:[ \t]*"?([^"\n]+)"?', text)}
                    self.assertIn(key, names, 'an entity of the board\'s files is named so')
                    # The screen's own row under Extras, bound to that entity, with the screen's words for it: a switch, a
                    # number (the speaker's volume, its media player's) or a choice (a select's options).
                    self.assertRegex(text, rf'settings_screen::(toggle|number|choice)\(screen_text::txt::settings_{key},')
                    self.assertIn(key, SCREEN_TEXT['screen']['settings'])
                    self.assertTrue(labels[key]['label'] and labels[key]['hint'], 'the editor\'s words')

    def test_a_board_with_audio_brings_its_features_for_plugins(self):
        # Plugin API 0.7: a plugin that needs a speaker fits a screen whose board brings ts_speaker, without another plugin.
        self.assertEqual(SHAPES['reterminald1001']['features'],
                         ['speaker', 'microphone', 'media_player', 'camera_sensor', 'bluetooth'])
        self.assertEqual(SHAPES['cyd']['features'], [])
        # The Waveshare P4 86 has its microphone and speaker on one bus (AUDIO_HALF_DUPLEX), and the same three features.
        self.assertEqual(SHAPES['wavesharep4']['features'], ['speaker', 'microphone', 'media_player', 'bluetooth'])
        # The M5Stack Tab5 too, on one bus, and its camera clocked from a pin (CAMERA_XCLK_PIN).
        self.assertEqual(SHAPES['tab5']['features'],
                         ['speaker', 'microphone', 'media_player', 'camera_sensor', 'bluetooth'])

    def test_bluetooth_follows_the_radio_and_the_memory_not_a_list(self):
        # The feature `bluetooth` (a Bluetooth proxy plugin needs it) follows the hardware, never a list of boards: every
        # board whose Wi-Fi is an ESP32-C6 beside the chip (esp32_hosted, every ESP32-P4) has it, so a new P4 board
        # brings it by its hardware file. An ESP32-S3 with an RGB panel never does: Bluetooth left it 4.8 KB of internal
        # memory and the screen hung on Wi-Fi (wishlist 43).
        boards = {board: shape for board, shape in SHAPES.items() if not board.startswith(('checkout/', 'packages/'))}
        for board, shape in boards.items():
            files = profiles.chain(profiles.BOARDS[board])
            hosted = any(re.search(r'(?m)^esp32_hosted:', path.read_text()) for path in files)
            rgb = any(path.name == 'esp32s3-rgb.yaml' for path in files)
            with self.subTest(board=board):
                if hosted:
                    self.assertIn('bluetooth', shape['features'])
                if rgb or shape['chip'] == 'ESP32':
                    self.assertNotIn('bluetooth', shape['features'])
        self.assertEqual(sum('bluetooth' in shape['features'] for shape in boards.values()),
                         sum(shape['chip'] == 'ESP32-P4' for shape in boards.values()))

    def test_a_camera_clocked_from_a_pin_has_ledc_timer_0_to_itself(self):
        # The camera driver (esp_video_camera) makes a sensor's clock with LEDC timer 0 and channel 0, which ESPHome gives
        # the first PWM output when it names no channel (timer = channel / 2): on one timer the two undo each other.
        for board, shape in SHAPES.items():
            if board.startswith(('checkout/', 'packages/')) or 'camera_sensor' not in (shape.get('features') or []):
                continue
            text = profiles.resolved(f'packages/{board}.yaml')
            clock = re.search(r'(?m)^\s+CAMERA_XCLK_PIN:\s*"?(-?\d+)"?', text)
            self.assertIsNotNone(clock, f'{board} names the pin that clocks its camera (-1: its own clock)')
            if int(clock.group(1)) < 0:
                continue
            for output in re.findall(r'(?ms)^  - platform: ledc\n(.*?)(?=^  - |^\S|\Z)', text):
                with self.subTest(board=board, output=output.split()[1] if output.split() else output):
                    channel = re.search(r'(?m)^\s+channel:\s*(\d+)', output)
                    self.assertTrue(channel and int(channel.group(1)) >= 2,
                                    'a PWM output beside a camera clock stands on channel 2 or higher')

    def test_the_rows_on_the_screen_are_the_catalogs_settings_in_its_order(self):
        # The screen follows the catalog: a board's `settings` in boards.yaml is the one list of its Extras and their
        # order, which the app shows as it is (entity_settings.extras_for). Each feature, part and board file pushes its
        # rows through a hook of its own, and the core runs the hooks in one order (packages/core.yaml, BOOT_AUDIO to
        # BOOT_BOARD_SETTINGS); for every board, the order in which those hooks push rows is the order of its `settings`.
        row = re.compile(r'board_rows\.push_back\(settings_screen::(?:toggle|number|choice)\(screen_text::txt::settings_(\w+),')
        for board in profiles.BOARDS:
            with self.subTest(board=board):
                self.assertEqual(row.findall(profiles.merged(f'packages/{board}.yaml')),
                                 list(profiles.CATALOG[board].get('settings') or []))

    def test_a_board_without_extras_has_no_page_and_no_row(self):
        # The core's hooks are empty, so only a board that lists settings (boards.yaml `settings`) adds rows; that the
        # Extras page then shows exactly when there are rows is tests/test_settings_screen.cpp (has_board_rows).
        core = profiles.substitutions_of(profiles.CORE)
        for hook in ('BOOT_AUDIO', 'BOOT_WAKE_WHEN_MOVED', 'BOOT_BUZZER', 'BOOT_PAPER_GREYS', 'BOOT_SPEAKER_PART',
                     'BOOT_MIC_CONTROLS', 'BOOT_MICROPHONE_PART', 'BOOT_BOARD_SETTINGS'):
            self.assertEqual(core.get(hook), '', f'packages/core.yaml sets {hook}: it is a board\'s hook, empty in the core')
        # A feature's row comes with the feature: no board file carries the row of a setting a feature brings.
        for feature, key in (('wake-when-moved', 'wake_when_moved'), ('buzzer', 'tap_sound'), ('paper-greys', 'greys')):
            self.assertIn(f'settings_{key},', (profiles.ROOT / f'packages/features/{feature}.yaml').read_text())
            for path in profiles.BOARDS.values():
                self.assertNotIn(f'settings_{key},', path.read_text(), f'{path.name}: the row of {key} is {feature}.yaml\'s')
        # How a feature's switch stands on a new screen is the feature's substitution, off unless a board states
        # otherwise: the reTerminal Sticky wakes when moved and prints greys from its start, the E1001 prints black
        # and white (docs/PAPER.md, "Four greys").
        for feature, name in (('wake-when-moved', 'WAKE_WHEN_MOVED_AT_FIRST'), ('paper-greys', 'PAPER_GREYS_AT_FIRST')):
            text = (profiles.ROOT / f'packages/features/{feature}.yaml').read_text()
            self.assertIn(f'  {name}: RESTORE_DEFAULT_OFF\n', text)
            self.assertIn(f'restore_mode: ${{{name}}}\n', text)
            self.assertNotIn('restore_mode: RESTORE_', text, f'{feature}.yaml: its switch starts as {name} says')
        starts = {board: profiles.board_values(board).get('PAPER_GREYS_AT_FIRST') for board in profiles.BOARDS}
        self.assertEqual({board: start for board, start in starts.items() if start},
                         {'reterminalsticky': 'RESTORE_DEFAULT_ON', 'reterminale1001': 'RESTORE_DEFAULT_OFF'})
        self.assertIn('restore_mode: RESTORE_DEFAULT_ON', profiles.merged('packages/reterminalsticky.yaml').split('name: "Greys"')[1][:400])
        self.assertIn('restore_mode: RESTORE_DEFAULT_OFF', profiles.merged('packages/reterminale1001.yaml').split('name: "Greys"')[1][:400])
        for board in profiles.BOARDS:
            listed = bool(profiles.CATALOG[board].get('settings'))
            rows = 'board_rows.push_back' in profiles.resolved(f'packages/{board}.yaml')
            self.assertEqual(rows, listed, f'{board}: a board adds Extras rows exactly when boards.yaml lists its settings')


class HA:
    def __init__(self):
        self.calls = []
        self.registry = [
            {'entity_id': 'switch.hall_microphone', 'device_id': 'd1', 'platform': 'esphome', 'original_name': 'Microphone'},
            {'entity_id': 'switch.hall_wake_when_moved', 'device_id': 'd1', 'platform': 'esphome', 'original_name': 'Wake when moved'},
            {'entity_id': 'switch.hall_dark_mode', 'device_id': 'd1', 'platform': 'esphome', 'original_name': 'Dark mode'},
            {'entity_id': 'switch.other_microphone', 'device_id': 'd2', 'platform': 'esphome', 'original_name': 'Microphone'},
            {'entity_id': 'media_player.hall_media_player', 'device_id': 'd1', 'platform': 'esphome', 'original_name': 'Media Player'},
        ]
        self.states = {'media_player.hall_media_player': {'state': 'idle', 'attributes': {'volume_level': 0.45}},
                       'switch.hall_microphone': {'state': 'on'}, 'switch.hall_wake_when_moved': {'state': 'off'},
                       'switch.hall_dark_mode': {'state': 'off'}, 'switch.other_microphone': {'state': 'on'}}

    async def call_service(self, domain, service, data):
        self.calls.append((domain, service, data))


class Manager:
    def __init__(self, board):
        self.ha = HA()
        self.board = board

    def screen(self, inbox):
        return {'id': inbox, 'device_id': 'd1', 'board': self.board, 'online': True} if inbox == 'text.hall_tiles' else None


class TheApp(unittest.TestCase):
    def test_offline_panel_keeps_extras_from_its_saved_board_profile(self):
        manager = Manager('unknown')
        original = manager.screen
        manager.screen = lambda inbox: {**original(inbox), 'online': False}
        manager.package_of = lambda screen: 'packages/reterminald1001.yaml'
        rows = entity_settings.extras_for(manager, 'text.hall_tiles')
        self.assertEqual([row['key'] for row in rows], ['media_player', 'microphone', 'call_ringtone', 'do_not_disturb', 'call_voice_switching', 'wake_when_moved',
                          'echo_cancellation'])
        self.assertTrue(all(not row['available'] for row in rows))

    def test_the_rows_are_the_boards_entities_in_its_order_with_the_apps_words(self):
        rows = entity_settings.extras_for(Manager('reterminald1001'), 'text.hall_tiles', 'nl')
        # A call's three switches and echo cancellation are rows of this board too; this Home Assistant has no entity
        # for them.
        calls = ['call_ringtone', 'do_not_disturb', 'call_voice_switching']
        self.assertEqual([r['key'] for r in rows[2:5]], calls)
        self.assertEqual(rows[-1]['key'], 'echo_cancellation')
        rows = [r for r in rows if r['key'] not in calls + ['echo_cancellation']]
        self.assertEqual([(r['key'], r['entity'], r['kind'], r['value'], r['available']) for r in rows[:3]],
                         [('media_player', 'media_player.hall_media_player', 'number', 45, True),
                          ('microphone', 'switch.hall_microphone', 'switch', True, True),
                          ('wake_when_moved', 'switch.hall_wake_when_moved', 'switch', False, True)])
        self.assertEqual(rows[2]['label']['en'], 'Wake when moved')
        self.assertTrue(rows[2]['hint']['en'])
        # The speaker's volume is its media player's, in percent, as Home Assistant's dialog sets it.
        self.assertEqual((rows[0]['label']['en'], rows[0]['min'], rows[0]['max'], rows[0]['unit']), ('Volume', 0, 100, '%'))
        # A board that lists nothing has no rows.
        self.assertEqual(entity_settings.extras_for(Manager('cyd'), 'text.hall_tiles'), [])

    def test_only_a_listed_entity_of_the_screens_own_device_changes(self):
        manager = Manager('reterminald1001')
        asyncio.run(entity_settings.set_extra(manager, 'text.hall_tiles', 'switch.hall_wake_when_moved', True))
        asyncio.run(entity_settings.set_extra(manager, 'text.hall_tiles', 'media_player.hall_media_player', 60))
        self.assertEqual(manager.ha.calls, [('switch', 'turn_on', {'entity_id': 'switch.hall_wake_when_moved'}),
                                            ('media_player', 'volume_set', {'entity_id': 'media_player.hall_media_player',
                                                                            'volume_level': 0.6})])
        for entity, value in (('switch.hall_dark_mode', True),       # the screen's own, but no extra of its board
                              ('switch.other_microphone', False),    # another screen's
                              ('switch.hall_microphone', 'on'),      # a switch takes true or false
                              ('media_player.hall_media_player', 150),  # a volume is 0 to 100 %
                              (None, True)):
            with self.subTest(entity=entity, value=value), self.assertRaises(ValueError):
                asyncio.run(entity_settings.set_extra(manager, 'text.hall_tiles', entity, value))
        self.assertEqual(len(manager.ha.calls), 2)
        with self.assertRaises(ValueError):
            asyncio.run(entity_settings.set_extra(Manager('cyd'), 'text.hall_tiles', 'switch.hall_microphone', False))


if __name__ == '__main__':
    unittest.main()
