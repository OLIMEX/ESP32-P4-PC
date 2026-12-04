"""Live values on the mockup, Identify, the test alert and the changelog for the Update badge (app 0.2.73).

The editor asks /api/states for the tiles it shows and draws Home Assistant's values on the mockup; Identify and
Try it call a screen's own show_alert action, with the same field rules as an alert event; the full inventory
carries the CHANGELOG sections so the badge can say what a screen gets.
"""
import contextlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import changelog  # noqa: E402

HAS_AIOHTTP = importlib.util.find_spec('aiohttp') is not None

SAMPLE = '''## 0.2.74 (firmware 0.2.62)

A new editor.

- **One workspace.** Sidebar, pages, [library](docs/X.md) with `code`.
- Second line.

## 0.2.71 (firmware 0.2.60)

- **Slider stays.** Text.
'''


class Changelog(unittest.TestCase):
    def test_sections_carry_plain_bullet_lines(self):
        sections = changelog.parse(SAMPLE)
        self.assertEqual([(s['app'], s['firmware']) for s in sections], [('0.2.74', '0.2.62'), ('0.2.71', '0.2.60')])
        self.assertEqual(sections[0]['lines'], ['One workspace. Sidebar, pages, library with code.', 'Second line.'])
        self.assertEqual(changelog.parse(SAMPLE, limit=1)[0]['app'], '0.2.74')
        self.assertEqual(sections[0]['boards'], [])

    def test_a_firmware_for_some_boards_names_them(self):
        """A fix for one board alone (app 0.3.21): `(firmware x for <board>, <board>)` with the keys of boards.yaml."""
        text = '## 0.3.21 (firmware 0.3.11 for waveshare4b, cyd)\n\n- Fix.\n\n## 0.3.20 (firmware 0.3.10 for waveshare4b)\n\n- Fix.\n'
        sections = changelog.parse(text)
        self.assertEqual([(s['firmware'], s['boards']) for s in sections],
                         [('0.3.11', ['waveshare4b', 'cyd']), ('0.3.10', ['waveshare4b'])])

    def test_italics_go_and_lone_asterisks_and_code_stay(self):
        # What's new showed "*Full page*" (app 0.2.78).
        self.assertEqual(changelog.plain('A size can be *Full page*: (*26.0 °C*, *Off*).'), 'A size can be Full page: (26.0 °C, Off).')
        self.assertEqual(changelog.plain('5 * 3 * 2, a*b*c, snake_case_name, camera.* or image.*'), '5 * 3 * 2, a*b*c, snake_case_name, camera.* or image.*')
        self.assertEqual(changelog.plain('**Bold** with `code *x*` and [a *link*](docs/X.md)'), 'Bold with code *x* and a link')

    def test_other_headings_star_bullets_and_wrapped_lines(self):
        text = '''# Changelog

## 0.2.80 (firmware 0.2.66)

Intro, not a bullet.

- **First.** It goes on
  on an indented line
and on a line right under it.
* A star bullet.
- Third.

  A second paragraph of the third one.

A paragraph after the list, not a bullet.

### Details

- Under a smaller heading, still this release.

## Unreleased

- Not in any release.

## 0.2.79 (firmware 0.2.65)

- Older.
'''
        sections = changelog.parse(text)
        self.assertEqual([s['app'] for s in sections], ['0.2.80', '0.2.79'])
        self.assertEqual(sections[0]['lines'], ['First. It goes on on an indented line and on a line right under it.', 'A star bullet.',
                                                'Third. A second paragraph of the third one.', 'Under a smaller heading, still this release.'])
        self.assertEqual(sections[1]['lines'], ['Older.'], 'a bullet under an unknown heading belongs to no release')

    def test_a_changelog_that_cant_be_read_leaves_the_notes_empty(self):
        # Updater() reads it when the app starts; a broken file must never stop the app (app 0.2.78).
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'CHANGELOG.md'
            folder.mkdir()
            latin = Path(tmp) / 'latin.md'
            latin.write_bytes('## 0.2.80 (firmware 0.2.66)\n\n- caf\xe9\n'.encode('latin-1'))
            for path in (folder, latin, Path(tmp) / 'missing.md'):
                with self.assertLogs('screen_manager', 'WARNING') if path.exists() else contextlib.nullcontext():
                    self.assertEqual(changelog.load(path), [], path)

    def test_the_real_changelog_is_found_and_shipped(self):
        sections = changelog.load()
        self.assertTrue(sections and sections[0]['lines'], 'CHANGELOG.md one folder up from the app')
        self.assertIn('COPY CHANGELOG.md /app/CHANGELOG.md', (ROOT / 'screen_manager/Dockerfile').read_text())


