"""The screensaver (app 0.4.48, firmware 0.29.0): what a screen shows in standby instead of its dimmed tiles.

- Each screen keeps its own choice, by its Home Assistant device, in screensavers.json beside the layouts: a media
  player, a camera and the order of the steps, with the clock as a step of its own. The layouts' storage is untouched.
- The app picks the first step that is on and available: a player that plays with a cover, a camera Home Assistant has,
  the clock always. A board without pictures has the clock alone.
- A screen whose hello lists `screensaver` hears what to show in one small message, when it changes and once in every
  session; it may then load that player's cover and that camera, which are on none of its tiles.
"""
from manager_fixtures import with_screen_grid, seed_layout
import asyncio
import importlib.util
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import header_bar  # noqa: E402
import screen_saver  # noqa: E402
from core import SCREENSAVER_MIN_FIRMWARE, media_extras, short, validate_layout  # noqa: E402

HAS_AIOHTTP = importlib.util.find_spec('aiohttp') is not None
if HAS_AIOHTTP:
    import lan_address
    import picture_sources
    from server import Manager

PLAYER, CAMERA = 'media_player.living_room', 'camera.front_door'
PLAYING = {'state': 'playing', 'attributes': {'friendly_name': 'Living room', 'media_title': 'Song', 'media_artist': 'Band',
                                              'media_duration': 200, 'entity_picture': '/api/media_player_proxy/x?cache=1'}}
DOOR = {'state': 'idle', 'attributes': {'friendly_name': 'Front door'}}
CHOICE = {'show': True, 'media': PLAYER, 'camera': CAMERA, 'order': ['media', 'photos', 'camera', 'clock'], 'off': [], 'weather': 'auto', 'more': [], 'items': [],
          'face': 'digital', 'numerals': 4, 'seconds': True, 'minute_hand': None, 'look': 'dark',
          'photos': {'source': '', 'every': 60, 'order': 'shuffle', 'fit': 'auto', 'motion': 'still'}, 'media_face': '', 'photos_face': '', 'plugins': {}, 'play_on': {}}