@unittest.skipUnless(HAS_AIOHTTP, 'Run using .venv-portal/bin/python for server tests')
class Endpoints(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import test_scaling
        from aiohttp.test_utils import TestClient, TestServer
        from server import Manager, create_app
        self.ha = test_scaling.fake_ha(firmware='0.2.60', node='office-1')
        self.ha.calls = []
        async def call(action, data):
            self.ha.calls.append((action, data))
        self.ha.call = call
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = Manager(self.ha, Path(self.tmp.name) / 'screens.json')
        self.client = TestClient(TestServer(create_app(self.manager, True)))
        await self.client.start_server()
        inventory = await (await self.client.get('/api/inventory')).json()
        self.csrf = inventory['csrf']
        self.screen = inventory['screens'][0]
        self.headers = {'X-Screen-CSRF': self.csrf}

    async def asyncTearDown(self):
        await self.client.close()
        self.tmp.cleanup()

    async def test_a_plugins_picture_comes_from_the_app_and_is_kept_a_day(self):
        # The editor's img-src is 'self': a plugin's store.png goes through the app (plugins.store_image).
        import io
        from PIL import Image
        picture = io.BytesIO()
        Image.new('RGB', (1280, 720), (10, 20, 30)).save(picture, 'PNG')
        sha = 'c' * 40
        manifest = {'id': 'clock', 'version': '1.0.0', 'api': '0.7', 'icon': 'clock-outline', 'maintainer': 'someone',
                    'license': 'MIT', 'topics': ['time']}
        self.manager.plugins._take_index({'format': 1, 'plugins': [{
            'repo': 'https://github.com/someone/tessera-clock', 'path': '.', 'label': 'community', 'image': 'store.png',
            'release': {'version': '1.0.0', 'sha': sha, 'date': '2026-10-12'}, 'manifest': manifest,
            'translations': {'en': {'app': {'name': 'Clock', 'summary': 'x'}, 'screen': {}}}}]})
        kept = self.manager.plugins.data / 'images' / f'clock-{sha}.png'
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(picture.getvalue())
        response = await self.client.get('/api/plugins/clock/image?v=' + sha)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers['Content-Type'], 'image/png')
        self.assertEqual(response.headers['Cache-Control'], 'private, max-age=86400')
        self.assertEqual(await response.read(), picture.getvalue())
        self.assertEqual((await self.client.get('/api/plugins/nothing/image')).status, 404)
        # A picture of its README (GitHub #450): kept under the commit and served by the app, a day in the browser.
        kept = self.manager.plugins.data / 'images' / 'readme' / f'clock-{sha}'
        kept.mkdir(parents=True)
        import hashlib
        (kept / (hashlib.sha256(b'docs/gold.png').hexdigest()[:32] + '.png')).write_bytes(picture.getvalue())
        response = await self.client.get(f'/api/plugins/clock/readme/docs/gold.png?v={sha}')
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers['Content-Type'], 'image/png')
        self.assertEqual(response.headers['Cache-Control'], 'private, max-age=86400')
        self.assertEqual(await response.read(), picture.getvalue())
        self.assertEqual((await self.client.get('/api/plugins/clock/readme/docs/gold.png')).headers['Cache-Control'],
                         'no-store', 'not asked for under a commit')
        self.assertEqual((await self.client.get('/api/plugins/clock/readme/..%2Fsecrets.png')).status, 404)
        self.assertEqual((await self.client.get('/api/plugins/clock/readme/logo.svg')).status, 404)

    async def test_display_precision_is_home_assistants_own_setting(self):
        # Home Assistant's entity settings (entity-registry-settings-editor.ts): read and set in its registry.
        import server
        self.ha.registry = [{'entity_id': 'sensor.t', 'options': {'sensor': {'suggested_display_precision': 2}}}]
        self.ha.states['sensor.t'] = {'state': '21.456', 'attributes': {'unit_of_measurement': '°C'}}
        sent = []
        async def request(kind, **data):
            sent.append((kind, data))
            return {'entity_entry': {'entity_id': 'sensor.t', 'options': {'sensor': {'suggested_display_precision': 2,
                                                                                     'display_precision': data['options']['display_precision']}}}}
        self.ha.request = request
        self.ha.display_precision = server.HomeAssistant.display_precision.__get__(self.ha)
        self.ha.set_display_precision = server.HomeAssistant.set_display_precision.__get__(self.ha)
        answer = await (await self.client.get('/api/display-precision', params={'entity': 'sensor.t'})).json()
        self.assertEqual(answer, {'own': None, 'suggested': 2, 'editable': True, 'state': '21.456'})
        response = await self.client.put('/api/display-precision', json={'entity': 'sensor.t', 'precision': 1}, headers=self.headers)
        self.assertEqual((await response.json())['own'], 1)
        self.assertEqual(sent, [('config/entity_registry/update', {'entity_id': 'sensor.t', 'options_domain': 'sensor',
                                                                  'options': {'suggested_display_precision': 2, 'display_precision': 1}})])
        # A wrong value or a sensor Home Assistant keeps no settings for: the editor's own error, as JSON.
        for body in ({'entity': 'sensor.t', 'precision': 7}, {'entity': 'sensor.none', 'precision': 1}, {'entity': 'light.a', 'precision': 1}):
            response = await self.client.put('/api/display-precision', json=body, headers=self.headers)
            self.assertEqual(response.status, 400, body)
            self.assertIn('error', await response.json())
        # Without the editor's token nothing changes.
        self.assertEqual((await self.client.put('/api/display-precision', json={'entity': 'sensor.t', 'precision': 0})).status, 403)

    async def test_media_preview_hides_source_urls_and_preserves_image_proportions(self):
        import io
        from PIL import Image
        from unittest.mock import AsyncMock
        attributes = {'media_title': 'A track', 'media_artist': 'An artist',
                      'entity_picture': '/api/media/artwork?token=private', 'access_token': 'private'}
        self.ha.states['media_player.test'] = {'state': 'playing', 'attributes': attributes}
        response = await self.client.get('/api/states?entity=media_player.test')
        result = await response.json()
        self.assertEqual(response.status, 200)
        self.assertNotIn('private', str(result))
        self.assertEqual(result['states']['media_player.test']['a']['media_title'], 'A track')
        self.assertEqual(len(result['states']['media_player.test']['a']['artwork_mark']), 10)
        source = io.BytesIO()
        Image.new('RGB', (1200, 600), (80, 130, 210)).save(source, 'JPEG')
        self.manager.snapshots.picture = lambda entity: attributes['entity_picture']
        self.manager.snapshots.fetch_cover = AsyncMock(return_value=source.getvalue())
        response = await self.client.get('/api/media-art?entity=media_player.test')
        self.assertEqual(response.status, 200)
        tag = response.headers['ETag']
        with Image.open(io.BytesIO(await response.read())) as image:
            self.assertEqual(image.size, (512, 256))
        response = await self.client.get('/api/media-art?entity=media_player.test', headers={'If-None-Match': tag})
        self.assertEqual(response.status, 304)
        self.assertEqual((await self.client.get('/api/media-art?entity=light.a')).status, 404)
        self.assertEqual((await self.client.get('/api/media-art?entity=media_player.unknown')).status, 404)
        # A camera that fills a taller tile on the mockup (app 0.3.8): prepared pixels too, never a camera URL.
        self.ha.states['camera.garden'] = {'state': 'idle', 'attributes': {'access_token': 'private', 'entity_picture': '/api/camera_proxy/camera.garden?token=private'}}
        self.manager.snapshots.fetch = AsyncMock(return_value=source.getvalue())
        response = await self.client.get('/api/camera-preview?entity=camera.garden')
        self.assertEqual(response.status, 200)
        with Image.open(io.BytesIO(await response.read())) as image:
            self.assertEqual(image.size, (512, 256))
        self.assertEqual((await self.client.get('/api/camera-preview?entity=media_player.test')).status, 404)
        self.assertEqual((await self.client.get('/api/camera-preview?entity=camera.unknown')).status, 404)

    async def test_firmware_preview_stream_follows_only_its_entities_and_cleans_up(self):
        import asyncio
        from preview_events import MOST_ENTITIES, Changes
        self.ha.state_events = Changes()
        response = await self.client.get('/api/firmware-preview/events?entity=media_player.test&entity=sensor.t')
        self.assertEqual(response.status, 200)
        self.assertIn('text/event-stream', response.headers['Content-Type'])
        async def event():
            return await asyncio.wait_for(response.content.readuntil(b'\n\n'), 1)
        self.assertEqual(await event(), b'data: {}\n\n', 'initial and reconnect invalidation, no raw HA data')
        pending = asyncio.create_task(event())
        self.ha.state_events.notify('light.other')
        await asyncio.sleep(.02)
        self.assertFalse(pending.done(), 'unrelated entities must not rebuild the preview')
        self.ha.state_events.notify('media_player.test')
        self.assertEqual(await pending, b'data: {}\n\n')
        self.ha.state_events.notify('sensor.t')
        self.assertEqual(await event(), b'data: {}\n\n', 'top-bar entities also wake the preview')
        self.ha.state_events.notify()
        self.assertEqual(await event(), b'data: {}\n\n', 'HA reconnect refreshes every subscriber')
        response.close()
        for _ in range(30):
            self.ha.state_events.notify()
            await asyncio.sleep(.01)
            if not self.ha.state_events.listeners: break
        self.assertFalse(self.ha.state_events.listeners)
        self.assertEqual(self.ha.calls, [])
        for query in ('', '?entity=bad', '?' + '&'.join(['entity=light.a'] * (MOST_ENTITIES + 1))):
            self.assertEqual((await self.client.get('/api/firmware-preview/events' + query)).status, 400)

    async def test_ha_changes_wake_unsaved_previews_outside_physical_screen_filter(self):
        import asyncio
        from types import SimpleNamespace
        from aiohttp import WSMsgType
        from server import HomeAssistant
        ha = HomeAssistant(None, 'http://ha/api', 'unused')
        ha.relevant = {'light.physical'}
        wake = asyncio.Event()
        ha.state_events.listeners[wake] = frozenset({'media_player.test'})
        class Events:
            def __init__(self, state): self.state = state
            async def __aiter__(self):
                yield SimpleNamespace(type=WSMsgType.TEXT, json=lambda: {
                    'type': 'event', 'event': {'event_type': 'state_changed',
                    'data': {'entity_id': 'media_player.test', 'new_state': self.state}}})
        for state in ({'state': 'playing', 'attributes': {'media_title': 'Next track'}}, None):
            wake.clear()
            ha.ws = Events(state)
            with self.assertRaises(ConnectionError): await ha.read()
            self.assertTrue(wake.is_set())
            self.assertEqual(ha.states.get('media_player.test'), state)
            self.assertFalse(ha.changed.is_set(), 'physical-screen filtering stays unchanged')

    async def test_firmware_image_transport_uses_device_cover_bytes(self):
        import io
        from PIL import Image
        from unittest.mock import AsyncMock
        self.ha.states['media_player.test'] = {'state': 'playing', 'attributes': {'entity_picture': '/private?token=secret'}}
        self.manager.snapshots.picture = lambda entity: '/private?token=secret'
        source = io.BytesIO()
        Image.new('RGB', (160, 80), (220, 30, 70)).save(source, 'PNG')
        self.manager.snapshots.fetch_cover = AsyncMock(return_value=source.getvalue())
        command = {'service': 'esphome.screen_camera', 'event': True, 'data': {
            'entity': 'media_player.test', 'size': '120', 'bg': '123456',
            'session': '1111111111111111', 'rev': '2222222222222222', 'view': '3'}}
        body = {'request': command, 'shape': {'width': 720, 'height': 720}}
        self.assertEqual((await self.client.post('/api/firmware-preview/image', json=body)).status, 403)
        response = await self.client.post('/api/firmware-preview/image', json=body, headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        packet = await response.json()
        self.assertEqual((packet['op'], packet['t'], packet['view']), ('camera', 'cover', 3))
        self.assertEqual(packet['session'], command['data']['session'])
        self.assertNotIn('secret', str(packet))
        self.assertNotIn('/private', str(packet))
        token = packet['u'].rsplit('/', 1)[1]
        pixels = await self.client.get('/api/firmware-preview/images/' + token)
        self.assertEqual(pixels.status, 200)
        # What a screen's card gets for the same question, painted by the same service.
        import picture_legacy
        import preview_images
        screen = preview_images.screen_of(body['shape'])
        question = picture_legacy.read(command['data'], screen).question
        expected = await self.manager.pictures.picture(preview_images.INBOX, screen, question)
        raw = await pixels.read()
        self.assertEqual(raw, expected.body, 'the preview transports the device bytes without a second image renderer')
        with Image.open(io.BytesIO(raw)) as image:
            self.assertEqual(image.size, (120, 120))
            self.assertEqual(image.getpixel((0, 0)), (0x12, 0x34, 0x56))
        self.assertEqual(self.ha.calls, [])
        self.assertFalse(self.manager.layouts)
        for change in [{'size': '10000'}, {'entity': 'light.a'},
                       {'url': 'http://example.com'}, {'view': '-1'}, {'session': 'bad'}, {'bg': 'white'}]:
            invalid = {**body, 'request': {**command, 'data': {**command['data'], **change}}}
            response = await self.client.post('/api/firmware-preview/image', json=invalid, headers=self.headers)
            self.assertEqual(response.status, 400, await response.text())
        # A player Home Assistant does not have is refused as a screen's would be: an answer without a link.
        unknown = {**body, 'request': {**command, 'data': {**command['data'], 'entity': 'media_player.unknown'}}}
        response = await self.client.post('/api/firmware-preview/image', json=unknown, headers=self.headers)
        self.assertEqual((response.status, (await response.json())['u']), (200, ''))
        self.assertEqual((await self.client.get('/api/firmware-preview/images/abcdefghijklmnop.bmp')).status, 404)

    async def test_the_preview_of_a_glass_of_ink_gets_its_pictures_in_ink(self):
        # The preview of a board of e-paper (docs/PAPER.md, FirmwarePreview's inks) asks with the board's inks, and the
        # app paints its pictures as it paints them for such a screen (picture_paint.inked): black and white only.
        import io
        from PIL import Image
        from unittest.mock import AsyncMock
        import core
        import preview_images
        self.ha.states['media_player.test'] = {'state': 'playing', 'attributes': {'entity_picture': '/cover'}}
        self.manager.snapshots.picture = lambda entity: '/cover'
        source = io.BytesIO()
        Image.new('RGB', (160, 80), (220, 30, 70)).save(source, 'PNG')
        self.manager.snapshots.fetch_cover = AsyncMock(return_value=source.getvalue())
        command = {'service': 'esphome.screen_camera', 'event': True, 'data': {
            'entity': 'media_player.test', 'size': '120', 'bg': '123456',
            'session': '1111111111111111', 'rev': '3333333333333333', 'view': '3'}}
        self.assertEqual(core.inks_of(preview_images.screen_of({'width': 800, 'height': 480, 'inks': 2})), 2)
        self.assertEqual(core.inks_of(preview_images.screen_of({'width': 800, 'height': 480})), 0)
        self.assertEqual(core.inks_of(preview_images.screen_of({'width': 800, 'height': 480, 'inks': 7})), 0)
        self.assertEqual(core.inks_of(preview_images.screen_of({'width': 800, 'height': 480, 'inks': 4})), 4)
        # Two inks: black and white. Four: the panel's four greys (picture_paint.INKS), the cover's red among them.
        for inks, allowed in ((2, {0, 255}), (4, {0, 64, 128, 255})):
            body = {'request': command, 'shape': {'width': 800, 'height': 480, 'inks': inks}}
            response = await self.client.post('/api/firmware-preview/image', json=body, headers=self.headers)
            self.assertEqual(response.status, 200, await response.text())
            token = (await response.json())['u'].rsplit('/', 1)[1]
            pixels = await self.client.get('/api/firmware-preview/images/' + token)
            self.assertEqual(pixels.status, 200)
            with Image.open(io.BytesIO(await pixels.read())) as image:
                greys = {sum(pixel) // 3 for pixel in image.convert('RGB').getdata()}
            self.assertLessEqual(greys, allowed, f'a picture for a glass of {inks} inks is in its greys alone')
            if inks == 4:
                self.assertTrue(greys & {64, 128}, f'a picture for a glass of four inks keeps a grey between ({greys})')

    async def test_firmware_cover_strip_uses_the_shared_atlas_and_missing_art_placeholder(self):
        import io
        import json
        from PIL import Image
        from unittest.mock import AsyncMock
        self.ha.states['media_player.test'] = {'state': 'playing', 'attributes': {}}
        self.manager.snapshots.picture = lambda entity: '/private'
        source = io.BytesIO()
        Image.new('RGB', (160, 80), (50, 120, 200)).save(source, 'PNG')
        self.manager.snapshots.fetch_cover = AsyncMock(return_value=source.getvalue())
        # Firmware 0.16.0+ names each square's tile by index (`idx`); the preview takes the request with it. The tiles
        # are the page the preview compiled last (Manager.preview_tiles, set by /api/firmware-preview), as a screen's
        # are its layout: a tile that is not a pictured tile there gets no picture.
        fields = {'tiles': 'media_player.test', 'idx': '0', 'size': '64', 'bg': '123456', 'session': '1111111111111111',
                  'rev': '2222222222222222', 'view': '4', 'atlas': json.dumps([[0, 0, 120, 80, 8, 0]])}
        body = {'request': {'service': 'esphome.screen_camera', 'event': True, 'data': fields},
                'shape': {'width': 720, 'height': 720}}
        response = await self.client.post('/api/firmware-preview/image', json=body, headers=self.headers)
        self.assertEqual((response.status, (await response.json())['u']), (200, ''))
        self.manager.preview_tiles = [{'entity': 'media_player.test', 'name': '', 'options': {'display': 'cover', 'size': 'wide'}}]
        response = await self.client.post('/api/firmware-preview/image', json=body, headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        packet = await response.json()
        self.assertEqual((packet['t'], packet['e']), ('live', 'media_player.test'))
        pixels = await self.client.get('/api/firmware-preview/images/' + packet['u'].rsplit('/', 1)[1])
        with Image.open(io.BytesIO(await pixels.read())) as image:
            self.assertEqual(image.size, (120, 80))
        self.manager.snapshots.picture = lambda entity: ''
        body['request']['data'] = {'entity': 'media_player.test', 'size': '120', 'bg': '123456',
                                  'session': '1111111111111111', 'rev': '2222222222222222', 'view': '5'}
        response = await self.client.post('/api/firmware-preview/image', json=body, headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        self.assertEqual((await response.json())['u'], '')

    async def test_each_preview_on_a_page_has_its_own_layout(self):
        # The overview shows a mockup of every screen: each compiled its own layout, and its questions name its revision
        # (`rev`). A tile is checked against the layout of that revision, not the one compiled last.
        import io
        import json
        from PIL import Image
        from unittest.mock import AsyncMock
        self.ha.states['media_player.test'] = {'state': 'playing', 'attributes': {}}
        self.ha.states['light.hall'] = {'state': 'on', 'attributes': {}}
        self.manager.snapshots.picture = lambda entity: '/private'
        source = io.BytesIO()
        Image.new('RGB', (160, 80), (50, 120, 200)).save(source, 'PNG')
        self.manager.snapshots.fetch_cover = AsyncMock(return_value=source.getvalue())
        cover = [{'entity': 'media_player.test', 'name': '', 'options': {'display': 'cover', 'size': 'wide'}}]
        lamp = [{'entity': 'light.hall', 'name': '', 'options': {}}]
        self.manager.preview_layouts['aaaaaaaaaaaaaaaa'] = cover
        self.manager.preview_layouts['bbbbbbbbbbbbbbbb'] = lamp
        self.manager.preview_tiles = lamp  # the one compiled last

        async def ask(rev):
            fields = {'tiles': 'media_player.test', 'idx': '0', 'size': '64', 'bg': '123456', 'session': '1111111111111111',
                      'rev': rev, 'view': '4', 'atlas': json.dumps([[0, 0, 120, 80, 8, 0]])}
            body = {'request': {'service': 'esphome.screen_camera', 'event': True, 'data': fields},
                    'shape': {'width': 720, 'height': 720}}
            response = await self.client.post('/api/firmware-preview/image', json=body, headers=self.headers)
            self.assertEqual(response.status, 200, await response.text())
            return (await response.json())['u']
        self.assertTrue(await ask('aaaaaaaaaaaaaaaa'), 'the cover of the mockup whose layout has it')
        self.assertEqual(await ask('bbbbbbbbbbbbbbbb'), '', 'a lamp is no pictured tile')
        self.assertEqual(await ask('cccccccccccccccc'), '', 'an unknown revision: the layout compiled last')

    async def test_states_give_the_value_word_and_attributes_per_entity(self):
        response = await self.client.get('/api/states?entity=light.a&entity=sensor.t&entity=light.nope&entity=screen.clock')
        states = (await response.json())['states']
        self.assertEqual(set(states), {'light.a', 'sensor.t'}, 'unknown entities and built-ins are left out')
        self.assertEqual(states['light.a']['state'], 'on')
        self.assertEqual(states['sensor.t']['state'], '21.5')
        self.assertEqual(states['sensor.t']['a']['unit_of_measurement'], '°C')
        self.assertIn('word', states['light.a'])
        # A sensor's state class tells a counter from a value that goes up and down: what a new tile starts as
        # (web/src/model/sensor-look.ts). The editor gets it; a screen never does (core.ATTRS).
        self.manager.ha.states['sensor.energy'] = {'state': '120.5', 'attributes': {'unit_of_measurement': 'kWh', 'state_class': 'total_increasing'}}
        response = await self.client.get('/api/states?entity=sensor.energy')
        self.assertEqual((await response.json())['states']['sensor.energy']['a']['state_class'], 'total_increasing')
        # A duration's word is how the screens write it, in hours and minutes (durations.py, wishlist 107).
        self.manager.ha.states['sensor.left'] = {'state': '0.2', 'attributes': {'device_class': 'duration', 'unit_of_measurement': 'h'}}
        response = await self.client.get('/api/states?entity=sensor.left')
        self.assertEqual((await response.json())['states']['sensor.left']['word'], '12m')
        # A tile's second line set to a value of the entity shows on the mockup as the screen gets it (ha_catalogue).
        self.manager.ha.states['climate.hall'] = {'state': 'heat', 'attributes': {'current_humidity': 61.60000000000001,
                                                                                    'access_token': 'private'}}
        self.manager.ha.state_words = {**(getattr(self.manager.ha, 'state_words', None) or {}),
                                       'component.climate.entity_component._.state_attributes.current_humidity.name': 'Humidity'}
        response = await self.client.get('/api/states?entity=climate.hall')
        self.assertEqual((await response.json())['states']['climate.hall']['sub'], {'current_humidity': '61.6%'})

    async def test_firmware_preview_uses_device_packets_without_saving_or_actions(self):
        from core import Grid
        from page_layout import compile_tiles, bar_items
        import page_delivery
        legacy = {'title': 'Preview', 'pages': 2, 'tiles': [
            {'entity': 'light.a', 'name': 'Desk', 'slot': 0, 'options': {'background': 'green'}},
            {'entity': 'sensor.t', 'name': 'Temperature', 'slot': 6}]}
        before = dict(self.manager.layouts)
        imported = await self.client.post('/api/firmware-preview/import', json={
            'document': legacy, 'sourceGrid': {'columns': 2, 'rows': 3}}, headers=self.headers)
        self.assertEqual(imported.status, 200, await imported.text())
        record = await imported.json()
        data = {'shape': {'width': 720, 'height': 720, 'columns': 2, 'rows': 3}, 'layout': record['layout']}
        response = await self.client.post('/api/firmware-preview', json=data, headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        bundle = await response.json()
        values = [await self.manager.tile_message(i, tile, lamps=True)
                  for i, tile in enumerate(compile_tiles(record['layout'], Grid(2, 3)))]
        bars = [self.manager.header_message({'header': {'items': bar_items(page)}})['items']
                for page in record['layout']['pages']]
        region = self.manager.page_region()
        begin, tiles, pages, states = page_delivery.prepare('', record, region, values, bars)
        self.assertEqual(bundle['revision'], page_delivery.configuration(record, region))
        self.assertEqual(bundle['configuration'], [begin, *pages, *tiles, {'op': 'commit'}])
        self.assertEqual(bundle['values'], [*states, *[page_delivery.page_message(page, i, bar, initial=False)
            for i, (page, bar) in enumerate(zip(record['layout']['pages'], bars))]])
        self.assertEqual(len(pages), 2)
        self.assertEqual([tile['slot'] for tile in tiles], [0, 6])
        self.assertEqual(self.manager.layouts, before)
        self.assertEqual(self.ha.calls, [])
        data['shape']['columns'] = 0
        response = await self.client.post('/api/firmware-preview', json=data, headers=self.headers)
        self.assertEqual(response.status, 400)

    async def test_the_preview_gets_a_vacuums_card_block(self):
        # The preview is built with the vacuum card's module (modules.py `preview`), so a vacuum's tile there gets the
        # block a screen whose hello says vacuum_card gets (its map, its rooms): its larger tile draws its face, not a
        # headline (docs/VACUUM.md). A screen that said no such hello still gets none.
        self.ha.states['vacuum.robot'] = {'state': 'docked', 'attributes': {'friendly_name': 'Robot', 'supported_features': 16384}}
        card = {'map': {'e': 'image.robot_home', 'm': '1'}, 'rooms': [['kitchen', 'Kitchen', 'F0B7C', 0]]}
        self.manager.vacuum_block = lambda entity, device=None: card if entity == 'vacuum.robot' else None
        legacy = {'title': 'Robot', 'tiles': [{'entity': 'vacuum.robot', 'name': 'Robot', 'slot': 0,
                                               'options': {'size': 'square', 'controls': 'rooms'}}]}
        imported = await self.client.post('/api/firmware-preview/import', json={
            'document': legacy, 'sourceGrid': {'columns': 2, 'rows': 3}}, headers=self.headers)
        self.assertEqual(imported.status, 200, await imported.text())
        data = {'shape': {'width': 720, 'height': 720, 'columns': 2, 'rows': 3}, 'layout': (await imported.json())['layout']}
        response = await self.client.post('/api/firmware-preview', json=data, headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        sent = [v for v in (await response.json())['values'] if v.get('entity') == 'vacuum.robot']
        self.assertEqual([v['x']['vc'] for v in sent], [card])
        plain = await self.manager.tile_message(0, {'entity': 'vacuum.robot', 'name': 'Robot', 'slot': 0, 'options': {}})
        self.assertNotIn('vc', plain.get('x') or {})

    async def test_firmware_preview_takes_what_the_largest_board_takes(self):
        """A screen with more than the eight pages every screen once had gets its preview (core.PREVIEW_CEILINGS, the
        ceilings the WASM is built with): nine pages come through, one past the largest board does not."""
        from core import PREVIEW_CEILINGS
        imported = await self.client.post('/api/firmware-preview/import', json={
            'document': {'title': 'Many', 'pages': 1, 'tiles': [{'entity': 'light.a', 'name': 'Desk', 'slot': 0}]},
            'sourceGrid': {'columns': 2, 'rows': 3}}, headers=self.headers)
        layout = (await imported.json())['layout']
        first = layout['pages'][0]
        def pages(n):
            bar = {**first['topbar'], 'leading': [], 'trailing': []}
            return [first] + [{**first, 'id': f'{i:016x}', 'topbar': bar, 'tiles': []} for i in range(1, n)]
        self.assertGreater(PREVIEW_CEILINGS[0], 9)
        for count, status in ((9, 200), (PREVIEW_CEILINGS[0], 200), (PREVIEW_CEILINGS[0] + 1, 400)):
            data = {'shape': {'width': 480, 'height': 480, 'columns': 2, 'rows': 3}, 'layout': {**layout, 'pages': pages(count)}}
            response = await self.client.post('/api/firmware-preview', json=data, headers=self.headers)
            self.assertEqual(response.status, status, f'{count} pages: {await response.text()}')
            if status == 200:
                self.assertEqual((await response.json())['configuration'][0]['pages'], count)

    async def test_preview_policy_allows_wasm_without_javascript_eval(self):
        response = await self.client.get('/')
        policy = response.headers['Content-Security-Policy']
        self.assertIn("script-src 'self' 'wasm-unsafe-eval'", policy)
        self.assertNotIn("'unsafe-eval'", policy)
        self.assertNotIn("'unsafe-inline'", policy)

    async def test_preview_relays_entity_commands_and_returns_ha_errors(self):
        from server import Refused
        async def entity_actions(entity):
            return {'light.turn_on', 'light.turn_off'}
        self.ha.entity_actions = entity_actions
        command = {'service': 'light.turn_on', 'call_id': 42, 'event': False,
                   'data': {'entity_id': 'light.a', 'brightness': '180'}, 'templates': {}}
        response = await self.client.post('/api/firmware-preview/action', json=command, headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        self.assertEqual(await response.json(), {'success': True})
        self.assertEqual(self.ha.calls, [('light.turn_on', command['data'])])
        self.assertFalse(self.manager.layouts, 'commands never save a preview layout')

        async def refused(*args):
            raise Refused('The device rejected this value')
        self.ha.call = refused
        response = await self.client.post('/api/firmware-preview/action', json=command, headers=self.headers)
        self.assertEqual(response.status, 400)
        self.assertIn('The device rejected this value', (await response.json())['error'])

        async def disconnected(*args):
            raise ConnectionError()
        self.ha.call = disconnected
        response = await self.client.post('/api/firmware-preview/action', json=command, headers=self.headers)
        self.assertEqual(response.status, 503)

    async def test_preview_commands_require_csrf_and_an_action_for_an_existing_entity(self):
        async def entity_actions(entity):
            return {'light.turn_on'}
        self.ha.entity_actions = entity_actions
        command = {'service': 'light.turn_on', 'data': {'entity_id': 'light.a'}}
        response = await self.client.post('/api/firmware-preview/action', json=command)
        self.assertEqual(response.status, 403)
        for invalid in [None, {}, {**command, 'service': 'homeassistant.restart'},
                        {**command, 'data': {'entity_id': 'light.missing'}},
                        {**command, 'data': {'entity_id': ['light.a']}},
                        {**command, 'event': True}, {**command, 'templates': {'brightness': '{{ 1 }}'}}]:
            response = await self.client.post('/api/firmware-preview/action', json=invalid, headers=self.headers)
            self.assertEqual(response.status, 400, await response.text())
        self.assertEqual(self.ha.calls, [])

    async def test_identify_blinks_the_screen_through_its_alert_action(self):
        response = await self.client.post(f"/api/screens/{self.screen['id']}/identify", headers=self.headers)
        self.assertEqual(response.status, 200, await response.text())
        (action, data), = self.ha.calls
        self.assertEqual(action, 'esphome.office_1_show_alert')
        self.assertEqual((data['title'], data['flash'], data['timeout'], data['icon']), (f"This is {self.screen['name']}", True, 8, 'bell-ring'))
        missing = await self.client.post('/api/screens/text.nope/identify', headers=self.headers)
        self.assertEqual(missing.status, 400)

    async def test_the_test_alert_reaches_one_screen_or_all_with_the_event_rules(self):
        body = {'screen': self.screen['id'], 'data': {'title': 'Door', 'timeout': 'soon', 'flash': 'yes'}}
        response = await self.client.post('/api/alerts/test', headers=self.headers, json=body)
        result = await response.json()
        self.assertEqual((response.status, result['sent'], result['unusable']), (200, 1, ['timeout']), result)
        action, data = self.ha.calls[-1]
        self.assertEqual(action, 'esphome.office_1_show_alert')
        self.assertEqual((data['title'], data['timeout'], data['flash'], data['subtitle']), ('Door', 0, True, ''))
        everyone = await self.client.post('/api/alerts/test', headers=self.headers, json={'screen': 'all', 'data': {'title': 'Hi'}})
        self.assertEqual(everyone.status, 200, await everyone.text())
        self.assertEqual((await everyone.json())['sent'], 1)
        self.assertEqual(len(self.ha.calls), 2)
        bad = await self.client.post('/api/alerts/test', headers=self.headers, json={'screen': 'text.nope'})
        self.assertEqual(bad.status, 400)

    async def test_home_assistant_saying_no_or_not_answering_is_a_sentence_not_a_500(self):
        # Identify and Try it answered a bare 500 with a traceback in the log (app 0.2.78).
        from server import Refused
        cases = ((Refused('Action esphome.office_1_show_alert not found'), 400,
                  "Home Assistant didn't take it: Action esphome.office_1_show_alert not found."),
                 (Refused(''), 400, "Home Assistant didn't take it: no reason given."),
                 (ConnectionError("Home Assistant isn't connected."), 503, "Home Assistant isn't reachable right now. Try again in a moment."),
                 (TimeoutError(), 503, "Home Assistant isn't reachable right now. Try again in a moment."))
        for error, status, sentence in cases:
            async def call(action, data, error=error):
                raise error
            self.ha.call = call
            for response in (await self.client.post(f"/api/screens/{self.screen['id']}/identify", headers=self.headers),
                             await self.client.post('/api/alerts/test', headers=self.headers,
                                                    json={'screen': self.screen['id'], 'data': {'title': 'Door'}})):
                self.assertEqual((response.status, await response.json()), (status, {'error': sentence}), repr(error))

    async def test_the_full_inventory_carries_the_changelog(self):
        # Only the full inventory (app 0.2.78): the live payload goes out every few seconds and needs no notes.
        inventory = await (await self.client.get('/api/inventory')).json()
        sections = inventory['changelog']
        self.assertTrue(sections)
        self.assertEqual(set(sections[0]), {'app', 'firmware', 'boards', 'lines'})
        self.assertNotIn('changelog', inventory['updates'])
        light = await (await self.client.get('/api/inventory?light=1')).json()
        self.assertNotIn('changelog', light)
        self.assertNotIn('changelog', light['updates'])


class Editor(unittest.TestCase):
    """The page side of the same features, proven in the editor's own tests: the live values asked sixty at a time,
    one round at a time, a group's lamps after them (web/tests/live-states.spec.ts) and drawn on the mockup (lit, a
    slider's fill, a wide card's toggle: components.spec.ts); identify and the test alert's requests
    (live-states.spec.ts); copying and importing a layout, remapped and never cut to a tile limit (store.spec.ts,
    page-editor.spec.ts, pages.spec.ts); the library's room and placed filters and the palette with Cmd K
    (components.spec.ts, palette-actions.spec.ts); an update's notes and progress (screen-status.spec.ts,
    builds.spec.ts, builds-visible.spec.ts, components.spec.ts); a full page and the page keys (layout.spec.ts,
    tile-options.spec.ts, tile-resize.spec.ts, tile-face.spec.ts, store.spec.ts, library.spec.ts). Kept below as
    quotes until a component test clicks them: the controls that only wire a click to a store's function."""

    def setUp(self):
        import editor_sources
        self.store = editor_sources.source('stores/document.ts')
        self.page = editor_sources.PAGE

    def test_the_mockup_follows_home_assistant_while_on_screen(self):
        self.assertIn('useVisibleInterval(loadStates, 8000, { when: () => Boolean(layout.value) && ui.tab === "layout" && ui.route === "" });', self.store,
                      'the mockup asks for its values every 8 s while the layout is on screen')

    def test_the_menu_and_the_wizards_have_their_controls(self):
        for marker in ('id="identify"', 'id="alert-wizard-open"', 'id="alert-try"', 'id="copy-layout"', 'id="export-layout"',
                       'id="import-layout"', 'accept: "application/json,.json"', 'id="open-palette"'):
            self.assertIn(marker, self.page, f'the page has {marker}')
        self.assertIn('function exportLayout(', self.store, 'the document store exports a layout')

    def test_the_editors_texts(self):
        import editor_sources
        self.assertEqual(editor_sources.text('tile.goes_to.label'), 'Goes to page')
        self.assertEqual(editor_sources.text('library.filters.screen'), 'Screen')

if __name__ == '__main__':
    unittest.main()