class Choice(unittest.TestCase):
    def test_a_choice_is_checked_and_filled_in(self):
        self.assertEqual(screen_saver.validate({}), screen_saver.DEFAULT)
        self.assertEqual(screen_saver.validate({'show': True})['order'], ['media', 'photos', 'camera', 'clock'])
        # An order saved before the photos (app 0.4.88) gets them right after the music.
        self.assertEqual(screen_saver.validate({'order': ['clock', 'media', 'camera']})['order'], ['clock', 'media', 'photos', 'camera'])
        for wrong in ({'show': 'yes'}, {'media': 'camera.front'}, {'camera': 'media_player.x'}, {'media': 'Media Player'},
                      {'order': ['media', 'clock']}, {'order': ['media', 'media', 'clock']}, {'off': ['tv']}, {'colour': 1}, None):
            with self.assertRaises(ValueError, msg=wrong):
                screen_saver.validate(wrong)
        # An image entity is a camera too (a doorbell's last snapshot), as on an alert.
        self.assertEqual(screen_saver.validate({'camera': 'image.doorbell'})['camera'], 'image.doorbell')
        # What is off keeps the order's order.
        self.assertEqual(screen_saver.validate({'order': ['clock', 'camera', 'media'], 'off': ['media', 'clock']})['off'], ['clock', 'media'])

    def test_the_first_step_that_is_available(self):
        states = {PLAYER: PLAYING, CAMERA: DOOR}
        self.assertEqual(screen_saver.pick(CHOICE, states, True), 'media')
        paused = {**states, PLAYER: {**PLAYING, 'state': 'paused'}}
        self.assertEqual(screen_saver.pick(CHOICE, paused, True), 'camera')
        bare = {**states, PLAYER: {'state': 'playing', 'attributes': {'media_title': 'Radio'}}}
        self.assertEqual(screen_saver.pick(CHOICE, bare, True), 'camera', 'a player without a cover is not the screensaver')
        gone = {**paused, CAMERA: {'state': 'unavailable'}}
        self.assertEqual(screen_saver.pick(CHOICE, gone, True), 'clock')
        self.assertEqual(screen_saver.pick({**CHOICE, 'off': ['clock']}, gone, True), '', 'nothing available: dark as before')
        self.assertEqual(screen_saver.pick({**CHOICE, 'order': ['clock', 'media', 'camera']}, states, True), 'clock')
        self.assertEqual(screen_saver.pick({**CHOICE, 'show': False}, states, True), '')
        # A board without pictures: the clock alone.
        self.assertEqual(screen_saver.pick(CHOICE, states, False), 'clock')

    def test_the_music_step_tries_its_players_in_their_order(self):
        """App 0.4.54: a speaker first and the television under it next; the step shows the first that plays with a cover."""
        tv = 'media_player.apple_tv'
        poster = {'state': 'playing', 'attributes': {'friendly_name': 'Apple TV', 'media_title': 'Series',
                                                     'entity_picture': '/api/media_player_proxy/tv?cache=2'}}
        choice = {**CHOICE, 'more': [tv]}
        self.assertEqual(screen_saver.validate(choice)['more'], [tv])
        self.assertEqual(screen_saver.players(choice), [PLAYER, tv])
        self.assertEqual(screen_saver.entities(choice), {PLAYER, tv, CAMERA})
        both = {PLAYER: PLAYING, tv: poster, CAMERA: DOOR}
        self.assertEqual(screen_saver.player(choice, both), PLAYER)
        # The speaker plays the television's sound: it plays, without a cover, so the television's poster shows.
        sound = {**both, PLAYER: {'state': 'playing', 'attributes': {'friendly_name': 'Living room', 'source': 'TV'}}}
        self.assertEqual(screen_saver.player(choice, sound), tv)
        said = screen_saver.message(choice, sound, True, short, media_extras)
        self.assertEqual((said['k'], said['e'], said['n'], said['t']), ('media', tv, 'Apple TV', 'Series'))
        # Neither plays: the next step. A paused television keeps its poster in Home Assistant and still counts as off.
        idle = {**sound, tv: {**poster, 'state': 'paused'}}
        self.assertEqual((screen_saver.player(choice, idle), screen_saver.pick(choice, idle, True)), ('', 'camera'))
        # Without a first player the others still count, and a board without pictures has the clock alone.
        self.assertEqual(screen_saver.message({**choice, 'media': ''}, both, True, short, media_extras)['e'], tv)
        self.assertEqual(screen_saver.pick(choice, both, False), 'clock')
        for wrong in ([PLAYER], [tv, tv], ['camera.front_door'], ['Media Player'], [''], [f'media_player.p{i}' for i in range(4)], tv, [1]):
            with self.assertRaises(ValueError, msg=wrong):
                screen_saver.validate({**CHOICE, 'more': wrong})
        # A choice kept before 0.4.54 has one player.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screensavers.json'
            path.write_text(json.dumps({'version': 1, 'screens': {'d1': {key: CHOICE[key] for key in CHOICE if key != 'more'}}}))
            self.assertEqual(screen_saver.ScreenSavers(path).get('d1'), CHOICE)

    def test_a_player_counts_only_on_the_devices_chosen_for_it(self):
        """GitHub #182: the living room's screen shows Spotify while it plays on the television, not on a laptop or a
        phone. `play_on` names the devices by the player's `source` (Spotify Connect's device); a player without names
        counts anywhere, as before."""
        spotify, tv = 'media_player.spotify', 'media_player.apple_tv'
        on = lambda source: {**PLAYING, 'attributes': {**PLAYING['attributes'], 'source': source}}
        poster = {'state': 'playing', 'attributes': {'friendly_name': 'Apple TV', 'entity_picture': '/api/media_player_proxy/tv?cache=2'}}
        choice = screen_saver.validate({**CHOICE, 'media': spotify, 'play_on': {spotify: ['Living Room TV']}})
        self.assertEqual(choice['play_on'], {spotify: ['Living Room TV']})
        self.assertEqual(screen_saver.pick(choice, {spotify: on('Living Room TV'), CAMERA: DOOR}, True), 'media')
        self.assertEqual(screen_saver.pick(choice, {spotify: on('Laptop'), CAMERA: DOOR}, True), 'camera')
        self.assertEqual(screen_saver.pick(choice, {spotify: PLAYING, CAMERA: DOOR}, True), 'camera', 'no source, no device')
        # Passed over, the next player of the step shows, and a player without names counts wherever it plays.
        both = {**choice, 'more': [tv]}
        self.assertEqual(screen_saver.player(both, {spotify: on('Phone'), tv: poster}), tv)
        self.assertEqual(screen_saver.player({**both, 'play_on': {}}, {spotify: on('Phone'), tv: poster}), spotify)
        # Paused or held on the glass, a player on another device counts no more than one that plays there.
        now = datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc).timestamp()
        paused = lambda source: {**on(source), 'state': 'paused', 'last_changed': '2026-10-10T11:59:30+00:00'}
        self.assertEqual(screen_saver.player(choice, {spotify: paused('Living Room TV')}, True, now, held=spotify), spotify)
        self.assertEqual(screen_saver.player(choice, {spotify: paused('Phone')}, True, now, held=spotify), '')
        self.assertEqual(screen_saver.player(choice, {spotify: paused('Phone')}, True, now), '')
        # A player that leaves the step takes its names along; a player without names is not kept.
        self.assertEqual(screen_saver.validate({**CHOICE, 'play_on': {spotify: ['TV']}})['play_on'], {})
        self.assertEqual(screen_saver.validate({**CHOICE, 'play_on': {PLAYER: []}})['play_on'], {})
        for wrong in ([], {PLAYER: 'TV'}, {PLAYER: ['TV', 'TV']}, {PLAYER: ['']}, {PLAYER: [1]}, {PLAYER: ['x' * 101]},
                      {PLAYER: [f'd{i}' for i in range(screen_saver.PLAY_ON_NAMES + 1)]}):
            with self.assertRaises(ValueError, msg=wrong):
                screen_saver.validate({**CHOICE, 'play_on': wrong})
        # Kept and read back, and a choice kept before has none.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screensavers.json'
            savers = screen_saver.ScreenSavers(path)
            savers.set('d1', choice)
            self.assertEqual(screen_saver.ScreenSavers(path).get('d1')['play_on'], {spotify: ['Living Room TV']})
            path.write_text(json.dumps({'version': 1, 'screens': {'d1': {key: CHOICE[key] for key in CHOICE if key != 'play_on'}}}))
            self.assertEqual(screen_saver.ScreenSavers(path).get('d1'), CHOICE)

    def test_a_player_whose_cover_does_not_come_gives_way(self):
        """GitHub #229: a player that plays with an `entity_picture` the app cannot fetch (an HTTP error, the string
        `none`) is passed over, so the screen shows the next step instead of a black glass where no cover comes."""
        tv = 'media_player.apple_tv'
        poster = {'state': 'playing', 'attributes': {'friendly_name': 'Apple TV', 'entity_picture': '/api/media_player_proxy/tv?cache=2'}}
        states = {PLAYER: PLAYING, CAMERA: DOOR}
        self.assertEqual(screen_saver.pick(CHOICE, states, True, broken={PLAYER}), 'camera')
        self.assertEqual(screen_saver.pick({**CHOICE, 'camera': ''}, states, True, broken={PLAYER}), 'clock')
        said = screen_saver.message(CHOICE, states, True, short, media_extras, broken={PLAYER})
        self.assertEqual((said['k'], said['e']), ('camera', CAMERA))
        # With more players the next one that plays with a cover shows.
        choice = {**CHOICE, 'more': [tv]}
        both = {**states, tv: poster}
        self.assertEqual(screen_saver.message(choice, both, True, short, media_extras, broken={PLAYER})['e'], tv)
        # On a screen with keys a paused player whose cover does not come counts no more than one that plays, also the
        # one on the glass.
        now = datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc).timestamp()
        paused = {**states, PLAYER: {**PLAYING, 'state': 'paused', 'last_changed': '2026-10-10T11:59:30+00:00'}}
        self.assertEqual(screen_saver.pick(CHOICE, paused, True, keys=True, now=now, held=PLAYER), 'media')
        self.assertEqual(screen_saver.pick(CHOICE, paused, True, keys=True, now=now, held=PLAYER, broken={PLAYER}), 'camera')

    def test_a_screen_with_keys_keeps_a_paused_player_for_a_while(self):
        """App 0.4.55, firmware 0.33.0: the screensaver has play or pause and the volume, so a player paused there still
        shows; one that plays goes first, and a pause of long ago gives way to the camera."""
        tv = 'media_player.apple_tv'
        now = 1_800_000_000
        stamp = lambda ago: datetime.fromtimestamp(now - ago, timezone.utc).isoformat()
        paused = {**PLAYING, 'state': 'paused', 'last_changed': stamp(30)}
        poster = {'state': 'playing', 'attributes': {'friendly_name': 'Apple TV', 'media_title': 'Series', 'supported_features': 3,
                                                     'entity_picture': '/api/media_player_proxy/tv?cache=2'}}
        choice = {**CHOICE, 'more': [tv]}
        states = {PLAYER: paused, tv: poster, CAMERA: DOOR}
        # Without keys nothing changed: a paused player is no step.
        self.assertEqual(screen_saver.pick(CHOICE, {PLAYER: paused, CAMERA: DOOR}, True), 'camera')
        self.assertEqual(screen_saver.player(CHOICE, {PLAYER: paused}, True, now), PLAYER)
        # One that plays goes before one that is paused, whatever their order.
        self.assertEqual(screen_saver.player(choice, states, True, now), tv)
        self.assertEqual(screen_saver.player(choice, {**states, tv: {**poster, 'state': 'paused', 'last_changed': stamp(5)}}, True, now), PLAYER)
        # The player on the glass, paused there, keeps it for two minutes although the other plays; then that one shows.
        self.assertEqual(screen_saver.player(choice, states, True, now, held=PLAYER), PLAYER)
        later = {**states, PLAYER: {**paused, 'last_changed': stamp(screen_saver.HELD_SECONDS + 1)}}
        self.assertEqual(screen_saver.player(choice, later, True, now, held=PLAYER), tv)
        self.assertEqual(screen_saver.player(choice, states, True, now, held='media_player.gone'), tv)
        self.assertEqual(screen_saver.player(choice, states, False, now, held=PLAYER), tv)
        # Ten minutes after the pause the next step shows, and a paused player without a cover never did.
        old = {PLAYER: {**paused, 'last_changed': stamp(screen_saver.PAUSED_SECONDS + 1)}, CAMERA: DOOR}
        self.assertEqual(screen_saver.pick(CHOICE, old, True, True, now), 'camera')
        self.assertEqual(screen_saver.player(CHOICE, {PLAYER: {'state': 'paused', 'attributes': {}, 'last_changed': stamp(5)}}, True, now), '')
        self.assertEqual(screen_saver.player(CHOICE, {PLAYER: {**paused, 'last_changed': None}}, True, now), '')
        # The message names the state and what the player can do, for the keys; a screen without keys gets neither.
        said = screen_saver.message(CHOICE, {PLAYER: {**paused, 'attributes': {**paused['attributes'], 'supported_features': 21437}}},
                                    True, short, media_extras, keys=True, now=now)
        self.assertEqual((said['k'], said['e'], said['s'], said['f']), ('media', PLAYER, 'paused', 21437))
        plain = screen_saver.message(CHOICE, {PLAYER: PLAYING}, True, short, media_extras)
        self.assertTrue('s' not in plain and 'f' not in plain)
        self.assertEqual(screen_saver.message(CHOICE, {PLAYER: PLAYING}, True, short, media_extras, keys=True)['f'], 0)
        # A muted player says so, for the volume keys.
        muted = {PLAYER: {**PLAYING, 'attributes': {**PLAYING['attributes'], 'is_volume_muted': True}}}
        self.assertEqual(screen_saver.message(CHOICE, muted, True, short, media_extras, keys=True)['m'], 1)
        self.assertNotIn('m', screen_saver.message(CHOICE, {PLAYER: PLAYING}, True, short, media_extras, keys=True))
        self.assertNotIn('m', screen_saver.message(CHOICE, muted, True, short, media_extras))

    def test_the_message_carries_what_the_screen_draws(self):
        states = {PLAYER: PLAYING, CAMERA: DOOR}
        media = screen_saver.message(CHOICE, states, True, short, media_extras, lambda e, a: '102030,102030')
        self.assertEqual((media['op'], media['k'], media['e'], media['n'], media['t']), ('saver', 'media', PLAYER, 'Living room', 'Song'))
        self.assertEqual((media['x']['artist'], media['x']['g']), ('Band', '102030,102030'))
        self.assertIn('pic', media['x'])
        # Where the track is shows nowhere: a new position is no new message.
        self.assertEqual(set(media['x']), {'artist', 'pic', 'g'})
        camera = screen_saver.message({**CHOICE, 'off': ['media']}, states, True, short, media_extras)
        self.assertEqual(camera, {'op': 'saver', 'k': 'camera', 'e': CAMERA, 'n': 'Front door'})
        self.assertEqual(screen_saver.message(CHOICE, states, False, short, media_extras), {'op': 'saver', 'k': 'clock'})
        self.assertEqual(screen_saver.message({**CHOICE, 'show': False}, states, True, short, media_extras), {'op': 'saver', 'k': ''})

    def test_the_clock_has_a_face_on_a_screen_that_draws_them(self):
        """Module clock_faces: Glass, Classic or Bauhaus with their numerals, seconds hand and look, sent as `cf` only to a
        screen whose hello lists clock_faces; any other screen keeps the digital clock."""
        self.assertEqual({key: screen_saver.DEFAULT[key] for key in ('face', 'numerals', 'seconds', 'look')},
                         {'face': 'digital', 'numerals': 4, 'seconds': True, 'look': 'dark'})
        choice = screen_saver.validate({'show': True, 'face': 'glass', 'numerals': 12, 'seconds': False, 'look': 'auto'})
        self.assertEqual((choice['face'], choice['numerals'], choice['seconds'], choice['look']), ('glass', 12, False, 'auto'))
        for wrong in ({'face': 'flip'}, {'numerals': 6}, {'numerals': True}, {'seconds': 1}, {'look': 'night'}):
            with self.assertRaises(ValueError, msg=wrong):
                screen_saver.validate(wrong)
        clock = {**CHOICE, 'off': ['media', 'camera'], 'face': 'bauhaus', 'look': 'light'}
        drawn = screen_saver.message(clock, {}, True, short, media_extras, faces=True)
        self.assertEqual(drawn['cf'], {'f': 'bauhaus', 'n': 4, 's': 1, 'm': 1, 'l': 'light'})
        self.assertNotIn('cf', screen_saver.message(clock, {}, True, short, media_extras))
        self.assertNotIn('cf', screen_saver.message({**clock, 'face': 'digital'}, {}, True, short, media_extras, faces=True))
        # A face is the clock's: a cover or a camera carries none.
        self.assertNotIn('cf', screen_saver.message({**CHOICE, 'face': 'glass'}, {PLAYER: PLAYING}, True, short, media_extras, faces=True))

    def test_a_face_has_its_minute_hand_or_its_hour_hand_alone(self):
        """The face's minute hand (`m` in `cf`): the editor's choice, and where it made none, none on e-paper and one on
        every other glass. Without it the screen draws the face every ten minutes, so it has no seconds hand either."""
        self.assertIsNone(screen_saver.DEFAULT['minute_hand'])
        clock = {**CHOICE, 'off': ['media', 'camera'], 'face': 'classic'}
        # A choice saved before the option has no such key: it keeps working, and takes what its glass starts with.
        old = {key: value for key, value in clock.items() if key != 'minute_hand'}
        self.assertIsNone(screen_saver.validate(old)['minute_hand'])
        for choice in (clock, old):
            lit = screen_saver.message(choice, {}, True, short, media_extras, faces=True)
            self.assertEqual((lit['cf']['m'], lit['cf']['s']), (1, 1))
            ink = screen_saver.message(choice, {}, True, short, media_extras, faces=True, paper=True)
            self.assertEqual((ink['cf']['m'], ink['cf']['s']), (0, 0))
        # What the editor set holds on either glass.
        for chosen, paper in ((True, True), (True, False), (False, True), (False, False)):
            kept = screen_saver.validate({**clock, 'minute_hand': chosen})
            self.assertIs(kept['minute_hand'], chosen)
            self.assertIs(screen_saver.minute_hand(kept, paper), chosen)
            cf = screen_saver.message(kept, {}, True, short, media_extras, faces=True, paper=paper)['cf']
            self.assertEqual((cf['m'], cf['s']), (1, 1) if chosen else (0, 0))
        # With its minute hand the seconds hand is the choice's own.
        cf = screen_saver.message({**clock, 'minute_hand': True, 'seconds': False}, {}, True, short, media_extras, faces=True, paper=True)['cf']
        self.assertEqual((cf['m'], cf['s']), (1, 0))
        for wrong in ({'minute_hand': 1}, {'minute_hand': 'off'}, {'minute_hand': 0}):
            with self.assertRaises(ValueError, msg=wrong):
                screen_saver.validate(wrong)
        # The clock in numbers has no hands: no face goes out for it, whatever the glass.
        self.assertNotIn('cf', screen_saver.message({**clock, 'face': 'digital'}, {}, True, short, media_extras, faces=True, paper=True))
        # It is kept as chosen, and None (as the glass) is the default that is not written down.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screensavers.json'
            savers = screen_saver.ScreenSavers(path)
            savers.set('d1', {'minute_hand': False})
            self.assertIs(screen_saver.ScreenSavers(path).get('d1')['minute_hand'], False)
            savers.set('d1', {'minute_hand': None})
            self.assertNotIn('d1', screen_saver.ScreenSavers(path).choices)
            path.write_text('{"version": 1, "screens": {"d2": {"show": true, "face": "glass", "seconds": true}}}')
            self.assertIsNone(screen_saver.ScreenSavers(path).get('d2')['minute_hand'])

    def test_the_clock_shows_the_outside_temperature(self):
        """App 0.4.52: under the clock the outside temperature, whole degrees in Home Assistant's own unit, from its
        first weather entity unless the owner chose one, or none."""
        home = {'state': 'cloudy', 'attributes': {'temperature': 21.6, 'temperature_unit': '°C', 'friendly_name': 'Home'}}
        north = {'state': 'sunny', 'attributes': {'temperature': 70.4, 'temperature_unit': '°F'}}
        states = {'weather.home': home, 'weather.north': north, 'weather.broken': {'state': 'unavailable', 'attributes': {}}}
        clock = {**CHOICE, 'off': ['media', 'camera']}
        self.assertEqual(screen_saver.message(clock, states, True, short, media_extras), {'op': 'saver', 'k': 'clock', 'w': '22°'})
        self.assertEqual(screen_saver.message({**clock, 'weather': 'weather.north'}, states, True, short, media_extras)['w'], '70°')
        self.assertNotIn('w', screen_saver.message({**clock, 'weather': ''}, states, True, short, media_extras))
        self.assertNotIn('w', screen_saver.message({**clock, 'weather': 'weather.broken'}, states, True, short, media_extras))
        # The forecast Home Assistant made for its home comes first, whatever its id sorts as.
        self.assertEqual(screen_saver.weather_entity(clock, {**states, 'weather.forecast_home': home}), 'weather.forecast_home')
        # Without a weather entity in Home Assistant there is no temperature, and minus zero is zero.
        self.assertEqual(screen_saver.message(clock, {}, True, short, media_extras), {'op': 'saver', 'k': 'clock'})
        self.assertEqual(screen_saver.temperature(clock, {'weather.cold': {'state': 'snowy', 'attributes': {'temperature': -0.4}}}), '0°')
        self.assertEqual(screen_saver.temperature(clock, {'weather.cold': {'state': 'snowy', 'attributes': {'temperature': -3.6}}}), '-4°')
        # A picture step carries no temperature, and the app follows the weather entity so a new value goes out.
        self.assertNotIn('w', screen_saver.message(CHOICE, {**states, PLAYER: PLAYING}, True, short, media_extras))
        self.assertIn('weather.home', screen_saver.entities(clock, states))
        self.assertNotIn('weather.home', screen_saver.entities({**clock, 'show': False}, states))
        self.assertEqual(screen_saver.validate({'weather': 'weather.home'})['weather'], 'weather.home')
        for wrong in ('sensor.outside', 'Weather', 7):
            with self.assertRaises(ValueError):
                screen_saver.validate({'weather': wrong})
        # A choice kept before 0.4.52 reads as the automatic temperature.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screensavers.json'
            path.write_text('{"version": 1, "screens": {"d1": {"show": true, "media": "", "camera": "", "order": ["media", "camera", "clock"], "off": []}}}')
            self.assertEqual(screen_saver.ScreenSavers(path).get('d1')['weather'], 'auto')

    def test_the_clock_shows_entities_beside_the_temperature(self):
        """App 0.4.81: the top bar's entity items on the clock, by their text, their icon or both, one row after the
        temperature; a screen that did not say it takes the row gets the temperature alone."""
        home = {'state': 'cloudy', 'attributes': {'temperature': 21.6, 'temperature_unit': '°C'}}
        door = {'state': 'on', 'attributes': {'device_class': 'door', 'friendly_name': 'Door'}}
        items = [{'type': 'entity', 'entity': 'binary_sensor.door', 'content': 'state', 'icon': 'none', 'show': 'always'},
                 {'type': 'entity', 'entity': 'sensor.power', 'content': 'icon', 'icon': 'auto', 'show': 'always'}]
        states = {'weather.home': home, 'binary_sensor.door': door, 'sensor.power': {'state': '5', 'attributes': {}}}
        clock = {**CHOICE, 'off': ['media', 'camera'], 'items': screen_saver.valid_items(items)}
        # The top bar's own wire items, without their colour: the clock has one ink.
        bar = lambda item: header_bar.entity_item(item, states)[0]
        row = screen_saver.message(clock, states, True, short, media_extras, bar=bar)
        self.assertEqual(row['w'], '22°')
        self.assertEqual(row['wi'], [{'k': 'text', 't': '22°'}, {'k': 'text', 't': 'Open'},
                                     {'k': 'text', 'i': bar(items[1])['i'], 't': ''}])
        self.assertNotIn('wi', screen_saver.message(clock, states, True, short, media_extras))
        self.assertNotIn('wi', screen_saver.message({**clock, 'items': []}, states, True, short, media_extras, bar=bar))
        self.assertNotIn('wi', screen_saver.message(CHOICE, {**states, PLAYER: PLAYING}, True, short, media_extras, bar=bar))
        self.assertLessEqual({'binary_sensor.door', 'sensor.power'}, screen_saver.entities(clock, states))
        self.assertFalse({'binary_sensor.door'} & screen_saver.entities({**clock, 'show': False}, states))
        # Checked as the top bar checks its own items, and the clock takes only a few of them.
        self.assertEqual(screen_saver.validate({'items': [{'entity': 'sensor.power'}]})['items'],
                         [{'type': 'entity', 'entity': 'sensor.power', 'content': 'state', 'icon': 'auto', 'show': 'always'}])
        for wrong in ('x', [{'entity': 'camera.front_door'}], [{'entity': 'sensor.power', 'content': 'last_changed'}],
                      [{'entity': 'sensor.power', 'show': 'active'}], [{'type': 'clock'}],
                      [{'entity': 'sensor.power', 'content': 'icon', 'icon': 'none'}],
                      [{'entity': f'sensor.p{n}'} for n in range(screen_saver.ITEMS_MAX + 1)]):
            with self.assertRaises(ValueError):
                screen_saver.validate({'items': wrong})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screensavers.json'
            savers = screen_saver.ScreenSavers(path)
            savers.set('d1', {'items': items})
            self.assertEqual(screen_saver.ScreenSavers(path).get('d1')['items'], screen_saver.valid_items(items))
            savers.get('d1')['items'][0]['content'] = 'icon'
            self.assertEqual(savers.get('d1')['items'][0]['content'], 'state', 'a copy, never the kept choice')

    def test_kept_per_device_beside_the_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'screensavers.json'
            savers = screen_saver.ScreenSavers(path)
            self.assertEqual(savers.get('d1'), screen_saver.DEFAULT)
            savers.set('d1', CHOICE)
            self.assertEqual(screen_saver.ScreenSavers(path).get('d1'), CHOICE)
            self.assertEqual(json.loads(path.read_text())['version'], 1)
            savers.get('d1')['order'].reverse()
            self.assertEqual(savers.get('d1')['order'], CHOICE['order'], 'a copy, never the kept choice')
            savers.set('d1', {})
            self.assertNotIn('d1', screen_saver.ScreenSavers(path).choices, 'the default is not written down')
            path.write_text('{"version": 1, "screens": {"d2": {"show": "x"}}}')
            self.assertEqual(screen_saver.ScreenSavers(path).get('d2'), screen_saver.DEFAULT)


HAS_PIL = importlib.util.find_spec('PIL') is not None


@unittest.skipUnless(HAS_PIL, 'Run using .venv-portal/bin/python for picture tests')
class Picture(unittest.TestCase):
    """The screensaver's picture (picture_paint): one picture of the screen's whole box, a little darker everywhere."""

    def picture(self, size, colour=(200, 200, 200)):
        from PIL import Image
        out = io.BytesIO()
        Image.new('RGB', size, colour).save(out, 'JPEG')
        return out.getvalue()

    def open(self, bmp):
        from PIL import Image
        return Image.open(io.BytesIO(bmp)).convert('RGB')

    def saver(self, raw, box, kind, ground=0):
        """The screensaver's picture as the one painter makes it: the whole glass, a camera cut to it, a cover filling
        about square glass and beside its own colour on long glass (fit `saver`), darkened, in 8 bits."""
        import picture_legacy
        import picture_paint
        from picture_question import Owner, Place, Question, Source
        place = Place(0, 0, *box, fit='cover' if kind == 'camera' else 'saver', ground=ground, dim=picture_legacy.SAVER_DIM)
        source = Source('camera', CAMERA) if kind == 'camera' else Source('cover', PLAYER)
        return picture_paint.paint(Question(Owner('saver'), (source,), box, (place,), formats=('bmp8',)), [raw])

    def test_a_camera_fills_the_glass_darkened(self):
        image = self.open(self.saver(self.picture((1920, 1080)), (480, 480), 'camera'))
        self.assertEqual(image.size, (480, 480))
        # Cut to the glass, not fitted into it: no black bars, and every pixel a little darker, the same everywhere.
        for point in ((2, 2), (240, 240), (477, 477)):
            self.assertTrue(120 <= image.getpixel(point)[0] <= 160, image.getpixel(point))
        # As an older screen asks for it (firmware 0.29.0): the whole glass, cut to it, darkened, in 8 bits, fetched again
        # at the screensaver's own pace.
        import picture_legacy
        found = picture_legacy.read({'saver': 'camera', 'entity': CAMERA, 'view': '3'}, {'board': 'guition', 'firmware': '0.29.0'})
        self.assertEqual((found.kind, found.entity, found.question.owner.kind, found.question.formats), ('saver', CAMERA, 'saver', ('bmp8',)))
        self.assertEqual(found.question.places[0], picture_legacy.Place(0, 0, 480, 480, fit='cover', dim=picture_legacy.SAVER_DIM))
        self.assertEqual(found.question.pace, picture_legacy.SAVER_PACE)

    def test_a_cover_fills_square_glass_and_stands_beside_its_colour_on_long_glass(self):
        cover = self.picture((640, 640), (240, 240, 240))
        square = self.open(self.saver(cover, (480, 480), 'media', 0x204060))
        self.assertGreater(square.getpixel((470, 240))[0], 140)
        wide = self.open(self.saver(cover, (1024, 600), 'media', 0x204060))
        self.assertEqual(wide.size, (1024, 600))
        self.assertGreater(wide.getpixel((300, 300))[0], 140, 'the cover at the left, the full height')
        right = wide.getpixel((900, 300))
        self.assertTrue(abs(right[2] - 0x60 * 0.7) < 12 and right[0] < 40, right)
        tall = self.open(self.saver(cover, (600, 1024), 'media', 0x204060))
        self.assertGreater(tall.getpixel((300, 300))[0], 140, 'the cover at the top, the full width')
        self.assertLess(tall.getpixel((300, 900))[0], 40)

    def test_the_firmware_lays_its_words_by_the_same_rule(self):
        import picture_paint
        self.assertEqual(picture_paint.SQUARE, (5, 4))
        # The cover fills glass that is about square (picture_paint.fills against a square), and stands at the left of
        # lying glass or at the top of standing glass. The firmware's saver_view::shape gives the same answer for these
        # same boxes in tests/test_saver_view.cpp: change one side and that test, or the two lay a cover apart.
        for box, shape in (((480, 480), 'fill'), ((500, 400), 'fill'), ((501, 400), 'side'), ((400, 501), 'top'), ((1024, 600), 'side')):
            fills = picture_paint.fills(box, (1, 1))
            self.assertEqual('fill' if fills else 'side' if box[0] > box[1] else 'top', shape, box)
            image = self.open(self.saver(self.picture((300, 300), (240, 240, 240)), box, 'media', 0x000000))
            far = image.getpixel((box[0] - 2, box[1] - 2))
            self.assertEqual(far[0] > 100, fills, (box, far))


@unittest.skipUnless(HAS_AIOHTTP, 'Run using .venv-portal/bin/python for server tests')
class TheApp(unittest.IsolatedAsyncioTestCase):
    def ha(self, firmware='0.29.0'):
        class HA:
            online = True

            def __init__(self):
                self.registry = [{'entity_id': 'text.d1_tiles', 'platform': 'esphome', 'original_name': 'Tile settings', 'device_id': 'd1'},
                                 {'entity_id': 'sensor.d1_node', 'platform': 'esphome', 'original_name': 'Device name', 'device_id': 'd1'},
                                 {'entity_id': 'sensor.d1_fw', 'platform': 'esphome', 'original_name': 'Screen firmware', 'device_id': 'd1'},
                                 {'entity_id': 'select.d1_type', 'platform': 'esphome', 'original_name': 'Guition screen type', 'device_id': 'd1'}]
                self.devices, self.areas = [{'id': 'd1', 'name': 'Hall'}], []
                self.states = {'text.d1_tiles': {'state': 'Synced'}, 'sensor.d1_node': {'state': 'hall'}, 'sensor.d1_fw': {'state': firmware},
                               PLAYER: PLAYING, CAMERA: DOOR}
                self.changed, self.dirty, self.log = asyncio.Event(), set(), []

            async def send(self, inbox, message, action=None, respond=False):
                self.log.append(('send', inbox, dict(message)))
        return HA()

    async def test_the_screen_hears_once_per_change_and_per_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            ha = self.ha()
            m = Manager(with_screen_grid(ha), Path(tmp) / 'screens.json')
            seed_layout(m, 'text.d1_tiles', validate_layout({'title': 'Hall', 'tiles': [{'entity': 'light.hall', 'name': 'Hall'}]}))
            sent = []

            class Sender:
                protocol, session, confirmed, features = 2, 'S1', 'R1', {screen_saver.FEATURE}

                async def auxiliary(self, message, *, session, revision):
                    sent.append((dict(message), session, revision))
                    return True
            m.page_senders['text.d1_tiles'] = sender = Sender()
            screen = m.screen('text.d1_tiles')
            m.savers.set('d1', CHOICE)
            # The player and the camera are followed, and the screen may load them though no tile shows them.
            self.assertTrue({PLAYER, CAMERA} <= m.watched_entities())
            self.assertTrue(m.camera_allowed('text.d1_tiles', CAMERA) and m.camera_allowed('text.d1_tiles', PLAYER))
            self.assertFalse(m.camera_allowed('text.d1_tiles', 'camera.garden'))
            # So are the players the music step tries next (app 0.4.54).
            m.savers.set('d1', {**CHOICE, 'more': ['media_player.apple_tv']})
            self.assertIn('media_player.apple_tv', m.watched_entities())
            self.assertTrue(m.camera_allowed('text.d1_tiles', 'media_player.apple_tv'))
            await m.sync_saver('text.d1_tiles', screen)
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual([(s[0]['k'], s[1], s[2]) for s in sent], [('media', 'S1', 'R1')])
            ha.states[PLAYER] = {**PLAYING, 'state': 'paused'}
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(sent[-1][0], {'op': 'saver', 'k': 'camera', 'e': CAMERA, 'n': 'Front door'})
            sender.session = 'S2'
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual((len(sent), sent[-1][1]), (3, 'S2'), 'a new session hears it again')
            # A screen whose screensaver has keys (firmware 0.33.0+) hears the player's state and what it can do.
            m.savers.set('d1', CHOICE)
            ha.states[PLAYER] = PLAYING
            sender.features = {screen_saver.FEATURE, screen_saver.KEYS_FEATURE}
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual((sent[-1][0]['k'], sent[-1][0]['s'], sent[-1][0]['f']), ('media', 'playing', 0))
            # The clock's entities (firmware 0.50.0+) go to a screen that takes the row, as the top bar sends them, and
            # follow their entity.
            ha.states['light.hall'] = {'state': 'on', 'attributes': {'friendly_name': 'Hall'}}
            m.savers.set('d1', {**CHOICE, 'off': ['media', 'camera'], 'weather': '',
                                'items': [{'entity': 'light.hall', 'icon': 'none'}]})
            self.assertIn('light.hall', m.watched_entities())
            await m.sync_saver('text.d1_tiles', screen)
            self.assertNotIn('wi', sent[-1][0], 'a screen without the row hears the clock alone')
            sender.features = {screen_saver.FEATURE, screen_saver.ITEMS_FEATURE}
            sender.session = 'S3'
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(sent[-1][0]['wi'], [{'k': 'text', 't': 'On'}])
            count = len(sent)
            # A screen with a session but no layout yet (one that waits for its grid to be adapted) hears nothing: it
            # would refuse a message without a revision, and that refusal would hide why it waits.
            sender.session, sender.confirmed = 'S4', None
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(len(sent), count)
            sender.confirmed = 'R4'
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(len(sent), count + 1)
            count = len(sent)
            # A screen whose hello does not list it hears nothing.
            sender.features = set()
            m.savers.set('d1', {})
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(len(sent), count)

    async def test_a_cover_that_does_not_come_gives_the_glass_to_the_next_step(self):
        """GitHub #229: the cover cannot be fetched, the screen hears there is none and then the next step; a word whose
        answer timed out is sent again, also when it equals the word before it."""
        with tempfile.TemporaryDirectory() as tmp:
            ha = self.ha('0.54.0')
            m = Manager(with_screen_grid(ha), Path(tmp) / 'screens.json')
            seed_layout(m, 'text.d1_tiles', validate_layout({'title': 'Hall', 'tiles': [{'entity': 'light.hall', 'name': 'Hall'}]}))
            sent, refuse = [], []

            class Sender:
                protocol, session, confirmed, features = 2, 'S1', 'R1', {screen_saver.FEATURE}

                async def auxiliary(self, message, *, session, revision):
                    if refuse:
                        refuse.pop()
                        raise TimeoutError
                    sent.append(dict(message))
                    return True
            m.page_senders['text.d1_tiles'] = Sender()
            screen = m.screen('text.d1_tiles')
            m.savers.set('d1', {**CHOICE, 'camera': ''})
            clock = [100.0]
            fetched = []

            async def failing(entity):
                fetched.append(entity)
                raise RuntimeError('404')
            pictures = {PLAYER: '/api/media_player_proxy/x?cache=1'}
            m.snapshots.fetch_cover, m.snapshots.picture, m.snapshots.clock = failing, lambda e: pictures.get(e, ''), lambda: clock[0]
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(sent[-1]['k'], 'media', 'nothing is known of the cover yet: the player counts')
            # The screen asks for the picture; the cover fails, so it hears there is none, and the next pass the clock.
            answers = []

            async def send_auxiliary(inbox, message, action, request):
                answers.append(message)
            m.send_auxiliary = send_auxiliary
            m.transport = lambda inbox, screen: 'esphome.d1_tiles'

            async def base_url(request, *args, **kwargs):
                return 'http://addon:8098'
            original = lan_address.base_url
            lan_address.base_url = base_url
            try:
                ha.changed.clear()
                ha.request = None
                screen['online'] = True
                await m.answer_camera({'inbox': 'text.d1_tiles', 'saver': 'media', 'entity': PLAYER})
            finally:
                lan_address.base_url = original
            self.assertEqual(answers[-1]['u'], '')
            self.assertTrue(ha.changed.is_set(), 'a pass right away')
            self.assertTrue(m.snapshots.cover_broken(PLAYER))
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(sent[-1]['k'], 'clock')
            # The app tries the cover again by itself, not before COVER_RETRY_SECONDS.
            count = len(fetched)
            await m.sync_saver('text.d1_tiles', screen)
            await asyncio.sleep(0)
            self.assertEqual(len(fetched), count)
            clock[0] += picture_sources.COVER_RETRY_SECONDS

            async def working(entity):
                fetched.append(entity)
                return b'cover'
            m.snapshots.fetch_cover = working
            self.assertTrue(m.snapshots.cover_broken(PLAYER), 'still on its way')
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            self.assertFalse(m.snapshots.cover_broken(PLAYER), 'it came')
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(sent[-1]['k'], 'media')
            # A new track is another picture, which counts at once even after a failure.
            m.snapshots.fetch_cover = failing
            pictures[PLAYER] = '/api/media_player_proxy/x?cache=2'
            await m.snapshots.fetch_cover_one(PLAYER, m.snapshots.watch(PLAYER), pictures[PLAYER])
            self.assertTrue(m.snapshots.cover_broken(PLAYER))
            pictures[PLAYER] = '/api/media_player_proxy/x?cache=3'
            self.assertFalse(m.snapshots.cover_broken(PLAYER))
            # The word whose answer timed out: clock, then media (timed out, yet it may have reached the screen), then
            # clock again, which goes out although it equals the last word delivered.
            ha.states[PLAYER] = {**PLAYING, 'state': 'idle'}
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(sent[-1]['k'], 'clock')
            ha.states[PLAYER] = PLAYING
            refuse.append(True)
            count = len(sent)
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual(len(sent), count)
            ha.states[PLAYER] = {**PLAYING, 'state': 'idle'}
            await m.sync_saver('text.d1_tiles', screen)
            self.assertEqual((len(sent), sent[-1]['k']), (count + 1, 'clock'))

    async def test_the_editor_sees_the_choice_and_what_the_screen_can(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = Manager(with_screen_grid(self.ha('0.28.0')), Path(tmp) / 'screens.json')
            screen = m.screen('text.d1_tiles')
            self.assertLess(m.firmware_version('text.d1_tiles', screen), SCREENSAVER_MIN_FIRMWARE)
            m.savers.set('d1', CHOICE)
            self.assertEqual(m.saver_entities('text.d1_tiles'), {PLAYER, CAMERA})
            self.assertEqual(m.saver_message(screen)['k'], 'media')

    async def test_a_face_starts_without_its_minute_hand_on_a_screen_of_e_paper(self):
        """The app knows the glass (core.is_paper): a choice that says nothing of the minute hand goes out with one to a
        glass that is lit and without one to e-paper, and what the editor set goes out as it is."""
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            m = Manager(with_screen_grid(self.ha()), Path(tmp) / 'screens.json')
            screen = m.screen('text.d1_tiles')
            m.page_senders[screen['id']] = SimpleNamespace(features=(screen_saver.FACES_FEATURE,))
            m.savers.set('d1', {'show': True, 'face': 'classic', 'off': ['media', 'photos', 'camera']})
            paper = {**screen, 'inks': 2}
            self.assertEqual((m.saver_message(screen)['cf']['m'], m.saver_message(paper)['cf']['m']), (1, 0))
            m.savers.set('d1', {**m.savers.get('d1'), 'minute_hand': True})
            self.assertEqual((m.saver_message(screen)['cf']['m'], m.saver_message(paper)['cf']['m']), (1, 1))
            m.savers.set('d1', {**m.savers.get('d1'), 'minute_hand': False})
            self.assertEqual((m.saver_message(screen)['cf']['m'], m.saver_message(paper)['cf']['m']), (0, 0))


if __name__ == '__main__':
    unittest.main()
