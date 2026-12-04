"""Build every board as a host program, run its self test, and render what it draws (tools/render/host.py).

For each variant (a board of the catalog, lying down and, where its glass is not square, standing up) this compiles the
real firmware for the host, starts it, and drives it over its API with no Home Assistant involved:

- the demo layout of diagnostics/send_layout.py (every kind of card, fixed states at a fixed moment);
- the firmware's own self test (ui_self_test): every page and overlay rendered, each page's cards and bar checked,
  and on every board the geometry check that nothing falls outside its area. A FAIL fails the run;
- PNGs of every page, of the alerts (plain, long, with a button, with two buttons and button colors; each checked for its
  parts inside the card and apart, its words on their own parts, one button or two as asked and a title one line high),
  of an alert with a camera picture
  (one button and two) on the boards
  that draw pictures (sized by the add-on's own picture_question.alert_box for the frame this screen's card makes for it
  and painted by its picture_paint), and of page 1 in Dark mode.

Every picture a screen asks for is answered the way ESP Screen Manager answers it (docs/PICTURES.md): the question read
by picture_question (or picture_legacy, for the fields of older firmware), painted by picture_paint from the harness's own
drawn pictures, and answered with picture_question.answer.

    python3 tools/render/run.py                       every variant, into .esphome/render/out/
    python3 tools/render/run.py guition cyd-portrait  those variants
    python3 tools/render/run.py --tree ../main --out .esphome/render/base
                                                      another tree (a checkout of an older commit), to compare with
                                                      tools/compare_renders.py

Run it with the Python of ESPHome (it needs aioesphomeapi and Pillow); ESPHOME names the esphome command, SDL2 must be
installed. It exits 1 when a variant does not build, does not start, or fails its self test.
"""
import argparse
import asyncio
import dataclasses
import http.server
import io
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from aioesphomeapi import APIClient, LogLevel, UserServiceArgType
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / 'diagnostics'))
sys.path.insert(0, str(REPO / 'screen_manager' / 'app'))
import host  # noqa: E402
import ink_audit  # noqa: E402
import send_layout  # noqa: E402

# Every render shows the same moment: Tuesday 15 September 2026, 10:08 in Amsterdam.
MOMENT = datetime(2026, 9, 15, 10, 8, tzinfo=ZoneInfo('Europe/Amsterdam'))
LONG_TITLE = 'The washing machine in the basement has finished its extra long cotton cycle'
LONG_SUBTITLE = ('The drum has been standing full of wet laundry for almost two hours now, so it will start to smell '
                 'soon. Hang it up in the attic or move it to the dryer, then tap the button to clear this reminder.')
ALERTS = (
    ('alert-plain', dict(title='Someone is at the door', subtitle='Front door camera\nTap Coming to let them know', icon='doorbell')),
    ('alert-long', dict(title=LONG_TITLE, subtitle=LONG_SUBTITLE, icon='washing-machine')),
    ('alert-button', dict(title='Doorbell', subtitle='', icon='doorbell', button_text='Coming')),
    # Two buttons (show_alert_choice, firmware 0.3.3+): in the keys' own paints, in key colours, and on a coloured card.
    ('alert-choice', dict(title='Someone is at the door', subtitle='Front door camera', icon='doorbell',
                          button_text='Open', button2_text='Not now')),
    ('alert-choice-colors', dict(title='Open the garage?', subtitle='The car is on the driveway', icon='garage',
                                 button_text='Accept', button_color='green', button2_text='Decline', button2_color='red')),
    ('alert-choice-card', dict(title='Washing machine done', subtitle='Hang the laundry up or move it to the dryer',
                               icon='washing-machine', color='blue', button_text='Heard', button2_text='Remind me',
                               button2_color='gray')),
)
CHOICE_FIELDS = ('button_color', 'button2_text', 'button2_color')
# The starting screen's steps (firmware 0.38.0, render_boot): a network, its address, Home Assistant, Tessera, a Wi-Fi
# problem with and without a hotspot, and an update. `waited` is how long the step has taken, in ms.
BOOT_DEFAULTS = dict(connected=False, joined=False, ssid='', rssi=0, address='', scanned=False, seen=False, seen_rssi=0,
                     reason=0, failures=0, ha=0, waited=0, hotspot='', password='', ota=-1, empty=False)
NETWORK = dict(connected=True, ssid='Home network', rssi=-61, address='192.168.1.40')
BOOT_STATES = (
    ('starting-wifi', dict(ssid='Home network', waited=1000)),
    ('starting-wifi-password', dict(ssid='Home network', scanned=True, seen=True, seen_rssi=-57, reason=15, failures=3, waited=24000)),
    ('starting-wifi-missing', dict(ssid='Home network', scanned=True, failures=2, waited=41000)),
    ('starting-address', dict(ssid='Home network', joined=True, waited=4000)),
    ('starting-home-assistant', dict(NETWORK, waited=6000)),
    ('starting-home-assistant-hint', dict(NETWORK, waited=95000)),
    ('starting-tessera-hint', dict(NETWORK, ha=1, waited=48000)),
    # Tessera has no tiles for this screen yet (firmware 0.45.0): where to choose them, over a mosaic of its page.
    ('starting-first-tiles', dict(NETWORK, ha=1, empty=True)),
    ('starting-wifi-problem', dict(ssid='Home network', scanned=True, seen=True, seen_rssi=-86, reason=15, failures=6,
                                   hotspot='Kitchen Setup', password='a1b2c3d4')),
    ('starting-wifi-problem-usb', dict(ssid='Home network', reason=202, failures=6, hotspot='-')),
    ('updating', dict(NETWORK, ha=1, ota=45)),
)
PROBE = re.compile(r'probe page=(-?\d+) applied=(-?\d+) shown=(\d+) tiles=(\d+) alert=(\d) pages=(\d+)')
HEADER = re.compile(r'state page=(-?\d+) name=\[(.*?)\] shown=\[(.*?)\] name_box=(-?\d+),(-?\d+),(-?\d+),(-?\d+)')
NAVIGATION = re.compile(r'navigation page=(-?\d+) footer=(\d) back=(\d) grid_height=(\d+) tile=(-?\d+),(-?\d+) prev=(-?\d+),(-?\d+) header=(-?\d+),(-?\d+)')
ALERT = re.compile(r'alert on=(\d) ' + ' '.join(f'{part}=(-?\\d+),(-?\\d+),(-?\\d+),(-?\\d+)'
                                              for part in ('card', 'frame', 'icon', 'title', 'subtitle', 'button', 'button2')))
ALERT_WORDS = re.compile(r'alert words title=\[(.*?)\] button=\[(.*?)\] button2=\[(.*?)\]')
# A page's own title (app 0.2.123): a long one among them, the kind that stood in dots after a page change (GitHub #27).
PAGE_TITLES = ['Demo cards', 'Living room downstairs', 'Kitchen']
DOCK_TITLES = ['Home', 'Living room', 'Kitchen', 'Bedroom', 'Garden', 'Climate', 'Media', 'Energy']
MEDIA = re.compile(r'media open=(\d) back=(\S*) pill=(\S*) libkey=(\S*) knob=(\S*) keys=(\S*) faults=(.*?) \| (.*)$')
SAVER = re.compile(r'saver dimmed=(\d) keys=(\S*) words_right=(-?\d+)$')
ALARM = re.compile(r'alarm open=(\d) pad=(\d) back=(\S*) title=\[(.*?)\] status=\[(.*?)\] line=\[(.*?)\] modes=(\S*) keys=(\S*) faults=(.*?) locked=(\d+)$')


def overlap(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def alert_faults(state):
    """What is wrong with an alert card as LVGL placed it: a part outside the card, or two parts over each other."""
    parts = {name: box for name, box in state.items() if name != 'card' and box[2] >= box[0]}
    card, faults = state['card'], []
    for name, box in parts.items():
        if not (card[0] <= box[0] and box[2] <= card[2] and card[1] <= box[1] and box[3] <= card[3]):
            faults.append(f'{name} {box} outside the card {card}')
    names = list(parts)
    for i, one in enumerate(names):
        for other in names[i + 1:]:
            if overlap(parts[one], parts[other]):
                faults.append(f'{one} {parts[one]} over {other} {parts[other]}')
    return faults


def shown_as(words, given):
    """Whether a label shows `given`: whole, or cut short and ended in dots (screen_alert::clipped, or LVGL's long mode
    DOT, which writes its dots into the label's text)."""
    return words == given or (words.endswith('...') and given.startswith(words[:-3]))


def alert_words_faults(given, state, title_h):
    """What an alert shows wrongly of what Home Assistant gave it: each text on its own part (the title on the title, the
    first button's words on the first button, the second's on the second: screen_alert::make in alert_show), one button
    or two as it asked (alert_two_buttons, before alert_place lays the row out), and a title one line high however long
    it is (`title_h`, the height of the first alert's title), so a long one ends in dots instead of running into the
    subtitle."""
    faults, boxes = [], state['boxes']
    title, button, button2 = state['words']
    if not shown_as(title, given['title'].strip()):
        faults.append(f'the title shows [{title}], not [{given["title"]}]')
    if not shown_as(button, given.get('button_text', '').strip() or 'OK'):
        faults.append(f'the button shows [{button}], not [{given.get("button_text") or "OK"}]')
    two = bool(given.get('button2_text', '').strip())
    if (boxes['button2'][2] >= boxes['button2'][0]) != two:
        faults.append('no second button where one was asked for' if two else 'a second button nobody asked for')
    if two and not shown_as(button2, given['button2_text'].strip()):
        faults.append(f'the second button shows [{button2}], not [{given["button2_text"]}]')
    height = boxes['title'][3] - boxes['title'][1] + 1
    if height != title_h:
        faults.append(f'the title is {height} px high, not one line ({title_h} px)')
    return faults


def porch(width, height):
    """A drawn porch at night for the camera: sky, wall, a lit door, a lamp and a doormat inside a red frame, so a crop,
    a squeeze or an offset of the picture shows in a render. Deterministic, no photo."""
    image = Image.new('RGB', (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / height
        draw.line([(0, y), (width, y)], fill=(int(24 + 40 * t), int(34 + 50 * t), int(60 + 40 * t)))
    draw.rectangle([0, int(height * 0.18), width, height], fill=(150, 120, 100))
    for row in range(int(height * 0.18), height, 24):
        draw.line([(0, row), (width, row)], fill=(128, 100, 84), width=2)
    door = [int(width * 0.40), int(height * 0.30), int(width * 0.60), int(height * 0.92)]
    draw.rectangle(door, fill=(40, 70, 60), outline=(230, 220, 190), width=8)
    draw.ellipse([int(width * 0.66), int(height * 0.34), int(width * 0.70), int(height * 0.42)], fill=(255, 220, 120))
    draw.rectangle([int(width * 0.36), int(height * 0.92), int(width * 0.64), height], fill=(90, 60, 40))
    draw.rectangle([0, 0, width - 1, height - 1], outline=(255, 64, 64), width=6)
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=92)
    return out.getvalue()


class Pictures:
    """A little web server for the camera pictures the renders show, the way ESP Screens serves them (camera port)."""

    def __init__(self):
        self.files = {}
        files = self.files

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = files.get(self.path)
                self.send_response(200 if body else 404)
                self.send_header('Content-Type', 'image/bmp')
                self.send_header('Content-Length', str(len(body or b'')))
                self.end_headers()
                self.wfile.write(body or b'')

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self, name, body):
        self.files[f'/{name}'] = body
        return f'http://127.0.0.1:{self.server.server_address[1]}/{name}'


def screen_of(item):
    """The screen of a variant as ESP Screen Manager knows it: its board, the way it hangs and the firmware of this tree."""
    import core
    return {'board': item.board, 'orientation': 'portrait' if item.rotation else 'landscape',
            'firmware_known': core.FIRMWARE_VERSION}


def alert_picture(item, camera):
    """(BMP bytes, box) of the camera picture an alert on this variant gets, as the add-on sends it (server.alert_images):
    sized by its own rule for the frame this screen's card makes for it (picture_question.alert_box), painted by
    picture_paint."""
    import picture_paint
    import picture_question as pq
    raw = porch(*camera)
    screen = screen_of(item)
    box = pq.alert_box(screen, picture_paint.size_of(raw))
    # A box made for this picture's proportions is filled exactly; the 16:9 frame of older firmware gets it fitted inside.
    exact = box != pq.box(screen, 'thumb')
    question = pq.Question(pq.Owner('alert'), (pq.Source('camera', 'camera.front_door'),), box,
                           (pq.Place(0, 0, *box, fit='exact' if exact else 'shrink'),), formats=('bmp24',))
    return picture_paint.paint(question, [raw]), box


@dataclasses.dataclass
class Asked:
    """A screen's question for a picture as the add-on reads it (server.Manager.answer_camera): the question, the `t` and
    `e` its answer goes back with (`q` and nothing for a question, an older screen's own for its fields), and the event's
    fields."""
    question: object
    kind: str
    entity: str
    data: dict

    @property
    def owner(self):
        return self.question.owner

    @property
    def what(self):
        """The entity the picture is of: the one an older screen named, else the one its owner shows (a tile's, the
        photos'), else its first source's."""
        if self.kind != 'q':
            return self.entity
        source = self.question.sources[0]
        return self.question.owner.of or source.param('entity') or source.ref


def asked(data, screen):
    """The Asked of one esphome.screen_camera event, read as the add-on reads it: a question (`q` and its number `n`, from
    firmware whose hello from the app said `pictures`) by picture_question.parse, the fields of older firmware by
    picture_legacy.read. None for one the add-on does not answer."""
    import picture_legacy
    import picture_question as pq
    if 'q' in data:
        try:
            number = int(data.get('n'))
        except (TypeError, ValueError):
            return None
        shape = pq.shape_of(screen)
        question = pq.parse(data['q'], number, (shape.get('width', 0), shape.get('height', 0)))
        return Asked(question, 'q', '', data) if question else None
    legacy = picture_legacy.read(data, screen)
    return Asked(legacy.question, legacy.kind, legacy.entity, data) if legacy else None


def placed(question, place, **said):
    """`place` as its source would have it painted: what picture_sources.Resolved says of it (a camera tile's own `fit`
    and `fade`, the `ground` beside the screensaver's cover, whether a photo may `move`), by the add-on's own rule
    (picture_service.Service._painted)."""
    import picture_service
    import picture_sources
    return picture_service.Service._painted(None, question, place, picture_sources.Resolved(**said))


# The inks of the board being rendered, 0 for a glass that is lit: set as its run begins (Run).
PAPER_INKS = [0]


def painted(question, raws, said=None):
    """(bytes, question) of a screen's question painted as the add-on paints it (picture_service.Service.answer and
    picture): within the screen's cap, each place as its source says (`said`, a dict per place for placed()), from one raw
    picture per place (bytes, a picture, None for none, or a function of the place's width and height that draws it, as
    a map and the covers at rest are drawn) by picture_paint, in the format the question names first."""
    import picture_paint
    import picture_question as pq
    question = question.scaled(pq.scale_for(question.box, question.cap))
    question = dataclasses.replace(question, places=tuple(placed(question, place, **(said[n] if said else {}))
                                                          for n, place in enumerate(question.places)))
    raws = [raw(place.w, place.h) if callable(raw) else raw for raw, place in zip(raws, question.places)]
    # For a board whose glass is e-paper the app paints in the panel's inks (picture_service, core.inks_of).
    return picture_paint.paint(question, raws, inks=PAPER_INKS[0]), question


def too_old(esphome):
    """Refuse an ESPHome older than the app's (screen_manager/Dockerfile): an older one fails the host build on what it
    lacks (the SDL display's set_headless, before 2026.9), which reads as a broken test. docs/TESTING.md, section 3.
    Returns the version that runs, for a board that asks for a newer one than the app's (main)."""
    wanted = re.search(r'esphome/esphome:(\d+\.\d+\.\d+)', (REPO / 'screen_manager/Dockerfile').read_text())[1]
    try:
        said = subprocess.run([*esphome, 'version'], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f'{" ".join(esphome)} does not run ({error}); set ESPHOME to an ESPHome {wanted}') from error
    found = re.search(r'(\d+)\.(\d+)\.(\d+)', said)
    if not found or tuple(map(int, found.groups())) < tuple(map(int, wanted.split('.'))):
        raise SystemExit(f'The host renders need ESPHome {wanted} or newer (the app\'s) and {" ".join(esphome)} is '
                         f'{found[0] if found else "unknown"}: run uv run --no-project --python 3.13 --with esphome=={wanted} '
                         f'--with pillow python tools/render/run.py {" ".join(sys.argv[1:])}')
    return tuple(map(int, found.groups()))


def free(port):
    with socket.socket() as probe:
        return probe.connect_ex(('127.0.0.1', port)) != 0


class Run:
    """One variant's program, driven over its API."""

    def __init__(self, build, out, pictures, camera, only=None, greys=False):
        self.build, self.item, self.out, self.pictures, self.camera = build, build.variant, out, pictures, camera
        self.only = only
        self.greys = greys  # with the board's setting Greys on (--greys)
        PAPER_INKS[0] = build.inks
        self.screen = screen_of(build.variant)
        self.lines, self.warnings, self.failures = [], [], []
        self.ink_faults, self.ink_judged = [], 0  # the ink audit's, for a board whose glass is ink (audit)
        self.alert_title_h = None  # the first alert's title, one line high: every alert's title is as high

    async def call(self, name, **args):
        # An argument of text takes a number as text, as Home Assistant hands it over (show_page's page: an id or a number).
        service = self.services[name]
        text = {arg.name for arg in service.args if arg.type == UserServiceArgType.STRING}
        await self.client.execute_service(service, {key: str(value) if key in text else value for key, value in args.items()})

    def subscribe_logs(self):
        self.client.subscribe_logs(lambda m: self.lines.append(re.sub(r'\x1b\[[0-9;]*m', '', m.message.decode(errors='replace')
                                                                      if isinstance(m.message, bytes) else m.message)),
                                   log_level=LogLevel.LOG_LEVEL_DEBUG, dump_config=False)

    async def offline_swipe(self, forward, expected):
        """Schedule SDL input, then actually disconnect the only API client."""
        await self.call('render_offline_swipe', forward=forward)
        await asyncio.sleep(0.1)
        await self.client.disconnect()
        await asyncio.sleep(2)
        await self.client.connect(login=True)
        self.subscribe_logs()
        start = len(self.lines)
        await self.call('render_offline_result')
        line = await self.until(lambda line: 'offline verified=' in line, 10, 'offline input diagnostic', start)
        assert 'offline verified=1' in line, 'An API client stayed connected during the gesture'
        actual = await self.state()
        assert actual['page'] == expected, f'Offline swipe reached the wrong page: {actual}'

    async def until(self, test, timeout, what, start=None):
        start, end = len(self.lines) if start is None else start, time.monotonic() + timeout
        while time.monotonic() < end:
            for line in self.lines[start:]:
                if test(line):
                    return line
            await asyncio.sleep(0.05)
        raise RuntimeError(f'{what}: nothing after {timeout} s')

    async def tile_pictures(self, what, start, timeout=15):
        """Every tile picture the screen asked for since `start` has had its try (tile_picture.h): each tile asks alone,
        and the page is drawn once the last answer is on its card."""
        asked = lambda: sum('asked for the picture of tile' in line for line in self.lines[start:])
        ended = lambda: sum(re.search(r'tile \d+: (picture loaded|no picture|the picture failed)', line) is not None
                            for line in self.lines[start:])
        await self.until(lambda line: 'asked for the picture of tile' in line, 10, f'{what}: the ask', start)
        end = time.monotonic() + timeout
        while ended() < asked():
            if time.monotonic() > end:
                raise RuntimeError(f'{what}: {ended()} of {asked()} pictures after {timeout} s')
            await asyncio.sleep(0.05)

    async def probe(self):
        start = len(self.lines)
        await self.call('render_probe')
        line = await self.until(lambda l: PROBE.search(l), 10, 'render_probe', start)
        return tuple(int(v) for v in PROBE.search(line).groups())

    async def page_done(self, page, timeout=20):
        """The page is placed and its cards drawn."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            p = await self.probe()
            if p[0] == page and p[1] == page and p[2] > 0:
                return p
            await asyncio.sleep(0.2)
        raise RuntimeError(f'page {page + 1} never finished: {p}')

    async def page_picture(self, page, name, settle=0):
        """Page `page` turned to and rendered as <name>.png, with the tiles the firmware placed on it. The page must
        still be there once its picture is taken: a page that went back by itself (Back to page 1 on a standby clock
        that never started, the reTerminal E1001 on 2026-11-29) is a failure, not a picture of another page."""
        await self.call('render_page', page=page)
        await self.page_done(page)
        tiles = tuple(await self.slots())
        if settle:
            await asyncio.sleep(settle)
        image = await self.render(name)
        p = await self.probe()
        if p[0] != page or p[1] != page:
            self.failures.append(f'{name}: page {page + 1} went to page {p[1] + 1} by itself while it was rendered')
        return tiles, image

    def distinct_pages(self, shown):
        """`shown` is [(name, tiles, image)] of the pages: two pages with other tiles must not give the same picture.
        This held the reTerminal E1001's look book, where every page showed page 1 and the round said PASS."""
        for n, (name, tiles, image) in enumerate(shown):
            for other, other_tiles, other_image in shown[:n]:
                if tiles != other_tiles and image.tobytes() == other_image.tobytes():
                    self.failures.append(f'{name} is the same picture as {other}, though their tiles differ')

    async def snapshot(self, path):
        path.unlink(missing_ok=True)
        await self.call('render_png', path=str(path))
        end = time.monotonic() + 15
        while time.monotonic() < end:
            if path.exists():  # render_png writes <path>.part and renames it when it is complete
                with Image.open(path) as image:
                    return image.convert('RGB')
            await asyncio.sleep(0.05)
        raise RuntimeError(f'no snapshot at {path}')

    def ink_step(self, image, what=()):
        """What the paper glass's own ink step (paper_ink_tool.cpp, which is paper_ink.h) makes of `image`: the panel's
        inks, or with what=('raster',) where it printed a raster."""
        tool = self.build.work / 'paper_ink_tool'
        source = HERE / 'paper_ink_tool.cpp'
        rules = REPO / 'components' / 'paper_glass' / 'paper_ink.h'
        if not tool.exists() or tool.stat().st_mtime < max(source.stat().st_mtime, rules.stat().st_mtime):
            subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-O2', f'-I{REPO}', str(source), '-o', str(tool)], check=True)
        raw = io.BytesIO()
        image.convert('RGB').save(raw, 'PPM')
        done = subprocess.run([str(tool), str(self.build.inks), *what], input=raw.getvalue(), capture_output=True, check=True)
        return Image.open(io.BytesIO(done.stdout))

    def inked(self, image):
        """`image` as this board's glass of ink prints it. A board whose glass is lit gets its picture back as it is."""
        return self.ink_step(image).convert('RGB') if self.build.inks else image

    def audit(self, name, image, seen):
        """The ink audit of one picture (ink_audit.py): `image` is what LVGL drew, before the ink step, and `seen`
        what the host program saw LVGL draw for it (ink_audit.h)."""
        if not any(kind == 'T' for kind, _, _ in seen):
            return
        found, judged = ink_audit.faults(name, self.ink_step(image, ('raster',)).convert('L'), seen, image.convert('RGB'))
        self.ink_faults += found
        self.ink_judged += judged

    async def render(self, name, keep=True, timeout=25):
        """Snapshots until two in a row match (at least 0.4 s apart); the last is kept as <name>.png. On a board whose
        glass is e-paper the picture kept and handed back is the panel's inks (inked)."""
        start, previous = time.monotonic(), None
        while True:
            image = await self.snapshot(self.out / f'{name}.ppm')
            if previous is not None and image.tobytes() == previous.tobytes():
                break
            if time.monotonic() - start > timeout:
                self.warnings.append(f'{name}: never two equal snapshots in {timeout} s, kept the last')
                break
            previous = image
            await asyncio.sleep(0.4)
        (self.out / f'{name}.ppm').unlink(missing_ok=True)
        # What the host program saw LVGL draw for this picture, on a glass of ink: the ink audit reads it.
        seen_file = self.out / f'{name}.ppm.seen'
        if self.build.inks and seen_file.exists():
            self.audit(name, image, ink_audit.read(seen_file.read_text(errors='replace')))
        seen_file.unlink(missing_ok=True)
        image = self.inked(image)
        if keep:
            image.save(self.out / f'{name}.png')
        return image

    async def send(self, message):
        if not await self.sender.auxiliary(message, session=self.sender.session, revision=self.sender.confirmed):
            raise RuntimeError('The render configuration was superseded')

    def unanswered(self, calls, since=0):
        """[(call, Asked)] of the screen's picture questions among `calls[since:]` not answered yet (an answered call is
        marked `_answered`). One the add-on cannot read is a failure of the run, and is not asked again."""
        found = []
        for call in calls[since:]:
            if call.service != 'esphome.screen_camera' or call.data.get('_answered'):
                continue
            read = asked(dict(call.data), self.screen)
            if read is None:
                self.failures.append(f'a picture question the add-on cannot read: {dict(call.data)}')
                call.data['_answered'] = '1'
                continue
            found.append((call, read))
        return found

    async def reply(self, question, url, meta=None):
        """The answer to an Asked as the add-on sends it (server.Manager.answer_camera, send_auxiliary): the message of
        picture_question.answer, with the number an older screen gave its question (`view`, 0 for a question)."""
        import picture_question
        message = picture_question.answer(question.question, url, question.kind, question.entity, meta or None)
        try:
            view = int(question.data.get('view', 0))
        except (TypeError, ValueError):
            view = 0
        await self.send({**message, 'view': view})

    async def alert(self, name, reference, **given):
        """One alert over page 1, rendered and dismissed; page 1 must then look as it did."""
        args = dict(title='', subtitle='', icon='', color='', button_text='', timeout=0, flash=False)
        choice = any(field in given for field in CHOICE_FIELDS)
        if choice:
            args.update({field: '' for field in CHOICE_FIELDS})
        args.update(given)
        start = len(self.lines)
        await self.call('show_alert_choice' if choice else 'show_alert', **args)
        await self.until(lambda l: '[alert' in l and 'show "' in l, 10, f'{name}: the alert never showed', start)
        state = await self.state()
        self.failures += [f'{name}, as it opens: {fault}' for fault in alert_faults(state['boxes'])]
        if self.alert_title_h is None:
            self.alert_title_h = state['boxes']['title'][3] - state['boxes']['title'][1] + 1
        self.failures += [f'{name}: {fault}' for fault in alert_words_faults(args, state, self.alert_title_h)]
        if name.startswith('alert-camera'):
            if state['boxes']['frame'][2] < state['boxes']['frame'][0]:
                self.failures.append(f'{name}: no frame for the picture while it loads')
            await self.render(f'{name}-waiting')
            await self.camera_link(start)
            state = await self.state()
            self.failures += [f'{name}, with its picture: {fault}' for fault in alert_faults(state['boxes'])]
        await self.render(name)
        start = len(self.lines)
        await self.call('dismiss_alert')
        await self.until(lambda l: 'dismissed: remote' in l, 10, f'{name}: the alert was never dismissed', start)
        await self.page_done(0)
        after = await self.render(f'_after-{name}', keep=False)
        if after.tobytes() != reference.tobytes():
            self.failures.append(f'{name}: page 1 looks different after the alert was dismissed')

    async def camera_link(self, start):
        body, box = alert_picture(self.item, self.camera)
        url = self.pictures.url(f'{self.item.key}-alert.bmp', body)
        await self.send({'v': 1, 'op': 'camera', 't': 'alert', 'e': 'camera.front_door', 'u': url})
        line = await self.until(lambda l: 'alert picture shown' in l or 'alert picture failed' in l, 20,
                                'alert-camera: the picture never loaded', start)
        if 'failed' in line:
            raise RuntimeError(f'alert-camera: {line}')
        self.warnings.append(f'alert-camera: a {self.camera[0]} x {self.camera[1]} camera, sent at {box[0]} x {box[1]}')

    async def state(self):
        """The page title as its label shows it, and every part of the alert card, read back now."""
        start = len(self.lines)
        await self.call('render_state')
        line = await self.until(lambda l: ALERT.search(l), 10, 'render_state', start)
        header = next(HEADER.search(l) for l in self.lines[start:] if HEADER.search(l))
        words = next(ALERT_WORDS.search(l) for l in self.lines[start:] if ALERT_WORDS.search(l)).groups()
        values = [int(v) for v in ALERT.search(line).groups()]
        boxes = {name: tuple(values[1 + 4 * i:5 + 4 * i]) for i, name in enumerate(('card', 'frame', 'icon', 'title', 'subtitle', 'button', 'button2'))}
        return {'page': int(header[1]), 'name': header[2], 'shown': header[3], 'alert': values[0], 'boxes': boxes, 'words': words}

    async def swipe(self, forward):
        """A finger across the tiles, the way a page is changed on the glass; returns the title label as it was read back
        every 50 ms from the release until it had been the same for a second."""
        width, height = self.canvas
        y = int(height * 0.6)
        # From the edge of the glass, as a page is changed on the glass: a wipe over the tiles is never a page flip on the
        # capacitive boards (features/capacitive-touch.yaml, the edge swipe). The touch panel is read every few tens of
        # milliseconds, so the finger rests on the edge long enough to be seen there, then moves the way a finger does,
        # a little further at every read (LVGL's gesture, the CYD's page swipe, starts counting again when it stops).
        start, stop = (0.99, 0.3) if forward else (0.01, 0.7)
        # Update faster than the touchscreen/LVGL read timers. Leaving the
        # virtual finger still for 20 ms between jumps creates zero-velocity
        # reads and can reset LVGL's gesture accumulator on the small CYD.
        # A physical moving finger does not stop between sensor samples.
        points = [int(width * (start + (stop - start) * i / 28)) for i in range(29)]
        await self.call('render_finger', x=points[0], y=y, down=True)
        await asyncio.sleep(0.15)
        for x in points[1:]:
            await self.call('render_finger', x=x, y=y, down=True)
            await asyncio.sleep(0.005)
        await self.call('render_finger', x=points[-1], y=y, down=False)
        seen, steady, end = [], 0, time.monotonic() + 6
        while time.monotonic() < end:
            state = await self.state()
            seen.append(state)
            steady = steady + 1 if len(seen) > 1 and (state['page'], state['shown']) == (seen[-2]['page'], seen[-2]['shown']) else 0
            if steady >= 20:
                break
            await asyncio.sleep(0.05)
        return seen

    async def finger(self, points, rest=0.15, step=0.005):
        """One finger along `points`, resting on the first a moment, `step` seconds between two of them."""
        await self.call('render_finger', x=points[0][0], y=points[0][1], down=True)
        await asyncio.sleep(rest)
        for x, y in points[1:]:
            await self.call('render_finger', x=x, y=y, down=True)
            await asyncio.sleep(step)
        await self.call('render_finger', x=points[-1][0], y=points[-1][1], down=False)

    async def pager_round(self, grid):
        """--only pager: the page bar's dots with two, five and eight pages, a middle page on the glass, in the light
        look and the dark one (pager-N.png, pager-N-dark.png). On a glass of ink the page on the glass is a pill among
        dots (theme::pager_span); on a lit glass every picture is what it was."""
        for count in (2, 5, 8):
            record, values, bars, region = send_layout.configuration(grid, now=MOMENT, titles=DOCK_TITLES[:count], pages=count)
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            end = time.monotonic() + 30
            # A board whose grid fills its tile ceiling before eight pages shows the pages it holds (p[5]).
            while (p := await self.probe())[3] != len(values) or not 2 <= p[5] <= count or p[1] != 0:
                if time.monotonic() > end:
                    raise RuntimeError(f'pager: the layout of {count} pages never arrived: {p}')
                await asyncio.sleep(0.2)
            await self.call('show_page', page=p[5] // 2 + 1)
            await self.page_done(p[5] // 2)
            await self.render(f'pager-{count}')
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1)
            await self.render(f'pager-{count}-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1)
        # The same page with its tiles in sections, where the board draws them: a plain section over the upper rows and
        # one in contrast under it (pager-sections.png, pager-sections-dark.png).
        if 'sections' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board].get('modules', []) and grid.rows >= 2:
            page, upper = p[5] // 2, max(1, grid.rows // 2)
            sections = [{'id': '5ec9000000000001', 'title': 'Downstairs', 'placement': {'row': 0, 'column': 0, 'columns': grid.columns, 'rows': upper}}]
            if grid.rows - upper >= 1:
                sections.append({'id': '5ec9000000000002', 'title': 'Evening', 'contrast': True, 'contrastTiles': True,
                                 'placement': {'row': upper, 'column': 0, 'columns': grid.columns, 'rows': grid.rows - upper}})
            record['layout']['pages'][page]['sections'] = sections
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            await asyncio.sleep(1)
            await self.page_done(page)
            await self.render('pager-sections')
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1)
            await self.render('pager-sections-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1)
        self.warnings.append('Pager: the page bar with 2, 5 and 8 pages, light and dark')
        return 1

    async def dock(self, pages):
        """Up from the bottom edge (docs/MODULES.md): on a board with the dock module the drawer with every
        page opens, is rendered, and a tap above it, or a drag down on it, leaves the page as it was; on a lite board
        the swipe goes home."""
        shapes = json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board]
        self.client.switch_command(self.swipe_switch.key, True)
        await asyncio.sleep(0.3)
        await self.call('render_page', page=0)
        await self.page_done(0)
        before = await self.render('_dock-before', keep=False)
        width, height = self.canvas
        up = [(width // 2, int(height * (0.995 - 0.5 * i / 28))) for i in range(29)]
        start = len(self.lines)
        await self.finger(up)
        if 'dock' not in shapes['modules']:
            await self.until(lambda l: 'edge swipe up: close everything' in l, 6, 'swipe up on a lite board never went home', start)
            return
        await self.until(lambda l: 'edge swipe up: dock' in l, 6, 'swipe up never opened the dock', start)
        # Every page the screen holds (a large grid may hold fewer than eight pages of the demo's tiles), but the one left
        # out of the dock in its page settings when the run shows the dock full (--only dock, which sets showInDock off).
        left_out = 1 if self.only == 'dock' else 0
        shows = next((re.search(r'shows (\d+) of (\d+) pages', l) for l in self.lines[start:] if re.search(r'shows \d+ of \d+ pages', l)), None)
        if not shows or int(shows[1]) != int(shows[2]) - left_out:
            why = 'the page left out of it still counts' if left_out else 'it does not show every page'
            self.failures.append(f'dock: {why} ({shows[0] if shows else "no count logged"})')
        # The way in, as it moves: snapshots as fast as the host takes them, made into dock-open.gif.
        frames, clock = [], time.monotonic()
        while time.monotonic() - clock < 1.0:
            frames.append((time.monotonic() - clock, await self.snapshot(self.out / '_frame.ppm')))
        (self.out / '_frame.ppm').unlink(missing_ok=True)
        shown = await self.render('dock')
        # Where the pages do not fit the drawer at once it has dots, and a key at each end of them: the right one
        # leafs a drawer's width on, the left one back (module_dock.h, leaf). A glass that shows them all has none.
        start_keys = len(self.lines)
        await self.tap(width - 14, height - 14)
        await asyncio.sleep(0.9)
        if any('[dock' in l and 'view 2 of' in l for l in self.lines[start_keys:]):
            if (await self.render('dock-next')).tobytes() == shown.tobytes():
                self.failures.append('dock: the key at the end of the dots leafed, and the drawer looks the same')
            await self.tap(14, height - 14)
            await asyncio.sleep(0.9)
            if (await self.render('_dock-back', keep=False)).tobytes() != shown.tobytes():
                self.failures.append('dock: the key at the start of the dots did not bring the first pages back')
        elif any('[dock' in l and 'shows' not in l for l in self.lines[start_keys:]) is False and self.only == 'dock' and \
                shows and int(shows[2]) > 8:
            self.failures.append('dock: more pages than a drawer holds, and the key at the end of the dots did nothing')
        if len(frames) > 1:
            durations = [max(20, int(1000 * (b[0] - a[0]))) for a, b in zip(frames, frames[1:])] + [1200]
            frames[0][1].save(self.out / 'dock-open.gif', save_all=True, append_images=[f for _, f in frames[1:]],
                              duration=durations, loop=0)
        # A tap above the drawer closes it.
        await self.finger([(width // 2, 4), (width // 2, 4)], rest=0.1)
        await asyncio.sleep(0.5)
        if (await self.render('_dock-after', keep=False)).tobytes() != before.tobytes():
            self.failures.append('dock: page 1 looks different after a tap above the drawer closed it')
        # Open again, and drag it down: it follows the finger and goes.
        start = len(self.lines)
        await self.finger(up)
        await self.until(lambda l: 'edge swipe up: dock' in l, 6, 'swipe up never opened the dock again', start)
        await asyncio.sleep(0.8)
        # From the middle of the Dock to the bottom edge: half the drawer, where a slow drag has to cover a quarter of it
        # to close it (module_dock.h). The drawer says its height as it opens; on a 3.5-inch glass lying down it is
        # 274 of 320 px, and a drag over a fixed fifth of the glass fell half a pixel short of that quarter.
        tall = next((int(m[1]) for l in reversed(self.lines[start:]) if (m := re.search(r'dock: let go at \d+ of (\d+) px', l))),
                    int(height * 0.43))
        foot = int(height * 0.995)
        grip = [(width // 2, foot - tall // 2 + tall // 2 * i // 20) for i in range(21)]
        start = len(self.lines)
        await self.finger(grip, step=0.02)  # a hand's pace: some 0.4 s, which every board's touch read follows
        await self.until(lambda l: 'dock: dragged away' in l, 6, 'a drag down never closed the drawer', start)
        await asyncio.sleep(0.5)
        if (await self.render('_dock-dragged', keep=False)).tobytes() != before.tobytes():
            self.failures.append('dock: page 1 looks different after the drawer was dragged away')
        # One page (a large grid holds the whole demo): no page bar with dots to tap, and no page 2 to come home from.
        if pages < 2:
            self.warnings.append('dock: one page, so the page dots and the way home from page 2 were not tried')
            return
        # A tap on the page dots in the middle of the page bar opens it too; a tap above it closes it again.
        start = len(self.lines)
        await self.finger([(width // 2, height - 12), (width // 2, height - 12)], rest=0.1)
        await self.until(lambda l: 'page dots: dock' in l, 6, 'a tap on the page dots never opened the dock', start)
        await asyncio.sleep(0.8)
        await self.finger([(width // 2, 4), (width // 2, 4)], rest=0.1)
        await asyncio.sleep(0.5)
        if (await self.render('_dock-dots', keep=False)).tobytes() != before.tobytes():
            self.failures.append('dock: page 1 looks different after the Dock opened from the dots closed again')
        # Up once more over the open Dock goes home: from page 2, the Dock opens and a second swipe up lands on page 1.
        await self.call('render_page', page=1)
        await self.page_done(1)
        start = len(self.lines)
        await self.finger(up)
        await self.until(lambda l: 'edge swipe up: dock' in l, 6, 'swipe up never opened the dock from page 2', start)
        await asyncio.sleep(0.8)
        await self.finger(up)
        await self.until(lambda l: 'edge swipe up over the Dock: back home' in l, 6, 'a second swipe up never went home', start)
        await self.page_done(0)
        await asyncio.sleep(0.5)
        if (await self.render('_dock-home', keep=False)).tobytes() != before.tobytes():
            self.failures.append('dock: a second swipe up did not leave page 1 as it was, Dock closed')

    async def moments(self, pages):
        """A page change by a finger, forward and back to page 1, with the title read back in the moment after it."""
        if pages < 2:
            return 0
        # "Swipe between pages" is off until someone turns it on; its switch, as Home Assistant turns it on.
        self.client.switch_command(self.swipe_switch.key, True)
        await asyncio.sleep(0.3)
        await self.call('render_page', page=0)
        await self.page_done(0)
        count = 0
        for forward, target in ((True, 1), (False, 0)):
            seen = await self.swipe(forward)
            count += len(seen)
            if seen[-1]['page'] != target:
                self.failures.append(f'swipe {"forward" if forward else "back"}: page {seen[-1]["page"] + 1}, not {target + 1}')
                continue
            final = seen[-1]['shown']
            if seen[-1]['name'] != PAGE_TITLES[target]:
                self.failures.append(f'page {target + 1} is named {seen[-1]["name"]!r}, not {PAGE_TITLES[target]!r}')
            for state in seen:
                if state['page'] == target and '...' in state['shown'] and '...' not in final:
                    self.failures.append(f'page {target + 1}: its title stood as {state["shown"]!r} for a moment, then {final!r}')
                    break
            self.warnings.append(f'swipe to page {target + 1}: title {final!r}, {len(seen)} read-backs')
        return count

    def hello_record(self):
        """The hardware record of the screen's hello (hw.cpp, hw::hello), as the app's own Sender read it from the host build:
        the firmware writes it (live_tiles and the memory are only there when it does), and a template tile's numbers come
        with the module that has them, small enough for one state message."""
        import page_delivery
        caps = getattr(self.sender, 'caps', None) or {}
        if caps.get('live_tiles') is None or not isinstance(caps.get('psram_kb'), int) or not isinstance(caps.get('internal_kb'), int):
            self.failures.append(f'hello: no hardware record (hw::hello) in the screen\'s hello: {caps}')
            return
        if caps.get('text_tiles') is not None and not (isinstance(caps.get('text_bytes'), int)
                                                       and caps['text_bytes'] + 512 <= page_delivery.MAX_MESSAGE):
            self.failures.append(f'hello: the template tile\'s numbers do not fit a state message: {caps}')
        self.warnings.append(f'hello record: {page_delivery.caps_line(caps)}'
                             + (f', {caps["text_tiles"]} template tiles of {caps["text_bytes"]} B' if caps.get('text_tiles') else ''))

    async def self_test(self):
        start = len(self.lines)
        await self.call('ui_self_test')
        await self.until(lambda l: 'UI_TEST COMPLETE' in l, 120, 'the self test never completed', start)
        lines = self.lines[start:]
        checks = [l for l in lines if 'page_check=' in l]
        failed = [l for l in lines if 'page_check=FAIL' in l or 'GEOMETRY FAIL' in l]
        if not checks:
            self.failures.append('self test: no page_check line')
        self.failures += [f'self test: {l.strip()}' for l in failed]
        return len(checks)

    async def navigation_state(self):
        start = len(self.lines)
        await self.call('render_navigation')
        line = await self.until(lambda line: NAVIGATION.search(line), 10, 'navigation probe', start)
        ink = next(re.search(r'leading heights home=(\d+) back=(\d+)', line) for line in self.lines[start:] if 'leading heights home=' in line)
        assert int(ink[1]) > 0 and abs(int(ink[1]) - int(ink[2])) <= 1, 'Back must match Home ink height within raster rounding'
        values = [int(value) for value in NAVIGATION.search(line).groups()]
        return dict(page=values[0], footer=bool(values[1]), back=bool(values[2]), height=values[3],
                    tile=values[4:6], previous=values[6:8], header=values[8:10])

    async def tap_navigation(self, control, target, titles):
        before = await self.navigation_state()
        x, y = before[control]
        if x < 0 or y < 0:
            raise RuntimeError(f'{control} is hidden on page {before["page"] + 1}')
        await self.call('render_finger', x=x, y=y, down=True)
        await asyncio.sleep(0.2)
        await self.call('render_finger', x=x, y=y, down=False)
        end = time.monotonic() + 8
        while time.monotonic() < end:
            state = await self.state()
            if state['page'] == target:
                if state['name'] != titles[target] or '...' in state['shown']:
                    raise RuntimeError(f'Tap reached page {target + 1} with a stale/truncated title: {state}')
                break
            await asyncio.sleep(0.05)
        else:
            raise RuntimeError(f'{control} tap did not reach page {target + 1}: {state}')
        after = await self.navigation_state()
        if after['height'] != before['height']:
            raise RuntimeError(f'Tile height changed across a page tap: {before} -> {after}')
        await asyncio.sleep(0.2)  # separate fingers, including the repeat-action guard
        return after

    async def appearance_edits(self, grid):
        from core import state_message
        from layout_migrations import migrate_legacy
        from page_layout import compile_tiles
        from page_delivery import Refused
        record = migrate_legacy({'title': 'Before edit', 'tiles': [
            {'entity': 'light.test', 'name': 'Before name', 'slot': 0}]}, grid)
        states = {'light.test': {'state': 'on', 'attributes': {'brightness': 140, 'supported_color_modes': ['brightness']}}}
        def values():
            return [state_message(i, tile, states) for i, tile in enumerate(compile_tiles(record['layout'], grid))]
        region = {'keepalive': 120, 'clock_24h': True, 'numbers': 'point', 'group_min': 1, 'percent_space': False}
        await self.sender.synchronize(self.inbox.object_id, record, region, values(), [[]])
        await self.render('_appearance-start', keep=False)
        async def probe(control=0):
            start = len(self.lines)
            await self.call('render_appearance_probe', control=control)
            line = await self.until(lambda line: 'appearance tiles=' in line, 5, 'appearance probe', start)
            return re.search(r'appearance tiles=(\S+) pages=(\S+) detail=(\S+) active=(-?\d+) visible=(\d) title=\[(.*?)\] name=\[(.*?)\] blue=(\d)', line).groups()
        before = await probe(1)
        assert before[4] == '1', before
        reference = await self.render('_appearance-open', keep=False)
        revision = self.sender.confirmed
        try:
            await self.sender._packet({'op': 'appearance', 'base': revision, 'title': 'Must not appear', 'pages': [],
                                       'tiles': [{'i': 0, 'name': 'Invalid batch', 'background': 'red'},
                                                 {'i': 64, 'name': 'Invalid', 'background': 'blue'}]}, 'fffffffffffffffe')
        except Refused:
            pass
        else: raise AssertionError('Out-of-range appearance edit was accepted')
        assert (await self.render('_appearance-refused', keep=False)).tobytes() == reference.tobytes()
        assert await probe() == before, 'Refused appearance edit mutated the model'
        record['layout']['title'] = 'After edit'
        record['layout']['pages'][0]['tiles'][0]['appearance'].update(label='After name', background='blue')
        old_session = self.sender.session
        await self.sender.synchronize(self.inbox.object_id, record, region, values(), [[]])
        after = await probe()
        assert self.sender.session == old_session, 'A cosmetic save renegotiated a full layout'
        assert after[:5] == before[:5], (before, after)
        assert after[5:] == ('After edit', 'After name', '1'), after
        assert await self.sender.ping()
        await self.render('appearance-card-kept-open')
        await probe(-1)

    async def hello_again(self, grid):
        """A restarted app over the layout the screen holds: a new Sender, so a new hello and a new lease, with the same
        layout. It costs the glass nothing: the feed stays fresh and no card is drawn again. Another layout after it is
        exchanged whole, as always. A Guition 10.1 greyed its values and drew every card twice at each rebuild of the
        app (2026-11-16, then reproduced on a Waveshare 10.1 by restarting the app); docs/PAGES.md, "A hello"."""
        record, values, bars, region = send_layout.configuration(grid, now=MOMENT, titles=PAGE_TITLES,
                                                                 pages=len(PAGE_TITLES))  # a page each, whatever the grid
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)

        async def whole(tiles, pages, what):
            end = time.monotonic() + 30
            while (p := await self.probe())[3] != tiles or p[5] != pages or p[1] != 0:
                if time.monotonic() > end: raise AssertionError(f'{what} never landed whole: {p}')
                await asyncio.sleep(0.2)
        await whole(len(values), len(record['layout']['pages']), 'the layout')
        await asyncio.sleep(1)
        before, start = self.sender, len(self.lines)
        # As the app does when it starts (server.probe_pages): a hello to learn what the screen can do, then the layout
        # once Home Assistant's states are read, seconds later on a real house.
        self.sender = send_layout.api_sender(self.client, list(self.services.values()))
        await self.sender.probe()
        await asyncio.sleep(3)
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        assert self.sender.session and self.sender.session != before.session, 'a restarted app takes a new lease'
        assert self.sender.confirmed == before.confirmed, 'the same layout keeps its revision'
        await asyncio.sleep(1.5)
        cost = [line for line in self.lines[start:] if 'the feed is no longer fresh' in line or 'every card drawn' in line]
        assert not cost, f'a hello over the same layout changed the glass: {cost}'
        await whole(len(values), len(record['layout']['pages']), 'the same layout after a hello')
        # Another layout from the restarted app: one page fewer, exchanged whole like any new layout.
        record, values, bars, region = send_layout.configuration(grid, now=MOMENT, titles=PAGE_TITLES[:-1],
                                                                 pages=len(PAGE_TITLES) - 1)
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await self.until(lambda line: 'every card drawn: a new layout' in line, 10, 'the new layout', start)
        await whole(len(values), len(record['layout']['pages']), 'another layout after a hello')
        self.warnings.append('A hello: the same layout costs nothing, another one is exchanged whole')
        return 2

    async def pages_from_the_loop(self, grid):
        """A page is built on the loop's next pass, never at the bottom of the API's call that asked for it
        (docs/ARCHITECTURE.md, "The loop's stack"): a layout's commit answers as it did, a state that comes right after
        it shows on the page built after it, and two show_page calls in a row land on the last, each turn seen once."""
        # Another layout than the one on the glass (hello_again left PAGE_TITLES[:-1]), so the commit builds a page.
        record, values, bars, region = send_layout.configuration(grid, now=MOMENT, titles=PAGE_TITLES,
                                                                 pages=len(PAGE_TITLES))
        sensor = next((i for i, v in enumerate(values) if str(v.get('entity', '')).startswith('sensor.')), None)
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        if sensor is not None:
            # Straight after the commit's answer, before the loop's pass that builds the page.
            # A state message carries no options or slot: those are the tile's first message's (page_receiver.cpp). Every
            # tile of the entity gets it, as the app sends it (a layout of several pages repeats the demo's tiles).
            for value in values:
                if value.get('entity') == values[sensor]['entity']:
                    changed = {**{k: v for k, v in value.items() if k not in ('o', 'slot')}, 'op': 'state', 'state': '77'}
                    await self.sender._packet(changed, self.sender.confirmed)
        # Landed whole: every tile, every page, the page placed. Not a log line: the render log keeps a redraw's first
        # reason only, and a feed that was not fresh while the layout was exchanged may come first.
        end = time.monotonic() + 30
        while (p := await self.probe())[3] != len(values) or p[5] != len(record['layout']['pages']) or p[1] != 0:
            if time.monotonic() > end:
                raise AssertionError(f'the new layout never landed whole: {p}')
            await asyncio.sleep(0.2)
        await self.page_done(0)
        if sensor is not None:
            entity = values[sensor]['entity']
            end = time.monotonic() + 3  # a state's redraw comes with ui_refresh, 100 ms after it
            while '77' not in (cards := await self.cards()).get(entity, {}).get('value', '') and time.monotonic() < end:
                await asyncio.sleep(0.2)
            assert entity in cards and '77' in cards[entity]['value'], f'the state after the commit is on the page: {cards.get(entity)}'
        # Two pages asked at once: the last one opens, and the first at most once before it.
        start = len(self.lines)
        await asyncio.gather(self.call('show_page', page=2), self.call('show_page', page=3))
        await self.page_done(2)
        opened = [line for line in self.lines[start:] if 'open from Home Assistant' in line]
        assert opened and 'page 3 of' in opened[-1] and len(opened) <= 2, opened
        await self.call('show_page', page=1)
        await self.page_done(0)
        # A page by its own id (docs/PAGES.md, "A page's id"): the id the page message carried opens that page, and an
        # id that is no page of this layout opens nothing, never another page.
        start = len(self.lines)
        await self.call('show_page', page=record['layout']['pages'][1]['id'])
        await self.page_done(1)
        assert any('page 2 of' in line for line in self.lines[start:] if 'open from Home Assistant' in line), self.lines[start:]
        start = len(self.lines)
        await self.call('show_page', page='ffffffffffffffff')
        await self.until(lambda line: 'no page with that id' in line, 5, 'the refusal of an id that is no page', start)
        await self.call('show_page', page='the hall')
        await self.until(lambda line: 'is no page id and no number' in line, 5, 'the refusal of a word', start)
        assert not [line for line in self.lines[start:] if 'open from Home Assistant' in line], 'an unknown page opened one'
        assert (await self.probe())[1] == 1, 'the page stayed where it was'
        await self.call('show_page', page=1)
        await self.page_done(0)
        self.warnings.append(f'Pages from the loop: the commit, the state after it, then the page; {len(opened)} turn(s) for two asks; '
                             'a page by its id, and nothing for an id that is no page')
        return 2

    async def detail_navigation(self, grid, entities):
        """Real touchscreen taps, nested Back, hidden footer, and swipes past excluded pages with Loop pages on and off.

        This replaces the demo only after its render checks. There are no HA
        actions: every card navigates to a page. No test hooks ship on a board.
        """
        from core import state_message
        from layout_migrations import migrate_legacy
        from page_layout import compile_tiles
        # Larger grids can have only three pages within the existing 64-cell
        # limit. Keep a nested detail route on those boards too.
        extra_overview = grid.pages >= 4
        titles = ['Lighting', *(['Overview'] if extra_overview else []), 'Details', 'Nested']
        home_page, detail_page, nested_page = int(extra_overview), len(titles) - 2, len(titles) - 1
        targets = [detail_page + 1] * detail_page + [nested_page + 1, 1]
        record = migrate_legacy({'title': 'Navigation', 'pages': len(titles), 'page_titles': titles, 'tiles': [
            {'entity': f'screen.page_{target}', 'name': titles[target - 1], 'slot': index * grid.slots}
            for index, target in enumerate(targets)]}, grid)
        document = record['layout']
        document['homePageId'] = document['pages'][home_page]['id']
        for page in document['pages'][detail_page:]: page['navigation']['excludeFromPagination'] = True
        values = [state_message(i, tile, {}) for i, tile in enumerate(compile_tiles(document, grid))]
        bars = [[{'k': 'clock'}] for _ in document['pages']]
        region = {'keepalive': 120, 'clock_24h': True, 'numbers': 'point', 'group_min': 1, 'percent_space': False}
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        # The real ArduinoJson receiver must refuse every malformed destination
        # atomically, and keep the current layout after an oversize replacement.
        from page_delivery import Refused
        reference = await self.render('_before-refusal', keep=False)
        for message, revision in [
            ({'op': 'bar_value', 'item': {'k': 'text', 't': 'Must not appear'}, 'targets': [0, 48]}, self.sender.confirmed),
            ({'op': 'bar_value', 'item': {'k': 'text', 't': 'Must not appear'}, 'targets': [0, 0]}, self.sender.confirmed),
            ({'op': 'begin', 'inbox': self.inbox.object_id, 'title': 'Too large', 'pages': 1,
              'tiles': 65, 'home': 0, **region}, 'ffffffffffffffff'),
        ]:
            try:
                await self.sender._packet(message, revision)
            except Refused:
                pass
            else:
                raise AssertionError('Malformed packet was not refused')
            restored = await self.render('_after-refusal', keep=False)
            assert restored.tobytes() == reference.tobytes(), 'Refusal changed the active layout or a bar'
        assert await self.sender.ping(), 'The original configuration must remain active after refusal'
        buttons = next(e for e in entities if getattr(e, 'name', '') == 'Page buttons')
        home = next(e for e in entities if getattr(e, 'name', '') == 'Show home button')
        loop = next(e for e in entities if getattr(e, 'name', '') == 'Loop pages')
        self.client.switch_command(self.swipe_switch.key, True)
        for footer in (True, False):
            self.client.switch_command(buttons.key, footer)
            self.client.switch_command(home.key, footer)  # Back also works with ordinary Home disabled.
            await self.call('show_page', page=1)
            await self.page_done(0)
            await asyncio.sleep(0.3)
            start = await self.navigation_state()
            assert start['footer'] == footer, start
            back_control = 'previous' if footer else 'header'
            detail = await self.tap_navigation('tile', detail_page, titles)
            assert detail['footer'] == footer and detail['back'] != footer, detail
            await self.render('detail-footer' if footer else 'detail-header')
            await self.tap_navigation('tile', nested_page, titles)
            await self.tap_navigation(back_control, detail_page, titles)
            await self.tap_navigation(back_control, 0, titles)  # source is not Home
            await self.call('show_page', page=nested_page + 1)  # external entry has no prior route
            await self.page_done(nested_page)
            await self.tap_navigation(back_control, home_page, titles)
            await self.call('show_page', page=1)
            await self.page_done(0)
            assert (await self.swipe(True))[-1]['page'] == home_page, 'swipe must stay within included pages'
            # Loop pages (on by default, docs/SETTINGS.md): past the last included page comes the first, never an
            # excluded one (PageData::step); off, the swipe stops at the last included page.
            assert (await self.swipe(True))[-1]['page'] == 0, 'past the last page a swipe comes round to the first, past excluded pages'
            self.client.switch_command(loop.key, False)
            await self.call('show_page', page=home_page + 1)
            await self.page_done(home_page)
            await asyncio.sleep(0.3)
            assert (await self.swipe(True))[-1]['page'] == home_page, 'without Loop pages a swipe stops before excluded pages'
            self.client.switch_command(loop.key, True)
            await self.call('show_page', page=detail_page + 1)
            await self.page_done(detail_page)
            assert (await self.swipe(False))[-1]['page'] == detail_page, 'detail pages have no sequential exit'
            self.warnings.append(f'Detail Back: nested/source/Home fallback, stable height and swipes; footer={footer}')
        self.client.switch_command(buttons.key, True)
        self.client.switch_command(home.key, True)
        await asyncio.sleep(0.3)
        await self.call('show_page', page=1)
        await self.page_done(0)
        reference = await self.render('_before-protocol-error', keep=False)
        for version, problem in ((1, 1), (99, 2)):
            await self.sender.send({'v': version, 'op': 'layout'})
            # A setting may arrive while the error blocks navigation. Re-place
            # the underlying page, then require its arrows to recover too.
            self.client.switch_command(buttons.key, False)
            await asyncio.sleep(0.2)
            self.client.switch_command(buttons.key, True)
            await asyncio.sleep(0.2)
            # The API acknowledges before the queued LVGL refresh; wait for
            # a stable rendered frame before inspecting its widget geometry.
            await self.render(f'protocol-error-{version}')
            start = len(self.lines)
            await self.call('render_problem')
            line = await self.until(lambda line: 'problem=' in line, 5, 'Missing error view diagnostic', start)
            assert f'problem={problem} covers=1 spinner=0' in line, line
            # A covered navigation tile must not respond to a real touch.
            await self.tap_navigation('tile', 0, titles)
            self.sender.disconnected()
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            await self.page_done(0)
            restored = await self.render('_after-protocol-error', keep=False)
            if restored.tobytes() != reference.tobytes():
                reference.save(self.out / 'recovery-expected.png')
                restored.save(self.out / 'recovery-actual.png')
            assert restored.tobytes() == reference.tobytes(), 'Recovery must restore the same complete screen'
        await self.call('show_page', page=1)
        await self.page_done(0)
        await self.offline_swipe(True, home_page)
        await self.offline_swipe(False, 0)
        self.warnings.append('Offline swipes passed with the API client disconnected; active layout survived malformed updates')
        return await self.self_test()

    async def plugin_round(self, grid):
        """The plugin host (docs/PLUGINS.md) on the real firmware, with the host probe plugin built in
        (tests/fixtures/plugins/host_probe): a layout with a plugin tile on page 1 and on page 2 and a sensor tile whose
        tap is the plugin's tap action, then every moment the probe logs, in the order the API promises them: the
        hello names the plugin, create then state then tick, new data, the look, a tap that opens the plugin's card and
        Back that closes it, the tap action, the plugin's question answered, a page change and back, standby. The self
        test runs on the layout too. Every count is read from the probe's own log lines."""
        from core import plugin_tile
        calls = []
        self.client.subscribe_service_calls(calls.append)
        # The probe's own lines carry its tag; nothing else on the log is read as a moment of the plugin.
        probe = lambda line, text: '[probe:' in line and text in line
        said = lambda start, text: sum(probe(line, text) for line in self.lines[start:])
        # Lists (plugin API 0.12): texts, and picks of a choice with the words the person saw.
        lists = {'words': ['a', 'b'], 'picks': [{'value': '1', 'label': 'One'}, {'value': '3', 'label': 'Three'}]}
        tiles = [dict(entity='plugin:host_probe.probe', name='Probe', slot=0, options={'plugin': {'word': 'Hello', **lists}}),
                 dict(entity='sensor.hall', name='Hall', slot=1, options={'tap': 'plugin:host_probe.open'}),
                 dict(entity='plugin:host_probe.probe', name='Second', slot=grid.slots, options={'plugin': {'word': 'Two'}})]
        record = send_layout.migrate_legacy(dict(title='Plugins', tiles=tiles), grid)
        compiled = send_layout.compile_tiles(record['layout'], grid)
        states = {'sensor.hall': {'state': '21', 'attributes': {'unit_of_measurement': '°C', 'friendly_name': 'Hall'}}}
        second = next(i for i, tile in enumerate(compiled) if tile['name'] == 'Second')
        sensor = next(i for i, tile in enumerate(compiled) if tile['entity'] == 'sensor.hall')
        def values(n, x=None):
            # The state message of a plugin tile as plugins.Plugins.tile_message shapes it: its options and its data.
            return [{'v': 1, 'op': 'state', 'i': i, 'entity': tile['entity'], 'name': tile['name'], 'state': 'ok', 'a': {},
                     'o': {'plugin': (tile.get('options') or {}).get('plugin') or {}}, 'x': {'n': n, **(x or {})}}
                    if plugin_tile(tile['entity']) else send_layout.state_message(i, tile, states)
                    for i, tile in enumerate(compiled)]
        bars = [[{'k': 'plugin', 't': 'plugin:host_probe.mark'}, {'k': 'clock'}] for _ in record['layout']['pages']]
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values(1), bars)
        # The hello says the firmware takes plugins, names the API, and the plugin with its tile (plugin_host::hello).
        mine = next((p for p in self.sender.plugins if p['id'] == 'host_probe'), None)
        assert 'plugins' in self.sender.features and self.sender.plugin_api and mine and mine['tiles'] == ['probe'], \
            f'the hello says plugin_api={self.sender.plugin_api} plugins={self.sender.plugins}'
        self.warnings.append(f'hello: plugin API {self.sender.plugin_api}, host_probe {mine["version"]}')
        await self.call('render_page', page=0)
        await self.page_done(0)
        # The life of the tile on page 1: made with its options, fed, ticked, in that order.
        await self.until(lambda l: probe(l, 'tile=0 create') and 'word=[Hello]' in l, 10, 'tile 0 created', start)
        await self.until(lambda l: probe(l, 'tile=0 lists words=[a,b] picks=[1:One,3:Three]'), 10, 'the list options', start)
        await self.until(lambda l: probe(l, 'tile=0 state n=1'), 10, 'tile 0 fed', start)
        await self.until(lambda l: probe(l, 'tile=0 tick'), 10, 'tile 0 ticked', start)
        order = [next(k for k, word in enumerate(('create', 'state', 'tick')) if f'tile=0 {word}' in l)
                 for l in self.lines[start:] if '[probe:' in l and any(f'tile=0 {w}' in l for w in ('create', 'state', 'tick'))][:3]
        assert order == [0, 1, 2], f'tile 0 moments came as {order}, not create, state, tick'
        # The large digits (plugin API 0.9): a face of their own, taller than VALUE, that has a value's characters only.
        fonts = await self.until(lambda l: probe(l, 'tile=0 fonts'), 10, 'the fonts of tile 0', start)
        digits, value, number, word = (int(v) for v in re.search(r'digits=(\d+) value=(\d+) covers=(\d),(\d)', fonts).groups())
        if not (digits > value and number == 1 and word == 0):
            self.failures.append(f'Font::DIGITS is not the large digits: {fonts}')
        # The clocks' digits (plugin API 0.29): half a page larger than DIGITS, the page's at least that, and a time in them.
        large, page, clock = (int(v) for v in re.search(r'large=(\d+) page=(\d+) clock=(\d)', fonts).groups())
        if not (large > digits and page >= large and clock == 1):
            self.failures.append(f'Font::DIGITS_LARGE and DIGITS_PAGE are not the clocks\' digits: {fonts}')
        # The tones for a block (plugin API 0.9): four colours of their own, GOOD on the badge, and a label one line high.
        tones = await self.until(lambda l: probe(l, 'tile=0 tones'), 10, 'the tones of tile 0', start)
        good, busy, alert, normal, fill = re.search(r'good=(\w+) busy=(\w+) alert=(\w+) normal=(\w+) fill=(\w+)', tones).groups()
        if len({good, busy, alert, normal}) != 4 or fill != good:
            self.failures.append(f'the tones are not four colours, or the fill is not GOOD: {tones}')
        height = await self.until(lambda l: probe(l, 'tile=0 label height'), 10, 'the height of a label', start)
        if re.search(r'height=(\d+) line=(\d+)', height).group(1) != re.search(r'height=(\d+) line=(\d+)', height).group(2):
            self.failures.append(f'a label is not one line high: {height}')
        # A tile renamed in the editor (plugin API 0.29, plugin_host made_from): the editor's save of a name reaches the
        # plugin, whose card is made again and gets the new name in create(); then the old name back for the rest.
        probe_tile = next(t for page in record['layout']['pages'] for t in page['tiles']
                          if (t.get('appearance') or {}).get('label') == 'Probe')
        for label in ('Renamed', 'Probe'):
            start_name = len(self.lines)
            probe_tile['appearance']['label'] = label
            compiled = send_layout.compile_tiles(record['layout'], grid)
            await self.sender.synchronize(self.inbox.object_id, record, region, values(1), bars)
            await self.until(lambda l: probe(l, 'tile=0 create') and f'name=[{label}]' in l, 10,
                             f'tile 0 made again with its new name {label}', start_name)
        # Boot came before the harness listened: the probe repeats what it heard then with every tile it makes.
        status = await self.until(lambda l: probe(l, 'status ready='), 10, 'the probe status', start)
        assert 'ready=1 settings=5 interval=1' in status, f'the moments of boot: {status}'
        # The probe sets up LATE, as a plugin with hardware does, the priority of the screen's on_boot: no moment of the
        # plugin (on_ready, settings, on_interval) came before its setup().
        if 'early=0' not in status:
            self.failures.append(f'a moment of the plugin came before its setup: {status}')
        # No update was shown (the plugin round skips the starting steps, whose 'updating' would call ota_status::wake).
        updates = int(re.search(r'updates=(\d+)', status).group(1))
        if updates:
            self.failures.append(f'before_update was heard {updates} times without an update')
        await self.until(lambda l: probe(l, 'bar read'), 10, 'the bar item was asked', 0)
        await self.render('plugin-page-1')
        # New data: on_state again, with the new number, and no new object.
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values(2), bars)
        await self.until(lambda l: probe(l, 'tile=0 state n=2'), 10, 'tile 0 fed again', start)
        assert said(start, 'tile=0 create') == 0, 'new data made a new tile object'
        # Two days of prices of a quarter of an hour, as the app gives a tile of an entity (Plugins.entity_part): the
        # whole 2.6 KB reaches the plugin, 96 a day, and its answer of a mapped command (`answers`) with 96 numbers.
        start = len(self.lines)
        days = json.loads((REPO / 'tests/fixtures/plugins/prices/nordpool_nl.json').read_text())['days']
        prices = lambda day: [round(p / 1000, 3) for p in day['prices']]
        attributes = {'unit_of_measurement': 'EUR/kWh', 'today': prices(days[1]), 'tomorrow': prices(days[0])}
        x = {'state': str(attributes['today'][0]), 'name': 'Electricity price', 'attributes': attributes}
        assert len(json.dumps({'n': 3, **x}, separators=(',', ':'))) <= 2600, 'the prices are larger than a tile may get'
        await self.sender.synchronize(self.inbox.object_id, record, region, values(3, x), bars)
        await self.until(lambda l: probe(l, 'tile=0 state n=3') and 'today=96 tomorrow=96' in l, 10, 'two days of prices', start)
        # The card's own colour (plugin API 0.26, ui::set_card_color): the tile names green, the card wears the screen's
        # green for a card in the pass that follows, and "none" gives the card back.
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values(4, {'card': 'green'}), bars)
        said_card = await self.until(lambda l: probe(l, 'tile=0 card set green'), 10, 'the tile set its card green', start)
        own, named = re.search(r'own=(\w+) named=(\w+)', said_card).groups()
        if own != named or own == 'FFFFFF':
            self.failures.append(f'ui::card_color is not the colour the tile set: {said_card}')
        await self.until(lambda l: probe(l, 'tile=0 tick') and f'ground={own}' in l, 10, 'the card wears the tile\'s colour', start)
        # An instrument's face edge to edge (plugin API 0.28, CardColor::INSTRUMENT): the card wears the INSTRUMENT
        # role's ground, the same that ui::color(theme::INSTRUMENT) gives, dark in the light look too.
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values(4, {'card': 'instrument'}), bars)
        said_dark = await self.until(lambda l: probe(l, 'tile=0 card set instrument'), 10, 'the tile set its card to an instrument', start)
        dark_own = re.search(r'own=(\w+)', said_dark).group(1)
        if dark_own != '0E1621':
            self.failures.append(f'CardColor::INSTRUMENT is not the instrument\'s ground: {said_dark}')
        await self.until(lambda l: probe(l, 'tile=0 tick') and f'ground={dark_own}' in l, 10, 'the card wears the instrument', start)
        start = len(self.lines)
        await self.sender.synchronize(self.inbox.object_id, record, region, values(5, {'card': 'none'}), bars)
        back = await self.until(lambda l: probe(l, 'tile=0 card set none'), 10, 'the tile gave its card back', start)
        plain = re.search(r'own=(\w+)', back).group(1)
        await self.until(lambda l: probe(l, 'tile=0 tick') and f'ground={plain}' in l, 10, 'the card is the person\'s again', start)
        if plain == own:
            self.failures.append(f'the card kept the tile\'s colour after CardColor::NONE: {back}')
        # In a section whose tiles follow its contrast (docs/THEME.md "A card's look"), on a board that draws sections: the
        # probe's card is in the other look, so ui::card_color answers in that look (green's dark value on the light
        # screen), the card wears it, an instrument's face is the instrument's in that look, and out of the section the
        # card is the screen's again. A section's header changes the card's room, so the card is made anew in its look
        # (create, not on_theme).
        if 'sections' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board].get('modules', []):
            import copy
            following = copy.deepcopy(record)
            following['layout']['pages'][0]['sections'] = [{'id': '5ec9000000000001', 'title': 'Following', 'contrast': True,
                'contrastTiles': True, 'placement': {'row': 0, 'column': 0, 'columns': 1, 'rows': 1}}]
            start = len(self.lines)
            await self.sender.synchronize(self.inbox.object_id, following, region, values(6, {'card': 'green'}), bars)
            told = await self.until(lambda l: probe(l, 'tile=0 card set green'), 10, 'the tile set its card green, following', start)
            if 'own=243A26' not in told:
                self.failures.append(f'ui::card_color in a following section is not green in the other look: {told}')
            await self.until(lambda l: probe(l, 'tile=0 tick') and 'ground=243A26' in l, 10, 'the card wears green in the other look', start)
            # A plugin-wide moment (on_interval) paints a role onto a part of the tile: the other look's INK in here.
            await self.until(lambda l: probe(l, 'interval painted tile=0 ink=DADADA'), 10, 'on_interval paints in the card\'s look', start)
            start = len(self.lines)
            await self.sender.synchronize(self.inbox.object_id, following, region, values(7, {'card': 'instrument'}), bars)
            told = await self.until(lambda l: probe(l, 'tile=0 card set instrument'), 10, 'an instrument, following', start)
            if 'own=0B1119' not in told:
                self.failures.append(f'an instrument\'s face in a following section is not the instrument in the other look: {told}')
            start = len(self.lines)
            await self.sender.synchronize(self.inbox.object_id, record, region, values(8, {'card': 'none'}), bars)
            await self.until(lambda l: probe(l, 'tile=0 tick') and f'ground={plain}' in l, 10, 'the card is the screen\'s again', start)
            await self.until(lambda l: probe(l, 'interval painted tile=0 ink=1B1B1B'), 10, 'on_interval paints in the screen\'s look again', start)
            self.warnings.append('plugin card in a following section: green and the instrument in the other look, back again')
        # Light and dark: on_theme, once each way.
        start = len(self.lines)
        self.client.switch_command(self.dark_switch.key, True)
        await self.until(lambda l: probe(l, 'tile=0 theme dark=1'), 10, 'dark', start)
        await self.render('plugin-page-1-dark')
        self.client.switch_command(self.dark_switch.key, False)
        await self.until(lambda l: probe(l, 'tile=0 theme dark=0'), 10, 'light again', start)
        # Pictures on the tile (plugin API 0.10): an address in the data gives the probe's two places a picture, the card
        # asks for both as one picture (one question of their places, an address and a fit each, as picture_question
        # reads it), the harness answers with a poster in both places, and the pieces land on the places.
        start = len(self.lines)
        since = len(calls)
        poster = 'https://image.tmdb.org/t/p/w342/probe.jpg'
        tile_asked = lambda: [(call, read) for call, read in self.unanswered(calls, since)
                              if read.owner.kind == 'plugin_tile' and read.owner.key == 'plugin:host_probe.probe']
        await self.sender.synchronize(self.inbox.object_id, record, region, values(3, {**x, 'picture': poster}), bars)
        await self.until(lambda l: probe(l, 'tile=0 picture set'), 10, 'the picture was set', start)
        shown = await self.until(lambda l: probe(l, 'tile=0 pictures='), 10, 'whether the host shows pictures', 0)
        # A board without pictures (the CYD) has the calls and lays the tile out without places: it asks for nothing.
        if 'pictures=0' in shown:
            await asyncio.sleep(2)
            questions = [read.data for _, read in tile_asked()]
            assert not questions, f'a board without pictures asked for the plugin tile\'s pictures: {questions}'
            self.warnings.append('pictures: none on this board (pictures=0), no question asked')
        else:
            served = {'posters': 0}
            async def answer_posters():
                answered = 0
                for call, read in tile_asked():
                    sources = [source.text for source in read.question.sources]
                    fits = [place.fit for place in read.question.places]
                    assert sources == [poster, poster] and fits == ['cover', 'within'], f'the places asked for {sources} as {fits}'
                    raw = porch(300, 450)
                    body, _ = painted(read.question, [raw, raw])
                    url = self.pictures.url(f'{self.item.key}-posters-{served["posters"]}.bmp', body)
                    served['posters'] += 1
                    await self.reply(read, url)
                    call.data['_answered'] = '1'
                    answered += 1
                return answered
            answered = 0
            for _ in range(24):
                await asyncio.sleep(0.5)
                answered += await answer_posters()
                if answered and any('tile 0: picture loaded' in l for l in self.lines[start:]):
                    break
            assert answered, 'the plugin tile did not ask for its pictures'
            await self.until(lambda l: 'tile 0: picture loaded' in l, 10, 'the pictures of tile 0 loaded', start)
            await asyncio.sleep(0.8)
            shot = await self.render('plugin-pictures')
            # The place must show the poster, not the card or its block: a loaded picture that draws nothing passed once.
            at = await self.until(lambda l: probe(l, 'tile=0 place0 '), 10, 'where the first place lies', start)
            x1, y1, x2, y2 = (int(n) for n in at.rsplit(' ', 1)[1].split(','))
            inner = shot.convert('RGB').crop((x1 + 2, y1 + 2, x2 - 1, y2 - 1))
            colours = inner.getcolors(1 << 16) or []
            assert len(colours) > 12, f'the first place shows {len(colours)} colours at {x1},{y1}-{x2},{y2}, not the poster'
            if os.environ.get('KEPT_PAGES_HOST') == '1':
                # Another address (a carousel that turned): with the store the places keep the poster they show until the
                # next picture is here, no flash of blocks; then the next one comes the same way.
                poster = 'https://image.tmdb.org/t/p/w342/probe-next.jpg'
                start, since = len(self.lines), len(calls)
                await self.sender.synchronize(self.inbox.object_id, record, region, values(3, {**x, 'picture': poster}), bars)
                await self.until(lambda l: probe(l, 'tile=0 picture set ' + poster), 10, 'the next picture was set', start)
                # Until the card asked for the next picture: before that it shows the last one anyway.
                for _ in range(40):
                    if any(poster in [source.text for source in read.question.sources] for _, read in tile_asked()):
                        break
                    await asyncio.sleep(0.25)
                else:
                    raise AssertionError('the card did not ask for its next picture')
                await asyncio.sleep(0.8)
                held = (await self.render('plugin-pictures-next', keep=False)).convert('RGB').crop((x1 + 2, y1 + 2, x2 - 1, y2 - 1))
                kept = len(held.getcolors(1 << 16) or [])
                assert kept > 12, f'the first place shows {kept} colours while the next picture comes: it did not keep its poster'
                more = 0
                for _ in range(24):
                    await asyncio.sleep(0.5)
                    more += await answer_posters()
                    if more and any('tile 0: picture loaded' in l for l in self.lines[start:]):
                        break
                assert more, 'the plugin tile did not ask for its next picture'
                answered += more
            self.warnings.append(f'pictures: {answered} question(s) of the plugin tile answered with an atlas of two posters')
        # The question the first tile asked: the app's answer reaches on_message (the harness stands in for the app).
        sent = next((c for c in calls if c.service == 'esphome.screen_plugin'), None)
        assert sent and sent.data.get('plugin') == 'host_probe' and sent.data.get('inbox'), f'no question from the plugin: {calls}'
        body = json.loads(sent.data['body'])
        start = len(self.lines)
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'re': body['re'], 'ok': True, 'result': {'events': 2}}})
        await self.until(lambda l: probe(l, f'message re={body["re"]} ok=1') and '"events":2' in l, 10, 'the answer reached on_message', start)
        start = len(self.lines)
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'re': body['re'], 'ok': True, 'result': {
            'prices': days[1]['prices'], 'start': 1791410400}}})
        await self.until(lambda l: probe(l, f'message re={body["re"]} ok=1 prices=96'), 10, 'a mapped answer of 96 prices', start)
        # A tap on the plugin tile: on_press as the finger lands (plugin API 0.11), then through the touch guard to on_tap;
        # the plugin opens its card.
        start = len(self.lines)
        tile = (await self.navigation_state())['tile']
        since = len(calls)
        await self.tap(*tile)
        tapped = await self.until(lambda l: probe(l, 'tile=0 tap'), 10, 'on_tap', start)
        # The action of several fields (plugin API 0.12) as Home Assistant's ESPHome integration gets it: the texts in
        # `data` as they are, the rest in `data_template` as literals Home Assistant reads back into their types, and
        # none of it a template, though two texts hold Jinja.
        await self.until(lambda l: probe(l, 'tile=0 action sent=1 refused=1'), 10, 'the action of several fields', start)
        for _ in range(20):
            played = [c for c in calls[since:] if c.service == 'music_assistant.play_media']
            if played:
                break
            await asyncio.sleep(0.25)
        assert len(played) == 1, f'the action of several fields reached Home Assistant {len(played)} times'
        data, rendered = dict(played[0].data), dict(played[0].data_template)
        assert data == {'entity_id': 'media_player.probe', 'media_id': '1989', 'media_type': 'album',
                        'artist': "{{ states('lock.door') }}"}, f'the texts of the action: {data}'
        def home_assistant_reads(text):
            # helpers/template: a template only with {{, {% or {#; else the text read as a Python literal (_parse_result).
            import ast
            assert not any(mark in text for mark in ('{{', '{%', '{#')), f'{text} would run as a template'
            try:
                return ast.literal_eval(text)
            except (ValueError, SyntaxError):
                return text
        read = {key: home_assistant_reads(text) for key, text in rendered.items()}
        assert read == {'volume': 0.4, 'radio_mode': False, 'ids': ['a', '{% b %}'], 'extra': {'none': None}}, \
            f'Home Assistant reads the values of the action as {read} (from {rendered})'
        self.warnings.append(f'action of several fields: {len(data)} texts and {len(rendered)} values, typed as sent')
        # Where the finger was (plugin API 0.10): in the tile's own pixels, so within its drawing area.
        made = next(l for l in self.lines if probe(l, 'tile=0 create'))
        tw, th = (int(v) for v in re.search(r'create (\d+)x(\d+)', made).groups())
        tx, ty = (int(v) for v in re.search(r'at=(-?\d+),(-?\d+)', tapped).groups())
        if not (0 <= tx < tw and 0 <= ty < th):
            self.failures.append(f'the tap point {tx},{ty} is not within the tile\'s {tw}x{th}: {tapped}')
        await self.until(lambda l: probe(l, 'press'), 10, 'on_press', start)
        await self.until(lambda l: probe(l, 'card open') and 'tile=0' in l, 10, 'the card opened', start)
        await self.until(lambda l: probe(l, 'card tick'), 10, 'the card ticked', start)
        # Pictures on the card (plugin API 0.13): its place asks for its picture as a plugin tile's do, as a card's
        # (owner plugin_card, with the entity it shows), the harness answers as the app does, and the piece lands on the
        # place. A board without pictures lays the card out without the place and asks for nothing.
        kept = os.environ.get('KEPT_PAGES_HOST') == '1'
        card_shows = await self.until(lambda l: probe(l, 'card pictures='), 10, 'whether the card shows pictures', start)
        card_asked = lambda since: [read for _, read in self.unanswered(calls, since) if read.owner.kind == 'plugin_card']
        async def card_picture(since, of):
            for _ in range(24):
                questions = card_asked(since)
                if questions:
                    break
                await asyncio.sleep(0.5)
            assert questions, 'the card did not ask for its picture'
            read = questions[-1]
            assert read.owner.key == 'plugin:host_probe.detail' and read.owner.of == of, f'the card asked as {read.data}'
            assert [source.text for source in read.question.sources] == ['https://image.tmdb.org/t/p/w342/probe-card.jpg'], \
                f'the card asked for {read.data}'
            raw = porch(400, 400)
            body, _ = painted(read.question, [raw])
            url = self.pictures.url(f'{self.item.key}-card-{since}.bmp', body)
            await self.reply(read, url)
        if 'pictures=0' in card_shows:
            await asyncio.sleep(2)
            questions = [read.data for read in card_asked(since)]
            assert not questions, f'a board without pictures asked for the card\'s picture: {questions}'
            self.warnings.append('card pictures: none on this board (pictures=0), no question asked')
        else:
            await card_picture(since, '')
            await self.until(lambda l: 'card plugin:host_probe.detail: its pictures are shown' in l, 10, 'the card\'s picture shown', start)
            await asyncio.sleep(0.8)
            shot = await self.render('plugin-card-picture')
            at = await self.until(lambda l: probe(l, 'card place '), 10, 'where the card\'s place lies', start)
            x1, y1, x2, y2 = (int(n) for n in at.rsplit(' ', 1)[1].split(','))
            colours = shot.convert('RGB').crop((x1 + 2, y1 + 2, x2 - 1, y2 - 1)).getcolors(1 << 16) or []
            assert len(colours) > 12, f'the card\'s place shows {len(colours)} colours at {x1},{y1}-{x2},{y2}, not its picture'
            if kept:
                stored = await self.until(lambda l: 'store:' in l and 'pcard' in l, 10, 'the card\'s picture in the store', start)
                self.warnings.append(f'card picture kept: {stored.split("store:", 1)[1].strip()[:80]}')
            self.warnings.append('card pictures: asked once, answered as pcard, shown on its place')
            # A popup over the card with pictures of its own: each is an owner of the loader, so the card keeps its
            # picture while the popup comes, shows and goes, and asks for nothing again.
            start_popup, since_popup = len(self.lines), len(calls)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_picture'}})
            for _ in range(24):
                questions = [read for _, read in self.unanswered(calls, since_popup) if read.owner.kind == 'plugin_card'
                             and read.owner.key == 'plugin:host_probe.shot']
                if questions:
                    break
                await asyncio.sleep(0.5)
            assert questions, 'the popup over the card did not ask for its picture'
            body, _ = painted(questions[-1].question, [porch(400, 400)])
            await self.reply(questions[-1], self.pictures.url(f'{self.item.key}-popup-over-card.bmp', body))
            await self.until(lambda l: probe(l, 'picture popup shown '), 10, 'the popup\'s picture over the card', start_popup)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_close'}})
            await self.until(lambda l: probe(l, 'picture popup destroy'), 10, 'the popup over the card closed', start_popup)
            await asyncio.sleep(1.5)
            again = [read.data for _, read in self.unanswered(calls, since_popup) if read.owner.kind == 'plugin_card'
                     and read.owner.key == 'plugin:host_probe.detail']
            assert not again, f'the card asked again for its picture after a popup over it: {again}'
            assert not [l for l in self.lines[start_popup:] if probe(l, 'card destroy')], 'the popup closed the card'
            shot = await self.render('plugin-card-after-popup')
            colours = shot.convert('RGB').crop((x1 + 2, y1 + 2, x2 - 1, y2 - 1)).getcolors(1 << 16) or []
            assert len(colours) > 12, f'after a popup over it the card\'s place shows {len(colours)} colours, not its picture'
            self.warnings.append('card pictures: kept through a popup with pictures over the card')
        await self.render('plugin-card')
        # A tap on the card's room (plugin API 0.12): on_tap through the touch filter, where in the card's own pixels;
        # a tap on another spot right after it counts too (a list's next row), the same spot again is a bounce.
        room = await self.until(lambda l: probe(l, 'card room '), 10, 'where the card\'s room lies', start)
        x1, y1, x2, y2 = (int(n) for n in room.rsplit(' ', 1)[1].split(','))
        start = len(self.lines)
        await self.tap((x1 + x2) // 2, (y1 + y2) // 2)
        await self.tap((x1 + x2) // 2, y1 + (y2 - y1) // 4)
        await asyncio.sleep(1.0)
        taps = [re.search(r'card tap at=(-?\d+),(-?\d+)', l) for l in self.lines[start:] if probe(l, 'card tap at=')]
        assert len(taps) == 2, f'the card heard {len(taps)} taps of two on two spots'
        for tap in taps:
            cx, cy = int(tap.group(1)), int(tap.group(2))
            if not (0 <= cx <= x2 - x1 and 0 <= cy <= y2 - y1):
                self.failures.append(f'the card\'s tap point {cx},{cy} is not within its room {x2 - x1}x{y2 - y1}')
        self.warnings.append(f'card taps: {[(t.group(1), t.group(2)) for t in taps]} in a room of {x2 - x1}x{y2 - y1}')
        start = len(self.lines)
        await self.call('render_close_cards')
        await self.until(lambda l: probe(l, 'card destroy'), 10, 'the card closed', start)
        await self.until(lambda l: probe(l, 'cards_closed'), 10, 'on_cards_closed', start)
        # The card's picture leaves the store with the card (plugin API 0.13).
        if kept and 'pictures=1' in card_shows:
            gone = await self.until(lambda l: 'store:' in l and 'pcard' not in l, 10, 'the card\'s picture freed', start)
            self.warnings.append(f'card closed, store: {gone.split("store:", 1)[1].strip()[:80]}')
        # The tap action on the sensor tile: a short tap runs the plugin's action with the tile's entity.
        start = len(self.lines)
        since_action = len(calls)
        await self.call('render_tile_center', index=sensor)
        line = await self.until(lambda l: f'tile_center index={sensor}' in l, 5, 'the sensor tile', start)
        x, y = (int(v) for v in re.search(r'x=(-?\d+) y=(-?\d+)', line).groups())
        assert x >= 0 and y >= 0, 'the sensor tile is not on the glass'
        await self.tap(x, y)
        await self.until(lambda l: probe(l, 'tap_action entity=[sensor.hall]'), 10, 'the tap action', start)
        await self.until(lambda l: probe(l, 'card open') and 'entity=[sensor.hall]' in l, 10, 'the action opened the card', start)
        # Opened again, for an entity this time: it asks again, naming it (the app lets it show that entity's pictures).
        if 'pictures=1' in card_shows:
            await card_picture(since_action, 'sensor.hall')
            await self.until(lambda l: 'card plugin:host_probe.detail: its pictures are shown' in l, 10, 'the card\'s picture shown again', start)
            if kept:
                await self.until(lambda l: 'store:' in l and 'pcard' in l, 10, 'the card\'s picture in the store again', start)
                start = len(self.lines)
        await self.call('render_close_cards')
        await self.until(lambda l: probe(l, 'card destroy'), 10, 'the card closed again', start)
        if kept and 'pictures=1' in card_shows:
            await self.until(lambda l: 'store:' in l and 'pcard' not in l, 10, 'the card\'s picture freed again', start)
        # Page 2 and back: the tile there lives, and the one on page 1 ticks again afterwards; on a board without
        # PSRAM the card is made anew, on one with it the kept card simply shows again.
        start = len(self.lines)
        await self.call('render_page', page=1)
        await self.page_done(1)
        await self.until(lambda l: probe(l, f'tile={second} tick'), 10, 'the tile on page 2 ticked', start)
        await self.render('plugin-page-2')
        start = len(self.lines)
        await self.call('render_page', page=0)
        await self.page_done(0)
        await self.until(lambda l: probe(l, 'tile=0 tick'), 10, 'tile 0 ticked after the page came back', start)
        tiles_said = lambda text: sum(probe(l, text) and 'tile=' in l for l in self.lines)   # the tiles', not the card's
        creates, destroys = tiles_said('create'), tiles_said('destroy')
        assert 1 <= creates - destroys <= 2, f'{creates} tile objects made, {destroys} deleted: a leak or a card that went'
        self.warnings.append(f'tile objects: {creates} made, {destroys} deleted over two page changes')
        # Standby and back: on_standby both ways.
        if 'render_standby' in self.services:
            start = len(self.lines)
            await self.call('render_standby', enter=1)
            await self.until(lambda l: probe(l, 'standby dark=1'), 10, 'on_standby(true)', start)
            await self.call('render_standby', enter=0)
            await self.until(lambda l: probe(l, 'standby dark=0'), 10, 'on_standby(false)', start)
            # A plugin wakes the screen as Home Assistant's Wake button does (tessera::wake, plugin API 0.16): the same
            # script (wake_from) with the plugin's name in the log, and the plugin hears the screen come back. On a lit
            # screen it only counts the standby time from now.
            start = len(self.lines)
            await self.call('render_standby', enter=1)
            await self.until(lambda l: probe(l, 'standby dark=1'), 10, 'on_standby(true) before the plugin wakes it', start)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'wake'}})
            await self.until(lambda l: 'Wake from plugin host_probe, screen in standby' in l, 10, 'tessera::wake took wake_from', start)
            await self.until(lambda l: probe(l, 'standby dark=0'), 10, 'on_standby(false) after tessera::wake', start)
            start = len(self.lines)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'wake'}})
            await self.until(lambda l: 'Wake from plugin host_probe, screen on' in l, 10, 'tessera::wake on a lit screen', start)
            # How far the camera turns its picture (tessera::camera_turn, plugin API 0.19): 0 on a board that mounts no
            # camera upside down, lying down as built.
            start = len(self.lines)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'camera_turn'}})
            await self.until(lambda l: probe(l, 'camera_turn=0'), 10, 'tessera::camera_turn on a board lying down', start)
        await self.call('render_page', page=0)
        await self.page_done(0)
        # A card that closes itself, or opens another in its place, from inside one of its own calls (the probe's
        # closer, asked for by a message): the host goes on with a card only while it is still the one shown, and
        # deletes a card that closed only once the call it closed in returned, so its "gone" follows that call's "end".
        async def closer(mode, end, tile=-1, action=None):
            start = len(self.lines)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': mode, 'tile': tile}})
            await self.until(lambda l: probe(l, f'do {mode}'), 10, f'the closer {mode} asked', start)
            if action:
                await action(start)
            await self.until(lambda l: probe(l, f'closer gone mode={mode}'), 10, f'the closer {mode} closed', start)
            await asyncio.sleep(1.5)   # a tick and more: nothing reaches a card that closed
            said = [l[l.index('closer '):] for l in self.lines[start:] if probe(l, 'closer ')]
            gone = next(i for i, l in enumerate(said) if l.startswith('closer gone'))
            assert gone > 0 and said[gone - 1].startswith(f'closer {end} end alive=1'), \
                f'the closer {mode} was deleted inside its own call: {said}'
            assert len(said) == gone + 1, f'the closer {mode} was called after it closed: {said[gone + 1:]}'
            return start
        await closer('close_in_open', 'open')
        await closer('close_in_state', 'state')
        await closer('close_in_tick', 'tick')
        async def new_data(start):
            await self.until(lambda l: probe(l, 'closer tick end'), 10, 'the closer ticked', start)
            await self.sender.synchronize(self.inbox.object_id, record, region, values(5), bars)
        await closer('close_on_change', 'state', tile=0, action=new_data)
        async def dark(start):
            await self.until(lambda l: probe(l, 'closer tick end'), 10, 'the closer ticked', start)
            self.client.switch_command(self.dark_switch.key, True)
        start = await closer('close_in_theme', 'theme', action=dark)
        self.client.switch_command(self.dark_switch.key, False)
        await self.until(lambda l: probe(l, 'tile=0 theme dark=0'), 10, 'light after the closer', start)
        async def back(start):
            line = await self.until(lambda l: probe(l, 'closer back_key'), 10, 'the closer back key', start)
            await self.tap(*(int(v) for v in re.search(r'x=(-?\d+) y=(-?\d+)', line).groups()))
            await self.until(lambda l: probe(l, 'card open') and 'entity=[back]' in l, 10, 'on_back opened the card', start)
        start = await closer('back_opens', 'back', action=back)
        # The card on_back opened stays: Back closed neither it nor the closer a second time.
        assert said(start, 'card destroy') == 0, 'Back closed the card on_back opened'
        await self.until(lambda l: probe(l, 'card tick'), 10, 'the card on_back opened ticks', start)
        start = len(self.lines)
        await self.call('render_close_cards')
        await self.until(lambda l: probe(l, 'card destroy'), 10, 'the card on_back opened closed', start)
        self.warnings.append('closer: closed in open, on_state, on_tick, new data, the look, and Back that opens a card')
        # A popup (plugin API 0.18): the alert's card over the page with the probe's words in it, which lives (its
        # interval and clock), takes a tap on the card where the finger was, goes on a tap beside it (on_dismiss first),
        # when its plugin closes it (no on_dismiss), when it closes itself inside its own on_tap (deleted only after that
        # call) and when an alert comes; showing one lights the screen as tessera::wake does.
        async def popup(mode='popup'):
            start = len(self.lines)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': mode}})
            line = await self.until(lambda l: probe(l, 'popup open '), 10, f'{mode}: the popup opened', start)
            w, h, x, y = (int(v) for v in re.search(r'open (\d+)x(\d+) at=(-?\d+),(-?\d+)', line).groups())
            await self.until(lambda l: probe(l, 'popup interval'), 10, f'{mode}: the popup\'s interval', start)
            await self.until(lambda l: probe(l, 'popup tick'), 10, f'{mode}: the popup\'s clock', start)
            assert any('Wake from plugin host_probe' in l for l in self.lines[start:]), f'{mode}: showing it woke nothing'
            key = next(l for l in self.lines[start:] if 'Popup of host_probe shows' in l)
            self.popup_key = tuple(int(v) for v in re.search(r'close key at (-?\d+),(-?\d+)', key).groups())
            return start, (x + w // 3, y + 6)   # on its first line: the card is only as high as what it shows
        start, middle = await popup()
        await self.render('plugin-popup')
        await self.tap(*middle)
        await self.until(lambda l: probe(l, 'popup tap at='), 10, 'a tap on the popup', start)
        tapped_at = next(l for l in self.lines[start:] if probe(l, 'popup tap at='))
        assert 'at=-1,-1' not in tapped_at, f'the popup\'s tap said no place: {tapped_at}'
        assert said(start, 'popup destroy') == 0, 'a tap on the popup closed it'
        await self.tap(4, 4)
        await self.until(lambda l: probe(l, 'popup destroy'), 10, 'a tap beside the popup closed it', start)
        assert said(start, 'popup dismiss') == 1, 'the popup a tap beside closed heard no on_dismiss'
        start, middle = await popup()
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_close'}})
        await self.until(lambda l: probe(l, 'popup shown=0'), 10, 'close_popup closed it', start)
        await self.until(lambda l: probe(l, 'popup destroy'), 10, 'the closed popup deleted', start)
        assert said(start, 'popup dismiss') == 0, 'close_popup called on_dismiss'
        start, middle = await popup('popup_self')
        await self.tap(*middle)
        await self.until(lambda l: probe(l, 'popup destroy'), 10, 'the popup that closed itself deleted', start)
        said_now = [l[l.index('popup '):] for l in self.lines[start:] if probe(l, 'popup ')]
        assert said_now.index('popup destroy') > said_now.index('popup tap end'), \
            f'the popup was deleted inside its own on_tap: {said_now}'
        # Its close key, the round key of every card's top bar, in the card's top right corner.
        start, middle = await popup()
        await self.render('plugin-popup-key')
        await self.tap(*self.popup_key)
        await self.until(lambda l: probe(l, 'popup destroy'), 10, 'the close key closed the popup', start)
        assert said(start, 'popup dismiss') == 1, 'the popup its close key closed heard no on_dismiss'
        assert said(start, 'popup tap at=') == 0, 'the close key reached the popup as a tap'
        # A popup lights a screen in standby, as tessera::wake does.
        if 'render_standby' in self.services:
            start = len(self.lines)
            await self.call('render_standby', enter=1)
            await self.until(lambda l: probe(l, 'standby dark=1'), 10, 'on_standby(true) before the popup', start)
            await popup()
            await self.until(lambda l: 'Wake from plugin host_probe, screen in standby' in l, 10, 'the popup woke the screen', start)
            await self.until(lambda l: probe(l, 'standby dark=0'), 10, 'on_standby(false) after the popup', start)
            assert said(start, 'popup destroy') == 0, 'the screen that woke closed its popup'
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_close'}})
            await self.until(lambda l: probe(l, 'popup destroy'), 10, 'the popup after standby closed', start)
        start, middle = await popup()
        await self.call('show_alert', title='Over the popup', subtitle='', icon='', color='', button_text='', timeout=0,
                        flash=False)
        await self.until(lambda l: probe(l, 'popup destroy'), 10, 'an alert closed the popup', start)
        assert said(start, 'popup dismiss') == 1, 'the popup an alert closed heard no on_dismiss'
        await self.call('dismiss_alert')
        self.warnings.append('popup: shown, ticked, tapped, closed beside, by its key, by its plugin, by itself and by an '
                             'alert; it woke a screen in standby')
        # A popup with an id of the manifest's `popups` (plugin API 0.27): its place asks for its picture as a card's
        # does (owner plugin_card, the popup's key), the harness answers as the app does, and the piece lands on the
        # place; on an instrument's ground (dark in both looks) a mark turned along a course (ui::rotate).
        start, since = len(self.lines), len(calls)
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_picture'}})
        made = await self.until(lambda l: probe(l, 'instrument ground='), 10, 'the picture popup opened', start)
        ground, ink, turned, pulsed, stilled = re.search(r'ground=(\w+) ink=(\w+) turned=(-?\d+) pulsed=(-?\d+) stilled=(-?\d+)', made).groups()
        if turned != '900' or ground == ink:
            self.failures.append(f'ui::rotate or the instrument roles: {made}')
        # A turned part keeps its turn through ui::animate and ui::still (a plane's icon that blinks keeps its course).
        if pulsed != '900' or stilled != '900':
            self.failures.append(f'a turned part lost its turn to ui::animate or ui::still: {made}')
        if 'pictures=1' in (await self.until(lambda l: probe(l, 'picture popup open pictures='), 10, 'its pictures', start)):
            for _ in range(24):
                questions = [read for _, read in self.unanswered(calls, since) if read.owner.kind == 'plugin_card'
                             and read.owner.key == 'plugin:host_probe.shot']
                if questions:
                    break
                await asyncio.sleep(0.5)
            assert questions, 'the popup did not ask for its picture'
            read = questions[-1]
            body, _ = painted(read.question, [porch(400, 400)])
            await self.reply(read, self.pictures.url(f'{self.item.key}-popup.bmp', body))
            shown = await self.until(lambda l: probe(l, 'picture popup shown '), 10, 'the popup\'s picture shown', start)
            await asyncio.sleep(0.6)
            shot = await self.render('plugin-popup-picture')
            x1, y1, x2, y2 = (int(n) for n in shown.rsplit(' ', 1)[1].split(','))
            colours = shot.convert('RGB').crop((x1 + 2, y1 + 2, x2 - 1, y2 - 1)).getcolors(1 << 16) or []
            assert len(colours) > 12, f'the popup\'s place shows {len(colours)} colours, not its picture'
            self.warnings.append('popup pictures: asked as a card\'s with the popup\'s key, shown on its place')
        else:
            self.warnings.append('popup pictures: none on this board (pictures=0)')
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_close'}})
        await self.until(lambda l: probe(l, 'picture popup destroy'), 10, 'the picture popup closed', start)
        # A popup that closes itself as it hears of its first picture: it hears of nothing more (its second place is never
        # told of), its places are not read again, and the screen goes on.
        if 'pictures=1' in (await self.until(lambda l: probe(l, 'picture popup open pictures='), 10, 'its pictures', start)):
            start, since = len(self.lines), len(calls)
            await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_picture_close'}})
            await self.until(lambda l: probe(l, 'picture popup open pictures='), 10, 'the closing popup opened', start)
            for _ in range(24):
                questions = [read for _, read in self.unanswered(calls, since) if read.owner.kind == 'plugin_card'
                             and read.owner.key == 'plugin:host_probe.shot']
                if questions:
                    break
                await asyncio.sleep(0.5)
            assert questions, 'the closing popup did not ask for its pictures'
            read = questions[-1]
            body, _ = painted(read.question, [porch(400, 400), porch(200, 200)])
            await self.reply(read, self.pictures.url(f'{self.item.key}-popup-close.bmp', body))
            await self.until(lambda l: probe(l, 'picture popup closes in on_picture'), 10, 'the popup closed in on_picture', start)
            await self.until(lambda l: probe(l, 'picture popup destroy'), 10, 'the popup that closed itself went', start)
            await asyncio.sleep(1.0)
            heard = [l for l in self.lines[start:] if probe(l, 'picture popup heard ')]
            assert len(heard) == 1, f'a popup that closed in on_picture heard more: {heard}'
            self.warnings.append('popup pictures: one that closes in on_picture hears nothing more')
        # A part's turn through ui::animate and ui::still, and none kept for a part that is gone (plugin_api.h, ui::rotate).
        start = len(self.lines)
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'turns'}})
        line = await self.until(lambda l: probe(l, 'turns pulsing='), 10, 'the turns of parts', start)
        got = dict(re.findall(r'(\w+)=([\d,]+)', line.split('turns ', 1)[1]))
        before, after, end = (int(n) for n in got['kept'].split(','))
        if (got['pulsing'], got['pulsed'], got['spun'], got['again'], got['unturned']) != ('900', '900', '900', '1800', '0') \
                or after != before or end != before - 3:
            self.failures.append(f'a part\'s turn through animate and still, or the turns kept: {line}')
        self.warnings.append(f'part turns: {line.split("turns ", 1)[1]}')
        # A popup without an id may make a place, but it has no pictures: it asks for nothing.
        start, since = len(self.lines), len(calls)
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_place'}})
        await self.until(lambda l: probe(l, 'do popup_place shown=1'), 10, 'the popup without an id', start)
        await asyncio.sleep(2.5)
        asked = [read.data for _, read in self.unanswered(calls, since) if read.owner.kind == 'plugin_card']
        assert not asked, f'a popup without an id asked for pictures: {asked}'
        await self.send({'v': 2, 'op': 'plugin', 'p': 'host_probe', 'm': {'do': 'popup_close'}})
        await self.until(lambda l: probe(l, 'popup destroy'), 10, 'the popup without an id closed', start)
        self.warnings.append('popup without an id: its place asks for nothing')
        # A slot that goes from the plugin tile to a plain card lets the plugin's object go at once (plugin_api.h), not
        # when the slot next draws a custom card; page 2 and back still show their plugin tiles, kept or made anew.
        start = len(self.lines)
        tiles = [dict(entity='sensor.hall', name='Hall', slot=0),
                 dict(entity='plugin:host_probe.probe', name='Moved', slot=1, options={'plugin': {'word': 'Moved'}}),
                 dict(entity='plugin:host_probe.probe', name='Second', slot=grid.slots, options={'plugin': {'word': 'Two'}})]
        record = send_layout.migrate_legacy(dict(title='Plugins', tiles=tiles), grid)
        compiled = send_layout.compile_tiles(record['layout'], grid)
        moved = next(i for i, tile in enumerate(compiled) if tile['name'] == 'Moved')
        second = next(i for i, tile in enumerate(compiled) if tile['name'] == 'Second')
        assert moved != 0, 'the plain card takes the first tile of the new layout'
        bars = [[{'k': 'plugin', 't': 'plugin:host_probe.mark'}, {'k': 'clock'}] for _ in record['layout']['pages']]
        await self.sender.synchronize(self.inbox.object_id, record, region, [
            {'v': 1, 'op': 'state', 'i': i, 'entity': tile['entity'], 'name': tile['name'], 'state': 'ok', 'a': {},
             'o': {'plugin': (tile.get('options') or {}).get('plugin') or {}}, 'x': {'n': 6}}
            if plugin_tile(tile['entity']) else send_layout.state_message(i, tile, states)
            for i, tile in enumerate(compiled)], bars)
        await self.call('render_page', page=0)
        await self.page_done(0)
        await self.until(lambda l: probe(l, f'tile={moved} create') and 'word=[Moved]' in l, 10, 'the moved tile made', start)
        await self.until(lambda l: probe(l, 'tile=0 destroy'), 10, 'the plugin tile let go when its slot shows a plain card', start)
        start = len(self.lines)
        await self.call('render_page', page=1)
        await self.page_done(1)
        await self.until(lambda l: probe(l, f'tile={second} tick'), 10, 'the tile on page 2 after the new layout', start)
        start = len(self.lines)
        await self.call('render_page', page=0)
        await self.page_done(0)
        await self.until(lambda l: probe(l, f'tile={moved} tick'), 10, 'the moved tile ticked after page 2', start)
        assert said(start, 'tile=0 ') == 0, 'the plugin tile that went still hears its moments'
        if 'render_standby' in self.services:
            await self.plugin_savers(calls, probe, said)
        return await self.self_test()

    async def plugin_savers(self, calls, probe, said):
        """A plugin's screensaver (plugin API 0.14, docs/PLUGINS.md "A screensaver") on the real firmware: the probe's
        face of the clock, its face of the music with the cover as a place and a key that takes taps, and its step of its
        own, each as the app's word says it (screen_saver.message's `pf`). The hello names them; each shows, hears its
        state and its clock, and goes when the next comes; a tap on the key wishes play or pause, sends the action and
        stays in standby, and without a word from Home Assistant the face goes back; a hold holds; a tap beside it wakes
        the screen and the saver leaves the glass. Every count from the probe's own lines."""
        import picture_question
        mine = next((p for p in self.sender.plugins if p['id'] == 'host_probe'), None)
        assert mine and mine.get('savers') == ['deck', 'dial', 'alarm', 'frame'], f'the hello names the savers {mine}'
        pictured = 'camera' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board]
        async def dimmed():
            if 'render_saver' not in self.services:
                return None
            begin = len(self.lines)
            await self.call('render_saver')
            return SAVER.search(await self.until(lambda l: SAVER.search(l), 10, 'render_saver', begin))[1] == '1'
        await self.call('render_standby', enter=1)
        start = len(self.lines)
        await self.send({'v': 1, 'op': 'saver', 'k': 'clock', 'w': '21°',
                         'pf': {'p': 'plugin:host_probe.dial', 'o': {}, 'x': {'temperature': '21°', 'items': []}}})
        shown = await self.until(lambda l: probe(l, 'saver=dial show'), 10, 'the clock face shown', start)
        assert 'dark=1' in shown, f'a saver is drawn in the dark look whatever the screen\'s: {shown}'
        await self.until(lambda l: probe(l, 'saver=dial state') and '21' in l, 10, 'the clock face hears the temperature', start)
        await self.until(lambda l: probe(l, 'saver=dial tick'), 10, 'the clock face ticks', start)
        await asyncio.sleep(0.6)
        await self.render('plugin-saver-dial')
        if pictured:
            start = len(calls)
            lines = len(self.lines)
            entity = 'media_player.living_room'
            word = {'k': 'media', 'e': entity, 'n': 'Living room', 't': 'Evening Drive', 'x': {'artist': 'Nova Coast', 'pic': 'c0ffee1234'},
                    's': 'playing', 'f': 1 | 4 | 8 | 1024 | 16384}
            contract = {'entity': entity, 'name': 'Living room', 'title': 'Evening Drive', 'artist': 'Nova Coast', 'state': 'playing',
                        'features': 1 | 4 | 8 | 1024 | 16384, 'muted': False, 'picture': 'step:', 'mark': 'c0ffee1234'}
            await self.send({'v': 1, 'op': 'saver', **word, 'pf': {'p': 'plugin:host_probe.deck', 'o': {}, 'x': contract}})
            await self.until(lambda l: probe(l, 'saver=dial destroy'), 10, 'the clock face left for the music', lines)
            key = await self.until(lambda l: probe(l, 'saver=deck key '), 10, 'the music face and its key', lines)
            x1, y1, x2, y2 = (int(n) for n in key.rsplit(' ', 1)[1].split(','))
            # Its cover: asked as a saver's (owner plugin_saver), the source the step's own picture (`step:`), answered
            # as the app does.
            for _ in range(24):
                questions = [read for _, read in self.unanswered(calls, start) if read.owner.kind == 'plugin_saver']
                if questions:
                    break
                await asyncio.sleep(0.5)
            assert questions, 'the music face did not ask for its cover'
            read = questions[-1]
            assert read.owner.key == 'plugin:host_probe.deck' and read.question.sources == (picture_question.Source('step'),), \
                f'the face asked as {read.data}'
            import media_art
            body, _ = painted(read.question, [media_art.png(0, 640)])
            url = self.pictures.url(f'{self.item.key}-psaver.bmp', body)
            await self.reply(read, url)
            await asyncio.sleep(1.5)
            await self.render('plugin-saver-deck')
            # The key: a tap wishes the pause, the action goes, the face hears "paused" at once and the screen stays dark.
            since, lines = len(calls), len(self.lines)
            await self.tap((x1 + x2) // 2, (y1 + y2) // 2)
            await self.until(lambda l: probe(l, 'saver=deck tap') and 'wish=1' in l, 10, 'the tap on the face\'s key', lines)
            await self.until(lambda l: probe(l, 'saver=deck state') and '"state":"paused"' in l, 10, 'the wish shown at once', lines)
            for _ in range(40):
                if any(c.service == 'media_player.media_play_pause' for c in calls[since:]):
                    break
                await asyncio.sleep(0.1)
            else:
                raise RuntimeError('saver: the face\'s key sent no media_play_pause')
            if await dimmed() is False:
                raise RuntimeError('saver: the tap on the face\'s key woke the screen')
            # No word from Home Assistant: the old value comes back (optimistic.h's cap), as Tessera's own keys do.
            await self.until(lambda l: probe(l, 'saver=deck state') and '"state":"playing"' in l, 10, 'the wish back without a word', lines)
            lines = len(self.lines)
            await self.call('render_finger', x=(x1 + x2) // 2, y=(y1 + y2) // 2, down=True)
            await asyncio.sleep(2.0)
            await self.call('render_finger', x=(x1 + x2) // 2, y=(y1 + y2) // 2, down=False)
            await self.until(lambda l: probe(l, 'saver=deck hold'), 10, 'a hold on the face\'s key', lines)
            self.warnings.append('saver face of the music: cover as psaver, a tap wishes and stays in standby, no word puts it back, a hold')
        if pictured:
            # A face over the step's own photo (`backdrop`): the screen asks for the photo as its own face does, the
            # face draws over it on a clear glass, and the photo moves (`mv`).
            start, lines = len(calls), len(self.lines)
            await self.send({'v': 1, 'op': 'saver', 'k': 'photos', 'e': 'saver.photos', 'n': '', 'x': {'pic': 'beef00beef', 'mv': 1},
                             'pf': {'p': 'plugin:host_probe.frame', 'o': {}, 'x': {'picture': 'step:', 'mark': 'beef00beef',
                                                                                     'index': 2, 'count': 9, 'album': 'Family'}}})
            await self.until(lambda l: probe(l, 'saver=frame show'), 10, 'the photo face over its photo', lines)
            for _ in range(24):
                questions = [read for _, read in self.unanswered(calls, start)
                             if read.owner.kind == 'saver' and read.question.sources[0].kind == 'photos']
                if questions:
                    break
                await asyncio.sleep(0.5)
            assert questions, 'the photo under the face was not asked for'
            # A photo set to fill the glass and move slowly, as the add-on paints it (picture_sources.Sources.get): cut
            # larger than the glass when that fits the screen's cap, so the screen moves it.
            body, question = painted(questions[-1].question, [porch(1600, 1200)], [{'fit': 'cover', 'move': True}])
            place = question.places[0]
            with Image.open(io.BytesIO(body)) as sent:
                size = sent.size
            moving = size != (place.w, place.h)
            url = self.pictures.url(f'{self.item.key}-frame.bmp', body)
            await self.reply(questions[-1], url)
            await asyncio.sleep(1.5)
            first = await self.render('plugin-saver-frame')
            await asyncio.sleep(2 * 1.6)
            later = await self.render('plugin-saver-frame-later')
            if moving and first.convert('RGB').tobytes() == later.convert('RGB').tobytes():
                raise RuntimeError('saver: the photo under the face did not move')
            self.warnings.append(f'saver face over its photo: photo {size[0]}x{size[1]}, {"moving" if moving else "still"}')
        lines = len(self.lines)
        await self.send({'v': 1, 'op': 'saver', 'k': 'plugin',
                         'pf': {'p': 'plugin:host_probe.alarm', 'o': {}, 'x': {'state': 'on', 'name': 'Alarm'}}})
        await self.until(lambda l: probe(l, 'saver=alarm show'), 10, 'the step of its own shown', lines)
        await asyncio.sleep(0.6)
        await self.render('plugin-saver-alarm')
        lines = len(self.lines)
        await self.tap(8, 8)
        await self.until(lambda l: probe(l, 'saver=alarm destroy'), 10, 'a tap beside wakes and the saver goes', lines)
        if await dimmed():
            raise RuntimeError('saver: a tap on the glass did not wake the screen')
        made, gone = said(0, 'saver=') and sum(probe(l, ' show ') and 'saver=' in l for l in self.lines), \
            sum(probe(l, 'saver=') and l.rstrip().endswith('destroy') for l in self.lines)
        assert made == gone, f'{made} savers shown, {gone} deleted'
        self.warnings.append(f'plugin savers: {made} shown and deleted, the clock face, the step of its own')

    async def rectangular_tiles(self, grid):
        """Real cards in multi-row cells, beside ordinary neighbors, on every board."""
        if grid.rows < 2: return 0
        checks = 0
        for size in ['tall', *(['square'] if grid.columns >= 2 else [])]:
            examples = ([('light.demo', {'inline': 'slider'}), ('sensor.demo_temperature', {'display': 'graph'}),
                         ('screen.clock', {'display': 'analog'})] if size == 'tall' else
                        [('media_player.demo_sonos', {'controls': 'playback'}), ('climate.demo_ac', {}),
                         ('screen.clock', {'display': 'analog'})])
            states = {**send_layout.demo_states(MOMENT), **send_layout.controls_states(MOMENT)}
            tiles = []
            for page, (entity, options) in enumerate(examples[:grid.pages]):
                slot = page * grid.slots
                tiles.append(dict(entity=entity, name=f'{size} card', slot=slot, options={**options, 'size': size}))
                occupied = set(grid.footprint(slot, size))
                neighbor = next((cell for cell in range(slot, slot + grid.slots) if cell not in occupied), None)
                if neighbor is not None:
                    entity = f'sensor.neighbor_{page}'
                    tiles.append(dict(entity=entity, name='Neighbor', slot=neighbor))
                    states[entity] = {'state': '21', 'attributes': {'unit_of_measurement': '°C'}}
            record = send_layout.migrate_legacy(dict(title='Rectangles', tiles=tiles), grid)
            values = []
            for index, tile in enumerate(send_layout.compile_tiles(record['layout'], grid)):
                message = send_layout.state_message(index, tile, states)
                if tile['entity'] == 'sensor.demo_temperature': message['history'] = {'hours': 24, 'values': [18, 20, 19, 23, 21]}
                values.append(message)
            bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
            region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            checks += await self.self_test()
            for page in range(len(bars)):
                await self.call('render_page', page=page)
                await self.page_done(page)
                await self.render(f'{size}-{page + 1}')
        return checks

    async def media_tiles(self, grid):
        """A player's tile on taller cards (`--only mediatiles`), as a sheet per board (media-sheet.png): every size of
        two rows or more the grid takes up to 3 x 3, its keys alone as before beside its volume and keys (volume_playback,
        media_rows: over the keys on a narrow card, standing at the right on a wide one), and the pair paused, at no volume
        and at full volume, with a long title and its artist, and in Dark mode."""
        from core import span_offered
        if grid.rows < 2: return 0
        sizes = ['tall', *(['square'] if grid.columns >= 2 else [])]
        sizes += [f'{c}x{r}' for r in (2, 3) for c in (1, 2, 3) if span_offered(c, r, grid) and f'{c}x{r}' not in ('1x2', '2x2')]
        def player(state='playing', volume=0.42, title='Evening Drive', artist='Nova Coast', muted=False):
            return {'state': state, 'attributes': {'friendly_name': 'Living room', 'volume_level': volume, 'is_volume_muted': muted,
                    'media_title': title, 'media_artist': artist, 'media_album_name': 'Low Sun', 'supported_features': 8321599}}
        long_title = 'Songs for the Long Way Home, Part Two'
        cases = [(f'{size} keys', size, 'playback', player()) for size in sizes]
        cases += [(f'{size} volume+keys', size, 'volume_playback', player()) for size in sizes]
        for size in sizes[:2]:
            cases += [(f'{size} paused', size, 'volume_playback', player('paused')),
                      (f'{size} no volume', size, 'volume_playback', player(volume=0.0)),
                      (f'{size} full volume', size, 'volume_playback', player(volume=1.0)),
                      (f'{size} long title', size, 'volume_playback', player(title=long_title, artist='Harbour Lights'))]
        shots = []
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        checks = 0
        for start in range(0, len(cases), grid.pages):
            batch = cases[start:start + grid.pages]
            states, tiles = {}, []
            for page, (_, size, controls, state) in enumerate(batch):
                entity = f'media_player.player_{page}'
                states[entity] = state
                tiles.append(dict(entity=entity, name='Living room', slot=page * grid.slots, options={'size': size, 'controls': controls, 'icon': 'speaker'}))
            record = send_layout.migrate_legacy(dict(title='Music', tiles=tiles), grid)
            values = [send_layout.state_message(index, tile, states, send_layout.extras(tile, states)) for index, tile in enumerate(send_layout.compile_tiles(record['layout'], grid))]
            bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            checks += await self.self_test()
            for page, (label, *_ ) in enumerate(batch):
                await self.call('render_page', page=page)
                await self.page_done(page)
                name = 'media-' + label.replace(' ', '-').replace('+', '-')
                await self.render(name)
                shots.append((label, name))
        # Dark mode, the pair on the first two sizes.
        dark = [(f'{size} dark', size) for size in sizes[:2]]
        if dark:
            states = {f'media_player.player_{i}': player() for i in range(len(dark))}
            tiles = [dict(entity=f'media_player.player_{i}', name='Living room', slot=i * grid.slots, options={'size': size, 'controls': 'volume_playback', 'icon': 'speaker'})
                     for i, (_, size) in enumerate(dark)]
            record = send_layout.migrate_legacy(dict(title='Music', tiles=tiles), grid)
            values = [send_layout.state_message(index, tile, states, send_layout.extras(tile, states)) for index, tile in enumerate(send_layout.compile_tiles(record['layout'], grid))]
            await self.sender.synchronize(self.inbox.object_id, record, region, values, [[{'k': 'clock'}] for _ in record['layout']['pages']])
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            for page, (label, _) in enumerate(dark):
                await self.call('render_page', page=page)
                await self.page_done(page)
                name = 'media-' + label.replace(' ', '-')
                await self.render(name)
                shots.append((label, name))
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.0)
        # One sheet of them all, four across, each with its label.
        images = [(label, Image.open(self.out / f'{name}.png').convert('RGB')) for label, name in shots]
        w, h = images[0][1].size
        across, pad, top = 4, 16, 22
        rows = (len(images) + across - 1) // across
        sheet = Image.new('RGB', (across * (w + pad) + pad, rows * (h + pad + top) + pad), (250, 250, 250))
        draw = ImageDraw.Draw(sheet)
        for i, (label, image) in enumerate(images):
            x, y = pad + (i % across) * (w + pad), pad + (i // across) * (h + pad + top)
            draw.text((x, y), label, fill=(40, 40, 40))
            sheet.paste(image, (x, y + top))
        sheet.save(self.out / 'media-sheet.png')
        return checks

    async def bedside_clock(self, grid):
        """The bedside clock over its page with three keys (firmware 0.8.0+), on every board and both orientations: its
        digits come from a size the looks work out from the glass (FONT_BEDSIDE_SIZE), and the self test fails a board
        where they fit in no arrangement or a key falls outside its clock. A key is a tile without a cell (`in`)."""
        states = {**send_layout.demo_states(MOMENT), **send_layout.controls_states(MOMENT),
                  'lock.demo_front': {'state': 'locked', 'attributes': {'friendly_name': 'Front door'}}}
        tiles = [dict(entity='screen.nightstand', name='', slot=0, options={'size': 'full', 'background': 'none'}),
                 *(dict(entity=entity, name=name, key=place, **{'in': 'screen.nightstand'}) for place, (entity, name) in
                   enumerate([('light.demo', 'Lamp'), ('sensor.demo_temperature', 'Bedroom'), ('lock.demo_front', 'Front door')]))]
        record = send_layout.migrate_legacy(dict(title='Bedroom', tiles=tiles), grid)
        values = [send_layout.state_message(i, tile, states) for i, tile in enumerate(send_layout.compile_tiles(record['layout'], grid))]
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        await self.sender.synchronize(self.inbox.object_id, record, region, values, [[{'k': 'clock'}]])
        checks = await self.self_test()
        await self.call('render_page', page=0)
        await self.page_done(0)
        await self.render('bedside')
        return checks

    async def alarm_probe(self):
        start = len(self.lines)
        await self.call('render_alarm')
        line = await self.until(lambda l: ALARM.search(l), 10, 'render_alarm', start)
        m = ALARM.search(line)
        points = lambda text: [tuple(int(n) for n in p.rstrip('d').split(',')) + (p.endswith('d'),) for p in text.split(';') if p]
        return {'open': m[1] == '1', 'pad': m[2] == '1', 'back': tuple(int(n) for n in m[3].split(',')) if m[3] else None,
                'title': m[4], 'status': m[5], 'line': m[6], 'modes': points(m[7]), 'keys': points(m[8]), 'faults': m[9],
                'locked': int(m[10])}

    async def look_book(self, pages):
        """A look book of this board, to leaf through: every page of the demo layout, the card a hold opens on every
        tile, the colour card's example, the alerts, the settings pages, and the screen at rest with its page and
        with each clock face. One picture each and no checks. Made for a board whose glass is e-paper, where every
        picture is the panel's inks (inked) and a design is judged by eye before it goes to a real glass
        (docs/PAPER.md, "Seeing it without a screen"); it runs on any board.

            python3 tools/render/run.py reterminalsticky-portrait --only paper
        """
        made = 0

        async def keep(name, settle=0.6):
            nonlocal made
            await asyncio.sleep(settle)
            await self.render(name)
            made += 1

        async def home(page=0):
            await self.call('render_close_cards')
            await self.call('render_page', page=page)
            await self.page_done(page)

        shown = []
        for page in range(pages):
            await self.call('render_close_cards')
            tiles, image = await self.page_picture(page, f'page-{page + 1}', 1.0)
            shown.append((f'page-{page + 1}', tiles, image))
            made += 1
            for n, (entity, (x, y)) in enumerate((await self.slots()).items()):
                await self.hold(x, y)
                await keep(f'page-{page + 1}-card-{n + 1}-{entity.replace(".", "-")}')
                await home(page)
                await asyncio.sleep(0.3)
        self.distinct_pages(shown)
        # The colour card as the screen's own example shows it: a lamp with a colour, a white shade and a brightness.
        await home()
        if 'light_controls_preview' in self.services:
            await self.call('light_controls_preview')
            await keep('colour-card', 1.0)
            await self.call('render_close_cards')
        # The alerts, each over page 1.
        for name, given in ALERTS:
            await home()
            args = dict(title='', subtitle='', icon='', color='', button_text='', timeout=0, flash=False)
            choice = any(field in given for field in CHOICE_FIELDS)
            if choice:
                args.update({field: '' for field in CHOICE_FIELDS})
            args.update(given)
            await self.call('show_alert_choice' if choice else 'show_alert', **args)
            await keep(name, 1.0)
            await self.call('dismiss_alert')
            await asyncio.sleep(0.5)
        # The settings: its first page and each page behind it.
        if 'open_settings' in self.services:
            # The table's own pages, a few of the plugins' and the board's Extras (settings_screen.h, BOARD_PAGE); the
            # screen says which of them it has.
            for page in (*range(8), 250):
                await home()
                start = len(self.lines)
                await self.call('open_settings', page=page)
                await asyncio.sleep(0.8)
                if any('settings' in line.lower() and 'no page' in line.lower() for line in self.lines[start:]):
                    continue
                await keep('settings-extras' if page == 250 else f'settings-{page}')
            await home()
        # At rest: the page in its calm look, then each face of the clock as the screensaver.
        await home()
        await self.call('render_standby', enter=1)
        await keep('rest-page', 1.5)
        faces = [('saver-clock', {'k': 'clock'})]
        if 'clock_faces' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board].get('modules', ()):
            faces += [(f'saver-{face}-{look}', {'k': 'clock', 'cf': {'f': face, 'n': 4, 's': 1, 'l': look}})
                      for face in ('glass', 'classic', 'bauhaus') for look in ('light', 'dark')]
        for name, message in faces:
            await self.send({'v': 1, 'op': 'saver', **message})
            await keep(name, 1.5)
        await self.clock_saver_wakes()
        await self.call('render_standby', enter=0)
        await asyncio.sleep(0.6)
        await home()
        await keep('awake-again')
        return made

    async def clock_saver_wakes(self):
        """Under the clock as its screensaver, a tap on the glass wakes the screen. The clock covers the whole glass and
        the page under it is not drawn (saver_lvgl.h, saver_cover); the sheet that takes the waking tap lies on that
        page's screen, and the day the page was first hidden it was hidden with it: no finger woke a screen any more
        (a Guition 4-inch, 2026-11-30). Woken by Home Assistant, as every other check here leaves standby, it woke."""
        await self.call('render_standby', enter=1)
        await self.send({'v': 1, 'op': 'saver', 'k': 'clock'})
        await asyncio.sleep(1.5)
        if not (await self.standby_state())['dimmed']:
            raise RuntimeError('saver: the screen did not rest under its clock')
        await self.tap(40, 40)
        await asyncio.sleep(1.0)
        if (await self.standby_state())['dimmed']:
            raise RuntimeError('saver: a tap on the glass under the clock did not wake the screen')

    async def standby_state(self):
        """What ui_state says of standby and pages: the standby clock (idle), the page clock (use), dimmed and the page."""
        start = len(self.lines)
        await self.call('ui_state')
        line = await self.until(lambda l: 'ui_diag' in l and 'use_idle_ms=' in l, 10, 'ui_state', start)
        nav = await self.until(lambda l: 'ui_diag' in l and 'navigation page=' in l, 10, 'ui_state navigation', start)
        found = re.search(r'idle_ms=(\d+) use_idle_ms=(\d+) dimmed=(\d+)', line)
        return dict(idle=int(found[1]), use=int(found[2]), dimmed=found[3] == '1',
                    page=int(re.search(r'navigation page=(\d+)', nav)[1]))

    async def standby_round(self):
        """Wake and Sleep for Home Assistant automations (docs/SETTINGS.md), on the real firmware: Sleep dims now and holds
        whatever turns Auto standby off; Wake lights a dimmed screen and only restarts the standby time of a lit one, and
        is no touch, so it never holds up Back to page 1; a tap on the dimmed glass and Wake take the same way out; Sleep
        closes an alert from Home Assistant's side; a setting the screen changes itself reaches Home Assistant. Took the
        place of quotes of core.yaml (tests/test_wake_sleep.py, tests/test_screen_owned_settings.py)."""
        entities = {getattr(e, 'name', ''): e for e in (await self.client.list_entities_services())[0]}
        wake, sleep, auto = entities['Wake'], entities['Sleep'], entities['Auto standby']
        failed = lambda what: self.failures.append(f'standby: {what}')  # noqa: E731
        width, height = self.canvas

        async def press(button, log):
            start = len(self.lines)
            self.client.button_command(button.key)
            await self.until(lambda l: log in l, 10, f'the {button.name} button', start)
            await asyncio.sleep(0.6)
            return await self.standby_state()

        self.client.switch_command(auto.key, True)
        await asyncio.sleep(0.6)
        state = await press(sleep, "Standby from Home Assistant's Sleep")
        if not state['dimmed']:
            failed('Sleep did not dim the screen')
        # Auto standby turned off, which applies the settings again: a Sleep holds.
        self.client.switch_command(auto.key, False)
        await asyncio.sleep(1.2)
        state = await self.standby_state()
        if not state['dimmed']:
            failed('turning Auto standby off undid a Sleep')
        # Wake on a dimmed screen lights it, and is no touch: the page clock goes on.
        await asyncio.sleep(1.5)
        state = await press(wake, 'Wake from Home Assistant, screen in standby')
        if state['dimmed']:
            failed('Wake did not light a dimmed screen')
        if state['use'] < 1500:
            failed(f'Wake restarted the page clock ({state["use"]} ms): it would hold up Back to page 1')
        # Wake on a lit screen restarts the standby time alone.
        await asyncio.sleep(1.5)
        state = await press(wake, 'Wake from Home Assistant, screen on')
        if state['dimmed'] or state['idle'] > 1500 or state['use'] < 3000:
            failed(f'Wake on a lit screen: {state} (lit, the standby clock restarted, the page clock not)')
        # Auto standby turned on counts the standby time from that moment, and is no touch either.
        await asyncio.sleep(1.5)
        self.client.switch_command(auto.key, True)
        await asyncio.sleep(0.6)
        state = await self.standby_state()
        if state['idle'] > 1500 or state['use'] < 3000:
            failed(f'Auto standby turned on: {state} (the standby clock restarts, the page clock goes on)')
        # A tap on the dimmed glass ends a Sleep the way Wake does.
        await press(sleep, "Standby from Home Assistant's Sleep")
        await self.tap(width // 2, height // 2)
        await asyncio.sleep(0.6)
        state = await self.standby_state()
        if state['dimmed']:
            failed('a tap on the dimmed glass did not end a Sleep')
        if state['use'] > 1500:
            failed(f'a tap is a touch: the page clock starts from it ({state})')
        # Sleep closes an alert, said to Home Assistant as closed from its side.
        start = len(self.lines)
        await self.call('show_alert', title='Washing done', subtitle='', icon='', color='', button_text='', timeout=0, flash=False)
        await self.until(lambda l: '[alert' in l and 'show "' in l, 10, 'the alert before Sleep', start)
        start = len(self.lines)
        self.client.button_command(sleep.key)
        await self.until(lambda l: 'dismissed: remote' in l, 10, 'Sleep did not close the alert as closed from Home Assistant', start)
        await press(wake, 'Wake from Home Assistant')
        # GitHub #457: with Back to page 1 on standby, a Sleep from Home Assistant (inside the API's call) goes to page 1 on
        # the loop's next pass and shows itself after it: the screen is in standby, on page 1, and stays there. The order
        # itself, the screensaver last, is tests/test_screen_standby.cpp's.
        on_standby = entities['Back to page 1 on standby']
        self.client.switch_command(on_standby.key, True)
        await asyncio.sleep(0.6)
        await self.call('show_page', page=2)
        await asyncio.sleep(1)
        if (await self.standby_state())['page'] != 1:
            failed('show_page 2 before the Sleep that goes home')
        await press(sleep, "Standby from Home Assistant's Sleep")
        await asyncio.sleep(1)
        state = await self.standby_state()
        if not state['dimmed'] or state['page'] != 0:
            failed(f'Sleep with Back to page 1 on standby: {state} (in standby, on page 1)')
        self.client.switch_command(on_standby.key, False)
        await press(wake, 'Wake from Home Assistant')
        # Back to page 1 counts from the last touch: page 2 opened from Home Assistant, Wake pressed every few seconds,
        # and the page still goes home once its time is over.
        home, after = entities['Back to page 1'], entities['Back to page 1 after']
        self.client.switch_command(auto.key, False)
        self.client.number_command(after.key, 30)
        self.client.switch_command(home.key, True)
        await asyncio.sleep(0.6)
        await self.call('show_page', page=2)
        await asyncio.sleep(1)
        state = await self.standby_state()
        if state['page'] != 1 or state['use'] > 1500:
            failed(f'show_page 2: {state} (page index 1, the page clock started from it)')
        for _ in range(7):
            await asyncio.sleep(4)
            self.client.button_command(wake.key)
        end = time.monotonic() + 12
        while (state := await self.standby_state())['page'] != 0 and time.monotonic() < end:
            await asyncio.sleep(1)
        if state['page'] != 0:
            failed(f'Back to page 1 never came while Wake was pressed every 4 s: {state}')
        self.client.switch_command(home.key, False)
        # Home Assistant sees every setting change the screen makes itself: a brightness under the standby brightness
        # pulls that one down, and its entity follows without anyone setting it (apply_screen_settings publishes it).
        states = {}
        self.client.subscribe_states(lambda update: states.__setitem__(getattr(update, 'key', None), getattr(update, 'state', None)))
        normal, dimmed = entities['Normal brightness'], entities['Standby brightness']
        self.client.number_command(dimmed.key, 30)
        self.client.number_command(normal.key, 80)
        await asyncio.sleep(1)
        self.client.number_command(normal.key, 10)
        end = time.monotonic() + 5
        while states.get(dimmed.key) != 10 and time.monotonic() < end:
            await asyncio.sleep(0.2)
        if states.get(dimmed.key) != 10:
            failed(f'the standby brightness the screen pulled down to 10 reached Home Assistant as {states.get(dimmed.key)}')
        return 'standby round'

    async def alert_life_round(self):
        """An alert's life on the real firmware (alert_life.h; tests/test_alert_life.cpp runs every rule of it): each ending
        as Home Assistant hears it, through the actions, the card's own two keys under a finger and the event the screen
        sends. Its time running out, a new alert over one, dismiss_alert, OK, the second button, an alert that lights a
        screen in standby, and one that flashes."""
        calls = []
        self.client.subscribe_service_calls(calls.append)
        entities = {getattr(e, 'name', ''): e for e in (await self.client.list_entities_services())[0]}
        failed = lambda what: self.failures.append(f'alert life: {what}')  # noqa: E731

        def heard():
            return [(call.data.get('action'), call.data.get('title')) for call in calls
                    if getattr(call, 'is_event', False) and call.service == 'esphome.screen_alert']

        async def show(title, action='show_alert', **more):
            args = dict(title=title, subtitle='', icon='', color='', button_text='', timeout=0, flash=False)
            if action == 'show_alert_choice':
                args.update({field: '' for field in CHOICE_FIELDS})
            args.update(more)
            start = len(self.lines)
            await self.call(action, **args)
            await self.until(lambda l: '[alert' in l and f'show "{title}"' in l, 10, f'the alert {title} never showed', start)

        async def ends(reason, title, start, seconds=10):
            await self.until(lambda l: f'dismissed: {reason}' in l, seconds, f'{title} never ended as {reason}', start)
            end = time.monotonic() + 5
            while (reason, title) not in heard() and time.monotonic() < end:
                await asyncio.sleep(0.1)
            if (reason, title) not in heard():
                failed(f'Home Assistant did not hear {title} end as {reason}: {heard()}')
            if (await self.state())['alert']:
                failed(f'{title} ended as {reason} and its card is still up')

        async def press(part, title, reason):
            box = (await self.state())['boxes'][part]
            start = len(self.lines)
            await self.tap((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
            await ends(reason, title, start)

        # Its time runs out.
        start = len(self.lines)
        await show('Oven', timeout=2)
        await ends('timeout', 'Oven', start)
        # A new alert over one: the first is replaced, the second ends from Home Assistant's side.
        await show('First')
        await show('Second')
        end = time.monotonic() + 5
        while ('replaced', 'First') not in heard() and time.monotonic() < end:
            await asyncio.sleep(0.1)
        if ('replaced', 'First') not in heard():
            failed(f'Home Assistant did not hear First replaced: {heard()}')
        start = len(self.lines)
        await self.call('dismiss_alert')
        await ends('remote', 'Second', start)
        # The card's own keys, under a finger.
        await show('Washing done')
        await press('button', 'Washing done', 'ok')
        await show('Gate', action='show_alert_choice', button_text='Open', button2_text='No')
        await press('button2', 'Gate', 'button2')
        # An alert lights a screen in standby, a standby by hand too.
        start = len(self.lines)
        self.client.button_command(entities['Sleep'].key)
        await self.until(lambda l: "Standby from Home Assistant's Sleep" in l, 10, 'Sleep before the alert', start)
        await asyncio.sleep(0.6)
        if not (await self.standby_state())['dimmed']:
            failed('Sleep did not dim the screen before the alert')
        await show('Door')
        await asyncio.sleep(0.6)
        if (await self.standby_state())['dimmed'] or not (await self.state())['alert']:
            failed('an alert did not light a screen in standby')
        start = len(self.lines)
        await self.call('dismiss_alert')
        await ends('remote', 'Door', start)
        # One that flashes stays up through its blinks and ends as any other.
        await show('Flash', flash=True)
        await asyncio.sleep(2)
        if not (await self.state())['alert']:
            failed('an alert that flashes went by itself')
        await press('button', 'Flash', 'ok')
        if len(heard()) != 7:
            failed(f'seven endings, one event each: {heard()}')
        return 'alert life round'

    async def tap(self, x, y):
        await self.call('render_finger', x=x, y=y, down=True)
        await asyncio.sleep(0.15)
        await self.call('render_finger', x=x, y=y, down=False)
        await asyncio.sleep(0.3)

    async def alarm_until(self, test, what, timeout=8):
        end = time.monotonic() + timeout
        while True:
            card = await self.alarm_probe()
            if test(card):
                return card
            if time.monotonic() > end:
                raise RuntimeError(f'alarm: {what}: {card}')
            await asyncio.sleep(0.15)

    async def alarm_panel(self, grid):
        """The alarm panel (firmware 0.3.3+) the way it is used: a finger on the tile opens its card, a mode opens the
        keypad, the digits and OK send Home Assistant's action with the code, Home Assistant answers and its states come
        back through the add-on's own messages. Someone coming in wakes the card with the keypad; three wrong codes lock
        it. Every key a finger's size and inside the glass, checked on every board by the card itself (render_alarm)."""
        from core import alarm_extras, state_message
        entity = 'alarm_control_panel.demo_home'
        calls = []
        self.client.subscribe_service_calls(calls.append)
        def alarm(state, delay=None, **attributes):
            attrs = {'friendly_name': 'Alarm', 'code_format': 'number', 'code_arm_required': True, 'changed_by': None,
                     'supported_features': 1 | 2 | 4 | 8 | 32, **attributes}
            if delay:
                attrs['delay'] = delay
            # The screen's clock stands at MOMENT (render_time), so a delay starts there.
            return {'state': state, 'attributes': attrs, 'last_changed': MOMENT.isoformat()}
        states = {entity: alarm('disarmed'), 'sensor.hall': {'state': '21.5', 'attributes': {'unit_of_measurement': '°C'}}}
        record = send_layout.migrate_legacy(dict(title='Alarm', tiles=[
            dict(entity=entity, name='Alarm', slot=0), dict(entity='sensor.hall', name='Hall', slot=1)]), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        async def push():
            values = []
            for index, tile in enumerate(tiles):
                extra = alarm_extras(states[tile['entity']], None) if tile['entity'] == entity else None
                values.append(state_message(index, tile, states, extra or None))
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await push()
        await self.call('render_page', page=0)
        await self.page_done(0)
        faults = []
        def keep(card, where):
            if card['faults']:
                faults.append(f'{where}: {card["faults"]}')
        async def call_for(service, since):
            end = time.monotonic() + 8
            while time.monotonic() < end:
                found = [c for c in calls[since:] if c.service == service]
                if found:
                    return found[-1]
                await asyncio.sleep(0.05)
            raise RuntimeError(f'alarm: the screen never sent {service}: {[c.service for c in calls[since:]]}')
        async def type_code(card, digits):
            for digit in digits:
                x, y, _ = card['keys'][10 if digit == '0' else int(digit) - 1]
                await self.tap(x, y)
        await self.render('_alarm-home', keep=False)
        tile = (await self.navigation_state())['tile']
        await self.tap(*tile)
        card = await self.alarm_until(lambda c: c['open'] and not c['pad'], 'the tile never opened its card')
        keep(card, 'card')
        if len(card['modes']) != 5:
            faults.append(f'card: {len(card["modes"])} mode keys, not the five the panel supports (trigger left out)')
        await self.render('alarm-card')
        # Arm away: the keypad, a code, OK. The screen sends the action with the code; Home Assistant answers and the
        # panel goes through its exit delay to armed away.
        await self.tap(*card['modes'][1][:2])
        card = await self.alarm_until(lambda c: c['pad'] and len(c['keys']) == 12, 'Away never opened the keypad')
        keep(card, 'keypad')
        await self.render('alarm-keypad')
        await type_code(card, '1234')
        await self.render('alarm-keypad-typed')
        since = len(calls)
        await self.tap(*card['keys'][11][:2])
        sent = await call_for('alarm_control_panel.alarm_arm_away', since)
        if sent.data.get('code') != '1234' or sent.data.get('entity_id') != entity or not sent.call_id:
            faults.append(f'arm away went out as {sent.service} {sent.data} call_id={sent.call_id}')
        self.client.send_homeassistant_action_response(sent.call_id, True, '', b'')
        states[entity] = alarm('arming', delay=30)
        await push()
        card = await self.alarm_until(lambda c: not c['pad'] and 'Arming' in c['status'], 'the keypad never gave way to the card')
        keep(card, 'arming')
        await self.snapshot(self.out / 'alarm-arming.png')
        states[entity] = alarm('armed_away', changed_by='Sam')
        await push()
        await asyncio.sleep(0.25)
        await self.snapshot(self.out / 'alarm-arriving.png')
        card = await self.alarm_until(lambda c: 'Armed away' in c['status'], 'the card never said armed away')
        await asyncio.sleep(1.6)
        await self.render('alarm-armed')
        # Someone comes in: the screen, on page 1 with the card closed, wakes with the keypad to disarm.
        await self.tap(*card['back'][:2])
        await self.alarm_until(lambda c: not c['open'], 'Back never closed the card')
        states[entity] = alarm('pending', delay=30)
        await push()
        card = await self.alarm_until(lambda c: c['open'] and c['pad'] and c['title'] == 'Disarm', 'pending never opened the keypad')
        keep(card, 'pending keypad')
        await self.snapshot(self.out / 'alarm-pending.png')
        # A wrong code refused by Home Assistant (the manual alarm's ServiceValidationError), then the right one.
        await type_code(card, '9999')
        since = len(calls)
        await self.tap(*card['keys'][11][:2])
        sent = await call_for('alarm_control_panel.alarm_disarm', since)
        self.client.send_homeassistant_action_response(sent.call_id, False, 'Invalid alarm code provided', b'')
        card = await self.alarm_until(lambda c: c['line'] == 'Wrong code', 'a refused code never said so')
        await self.render('alarm-wrong-code', timeout=3)
        refused = [c for c in calls if c.service == 'esphome.screen_alarm_code_refused']
        if not refused or 'code' in refused[-1].data or refused[-1].data.get('failures') != '1':
            faults.append(f'the refusal event: {[c.data for c in refused]}')
        await type_code(card, '1234')
        since = len(calls)
        await self.tap(*card['keys'][11][:2])
        sent = await call_for('alarm_control_panel.alarm_disarm', since)
        self.client.send_homeassistant_action_response(sent.call_id, True, '', b'')
        states[entity] = alarm('disarmed', changed_by='Sam')
        await push()
        card = await self.alarm_until(lambda c: c['open'] and not c['pad'] and 'Disarmed' in c['status'], 'disarming never showed the card')
        await asyncio.sleep(1)
        await self.render('alarm-disarmed')
        # Three wrong codes lock the keypad for 30 s, and Home Assistant hears of each.
        await self.tap(*card['modes'][0][:2])
        card = await self.alarm_until(lambda c: c['pad'], 'Home never opened the keypad')
        for attempt in range(3):
            await type_code(card, '0000')
            since = len(calls)
            await self.tap(*card['keys'][11][:2])
            sent = await call_for('alarm_control_panel.alarm_arm_home', since)
            self.client.send_homeassistant_action_response(sent.call_id, False, 'Invalid alarm code provided', b'')
            card = await self.alarm_until(lambda c: c['line'] in ('Wrong code',) or c['locked'], f'wrong code {attempt + 1} never counted')
            await asyncio.sleep(0.4)
        card = await self.alarm_until(lambda c: c['locked'] > 25 and all(k[2] for k in c['keys']), 'three wrong codes never locked the keypad')
        await self.render('alarm-locked', timeout=3)
        refused = [c for c in calls if c.service == 'esphome.screen_alarm_code_refused']
        if refused[-1].data.get('locked') != '30':
            faults.append(f'the third wrong code locked for {refused[-1].data.get("locked")} s, not 30')
        # The alarm goes off: the screen opens the keypad to disarm by itself (still locked here), on red. It is the
        # card now, so Back closes it, and the tile opens the keypad again.
        states[entity] = alarm('triggered')
        await push()
        card = await self.alarm_until(lambda c: c['pad'] and c['title'] == 'Disarm', 'going off never opened the keypad to disarm')
        keep(card, 'triggered')
        await self.snapshot(self.out / 'alarm-triggered.png')
        await self.tap(*card['back'][:2])
        await self.alarm_until(lambda c: not c['open'], 'Back on the red keypad never closed the card')
        await self.tap(*tile)
        card = await self.alarm_until(lambda c: c['open'] and c['pad'], 'the tile of a panel going off never opened its keypad')
        # A panel without a code: a mode goes straight out, without a keypad.
        states[entity] = alarm('disarmed', code_format=None)
        await push()
        card = await self.alarm_until(lambda c: len(c['modes']) == 5, 'the codeless card never came')
        since = len(calls)
        await self.tap(*card['modes'][3][:2])
        sent = await call_for('alarm_control_panel.alarm_arm_vacation', since)
        if 'code' in sent.data:
            faults.append(f'a codeless panel was sent a code: {sent.data}')
        await self.tap(*card['back'][:2])
        await self.call('render_page', page=0)
        states[entity] = alarm('arming')
        await push()
        await asyncio.sleep(0.5)
        await self.snapshot(self.out / 'alarm-tile-arming.png')
        self.failures += [f'alarm: {f}' for f in faults]
        self.warnings.append(f'alarm panel: card, keypad, arm with code, entry delay, wrong code, lock, trigger, codeless; {len(calls)} calls')
        return 1

    async def slots(self):
        start = len(self.lines)
        await self.call('render_slots')
        line = await self.until(lambda l: 'slots ' in l, 10, 'render_slots', start)
        found = {}
        for item in line.split('slots ', 1)[1].strip().split(';'):
            if '@' in item:
                entity, point = item.split('@')
                found[entity] = tuple(int(n) for n in point.split(','))
        return found

    async def hold(self, x, y):
        await self.call('render_finger', x=x, y=y, down=True)
        await asyncio.sleep(1.0)
        await self.call('render_finger', x=x, y=y, down=False)
        await asyncio.sleep(0.4)

    async def vacuum_tiles(self, grid):
        """A robot's larger tile (module_vacuum_tile.cpp, docs/VACUUM.md "A larger tile") the way it is used: each face on
        a 2x2 and the map with the rooms on the whole page, docked; two rooms tapped (Start counts them); cleaning with how
        far it is; an error; dark. The map is the add-on's own vacuum_map at the size the tile asks for. Every part a
        finger acts on is read back (render_vacuum) and must lie on the glass."""
        import vacuum_map
        from core import state_message
        calls = []
        self.client.subscribe_service_calls(calls.append)
        ENTITY = 'vacuum.robot'
        FULL = 4 | 8 | 16 | 32 | 512 | 4096 | 8192 | 16384
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        from PIL import Image as _Image, ImageDraw as _Draw
        cells = _Image.new('RGBA', (160, 84), (0, 0, 0, 0))
        d = _Draw.Draw(cells)
        for box, colour in [((2, 2, 60, 22), (165, 105, 189, 255)), ((2, 22, 50, 82), (217, 136, 128, 255)),
                            ((50, 50, 96, 82), (240, 178, 122, 255)), ((60, 2, 158, 82), (133, 193, 233, 255))]:
            d.rectangle(box, fill=colour, outline=(93, 109, 126, 255))
        plan = io.BytesIO()
        cells.resize((640, 336), _Image.NEAREST).save(plan, 'PNG')
        drawing = vacuum_map.read(plan.getvalue())
        rows = {'mode': {'e': 'select.robot_cleaning_mode', 's': 'vac_and_mop', 'o': ['vacuum', 'vac_and_mop', 'mop'],
                         'l': ['Vacuum', 'Vac & mop', 'Mop'], 'r': 'vbm'}}
        six = [['kitchen', 'Kitchen', 'F0B7C', 0], ['living_room', 'Living room', 'F04B9', 0], ['hall', 'Hallway', 'F081A', 0],
               ['bedroom', 'Bedroom', 'F02E3', 0], ['study', 'Office', 'F1239', 0], ['bathroom', 'Bathroom', 'F09A0', 0]]
        routines = [['button.robot_after_dinner', 'After dinner'], ['button.robot_daily', 'Daily clean'],
                    ['button.robot_deep', 'Deep clean'], ['button.robot_bin', 'Empty the bin'], ['button.robot_mop', 'Mop the kitchen']]
        card_map = {'e': 'image.robot_home', 'm': '2026-09-15T08:00:00+00:00'}
        def scene(state, battery=100, charging=True, room=None, vc=None):
            x = dict(rows, bat=battery)
            if charging:
                x['chg'] = 1
            if room:
                x['room'] = room
            x['vc'] = {'map': card_map, 'rooms': six, 'rt': routines, **(vc or {})}
            return {'state': state, 'attributes': {'friendly_name': 'Robot', 'supported_features': FULL}}, x
        faces = [('rooms', 'square'), ('map', 'square'), ('routines', 'square'), ('map_rooms', 'full')]
        legacy = [dict(entity=ENTITY, name='Robot', options={'size': size, 'controls': face}, slot=n * grid.slots)
                  for n, (face, size) in enumerate(faces)]
        record = send_layout.migrate_legacy(dict(title='Robot', tiles=legacy, pages=len(faces)), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        served = [0]
        async def answer_maps():
            for call, read in self.unanswered(calls):
                if read.question.sources[0].kind != 'vacuum':
                    continue
                ground, dark = read.question.places[0].ground, read.question.dark
                body, _ = painted(read.question, [lambda w, h: vacuum_map.render(drawing, (w, h), ground, dark)])
                await self.reply(read, self.pictures.url(f'{self.item.key}-vtile-{served[0]}.bmp', body))
                served[0] += 1
                call.data['_answered'] = '1'
        async def push(state, x):
            await self.sender.synchronize(self.inbox.object_id, record, region,
                                          [state_message(i, tile, {ENTITY: state}, x) for i, tile in enumerate(tiles)], bars)
            await asyncio.sleep(0.8)
        async def settle():
            for _ in range(3):
                await asyncio.sleep(0.7)
                await answer_maps()
        async def parts(page):
            start = len(self.lines)
            await self.call('render_vacuum')
            await self.until(lambda l: 'vacuum open=' in l, 10, 'render_vacuum', start)
            await asyncio.sleep(0.3)
            found = {}
            for line in self.lines[start:]:
                if 'vacuum tile slot=' not in line:
                    continue
                face = line.split('vacuum tile slot=', 1)[1].split(' ', 1)[1]
                spots = {}
                for item in face.split('|')[1].split(';'):
                    if '@' in item:
                        key, point = item.split('@')
                        spots[key] = tuple(int(n) for n in point.split(','))
                        if min(spots[key]) < 0:
                            self.warnings.append(f'vacuum tile {face.split("|")[0]}: part {key} off the glass at {point}')
                found[face.split('|')[0]] = (spots, face)
            return found
        async def show(page, name, dark=False):
            await self.call('render_page', page=page)
            await self.page_done(page)
            await settle()
            await self.render(name)
            if dark:
                self.client.switch_command(self.dark_switch.key, True)
                await settle()
                await self.render(name + '-dark')
                self.client.switch_command(self.dark_switch.key, False)
                await asyncio.sleep(1.5)
            card = await self.alarm_probe()
            if card['faults']:
                self.warnings.append(f'vacuum tile {name}: {card["faults"]}')
        # No finger has touched the glass for minutes: its Back to page 1 would take every page home within a second.
        home = next((e for e in (await self.client.list_entities_services())[0] if getattr(e, 'name', '') == 'Back to page 1'), None)
        if home:
            self.client.switch_command(home.key, False)
        await push(*scene('docked'))
        for page, (face, size) in enumerate(faces):
            await show(page, f'vacuum-tile-{face}', dark=face in ('rooms', 'map_rooms'))
        # Two rooms tapped on the 2x2 of rooms, the bedroom first: Start counts them, each says its place.
        await self.call('render_page', page=0)
        await self.page_done(0)
        found = await parts(0)
        spots = found.get('rooms', ({}, ''))[0]
        # The last room on the tile first, then the first: a short tile shows fewer rooms and a "+N".
        rooms = sorted((int(key[2:]) for key in spots if key.startswith('4:')), reverse=True)
        tapped = [rooms[0], rooms[-1]] if len(rooms) > 1 else rooms
        for room in tapped:
            await self.tap(*spots[f'4:{room}'])
            await asyncio.sleep(0.6)
        await self.render('vacuum-tile-rooms-picked')
        after = await parts(0)
        if 'picks=' + ''.join(f'{room},' for room in tapped) not in after.get('rooms', ({}, ''))[1]:
            self.warnings.append(f'vacuum tile: picks after two taps: {after.get("rooms")}')
        # Start cleans those two, in the order of the taps.
        since = len(calls)
        if '1:0' in spots:
            await self.tap(*spots['1:0'])
            await asyncio.sleep(1.6)
            sent = [c for c in calls[since:] if 'clean_area' in c.service or 'clean_area' in str(c.data)]
            if not sent:
                self.warnings.append(f'vacuum tile: Start with two rooms sent no vacuum.clean_area: {[c.service for c in calls[since:]]}')
        await push(*scene('cleaning', battery=64, charging=False, room='Living room', vc={'pg': 42}))
        await show(0, 'vacuum-tile-rooms-cleaning')
        await show(3, 'vacuum-tile-map_rooms-cleaning')
        await push(*scene('error', battery=38, charging=False, vc={'err': 'Main brush jammed'}))
        await show(3, 'vacuum-tile-map_rooms-error')
        if home:
            self.client.switch_command(home.key, True)
        return 1

    async def lock_panel(self, grid):
        """The lock (firmware 0.5.0+) the way it is used: a tap locks at once, a locked lock asks for a second tap on its
        tile, the card (hold) has Lock or Unlock and Open door with its own second tap, a jammed lock shows both keys, a
        lock-only tile never unlocks, and a lock with a code opens the alarm panel's keypad. Home Assistant's answers and
        states come back through the add-on's own messages. Every key a finger's size and inside the glass (render_alarm,
        which reads any open card)."""
        from core import lock_extras, state_message
        calls = []
        self.client.subscribe_service_calls(calls.append)
        def lock(state, name, features=0, **attributes):
            return {'state': state, 'attributes': {'friendly_name': name, 'supported_features': features, **attributes},
                    'last_changed': MOMENT.isoformat()}
        states = {'lock.front_door': lock('locked', 'Front door', changed_by='Keypad'),
                  'lock.back_door': lock('unlocked', 'Back door', 1),
                  'lock.gate': lock('locked', 'Gate'),
                  'lock.garage': lock('jammed', 'Garage'),
                  'lock.shed': lock('locking', 'Shed'),
                  'lock.cellar': lock('unavailable', 'Cellar')}
        order = list(states)
        tiles_in = [dict(entity=e, name=states[e]['attributes']['friendly_name'], slot=i) for i, e in enumerate(order)]
        tiles_in[2]['options'] = {'guard': 'lock_only'}
        record = send_layout.migrate_legacy(dict(title='Locks', tiles=tiles_in[:grid.columns * grid.rows]), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        entries = {}
        async def push():
            values = [state_message(index, tile, states, lock_extras(entries.get(tile['entity'])) or None)
                      for index, tile in enumerate(tiles)]
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await push()
        await self.call('render_page', page=0)
        await self.page_done(0)
        faults = []
        def keep(card, where):
            if card['faults']:
                faults.append(f'{where}: {card["faults"]}')
        async def call_for(service, since):
            end = time.monotonic() + 8
            while time.monotonic() < end:
                found = [c for c in calls[since:] if c.service == service]
                if found:
                    return found[-1]
                await asyncio.sleep(0.05)
            raise RuntimeError(f'lock: the screen never sent {service}: {[c.service for c in calls[since:]]}')
        def answer(sent, ok=True, text=''):
            self.client.send_homeassistant_action_response(sent.call_id, ok, text, b'')
        async def card_until(test, what):
            return await self.alarm_until(test, what)
        await asyncio.sleep(1.6)
        await self.render('lock-tiles')
        spots = await self.slots()
        # A locked lock asks first: the tile turns orange and says so; the second tap unlocks.
        since = len(calls)
        await self.tap(*spots['lock.front_door'])
        await asyncio.sleep(0.2)
        await self.snapshot(self.out / 'lock-tile-ask.png')
        if [c for c in calls[since:] if c.service.startswith('lock.')]:
            faults.append('one tap on a locked lock already sent an action')
        await asyncio.sleep(0.5)
        await self.tap(*spots['lock.front_door'])
        sent = await call_for('lock.unlock', since)
        if sent.data.get('entity_id') != 'lock.front_door' or 'code' in sent.data:
            faults.append(f'unlock went out as {sent.data}')
        answer(sent)
        states['lock.front_door'] = lock('unlocking', 'Front door')
        await push()
        await asyncio.sleep(0.5)
        await self.snapshot(self.out / 'lock-tile-unlocking.png')
        states['lock.front_door'] = lock('unlocked', 'Front door', changed_by='Wall screen')
        await push()
        await asyncio.sleep(1.8)
        # An unlocked lock locks with one tap.
        since = len(calls)
        await self.tap(*spots['lock.front_door'])
        sent = await call_for('lock.lock', since)
        answer(sent)
        states['lock.front_door'] = lock('locked', 'Front door', changed_by='Wall screen')
        await push()
        await asyncio.sleep(0.3)
        await self.snapshot(self.out / 'lock-tile-locked-arriving.png')
        await asyncio.sleep(1.6)
        # A lock-only tile says so and sends nothing.
        since = len(calls)
        await self.tap(*spots['lock.gate'])
        await asyncio.sleep(0.4)
        await self.snapshot(self.out / 'lock-tile-lock-only.png')
        if [c for c in calls[since:] if c.service.startswith('lock.')]:
            faults.append('a lock-only tile sent an action')
        await asyncio.sleep(3.2)
        # The card: hold the back door (unlocked, with Open door).
        await self.hold(*spots['lock.back_door'])
        card = await card_until(lambda c: c['open'] and len(c['modes']) == 2, 'holding the back door never opened its card with two keys')
        keep(card, 'card unlocked')
        await self.render('lock-card-unlocked')
        since = len(calls)
        await self.tap(*card['modes'][1][:2])
        await asyncio.sleep(0.3)
        await self.snapshot(self.out / 'lock-card-open-ask.png')
        await self.tap(*card['modes'][1][:2])
        sent = await call_for('lock.open', since)
        answer(sent)
        states['lock.back_door'] = lock('open', 'Back door', 1, changed_by='Wall screen')
        await push()
        await asyncio.sleep(0.6)
        await self.render('lock-card-open')
        since = len(calls)
        card = await card_until(lambda c: c['open'], 'the card closed')
        await self.tap(*card['modes'][0][:2])
        sent = await call_for('lock.lock', since)
        answer(sent)
        states['lock.back_door'] = lock('locking', 'Back door', 1)
        await push()
        await asyncio.sleep(0.5)
        await self.snapshot(self.out / 'lock-card-locking.png')
        states['lock.back_door'] = lock('locked', 'Back door', 1, changed_by='Wall screen')
        await push()
        await asyncio.sleep(0.3)
        await self.snapshot(self.out / 'lock-card-locked-arriving.png')
        await asyncio.sleep(1.6)
        card = await card_until(lambda c: c['open'] and len(c['modes']) == 2, 'the locked back door never showed Unlock and Open door')
        keep(card, 'card locked')
        await self.render('lock-card-locked')
        await self.tap(*card['modes'][0][:2])
        await asyncio.sleep(0.3)
        await self.snapshot(self.out / 'lock-card-unlock-ask.png')
        await asyncio.sleep(5.5)
        await self.tap(*card['back'][:2])
        await card_until(lambda c: not c['open'], 'Back never closed the card')
        # A jammed lock shows both keys.
        await self.hold(*spots['lock.garage'])
        card = await card_until(lambda c: c['open'] and len(c['modes']) == 2, 'the jammed garage never showed two keys')
        keep(card, 'card jammed')
        await self.render('lock-card-jammed')
        await self.tap(*card['back'][:2])
        await card_until(lambda c: not c['open'], 'Back never closed the card')
        # A lock-only card: only Lock, and only when it is not locked.
        await self.hold(*spots['lock.gate'])
        card = await card_until(lambda c: c['open'], 'the gate never opened its card')
        if len(card['modes']) != 1:
            faults.append(f'a locked lock-only card offered {len(card["modes"])} keys, not only its lock')
        await self.render('lock-card-lock-only')
        since = len(calls)
        await self.tap(*card['modes'][0][:2])
        await asyncio.sleep(0.6)
        if [c for c in calls[since:] if c.service.startswith('lock.')]:
            faults.append('the lock of a locked lock-only card sent an action')
        await self.tap(*card['back'][:2])
        await card_until(lambda c: not c['open'], 'Back never closed the card')
        # A lock with a code: the tap opens the keypad, the code goes out with the action.
        states['lock.front_door'] = lock('locked', 'Front door', code_format='^\\d{4}$')
        await push()
        await asyncio.sleep(0.8)
        await self.tap(*spots['lock.front_door'])
        card = await card_until(lambda c: c['pad'] and len(c['keys']) == 12, 'a lock with a code never opened the keypad')
        keep(card, 'keypad')
        await self.render('lock-keypad')
        for digit in '1234':
            x, y, _ = card['keys'][10 if digit == '0' else int(digit) - 1]
            await self.tap(x, y)
        await self.render('lock-keypad-typed')
        since = len(calls)
        await self.tap(*card['keys'][11][:2])
        sent = await call_for('lock.unlock', since)
        if sent.data.get('code') != '1234':
            faults.append(f'the code went out as {sent.data}')
        answer(sent, False, 'Invalid code')
        card = await card_until(lambda c: c['line'] == 'Wrong code', 'a refused code never said so')
        await self.render('lock-keypad-wrong', timeout=3)
        refused = [c for c in calls if c.service == 'esphome.screen_lock_code_refused']
        if not refused or 'code' in refused[-1].data:
            faults.append(f'the refusal event: {[c.data for c in refused]}')
        await self.tap(*card['back'][:2])
        await asyncio.sleep(0.5)
        await self.tap(*card['back'][:2])
        await self.call('render_page', page=0)
        await asyncio.sleep(1.6)
        await self.render('lock-tiles-end')
        self.failures += [f'lock: {f}' for f in faults]
        self.warnings.append(f'lock: tile ask, unlock, lock, lock-only, card open/lock/jammed, keypad; {len(calls)} calls')
        return 1

    async def cards(self):
        """What every card on the glass says and how it is coloured, read back from its labels (render_cards)."""
        start = len(self.lines)
        await self.call('render_cards')
        line = await self.until(lambda l: 'cards ' in l, 10, 'render_cards', start)
        found = {}
        for item in line.split('cards ', 1)[1].strip().split(';'):
            if '|' in item:
                entity, value, icon, ink, circle, box = item.split('|')
                found[entity] = {'value': value, 'icon': icon, 'ink': ink, 'circle': circle,
                                 'box': tuple(int(n) for n in box.split(','))}
        return found

    async def weather_panel(self, grid):
        """The weather card's week (design study 10-09) on this board: weather tiles of every size the grid holds, the
        days as the bench's met.no entity and the demo give them, each tile's card opened with a finger, light and dark."""
        from core import extras, state_message
        now = MOMENT.astimezone(timezone.utc)
        attrs = dict(temperature=10.6, temperature_unit='°C', humidity=92, wind_speed=28, wind_speed_unit='km/h', wind_bearing=208,
                     pressure=1011, pressure_unit='hPa', visibility=10, visibility_unit='km', precipitation_unit='mm', apparent_temperature=8.4)
        states = {'weather.home': {'state': 'rainy', 'attributes': {**attrs, 'friendly_name': 'Home', 'supported_features': 3}},
                  'sensor.hall': {'state': '21.5', 'attributes': {'unit_of_measurement': '°C', 'friendly_name': 'Hall'}}}
        forecast, hourly = send_layout.demo_forecast(now), send_layout.demo_hourly(now)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        async def show(name, sizes, display='forecast'):
            tiles_in = [dict(entity='weather.home', name='Home', options={'display': display, **({'size': z} if z else {})}) for z in sizes]
            tiles_in.append(dict(entity='sensor.hall', name='Hall', options={}))
            spans = {'wide': (2, 1), 'tall': (1, 2), 'square': (2, 2), 'full': (grid.columns, grid.rows)}
            taken = set()
            for tile in tiles_in:
                w, h = spans.get(tile['options'].get('size'), (1, 1))
                w, h = min(w, grid.columns), min(h, grid.rows)
                slot = 0
                while True:
                    page, cell = divmod(slot, grid.slots)
                    row, col = divmod(cell, grid.columns)
                    cells = {(page, row + r, col + c) for r in range(h) for c in range(w)}
                    if col + w <= grid.columns and row + h <= grid.rows and not cells & taken:
                        break
                    slot += 1
                taken |= cells
                tile['slot'] = slot
            record = send_layout.migrate_legacy(dict(title='Weather', tiles=tiles_in), grid)
            tiles = send_layout.compile_tiles(record['layout'], grid)
            bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
            values = [state_message(i, t, states, extras(t, states, forecast if t['entity'].startswith('weather.') else None, None,
                                                         hourly if t['entity'].startswith('weather.') else None, now, week=True), week=True)
                      for i, t in enumerate(tiles)]
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            await self.call('render_page', page=0)
            await self.page_done(0)
            await asyncio.sleep(1.0)
            await self.render(name)
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            await self.render(name + '-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.5)
        await show('weather-wide', ['wide'])
        await show('weather-square', ['square'])
        await show('weather-full', ['full'])
        # The coming hours on the same sizes (a tile's Display, Hourly forecast): the curve with the rain and the time
        # axis where the card has the room, a column per hour where it is too low for that.
        await show('weather-hours-wide', ['wide'], 'hourly')
        await show('weather-hours-square', ['square'], 'hourly')
        await show('weather-hours-full', ['full'], 'hourly')
        spots = await self.slots()
        if 'weather.home' in spots:
            await self.hold(*spots['weather.home'])
            await asyncio.sleep(1.2)
            await self.render('weather-card')
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            await self.render('weather-card-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.0)
        return 1

    async def todo_panel(self, grid):
        """The to-do card (module todo, docs/TODO.md) on this board: lists on every size of tile, a finger that ticks an
        item on a tile, the full screen, its keyboard, a letter's accents, and a name offered while typing. The lists
        are made up; what the screen asks (esphome.screen_todo) is done to them as Home Assistant would, with the
        app's own todo_feed, and sent back."""
        import profiles
        import todo_feed
        from core import extras, state_message
        tz = MOMENT.tzinfo
        calls = []
        self.client.subscribe_service_calls(calls.append)

        def item(uid, summary, done=False, due=None):
            return {'uid': uid, 'summary': summary, 'status': 'completed' if done else 'needs_action', 'due': due}
        day = MOMENT.date()
        lists = {
            'todo.shopping': [item(f's{n}', name) for n, name in enumerate(('Oat milk', 'Bananas', 'Coffee beans', 'Tomatoes', 'Dishwasher tablets', 'Olive oil', 'Sourdough bread', 'Eggs', 'Toilet paper'))]
                             + [item('sb', 'Butter', True), item('sa', 'Apples', True), item('sy', 'Yoghurt', True)],
            'todo.tasks': [item('t1', 'Renew passport', due=(day.replace(day=day.day - 4)).isoformat()), item('t2', 'Call the plumber', due=day.isoformat()),
                           item('t3', 'Water the plants', due=(day.replace(day=day.day + 1)).isoformat()), item('t4', 'Return the parcel', due=(day.replace(day=day.day + 3)).isoformat()),
                           item('t5', 'Book the dentist'), item('t6', 'Pay the invoice', True)],
            'todo.chores': [item('c1', 'Empty the bins', True), item('c2', 'Vacuum upstairs', True)],
        }
        names = {'todo.shopping': 'Shopping list', 'todo.tasks': 'To do', 'todo.chores': 'Chores'}
        numbers = todo_feed.Numbers()
        states = {'sensor.hall': {'state': '21.5', 'attributes': {'unit_of_measurement': '°C', 'friendly_name': 'Hall'}}}
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        shown = {}

        def refresh_states():
            for entity, items in lists.items():
                numbers.update(entity, items)
                states[entity] = {'state': str(sum(not todo_feed.done(i) for i in items)),
                                  'attributes': {'friendly_name': names[entity], 'supported_features': 127}}

        async def send():
            refresh_states()
            values = []
            for i, t in enumerate(shown['tiles']):
                extra = extras(t, states, None, None, None, MOMENT) or {}
                if t['entity'].startswith('todo.'):
                    extra = {**extra, 'todo': todo_feed.card(t, lists[t['entity']], numbers.of(t['entity']), 127, tz, MOMENT)}
                values.append(state_message(i, t, states, extra))
            await self.sender.synchronize(self.inbox.object_id, shown['record'], region, values, shown['bars'])

        async def answer():
            """What the screen asked since the last time, done to the lists as Home Assistant does it."""
            done = 0
            while calls:
                call = calls.pop(0)
                if call.service != todo_feed.EVENT:
                    continue
                data = dict(call.data)
                tile = shown['tiles'][int(data['i'])]
                entity, items = tile['entity'], lists[tile['entity']]
                uid = numbers.uid(entity, int(data.get('n') or 0))
                asked = todo_feed.request(data['a'], items, uid, data.get('t'), 127)
                print(f"    the screen asked: {data['a']} {data.get('t') or uid or ''} -> {asked}")
                if not asked:
                    continue
                service, body = asked
                if service == 'add_item':
                    items.insert(sum(not todo_feed.done(i) for i in items), item(f'n{len(items)}{time.monotonic_ns()}', body['item']))
                elif service == 'update_item':
                    for it in items:
                        if it['uid'] == body['item']:
                            it['status'] = body.get('status', it['status'])
                            it['summary'] = body.get('rename', it['summary'])
                    items.sort(key=todo_feed.done)
                elif service == 'remove_item':
                    items[:] = [it for it in items if it['uid'] != body['item']]
                elif service == 'remove_completed_items':
                    items[:] = [it for it in items if not todo_feed.done(it)]
                done += 1
            if done:
                await send()
            return done

        async def show(name, tiles_in, dark=True):
            spans = {'wide': (2, 1), 'tall': (1, 2), 'square': (2, 2), 'full': (grid.columns, grid.rows)}
            taken = set()
            for tile in tiles_in:
                w, h = spans.get(tile['options'].get('size'), (1, 1))
                w, h = min(w, grid.columns), min(h, grid.rows)
                slot = 0
                while True:
                    page, cell = divmod(slot, grid.slots)
                    row, col = divmod(cell, grid.columns)
                    cells = {(page, row + r, col + c) for r in range(h) for c in range(w)}
                    if col + w <= grid.columns and row + h <= grid.rows and not cells & taken:
                        break
                    slot += 1
                taken |= cells
                tile['slot'] = slot
            record = send_layout.migrate_legacy(dict(title='Kitchen', tiles=tiles_in), grid)
            shown.update(record=record, tiles=send_layout.compile_tiles(record['layout'], grid), bars=[[{'k': 'clock'}] for _ in record['layout']['pages']])
            await send()
            await self.call('render_page', page=0)
            await self.page_done(0)
            await asyncio.sleep(1.0)
            await self.render(name)
            if dark:
                await both(name, False)

        async def both(name, light=True):
            if light:
                await self.render(name)
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            await self.render(name + '-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.5)

        await show('todo-sizes', [dict(entity='todo.chores', name='Chores', options={}),
                                  dict(entity='todo.shopping', name='Shopping list', options={'size': 'wide'}),
                                  dict(entity='todo.tasks', name='To do', options={'size': 'tall'}),
                                  dict(entity='todo.shopping', name='Shopping list', options={'size': 'square'}),
                                  dict(entity='sensor.hall', name='Hall', options={})])
        await show('todo-full', [dict(entity='todo.shopping', name='Shopping list', options={'size': 'full'})])
        width, height = self.canvas
        spots = await self.slots()
        if 'todo.shopping' not in spots:
            raise RuntimeError('The to-do tile is not on the page')
        # A finger ticks the row in the middle of the list: it shows at once, in its place, and the list closes up
        # only when the finger has been away for a moment.
        await self.tap(*spots['todo.shopping'])
        await self.render('todo-ticked')
        if await answer() != 1:
            raise RuntimeError('A tap on a row of the to-do tile asked nothing of the app')
        await asyncio.sleep(0.3)
        await self.render('todo-ticked-held')
        await asyncio.sleep(2.6)
        await self.render('todo-settled')
        # The board's own sizes, as module_todo.h works them out, to find the keys.
        board = self.item.board if self.item.board.startswith('checkout/') else f'checkout/{self.item.board}.yaml'
        subs = profiles.substitutions(board)
        dpi = round(float(subs['DISPLAY_DPI']))
        scale = (dpi * 100 + 85) // 170
        px = lambda n: (n * scale + 50) // 100
        mm = lambda n: (dpi * n + 12) // 25
        big = width >= mm(150) and height >= mm(85)
        key, line = mm(7), round(int(subs['FONT_HEADLINE_SIZE' if big else 'FONT_SUBLABEL_BIG_SIZE']) * 1.172)
        head, rowh = max(px(56), key + px(16)), max(key, line + px(18))
        # The card's head opens the full screen.
        tile_top = int(subs['SCROLL_Y'])
        await self.tap(width // 3, tile_top + px(14) + key // 2)
        await asyncio.sleep(1.2)
        await both('todo-card')
        # A row drawn to the left shows what may be done with its item, and a tap on Remove removes it.
        y = head + px(4) + key + px(8) + rowh * 5 // 2
        column = min(width - 2 * px(16), px(740))
        x = width // 2 + column // 4
        await self.finger([(x, y)] + [(x - n * column // 40, y) for n in range(1, 15)], rest=0.1, step=0.02)
        await asyncio.sleep(0.6)
        await self.render('todo-swiped')
        await self.tap(width // 2 + column // 2 - px(40), y)
        await asyncio.sleep(0.3)
        if await answer() != 1:
            raise RuntimeError('A tap on Remove under a row drawn aside asked nothing of the app')
        await asyncio.sleep(0.8)
        await self.render('todo-removed')
        await self.tap(width // 2, head + px(4) + key // 2)
        await asyncio.sleep(0.8)
        await self.render('todo-keys')

        def keys(offered):
            sp, g, field, margin = px(10), max(3, px(6)), key, px(16)
            kw = min(width, mm(165))
            if width - kw < mm(24):
                kw = width
            floats = kw < width
            top = head + rowh + px(8)
            whole = height - top - (margin if floats else 0) < 2 * sp + field + 5 * g + 4 * mm(7)
            if whole:
                top = 0
            room = height - top - (margin if floats and not whole else 0)
            chips = mm(6) + g
            if not offered or (room - 2 * sp - field - chips - 5 * g) // 4 < mm(13) // 2:
                chips = 0
            keyh = max(px(20), min(mm(9), (room - 2 * sp - field - chips - 5 * g) // 4))
            sh = height if whole else 2 * sp + field + chips + 5 * g + 4 * keyh
            sx, sy = (width - kw) // 2, 0 if whole else height - sh - (margin if floats else 0)
            inner, x0 = kw - 2 * sp, sx + sp
            kwid, y0 = (inner - 9 * g) // 10, sy + sp + field + chips + g + g // 2
            if whole:
                y0 = max(y0, height - sp - 4 * keyh - 3 * g)
            x2, side = x0 + (kwid + g) // 2, (3 * kwid + g) // 2
            x3 = x0 + side + g + ((inner - 2 * side - 2 * g) - (7 * kwid + 6 * g)) // 2
            spot = {}
            for n, letter in enumerate('qwertyuiop'):
                spot[letter] = (x0 + n * (kwid + g) + kwid // 2, y0 + keyh // 2)
            for n, letter in enumerate('asdfghjkl'):
                spot[letter] = (x2 + n * (kwid + g) + kwid // 2, y0 + keyh + g + keyh // 2)
            for n, letter in enumerate('zxcvbnm'):
                spot[letter] = (x3 + n * (kwid + g) + kwid // 2, y0 + 2 * (keyh + g) + keyh // 2)
            spot['offer'] = (x0 + px(24), sy + sp + field + g + (chips - g) // 2)
            spot['back'] = (x0 + inner - side // 2, y0 + 2 * (keyh + g) + keyh // 2)
            spot['row'] = keyh
            spot['accent'] = (min(x0 + inner - 4 * kwid - 2 * g, max(x0, spot['e'][0] - kwid // 2 - g)) + g + kwid // 2, y0 - keyh // 2 - g - g // 2)
            spot['chips'] = chips
            return spot
        spot = keys(True)
        for letter in 'bu':
            await self.tap(*spot[letter])
        await asyncio.sleep(0.4)
        await self.render('todo-typed')
        # Held, A shows its accents over the first row, Æ the last, its letters over the keys under it (GitHub #498). A
        # tap beside the strip (m) closes it and types nothing, and so does backspace, which erases nothing.
        await self.hold(*spot['a'])
        await asyncio.sleep(0.4)
        await self.render('todo-accents-a')
        await self.tap(*spot['m'])
        await asyncio.sleep(0.4)
        await self.render('todo-accents-closed')
        await self.hold(*spot['a'])
        await asyncio.sleep(0.4)
        await self.tap(*spot['back'])
        await asyncio.sleep(0.4)
        await self.render('todo-accents-backspace')
        # Held, a letter shows its accents; a tap takes the first.
        await self.hold(*spot['e'])
        await asyncio.sleep(0.4)
        await self.render('todo-accents')
        await self.tap(*spot['accent'])
        await asyncio.sleep(0.4)
        await self.render('todo-accent-typed')
        # Typed away again, the names of what was done before are offered, and a tap on one brings it back.
        spot = keys(True)
        if spot['chips']:
            await self.call('render_finger', x=spot['back'][0], y=spot['back'][1], down=True)
            await asyncio.sleep(1.6)
            await self.call('render_finger', x=spot['back'][0], y=spot['back'][1], down=False)
            await asyncio.sleep(0.5)
            await self.render('todo-erased')
            await self.tap(*spot['offer'])
            await asyncio.sleep(0.3)
            if await answer() != 1:
                raise RuntimeError('A tap on an offered name asked nothing of the app')
            await asyncio.sleep(0.8)
            await self.render('todo-added')
        return 1

    async def text_panel(self, grid):
        """A Home Assistant text on this board (text, input_text; module text_edit, docs/TEXT_ENTITY.md): tiles of every
        size with a short value, a long one, a password and an empty one, then the field a tap opens with its keyboard,
        a password's field, the check faded under the text's min, and a value typed and sent. The entities are made up;
        what the screen sends (text.set_value, input_text.set_value) is done to them as Home Assistant would."""
        import profiles
        from core import extras, state_message
        calls = []
        self.client.subscribe_service_calls(calls.append)
        long = ('Back at three. Parcels go to the side door behind the garden gate, please ring twice and wait a moment '
                'before you leave them on the bench under the window.')
        states = {
            'text.status': {'state': 'Back at three', 'attributes': {'friendly_name': 'Door message', 'mode': 'text', 'min': 0, 'max': 255}},
            'text.message': {'state': long, 'attributes': {'friendly_name': 'Note for the courier', 'mode': 'text', 'min': 0, 'max': 255}},
            'input_text.door_code': {'state': '2468', 'attributes': {'friendly_name': 'Door code', 'mode': 'password', 'min': 4, 'max': 8}},
            'input_text.empty': {'state': '', 'attributes': {'friendly_name': 'Shopping note', 'mode': 'text', 'min': 0, 'max': 100}},
        }
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        shown = {}

        async def send():
            values = [state_message(i, t, states, extras(t, states, None, None, None, MOMENT) or None) for i, t in enumerate(shown['tiles'])]
            await self.sender.synchronize(self.inbox.object_id, shown['record'], region, values, shown['bars'])

        async def both(name, light=True):
            if light:
                await self.render(name)
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            await self.render(name + '-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.5)

        async def show(name, tiles_in):
            spans = {'wide': (2, 1), 'tall': (1, 2), 'square': (2, 2), 'full': (grid.columns, grid.rows)}
            taken = set()
            for tile in tiles_in:
                w, h = spans.get(tile['options'].get('size'), (1, 1))
                w, h = min(w, grid.columns), min(h, grid.rows)
                slot = 0
                while True:
                    page, cell = divmod(slot, grid.slots)
                    row, col = divmod(cell, grid.columns)
                    cells = {(page, row + r, col + c) for r in range(h) for c in range(w)}
                    if col + w <= grid.columns and row + h <= grid.rows and not cells & taken:
                        break
                    slot += 1
                taken |= cells
                tile['slot'] = slot
            record = send_layout.migrate_legacy(dict(title='Hall', tiles=tiles_in), grid)
            shown.update(record=record, tiles=send_layout.compile_tiles(record['layout'], grid), bars=[[{'k': 'clock'}] for _ in record['layout']['pages']])
            await send()
            await self.call('render_page', page=0)
            await self.page_done(0)
            await asyncio.sleep(1.0)
            await both(name)

        await show('text-sizes', [dict(entity='text.status', name='Door message', options={}),
                                  dict(entity='text.message', name='Note for the courier', options={'size': 'wide'}),
                                  dict(entity='input_text.door_code', name='Door code', options={'size': 'tall'}),
                                  dict(entity='text.message', name='Note for the courier', options={'size': 'square'}),
                                  dict(entity='input_text.empty', name='Shopping note', options={})])
        width, height = self.canvas
        spots = await self.slots()
        # A small grid puts the tall tile on a later page: the two tiles the field is opened from, on a page of their own.
        if 'text.message' not in spots or 'input_text.door_code' not in spots:
            await show('text-tiles', [dict(entity='text.message', name='Note for the courier', options={}),
                                      dict(entity='input_text.door_code', name='Door code', options={})])
            spots = await self.slots()
        for entity in ('text.message', 'input_text.door_code'):
            if entity not in spots:
                raise RuntimeError(f'The tile of {entity} is not on the page')
        # The board's own sizes, as keyboard.h and detail_bar.h work them out, to find the keys.
        board = self.item.board if self.item.board.startswith('checkout/') else f'checkout/{self.item.board}.yaml'
        subs = profiles.substitutions(board)
        dpi = round(float(subs['DISPLAY_DPI']))
        scale = (dpi * 100 + 85) // 170
        px = lambda n: (n * scale + 50) // 100
        mm = lambda n: (dpi * n + 12) // 25
        large = subs.get('LOOK', 'standard') == 'standard'
        bar_key, bar_y = px(60 if large else 40), px(16 if large else 8)
        bar_x = px(16 if large else 10)

        def keys(field=False):
            # The page's text area stands above the keys, so the keyboard comes without its own field
            # (keyboard.h Spec::field), unless the glass is too short for both.
            sp, g, margin = px(10), max(3, px(6)), px(16)
            fieldh, gaps, keys_y = (mm(7), 5 * g, mm(7) + g + g // 2) if field else (0, 3 * g + g // 2, 0)
            kw = min(width, mm(165))
            if width - kw < mm(24):
                kw = width
            floats = kw < width
            top = bar_y + bar_key + px(12)
            whole = height - top - (margin if floats else 0) < 2 * sp + fieldh + gaps + 4 * mm(7)
            if whole:
                top = 0
            room = height - top - (margin if floats and not whole else 0)
            keyh = max(px(20), min(mm(9), (room - 2 * sp - fieldh - gaps) // 4))
            sh = height if whole else 2 * sp + fieldh + gaps + 4 * keyh
            sx, sy = (width - kw) // 2, 0 if whole else height - sh - (margin if floats else 0)
            if not field and (whole or sy - px(12) - top < 2 * px(16) + px(20)):
                return keys(True)
            inner, x0 = kw - 2 * sp, sx + sp
            kwid, y0 = (inner - 9 * g) // 10, sy + sp + keys_y
            if whole:
                y0 = max(y0, height - sp - 4 * keyh - 3 * g)
            spot = {}
            for n, letter in enumerate('qwertyuiop'):
                spot[letter] = (x0 + n * (kwid + g) + kwid // 2, y0 + keyh // 2)
            side, wide = (3 * kwid + g) // 2, 2 * kwid + g
            spot['back'] = (x0 + inner - side // 2, y0 + 2 * (keyh + g) + keyh // 2)
            spot['check'] = (x0 + inner - wide // 2, y0 + 3 * (keyh + g) + keyh // 2)
            # The text area's first line, a third of the way in.
            area_x = (width - (kw if kw < width else width - 2 * px(16))) // 2
            spot['text'] = (area_x + px(16) + (inner // 3), top + px(16) + px(8))
            spot['field'] = field
            return spot
        spot = keys()
        # The long value's field: its end in view, the cursor after it.
        await self.tap(*spots['text.message'])
        await asyncio.sleep(1.2)
        await both('text-field')
        # A finger on the text puts the cursor there, and a letter goes in where it stands.
        if not spot['field']:
            await self.tap(*spot['text'])
            await asyncio.sleep(0.3)
            await self.tap(*spot['q'])
            await asyncio.sleep(0.4)
            await self.render('text-caret')
        # Back sends nothing.
        await self.tap(bar_x + bar_key // 2, bar_y + bar_key // 2)
        await asyncio.sleep(0.8)
        if any(c.service.endswith('.set_value') for c in calls):
            raise RuntimeError('Back from a text\'s field sent a value')
        # The password's field: a dot per character.
        await self.tap(*spots['input_text.door_code'])
        await asyncio.sleep(1.2)
        await both('text-password')
        # Under the door code's min of 4 the check is faded, and a tap on it sends nothing.
        await self.tap(*spot['back'])
        await asyncio.sleep(0.4)
        await self.render('text-short')
        await self.tap(*spot['check'])
        await asyncio.sleep(0.6)
        if any(c.service.endswith('.set_value') for c in calls):
            raise RuntimeError('The check sent a value shorter than the text\'s min')
        for letter in 'qw':
            await self.tap(*spot[letter])
        await asyncio.sleep(0.4)
        await self.render('text-typed')
        await self.tap(*spot['check'])
        await asyncio.sleep(0.6)
        sent = [c for c in calls if c.service.endswith('.set_value')]
        if len(sent) != 1 or sent[0].service != 'input_text.set_value' or dict(sent[0].data).get('value') != '246qw':
            raise RuntimeError(f'The check sent {[(c.service, dict(c.data)) for c in sent]}, not input_text.set_value 246qw')
        print(f"    the screen sent: {sent[0].service} {dict(sent[0].data)}")
        # The tile shows the new value at once; Home Assistant takes it, and its report squares the wish.
        await self.render('text-sent')
        states['input_text.door_code']['state'] = dict(sent[0].data)['value']
        await send()
        await asyncio.sleep(1.0)
        await both('text-settled')
        return 1

    async def calendar_panel(self, grid, emoji=False):
        """The calendar card (firmware 0.56.0) on this board: a whole page and smaller cards of three calendars with the
        bench's test events (tests/fixtures/calendar/bench.json) moved to the screen's day, the full screen a finger
        opens, its hours dragged by a finger, light and dark.

        `emoji` (the round "emoji", docs/ICONS.md "An icon in a text"): the family calendar's events and the tiles' names
        carry emoji, written as for a screen that draws an icon in a text. One with an icon is that icon on the line, one
        without is left out, and no picture has a box in it."""
        import calendar_feed
        import drawn_text
        from core import extras, state_message
        tz = MOMENT.tzinfo
        fixture = json.loads((REPO / 'tests/fixtures/calendar/bench.json').read_text())
        shift = MOMENT.date() - datetime(2026, 10, 11).date()

        def moved(value):
            if not isinstance(value, str) or not value:
                return value
            if len(value) == 10:
                return (datetime.fromisoformat(value).date() + shift).isoformat()
            return (datetime.fromisoformat(value) + shift).isoformat()
        fetched = {entity: [{**e, 'start': moved(e.get('start')), 'end': moved(e.get('end'))} for e in events]
                   for entity, events in fixture['events'].items()}
        states = {entity: {**value, 'state': 'on' if entity == 'calendar.work' else 'off'} for entity, value in fixture['states'].items()}
        states['sensor.hall'] = {'state': '21.5', 'attributes': {'unit_of_measurement': '°C', 'friendly_name': 'Hall'}}
        family, work, hall = 'Family', 'Work', 'Hall'
        if emoji:
            from datetime import timedelta

            def at(minutes):
                return (MOMENT + timedelta(minutes=minutes)).isoformat()
            today = MOMENT.date()
            # A birthday that runs now (the tile's line), what comes after it, and a day's event: emoji with an icon
            # (a cake, a party, a gift, a star, a tree, a plane), one of the hearts, and two without (a tooth, a flag).
            fetched['calendar.family'] = [
                {'start': at(-10), 'end': at(50), 'summary': '🎂 Anna 🎉', 'description': 'Bring the 🎁 and a ⭐', 'location': '🏠 Home'},
                {'start': at(120), 'end': at(180), 'summary': '🦷 Dentist ✈️ 🇳🇱 then 💙', 'description': ''},
                {'start': today.isoformat(), 'end': (today + timedelta(days=1)).isoformat(), 'summary': '🎄 Tree day', 'description': ''}]
            family, work, hall = '🎂 Birthdays', 'Work 💼', '🌡️ Hall 🦷'
            states['sensor.hall']['state'] = '☀️ Sunny 🦷'
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        both = ['calendar.family', 'calendar.rooms']

        async def show(name, tiles_in):
            spans = {'wide': (2, 1), 'tall': (1, 2), 'square': (2, 2), 'full': (grid.columns, grid.rows)}
            taken = set()
            for tile in tiles_in:
                w, h = spans.get(tile['options'].get('size'), (1, 1))
                w, h = min(w, grid.columns), min(h, grid.rows)
                slot = 0
                while True:
                    page, cell = divmod(slot, grid.slots)
                    row, col = divmod(cell, grid.columns)
                    cells = {(page, row + r, col + c) for r in range(h) for c in range(w)}
                    if col + w <= grid.columns and row + h <= grid.rows and not cells & taken:
                        break
                    slot += 1
                taken |= cells
                tile['slot'] = slot
            record = send_layout.migrate_legacy(dict(title='Calendar', tiles=tiles_in), grid)
            tiles = send_layout.compile_tiles(record['layout'], grid)
            bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
            values = []
            # The render's firmware is this tree's: it draws an icon that stands in a text (drawn_text.py).
            with drawn_text.drawing({}, True):
                for i, t in enumerate(tiles):
                    extra = extras(t, states, None, None, None, MOMENT) or {}
                    if t['entity'].startswith('calendar.'):
                        extra = {**extra, 'cal': calendar_feed.card(t, fetched, states, {}, tz, MOMENT)}
                    values.append(state_message(i, t, states, extra))
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            await self.call('render_page', page=0)
            await self.page_done(0)
            await asyncio.sleep(1.0)
            await self.render(name)
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            await self.render(name + '-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.5)
        if emoji:
            await show('emoji-sizes', [dict(entity='sensor.hall', name=hall, options={}),
                                       dict(entity='calendar.family', name=family, options={}),
                                       dict(entity='calendar.family', name=family, options={'size': 'wide'}),
                                       dict(entity='sensor.hall', name=hall, options={'size': 'wide'})])
            await show('emoji-full', [dict(entity='calendar.family', name=family, options={'size': 'full', 'calendars': ['calendar.work']})])
            return 1
        await show('calendar-sizes', [dict(entity='calendar.family', name=family, options={'calendars': ['calendar.work']}),
                                      dict(entity='calendar.work', name=work, options={'size': 'square', 'calendars': both}),
                                      dict(entity='calendar.rooms', name='Room A', options={'size': 'tall', 'places': ['Room A'], 'style': 'busy_free', 'soon': 15}),
                                      dict(entity='sensor.hall', name=hall, options={})])
        await show('calendar-full', [dict(entity='calendar.work', name=work, options={'size': 'full', 'calendars': both})])
        spots = await self.slots()
        if 'calendar.work' in spots:
            await self.tap(*spots['calendar.work'])
            await asyncio.sleep(1.2)
            await self.render('calendar-card')
            # A finger drags the hours up: the day heads stay, the hours move.
            width, height = self.canvas
            x, y0, y1 = width // 2, int(height * 0.8), int(height * 0.45)
            await self.call('render_finger', x=x, y=y0, down=True)
            await asyncio.sleep(0.15)
            for i in range(1, 21):
                await self.call('render_finger', x=x, y=y0 + (y1 - y0) * i // 20, down=True)
                await asyncio.sleep(0.01)
            await self.call('render_finger', x=x, y=y1, down=False)
            await asyncio.sleep(1.2)
            await self.render('calendar-card-scrolled')
            self.client.switch_command(self.dark_switch.key, True)
            await asyncio.sleep(1.5)
            await self.render('calendar-card-dark')
            self.client.switch_command(self.dark_switch.key, False)
            await asyncio.sleep(1.0)
        return 1

    async def vacuum_probe(self):
        start = len(self.lines)
        await self.call('render_vacuum')
        line = await self.until(lambda l: 'vacuum open=' in l, 10, 'render_vacuum', start)
        m = re.search(r'vacuum open=(\d) view=(-?\d+) keys=(\S*)', line)
        keys = {}
        for item in (m[3] if m else '').split(';'):
            if '@' in item:
                cmd, point = item.split('@')
                keys.setdefault(int(cmd), []).append(tuple(int(n) for n in point.split(',')))
        return {'open': bool(m and m[1] == '1'), 'view': int(m[2]) if m else -1, 'keys': keys}

    async def vacuum_panel(self, grid):
        """The vacuum card of the module (module_vacuum_card.h) the way it is used: a tap opens it with the robot's map
        (cleaned up and in the screen's look by the add-on's own vacuum_map), rooms picked in the order of the taps with
        Start counting them, the views of the rooms, the routines and suction and water, and the card of robots that offer
        less: no map, no pause, no battery, no dock, unavailable. A map from VACUUM_MAP (a PNG) replaces the drawn one."""
        import vacuum_map
        from core import state_message
        calls = []
        self.client.subscribe_service_calls(calls.append)
        ENTITY = 'vacuum.robot'
        FULL = 4 | 8 | 16 | 32 | 512 | 4096 | 8192 | 16384
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        def drawn_map():
            """A floor plan as a robot's integration draws it: a grid of 4-pixel cells, loud room colours, a hatched
            carpet, specks and the robot at its dock. Nobody's home."""
            from PIL import Image, ImageDraw
            g, w, h = 4, 160, 84
            cells = Image.new('RGBA', (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(cells)
            wall = (93, 109, 126, 255)
            rooms = [((2, 2, 60, 22), (165, 105, 189, 255)), ((2, 22, 50, 82), (217, 136, 128, 255)),
                     ((50, 50, 96, 82), (240, 178, 122, 255)), ((60, 2, 158, 82), (133, 193, 233, 255)), ((50, 22, 60, 50), (133, 193, 233, 255))]
            for box, colour in rooms:
                d.rectangle(box, fill=colour, outline=wall)
            d.rectangle((60, 30, 96, 50), fill=wall)
            for x in range(110, 140):
                for y in range(18, 34):
                    if (x + y) % 2:
                        cells.putpixel((x, y), (169, 247, 169, 255))
            for x, y in ((20, 40), (30, 60), (120, 70), (140, 50)):
                cells.putpixel((x, y), wall)
            image = cells.resize((w * g, h * g), Image.NEAREST)
            dd = ImageDraw.Draw(image)
            dd.ellipse((400, 10, 432, 42), fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=2)
            out = io.BytesIO()
            image.save(out, 'PNG')
            return out.getvalue()
        own = os.environ.get('VACUUM_MAP')
        drawing = vacuum_map.read(Path(own).read_bytes() if own else drawn_map())
        rows = {'mode': {'e': 'select.robot_cleaning_mode', 's': 'vac_and_mop', 'o': ['vacuum', 'vac_and_mop', 'mop'],
                         'l': ['Vacuum', 'Vac & mop', 'Mop'], 'r': 'vbm'},
                'water': {'e': 'select.robot_mop_intensity', 's': 'standard', 'o': ['mild', 'standard', 'intense'], 'l': ['Mild', 'Standard', 'Intense']},
                'fan': {'o': ['quiet', 'balanced', 'turbo', 'max'], 'l': ['Quiet', 'Normal', 'Turbo', 'Max']}}
        four = [['hall', 'Hall', 'F081A', 0], ['kitchen', 'Kitchen', 'F0B7C', 0], ['bedroom', 'Bedroom', 'F02E3', 0], ['living_room', 'Living room', 'F04B9', 0]]
        ten = [['hall', 'Hall', 'F081A', 0], ['living_room', 'Living room', 'F04B9', 0], ['kitchen', 'Kitchen', 'F0B7C', 0],
               ['dining_room', 'Dining room', 'F0A70', 0], ['toilet', 'Toilet', 'F09AB', 0], ['landing', 'Landing', 'F04CD', 1],
               ['bedroom', 'Bedroom', 'F02E3', 1], ['nursery', 'Nursery', 'F18FB', 1], ['bathroom', 'Bathroom', 'F09A0', 1], ['study', 'Study', 'F1239', 1]]
        routines = [['button.robot_kitchen_clean', 'Kitchen clean'], ['button.robot_deep', 'Deep'], ['button.robot_vac_then_mop', 'Vac followed by mop']]
        card_map = {'e': 'image.robot_home', 'm': '2026-09-15T08:00:00+00:00'}
        def scene(state, features=FULL, battery=100, charging=True, more=None, vc=None, room=None, extra=True):
            attributes = {'friendly_name': 'Robot', 'supported_features': features, 'fan_speed': 'turbo'}
            if features & 32:
                attributes['fan_speed_list'] = rows['fan']['o']
            x = dict(rows) if extra else {}
            if not features & 32:
                x.pop('fan', None)
            if battery is not None:
                x['bat'] = battery
                if charging:
                    x['chg'] = 1
            if room:
                x['room'] = room
            if vc is not None:
                x['vc'] = vc
            return {'state': state, 'attributes': attributes}, x
        served = [0]
        async def answer_maps(since=0):
            # Every question not answered yet, as the add-on answers each: a card built again after a change of look
            # asks before the next tap.
            for call, read in self.unanswered(calls):
                if read.question.sources[0].kind != 'vacuum':
                    continue
                # The map drawn at its place's size, in the screen's look and on the card's ground the place names, then
                # painted as every picture (picture_sources.Sources._vacuum).
                ground, dark = read.question.places[0].ground, read.question.dark
                body, _ = painted(read.question, [lambda w, h: vacuum_map.render(drawing, (w, h), ground, dark)])
                url = self.pictures.url(f'{self.item.key}-vmap-{served[0]}.bmp', body)
                served[0] += 1
                await self.reply(read, url)
                call.data['_answered'] = '1'
        record = send_layout.migrate_legacy(dict(title='Robot', tiles=[dict(entity=ENTITY, name='Robot', options={}, slot=0)]), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        async def push(state, x):
            states = {ENTITY: state}
            await self.sender.synchronize(self.inbox.object_id, record, region, [state_message(0, tiles[0], states, x)], bars)
            await asyncio.sleep(0.8)
        async def until_open(want=True, timeout=8):
            end = time.monotonic() + timeout
            while True:
                card = await self.vacuum_probe()
                if card['open'] == want:
                    return card
                if time.monotonic() > end:
                    raise RuntimeError(f'vacuum: the card never {"opened" if want else "closed"}: {card}')
                await asyncio.sleep(0.15)
        async def settle(since):
            await asyncio.sleep(0.6)
            await answer_maps(since)
            await asyncio.sleep(1.6)
            await answer_maps(since)
            await asyncio.sleep(0.6)
        async def tap_cmd(cmd, index=0):
            card = await self.vacuum_probe()
            spots = card['keys'].get(cmd)
            if not spots:
                self.warnings.append(f'vacuum: no key {cmd} on {card["view"]}: {sorted(card["keys"])}')
                return False
            since = len(calls)
            await self.tap(*spots[min(index, len(spots) - 1)])
            await settle(since)
            return True
        async def back():
            card = await self.alarm_probe()
            if card['back']:
                await self.tap(*card['back'][:2])
                await asyncio.sleep(0.8)
        only = os.environ.get('VACUUM_ONLY')  # one scene by its name's end, for a quick look at one change
        async def show(name, state, x, then=None, dark=False):
            if only and not name.endswith(only):
                return
            await push(state, x)
            await self.call('render_page', page=0)
            await self.page_done(0)
            await asyncio.sleep(0.6)
            spots = await self.slots()
            since = len(calls)
            # An unavailable tile opens no card: the card is opened while the robot is there, and then it goes.
            gone = state['state'] == 'unavailable'
            if gone:
                await push({**state, 'state': 'docked'}, x)
            await self.tap(*spots[ENTITY])
            await until_open()
            if gone:
                await push(state, x)
            await settle(since)
            await self.render(name)
            if dark:
                self.client.switch_command(self.dark_switch.key, True)
                since = len(calls)
                await settle(since)
                await self.render(name + '-dark')
                self.client.switch_command(self.dark_switch.key, False)
                await asyncio.sleep(1.5)
            card = await self.alarm_probe()
            if card['faults']:
                self.warnings.append(f'vacuum {name}: {card["faults"]}')
            if then:
                await then()
            card = await self.vacuum_probe()
            while card['open'] and card['view'] > 0:
                await back()
                card = await self.vacuum_probe()
            await back()
            await until_open(False)
        async def full_round():
            if await tap_cmd(810 + 1):
                await tap_cmd(810 + 3)
                await self.render('vacuum-card-picked')
            if await tap_cmd(840):
                await tap_cmd(810 + 0)
                await self.render('vacuum-rooms')
                await back()
            if await tap_cmd(841):
                await self.render('vacuum-routines')
                await back()
            if await tap_cmd(842):
                await self.render('vacuum-how')
                await back()
        await show('vacuum-card', *scene('docked', vc={'map': card_map, 'rooms': four, 'rt': routines}), then=full_round, dark=True)
        await show('vacuum-card-cleaning', *scene('cleaning', battery=64, charging=False, room='Living room',
                                                  vc={'map': card_map, 'rooms': four, 'rt': routines, 'pg': 45, 'ar': 18}))
        await show('vacuum-card-error', *scene('error', battery=38, charging=False, vc={'map': card_map, 'rooms': four, 'rt': routines, 'err': 'Main brush jammed'}))
        async def ten_round():
            if await tap_cmd(840):
                await self.render('vacuum-rooms-floors')
                await back()
        await show('vacuum-card-ten', *scene('docked', vc={'map': card_map, 'rooms': ten, 'floors': ['Ground floor', 'First floor'], 'rt': routines}), then=ten_round)
        async def unmapped_round():
            if await tap_cmd(840):
                await self.render('vacuum-rooms-unmapped')
                await back()
        many_routines = [[f'button.robot_routine_{n}', name] for n, name in enumerate(
            ['Kitchen after dinner', 'Hall quick', 'Deep clean', 'Bedrooms', 'Living room twice', 'Mop only', 'Vacuum only',
             'Around the table', 'Under the bed', 'Bathroom', 'Weekly', 'Before guests', 'Pet hair', 'Night run', 'Edges',
             'Carpet boost', 'Spot clean', 'Hallway mop', 'Office', 'Everything'])]
        async def routines_round():
            if await tap_cmd(841):
                await self.render('vacuum-routines-20')
                await tap_cmd(850)
                await self.render('vacuum-routines-20-page2')
                await back()
        await show('vacuum-card-routines20', *scene('docked', vc={'map': card_map, 'rooms': four, 'rt': many_routines}), then=routines_round)
        await show('vacuum-card-unmapped', *scene('docked', vc={'map': card_map, 'unmapped': 1}), then=unmapped_round)
        await show('vacuum-card-nomap', *scene('docked', vc={'rooms': four, 'rt': routines}))
        await show('vacuum-card-switchbot', *scene('cleaning', features=1 | 16 | 4096 | 8192, battery=72, charging=False, extra=False))
        await show('vacuum-card-cloud', *scene('docked', features=4 | 16 | 32 | 4096 | 8192, battery=None, extra=False))
        await show('vacuum-card-miele', *scene('cleaning', features=4 | 8 | 32 | 4096 | 8192, battery=55, charging=False, extra=False))
        await show('vacuum-card-unavailable', *scene('unavailable', features=0, battery=None, vc={'map': card_map, 'rooms': four, 'rt': routines}))
        return 1

    async def humidifier_panel(self, grid):
        """Humidifiers and dehumidifiers (firmware 0.42.0+) as tiles of every size and as their card, in the states Home
        Assistant has for them: drying, humidifying, idle, off, without a humidity sensor, unavailable. Each scene is its own layout; the cards a finger
        opens are rendered, the laundry room's in Dark mode too."""
        from core import extras, state_message
        def unit(state, name, device_class='humidifier', action=None, current=None, target=None, modes=None, mode=None, **more):
            attributes = {'friendly_name': name, 'device_class': device_class, 'min_humidity': 0, 'max_humidity': 100,
                          'supported_features': 1 if modes else 0, **more}
            if modes:
                attributes.update(available_modes=modes, mode=mode)
            if action:
                attributes['action'] = action if state == 'on' else 'off'
            if current is not None:
                attributes['current_humidity'] = current
            if target is not None:
                attributes['humidity'] = target
            return {'state': state, 'attributes': attributes, 'last_changed': MOMENT.isoformat()}
        # A generic hygrostat on a smart plug in a laundry room (GitHub #128): a dehumidifier with Home Assistant's away
        # mode; a bedroom humidifier with every standard mode; and the rest of what Home Assistant reports.
        states = {'humidifier.laundry': unit('on', 'Laundry room', 'dehumidifier', 'drying', 68, 55, ['normal', 'away'], 'normal'),
                  'humidifier.bedroom': unit('on', 'Bedroom', 'humidifier', 'humidifying', 38, 45,
                                             ['normal', 'eco', 'sleep', 'boost', 'auto', 'baby'], 'sleep'),
                  'humidifier.living': unit('on', 'Living room', 'humidifier', 'idle', 46, 45, ['normal', 'eco', 'boost'], 'eco'),
                  'humidifier.office': unit('off', 'Office', 'dehumidifier', 'off', 52, 50),
                  'humidifier.cellar': unit('on', 'Cellar', 'dehumidifier', None, None, 60),
                  'humidifier.attic': unit('unavailable', 'Attic'),
                  # An integration's own modes have no icon: the card lists them by name.
                  'humidifier.closet': unit('on', 'Closet', 'dehumidifier', 'idle', 51, 50, ['continuous', 'laundry', 'auto'], 'laundry')}
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        async def show(name, tiles_in, title='Humidity'):
            tiles_in = [dict(t) for t in tiles_in]
            # First fit, page after page: a tile spans its size's columns and rows from the cell it starts in.
            spans = {'single': (1, 1), 'wide': (2, 1), 'tall': (1, 2), 'square': (2, 2), 'full': (grid.columns, grid.rows)}
            taken = set()
            for tile in tiles_in:
                tile.setdefault('name', states[tile['entity']]['attributes']['friendly_name'])
                # A grid of one column (a board standing up) has no double width: its single cell is already the width.
                if grid.columns < 2 and tile['options'].get('size') in ('wide', 'square'):
                    tile['options'] = {**tile['options'], 'size': 'tall' if tile['options']['size'] == 'square' else 'single'}
                    if tile['options']['size'] == 'single':
                        tile['options'].pop('size')
                w, h = spans[tile['options'].get('size', 'single')]
                w, h = min(w, grid.columns), min(h, grid.rows)
                slot = 0
                while True:
                    page, cell = divmod(slot, grid.slots)
                    row, col = divmod(cell, grid.columns)
                    cells = {(page, row + r, col + c) for r in range(h) for c in range(w)}
                    if col + w <= grid.columns and row + h <= grid.rows and not cells & taken:
                        break
                    slot += 1
                taken |= cells
                tile['slot'] = slot
            record = send_layout.migrate_legacy(dict(title=title, tiles=tiles_in), grid)
            tiles = send_layout.compile_tiles(record['layout'], grid)
            bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
            values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
            pages = len(record['layout']['pages'])
            for page in range(pages):
                await self.call('render_page', page=page)
                await self.page_done(page)
                await asyncio.sleep(1.0)
                await self.render(name if pages == 1 else f'{name}-{page + 1}')
            await self.call('render_page', page=0)
            await self.page_done(0)
            await asyncio.sleep(0.6)
        async def card(name, entity, dark=False):
            spots = await self.slots()
            if entity not in spots:
                self.warnings.append(f'humidifier: {entity} is not on the glass for {name}')
                return
            await self.hold(*spots[entity])
            opened = await self.alarm_until(lambda c: c['open'], f'holding {entity} never opened its card')
            await asyncio.sleep(0.8)
            await self.render(name)
            if opened['faults']:
                self.warnings.append(f'humidifier card {entity}: {opened["faults"]}')
            if dark:
                self.client.switch_command(self.dark_switch.key, True)
                await asyncio.sleep(1.5)
                await self.render(name + '-dark')
                self.client.switch_command(self.dark_switch.key, False)
                await asyncio.sleep(1.5)
            await self.tap(*opened['back'][:2])
            await self.alarm_until(lambda c: not c['open'], 'Back never closed the card')
        e = lambda entity, **options: dict(entity=entity, options=options)
        everyone = [e(x) for x in states if x != 'humidifier.closet']
        await show('humidifier-tiles', everyone)
        self.client.switch_command(self.dark_switch.key, True)
        await asyncio.sleep(1.5)
        await self.render('humidifier-tiles-dark')
        self.client.switch_command(self.dark_switch.key, False)
        await asyncio.sleep(1.5)
        for entity in ('humidifier.laundry', 'humidifier.bedroom', 'humidifier.office', 'humidifier.cellar'):
            await card(f'humidifier-card-{entity.split(".")[1]}', entity, dark=entity == 'humidifier.laundry')
        await show('humidifier-own-modes', [e('humidifier.closet')])
        await card('humidifier-card-closet', 'humidifier.closet')
        await show('humidifier-wide', [e('humidifier.laundry', size='wide', controls='setpoint'),
                                       e('humidifier.bedroom', size='wide', controls='slider'),
                                       e('humidifier.bedroom', size='wide', controls='mode'),
                                       e('humidifier.office', size='wide', controls='toggle'),
                                       e('humidifier.living', size='wide', controls='setpoint'),
                                       e('humidifier.cellar', size='wide', controls='setpoint')])
        await show('humidifier-square', [e('humidifier.bedroom', size='square', controls='setpoint_mode'),
                                         e('humidifier.laundry'), e('humidifier.office')])
        await show('humidifier-square-laundry', [e('humidifier.laundry', size='square', controls='setpoint_mode'),
                                                 e('humidifier.bedroom'), e('humidifier.living')])
        await show('humidifier-tall', [e('humidifier.laundry', size='tall', controls='setpoint_mode'),
                                       e('humidifier.bedroom', size='tall', controls='setpoint_mode')])
        await show('humidifier-full', [e('humidifier.bedroom', size='full', controls='setpoint_mode')])
        return 1

    async def climate_panel(self, grid):
        """A thermostat's card with and without its swing row (`--only climate`): a ducted air conditioner whose
        integration lists swing modes while the feature is off in supported_features shows its fan row alone, as Home
        Assistant's own card does; the same unit with the feature on shows both rows. The ducted one in Dark mode too."""
        from core import extras, state_message
        def unit(name, features, swing=True):
            attributes = {'friendly_name': name, 'current_temperature': 21.5, 'temperature': 20, 'min_temp': 16,
                          'max_temp': 32, 'target_temp_step': 0.5, 'hvac_action': 'cooling',
                          'hvac_modes': ['off', 'cool', 'heat', 'dry', 'fan_only'],
                          'fan_modes': ['Auto', 'Quiet', 'Low', 'Medium'], 'fan_mode': 'Low',
                          'supported_features': features}
            if swing:
                attributes.update(swing_modes=['Highest', 'Middle', 'Normal', 'Lowest', 'Swing'], swing_mode='Swing')
            return {'state': 'cool', 'attributes': attributes, 'last_changed': MOMENT.isoformat()}
        # 393: a temperature, a fan, off and on. 425: the same with swing. 8: a fan coil with a fan alone, no temperature
        # to set and no turn_off or turn_on, so its card has no setpoint card and its power key sets the mode "off".
        states = {'climate.ducted': unit('Ducted', 393), 'climate.split': unit('Split unit', 425),
                  'climate.fan_coil': unit('Fan coil', 8, swing=False)}
        states['climate.fan_coil']['attributes'].pop('temperature')
        # A thermostat that keeps a range: the longest line a tile writes ("Heat/Cool · 18 - 22° · Now 21.5°"), which a
        # narrow tile shortens in turn (tile_controls::climate_tile_shorter).
        states['climate.range'] = unit('Range', 386 | 8, swing=False)
        states['climate.range']['state'] = 'heat_cool'
        states['climate.range']['attributes'].update(hvac_modes=['off', 'heat_cool', 'cool', 'heat'], target_temp_low=18, target_temp_high=22)
        states['climate.range']['attributes'].pop('temperature')
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        # First a thermostat's tile with its keys on it (before the cards, which need a finger: a board without touch
        # shows these and stops at the first card): the number between minus and plus and the mode bar, on a square tile
        # (the keys alone beside a big number) and on a wide one (the stepper in its pill, where the glass has the
        # room). On a glass of ink these keys are paper on the card's paper and show only by their rims; no picture of
        # a paper board held them until 2026-11-29, when they stood as a loose plus, minus and mode glyphs.
        keyed = [dict(entity=entity, name=states[entity]['attributes']['friendly_name'], slot=n * grid.slots,
                      options={'size': size, 'controls': 'setpoint_mode'})
                 for n, (entity, size) in enumerate((('climate.ducted', 'square'), ('climate.split', 'wide'), ('climate.range', 'square')))]
        record = send_layout.migrate_legacy(dict(title='Climate', tiles=keyed), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        for page, tile in enumerate(keyed):
            await self.call('render_page', page=page)
            await self.page_done(page)
            await asyncio.sleep(1.0)
            await self.render(f'climate-tile-keys-{page + 1}-{tile["options"]["size"]}')
        tiles_in = [dict(entity=entity, name=state['attributes']['friendly_name'], options={}, slot=slot)
                    for slot, (entity, state) in enumerate(states.items())]
        record = send_layout.migrate_legacy(dict(title='Climate', tiles=tiles_in), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await self.call('render_page', page=0)
        await self.page_done(0)
        await asyncio.sleep(1.0)
        await self.render('climate-tiles')
        for name, entity, dark in (('climate-card-no-swing', 'climate.ducted', True), ('climate-card-swing', 'climate.split', False),
                                   ('climate-card-no-setpoint', 'climate.fan_coil', True)):
            spots = await self.slots()
            if entity not in spots:
                self.warnings.append(f'climate: {entity} is not on the glass')
                continue
            await self.hold(*spots[entity])
            opened = await self.alarm_until(lambda c: c['open'], f'holding {entity} never opened its card')
            await asyncio.sleep(0.8)
            await self.render(name)
            if opened['faults']:
                self.warnings.append(f'climate card {entity}: {opened["faults"]}')
            if dark:
                self.client.switch_command(self.dark_switch.key, True)
                await asyncio.sleep(1.5)
                await self.render(name + '-dark')
                self.client.switch_command(self.dark_switch.key, False)
                await asyncio.sleep(1.5)
            await self.tap(*opened['back'][:2])
            await self.alarm_until(lambda c: not c['open'], 'Back never closed the card')
        return 1

    async def marquee_round(self, grid):
        """A long name and a long second line rolling by (`--only marquee`, Tile::name_scroll and sub_scroll), frame by
        frame: an airco in fan-only mode whose line does not fit, a lamp whose name does not fit, and the same two with
        their roll off, ended in dots or a shorter wording as before. Snapshots one after another (render() waits for two
        equal ones, which a moving line never gives), each kept as marquee-NN.png with its time since the first in
        marquee.txt, and marquee-sheet.png with them all. The rolling ones must move and the still ones must not."""
        from core import extras, state_message
        airco = {'state': 'fan_only', 'last_changed': MOMENT.isoformat(), 'attributes': {
            'friendly_name': 'Airco', 'current_temperature': 22.5, 'temperature': 20, 'min_temp': 16, 'max_temp': 32,
            'target_temp_step': 0.5, 'hvac_modes': ['off', 'heat_cool', 'cool', 'heat', 'fan_only', 'dry'],
            'fan_modes': ['auto'], 'fan_mode': 'auto', 'supported_features': 393}}
        lamp = {'state': 'on', 'last_changed': MOMENT.isoformat(), 'attributes': {
            'friendly_name': 'Lampen in de hal bij de voordeur', 'brightness': 180, 'color_mode': 'brightness',
            'supported_color_modes': ['brightness']}}
        states = {'climate.airco': airco, 'light.hall': lamp, 'climate.airco_still': airco, 'light.hall_still': lamp}
        names = {'climate.airco': 'Airco', 'light.hall': 'Lampen in de hal bij de voordeur',
                 'climate.airco_still': 'Airco (off)', 'light.hall_still': 'Lampen in de hal bij de voordeur (off)'}
        still = {'climate.airco_still': {'sub_scroll': 'off'}, 'light.hall_still': {'name_scroll': 'off'}}
        region = dict(keepalive=120, clock_24h=True, numbers='comma', group_min=1, percent_space=False)
        tiles_in = [dict(entity=entity, name=names[entity], options=still.get(entity, {}), slot=slot)
                    for slot, entity in enumerate(states)]
        record = send_layout.migrate_legacy(dict(title='Marquee', tiles=tiles_in), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await self.call('render_page', page=0)
        await self.page_done(0)
        frames, first, times = [], None, []
        count, every = int(os.environ.get('MARQUEE_FRAMES', '24')), float(os.environ.get('MARQUEE_EVERY', '0.25'))
        for n in range(count):
            image = await self.snapshot(self.out / 'marquee.ppm')
            now = time.monotonic()
            first = first if first is not None else now
            times.append(now - first)
            image.save(self.out / f'marquee-{n:02d}.png')
            frames.append(image)
            await asyncio.sleep(every)
        (self.out / 'marquee.ppm').unlink(missing_ok=True)
        (self.out / 'marquee.txt').write_text(''.join(f'marquee-{n:02d}.png {t:6.2f} s\n' for n, t in enumerate(times)))
        w, h = frames[0].size
        across = 4
        sheet = Image.new('RGB', (across * (w + 8), ((count + across - 1) // across) * (h + 24)), 'white')
        draw = ImageDraw.Draw(sheet)
        for n, (image, t) in enumerate(zip(frames, times)):
            x, y = (n % across) * (w + 8), (n // across) * (h + 24)
            draw.text((x + 4, y + 4), f'{n:02d}  {t:5.2f} s', fill=(0, 0, 0))
            sheet.paste(image, (x, y + 20))
        sheet.save(self.out / 'marquee-sheet.png')
        changed = sum(a.tobytes() != b.tobytes() for a, b in zip(frames, frames[1:]))
        if not changed:
            self.warnings.append('marquee: no frame differs from the one before: nothing rolled')
        return 1

    async def remote_panel(self, grid):
        """A remote (firmware 0.22.0, GitHub #117) the way it is used: a tap opens its card, as Home Assistant's tile card
        opens its dialog, with the power key in the top bar and the activities where the remote has them; the tap option
        toggle switches it, and a key is a tile of its own that performs remote.send_command."""
        from core import extras, state_message
        calls = []
        self.client.subscribe_service_calls(calls.append)
        def remote(state, name, activity=None, activities=None):
            attributes = {'friendly_name': name, 'supported_features': 4 if activities else 0}
            if activities:
                attributes.update(activity_list=activities, current_activity=activity)
            return {'state': state, 'attributes': attributes, 'last_changed': MOMENT.isoformat()}
        hub = ['Watch TV', 'Watch a film', 'Listen to music', 'Play a game']
        states = {'remote.living_room': remote('on', 'Living room', 'Watch TV', hub),
                  'remote.apple_tv': remote('on', 'Apple TV'),
                  'remote.bluray': remote('off', 'Blu-ray'),
                  'remote.shield': remote('on', 'Shield'),
                  'remote.bluray_ir': remote('on', 'Blu-ray IR'),
                  'remote.cinema': remote('unavailable', 'Cinema')}
        tiles_in = [dict(entity=e, name=states[e]['attributes']['friendly_name']) for e in states]
        tiles_in[3]['options'] = {'tap': 'toggle'}
        # A key of the Blu-ray player: Perform action with the command typed, and the device a Broadlink asks for.
        tiles_in[4].update(name='Play', options={'tap': 'action', 'icon': 'play', 'action': {
            'action': 'remote.send_command', 'data': {'command': 'play', 'device': 'bluray'}}})
        tiles_in = tiles_in[:grid.columns * grid.rows]
        for slot, tile in enumerate(tiles_in):
            tile['slot'] = slot
        record = send_layout.migrate_legacy(dict(title='Remotes', tiles=tiles_in), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        # The Apple TV's keypad (firmware 0.22.0) as the add-on sends it for its integration (catalogue.remote_keypad).
        import catalogue
        keypads = {'remote.apple_tv': 'apple_tv'}
        async def push():
            values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
            for value in values:
                keys = catalogue.remote_keypad(keypads.get(value['entity']))
                if keys:
                    value.setdefault('x', {})['keys'] = keys
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await push()
        await self.call('render_page', page=0)
        await self.page_done(0)
        faults = []
        async def call_for(service, since):
            end = time.monotonic() + 8
            while time.monotonic() < end:
                found = [c for c in calls[since:] if c.service == service]
                if found:
                    return found[-1]
                await asyncio.sleep(0.05)
            raise RuntimeError(f'remote: the screen never sent {service}: {[c.service for c in calls[since:]]}')
        def answer(sent, ok=True):
            self.client.send_homeassistant_action_response(sent.call_id, ok, '', b'')
        def sent_as(sent, data):
            if dict(sent.data) != data:
                faults.append(f'{sent.service} went out as {dict(sent.data)}, not {data}')
        await asyncio.sleep(1.6)
        await self.render('remote-tiles')
        cards = await self.cards()
        spots = await self.slots()
        grey = cards['remote.bluray']['circle']
        def expect(entity, value, lit, icon, where):
            card = cards.get(entity)
            if card is None:
                faults.append(f'{where}: {entity} is not on the glass')
                return
            if card['value'] != value:
                faults.append(f'{where}: {entity} says "{card["value"]}", not "{value}"')
            if card['icon'] != icon:
                faults.append(f'{where}: {entity} draws icon {card["icon"]}, not {icon}')
            if (card['circle'] != grey) != lit:
                faults.append(f'{where}: {entity} is {"coloured" if card["circle"] != grey else "grey"}, expected {"coloured" if lit else "grey"}')
        expect('remote.living_room', 'Watch TV', True, 'F0454', 'start')
        expect('remote.bluray', 'Off', False, 'F0EC4', 'start')
        if 'remote.shield' in cards:
            expect('remote.shield', 'On', True, 'F0454', 'start')
        # A tap opens the card: the power key and the four activities, the one it runs marked.
        await self.tap(*spots['remote.living_room'])
        card = await self.alarm_until(lambda c: c['open'] and len(c['modes']) == 5, 'the hub never opened its card with power and four activities')
        faults += [f'hub card: {f}' for f in card['faults'].split(';') if f]
        await self.render('remote-card')
        since = len(calls)
        await self.tap(*card['modes'][2][:2])
        sent = await call_for('remote.turn_on', since)
        sent_as(sent, {'entity_id': 'remote.living_room', 'activity': 'Watch a film'})
        answer(sent)
        states['remote.living_room'] = remote('on', 'Living room', 'Watch a film', hub)
        await push()
        await asyncio.sleep(0.8)
        await self.render('remote-card-activity')
        # The power key turns it off; the card shows no activity then.
        card = await self.alarm_until(lambda c: c['open'], 'the card closed')
        since = len(calls)
        await self.tap(*card['modes'][0][:2])
        sent = await call_for('remote.turn_off', since)
        sent_as(sent, {'entity_id': 'remote.living_room'})
        answer(sent)
        states['remote.living_room'] = remote('off', 'Living room', None, hub)
        await push()
        await asyncio.sleep(0.8)
        await self.render('remote-card-off')
        card = await self.alarm_until(lambda c: c['open'], 'the card closed')
        await self.tap(*card['back'][:2])
        await asyncio.sleep(0.6)
        # A remote without activities: its card is the power key alone.
        await self.tap(*spots['remote.bluray'])
        card = await self.alarm_until(lambda c: c['open'] and len(c['modes']) == 1, 'the Blu-ray card never opened with its power key alone')
        faults += [f'plain card: {f}' for f in card['faults'].split(';') if f]
        await self.render('remote-card-plain')
        await self.tap(*card['back'][:2])
        await asyncio.sleep(0.6)
        # A key: remote.send_command with the typed command and the device.
        if 'remote.bluray_ir' in spots:
            since = len(calls)
            await self.tap(*spots['remote.bluray_ir'])
            sent = await call_for('remote.send_command', since)
            sent_as(sent, {'entity_id': 'remote.bluray_ir', 'command': 'play', 'device': 'bluray'})
            answer(sent)
        # Set to On / off, a tap switches it, as Home Assistant's toggle sends it: turn_on or turn_off by the state the
        # tile shows, never toggle (optimistic_lvgl.h, toggle_tap). The Shield is on.
        if 'remote.shield' in spots:
            since = len(calls)
            await self.tap(*spots['remote.shield'])
            sent = await call_for('remote.turn_off', since)
            sent_as(sent, {'entity_id': 'remote.shield'})
            answer(sent)
        # The keypad: power in the bar, four arrows and OK, Back, Home, Play/Pause, the volume.
        if 'remote.apple_tv' in spots:
            await self.tap(*spots['remote.apple_tv'])
            card = await self.alarm_until(lambda c: c['open'] and len(c['modes']) >= 6, 'the Apple TV never opened its keypad')
            faults += [f'keypad: {f}' for f in card['faults'].split(';') if f]
            await self.render('remote-keypad')
            # modes: the power key, the four arrows, OK, then the round keys.
            for index, command in ((1, 'up'), (5, 'select'), (len(card['modes']) - 2, 'volume_up')):
                since = len(calls)
                await self.tap(*card['modes'][index][:2])
                sent = await call_for('remote.send_command', since)
                sent_as(sent, {'entity_id': 'remote.apple_tv', 'command': command})
            # Down three times in quick succession, as on a remote: three commands, none dropped.
            since = len(calls)
            for _ in range(3):
                await self.tap(*card['modes'][2][:2])
                await asyncio.sleep(0.1)
            await asyncio.sleep(1.0)
            downs = [c for c in calls[since:] if c.service == 'remote.send_command' and dict(c.data).get('command') == 'down']
            if len(downs) != 3:
                faults.append(f'three quick taps on down sent {len(downs)} commands')
            # Each integration's own keys, as Home Assistant's source has them: the row holds what that remote has.
            for platform in ('androidtv_remote', 'roku', 'sky_remote', 'lg_netcast', 'jvc_projector'):
                keypads['remote.apple_tv'] = platform
                await push()
                await asyncio.sleep(1.0)
                card = await self.alarm_until(lambda c: c['open'], 'the card closed')
                faults += [f'{platform} keypad: {f}' for f in card['faults'].split(';') if f]
                await self.render(f'remote-keypad-{platform}')
            await self.tap(*card['back'][:2])
            await asyncio.sleep(0.6)
        await asyncio.sleep(1.6)
        await self.render('remote-tiles-end')
        self.failures += [f'remote: {f}' for f in faults]
        self.warnings.append(f'remote: card, activity, power, plain card, key, toggle; {len(calls)} calls')

    async def media_probe(self):
        start = len(self.lines)
        await self.call('render_media')
        line = await self.until(lambda l: MEDIA.search(l), 10, 'render_media', start)
        m = MEDIA.search(line)
        point = lambda text: tuple(int(n) for n in text.split(',')) if text else None
        points = lambda text: [point(p) for p in text.split(';') if p]
        library = dict(part.split('=', 1) for part in m[8].split(' ') if '=' in part)
        return {'open': m[1] == '1', 'back': point(m[2]), 'pill': point(m[3]), 'library_key': point(m[4]), 'knob': point(m[5]),
                'keys': points(m[6]), 'faults': m[7], 'library': library.get('library') == '1', 'menu': library.get('menu') == '1',
                'folder': int(library.get('folder', 0)), 'items': int(library.get('items', 0)), 'page': library.get('page'),
                'grid': library.get('grid'), 'covers': int(library.get('covers', 0)), 'shown': int(library.get('shown', 0)),
                'marked': int(library.get('marked', 0)), 'lib_back': point(library.get('back')), 'speaker': point(library.get('speaker')),
                'cells': points(library.get('cells', '')), 'pager': points(library.get('pager', '')), 'rows': points(library.get('rows', '')),
                'joins': points(library.get('joins', '')), 'sliders': points(library.get('sliders', '')),
                'menu_pager': points(library.get('mpager', '')), 'input_key': point(library.get('inkey'))}

    async def media_until(self, test, what, timeout=8):
        end = time.monotonic() + timeout
        while True:
            card = await self.media_probe()
            if test(card):
                return card
            if time.monotonic() > end:
                raise RuntimeError(f'media: {what}: {card}')
            await asyncio.sleep(0.15)

    async def doorbell_round(self):
        """A doorbell's ring (module doorbell, docs/DOORBELL.md): the op doorbell opens the camera full view as a ring, with
        its picture as ESP Screens paints it in the room beside its keys; a touch answers it (esphome.screen_doorbell), a
        second ring keeps it open, and the close of a ring answered on another screen closes it."""
        calls = []
        self.client.subscribe_service_calls(calls.append)
        # Page 1 stands first: a layout that lands closes a camera's view (cancel_layout_input), a ring's too.
        await self.page_done(0)
        await asyncio.sleep(2)
        key, start, since = 'ring0001', len(self.lines), 0
        ring = {'v': 1, 'op': 'doorbell', 'e': 'camera.front_door', 'n': 'Front door', 'k': key, 'r': int(MOMENT.timestamp()) - 20}
        await self.send(ring)
        await self.until(lambda l: 'for a ring' in l, 10, 'doorbell: the view never opened', start)
        end, answered = time.monotonic() + 10, False
        while time.monotonic() < end and not answered:
            for call, read in self.unanswered(calls, since):
                body, _ = painted(read.question, [porch(*self.camera)], [{}])
                await self.reply(read, self.pictures.url(f'{self.item.key}-doorbell.bmp', body))
                call.data['_answered'] = '1'
                answered = True
                self.warnings.append(f'doorbell: its picture asked at {read.question.box[0]} x {read.question.box[1]}')
                break
            await asyncio.sleep(0.05)
        if not answered:
            self.failures.append('doorbell: the view asked for no picture')
        await self.render('doorbell')
        # A touch in the middle of the picture answers the ring, once.
        since = len(calls)
        await self.tap(self.canvas[0] // 3, self.canvas[1] // 2)
        await self.tap(self.canvas[0] // 3, self.canvas[1] // 2)
        reports = [dict(c.data) for c in calls[since:] if c.service == 'esphome.screen_doorbell']
        if [r.get('action') for r in reports] != ['answered'] or any(r.get('key') != key for r in reports):
            self.failures.append(f'doorbell: a touch should report answered once, reported {reports}')
        # Answered elsewhere: the close of that ring closes it here, without a report of its own.
        since, start = len(calls), len(self.lines)
        await self.send({'v': 1, 'op': 'doorbell', 'k': key, 'c': 1})
        await self.until(lambda l: 'answered on another screen' in l, 10, 'doorbell: the close never came', start)
        await self.page_done(0)
        await self.render('doorbell-closed')
        if any(c.service == 'esphome.screen_doorbell' for c in calls[since:]):
            self.failures.append('doorbell: a ring closed from elsewhere reported again')
        return 1

    async def saver_panel(self):
        """The screensaver (firmware 0.29.0+) over the demo layout in standby: a cover that plays, a camera and the clock,
        each as ESP Screens says it (screen_saver.py) and with its picture as ESP Screens paints it (picture_paint)."""
        import media_art
        import media_library
        calls = []
        self.client.subscribe_service_calls(calls.append)
        pictured = 'camera' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board]
        served = [0]
        async def answer(since, entity=None, timeout=8):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                for call, read in self.unanswered(calls, since):
                    # The question of this step: a question left from the step before (a wake that opened it) is not.
                    if entity and read.what != entity:
                        continue
                    # The screensaver's picture as ESP Screens paints it (picture_sources.Sources.get) for the places the
                    # screen asks: the player's cover beside its own colour, a camera's snapshot, and a photo of the
                    # photos step (app 0.4.89), a standing one, shown whole on its own colour.
                    kind = read.question.sources[0].kind
                    if kind == 'cover':
                        raw, said = media_art.png(0, 640), {'ground': int(ground.split(',')[0], 16) if ground and ground != '-' else 0}
                    elif kind == 'photos':
                        raw, said = porch(900, 1200), {'fit': 'auto', 'move': False}
                    else:
                        raw, said = porch(*self.camera), {}
                    body, _ = painted(read.question, [raw], [said])
                    url = self.pictures.url(f'{self.item.key}-saver-{served[0]}.bmp', body)
                    served[0] += 1
                    await self.reply(read, url)
                    call.data['_answered'] = '1'
                    return
                await asyncio.sleep(0.05)
        ground = media_library.ground_colours(media_art.png(0)) or ''
        # The clock's row of entities (firmware 0.50.0+), as the app sends the top bar's items: the temperature first, a
        # text alone, an icon alone, both, and a moment the screen counts itself.
        row = [{'k': 'text', 't': '21°'}, {'k': 'text', 't': 'Open'}, {'k': 'text', 'i': 'F0335', 't': ''},
               {'k': 'text', 'i': 'F140B', 't': '412 W'}, {'k': 'ago', 'i': 'F0D91', 'e': int(MOMENT.timestamp()) - 300}]
        steps = [('clock', {'k': 'clock'}), ('clock-row', {'k': 'clock', 'w': '21°', 'wi': row})]
        # The clock's faces (module clock_faces) on a board of the full tier, as the app sends them (screen_saver.face).
        if 'clock_faces' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board].get('modules', ()):
            steps += [('face-glass', {'k': 'clock', 'cf': {'f': 'glass', 'n': 4, 's': 1, 'l': 'dark'}}),
                      ('face-glass-light', {'k': 'clock', 'cf': {'f': 'glass', 'n': 12, 's': 1, 'l': 'light'}}),
                      ('face-classic', {'k': 'clock', 'w': '21°', 'wi': row, 'cf': {'f': 'classic', 'n': 4, 's': 1, 'l': 'dark'}}),
                      ('face-classic-light', {'k': 'clock', 'w': '21°', 'wi': row, 'cf': {'f': 'classic', 'n': 4, 's': 0, 'l': 'light'}}),
                      ('face-bauhaus', {'k': 'clock', 'cf': {'f': 'bauhaus', 'n': 4, 's': 1, 'l': 'light'}}),
                      ('face-bauhaus-dark', {'k': 'clock', 'cf': {'f': 'bauhaus', 'n': 4, 's': 1, 'l': 'dark'}})]
        if pictured:
            steps = [('media', {'k': 'media', 'e': 'media_player.living_room', 'n': 'Living room', 't': 'Evening Drive',
                                'x': {'artist': 'Nova Coast', 'album': 'Low Sun', 'pic': 'c0ffee1234', 'g': ground}}),
                     ('photos', {'k': 'photos', 'e': 'saver.photos', 'n': '', 'x': {'pic': 'f0f0f0f0f0'}}),
                     ('camera', {'k': 'camera', 'e': 'camera.front_door', 'n': 'Front door'}), *steps]
        async def probe():
            start = len(self.lines)
            await self.call('render_saver')
            m = SAVER.search(await self.until(lambda l: SAVER.search(l), 10, 'render_saver', start))
            return m[1] == '1', [tuple(int(n) for n in p.split(',')) if p != '-' else None for p in m[2].split(';') if p], int(m[3])
        async def sent(since, service, entity, timeout=4):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                if any(c.service == service and dict(c.data).get('entity_id') == entity for c in calls[since:]):
                    return
                await asyncio.sleep(0.05)
            raise RuntimeError(f'saver: no {service} for {entity}: {[c.service for c in calls[since:]]}')
        await self.call('render_standby', enter=1)
        for name, message in steps:
            start = len(calls)
            await self.send({'v': 1, 'op': 'saver', **message})
            if not name.startswith('clock') and not name.startswith('face'):
                await answer(start, message.get('e'))
            await asyncio.sleep(1.5)
            await self.render(f'saver-{name}')
            if name != 'media':
                continue
            # The player's keys (firmware 0.33.0+): each sends its action for the player on the glass and the screen
            # stays in standby; the play key turns at once; a long title ends before the keys; a tap beside them wakes.
            entity = message['e']
            keyed = {**message, 's': 'playing', 'f': 1 | 4 | 8 | 1024 | 16384}
            await self.send({'v': 1, 'op': 'saver', **keyed})
            await asyncio.sleep(0.8)
            dimmed, keys, _ = await probe()
            if not dimmed or len(keys) != 3 or None in keys:
                raise RuntimeError(f'saver: the keys of a player that plays: dimmed={dimmed} keys={keys}')
            await self.render('saver-media-keys')
            for key, service in zip(keys, ('media_player.volume_up', 'media_player.volume_down', 'media_player.media_play_pause')):
                since = len(calls)
                await self.tap(*key)
                await sent(since, service, entity)
                if not (await probe())[0]:
                    raise RuntimeError(f'saver: the tap on the {service} key woke the screen')
            await self.render('saver-media-paused')
            # Volume down held for a second and a half mutes, once, and the screen stays in standby; the next tap on a volume
            # key only takes the mute off.
            async def field(since, value, timeout=4):
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    found = [dict(c.data).get('is_volume_muted') for c in calls[since:] if c.service == 'media_player.volume_mute']
                    if found:
                        return found
                    await asyncio.sleep(0.05)
                raise RuntimeError(f'saver: no volume_mute {value}: {[c.service for c in calls[since:]]}')
            since = len(calls)
            await self.call('render_finger', x=keys[1][0], y=keys[1][1], down=True)
            await asyncio.sleep(2.0)
            await self.call('render_finger', x=keys[1][0], y=keys[1][1], down=False)
            await asyncio.sleep(0.4)
            after = [(c.service, dict(c.data).get('is_volume_muted')) for c in calls[since:] if c.service.startswith('media_player.')]
            if await field(since, 'true') != ['true'] or after != [('media_player.volume_mute', 'true')] or not (await probe())[0]:
                raise RuntimeError(f'saver: holding volume down mutes once and nothing else: {after}')
            await self.send({'v': 1, 'op': 'saver', **keyed, 's': 'paused', 'm': 1})
            await asyncio.sleep(0.8)
            await self.render('saver-media-muted')
            since = len(calls)
            await self.tap(*keys[0])
            after = [(c.service, dict(c.data).get('is_volume_muted')) for c in calls[since:] if c.service.startswith('media_player.')]
            if await field(since, 'false') != ['false'] or after != [('media_player.volume_mute', 'false')] or not (await probe())[0]:
                raise RuntimeError(f'saver: a tap on a volume key of a muted player takes the mute off: {after}')
            # Home Assistant's word after the pause, a player without a volume, and a long title.
            await self.send({'v': 1, 'op': 'saver', **keyed, 's': 'paused', 'f': 1 | 16384})
            await asyncio.sleep(0.8)
            dimmed, alone, _ = await probe()
            if not dimmed or alone[:2] != [None, None] or alone[2] != keys[2]:
                raise RuntimeError(f'saver: a player without a volume keeps the play key alone: {alone}')
            await self.send({'v': 1, 'op': 'saver', **keyed, 't': 'Symphony No. 9 in D minor, Op. 125 "Choral": IV. Presto, Allegro assai',
                             'x': {**message['x'], 'artist': 'Berliner Philharmoniker and the Rundfunkchor Berlin, Herbert von Karajan'}})
            await asyncio.sleep(0.8)
            dimmed, keys, right = await probe()
            if not dimmed or right >= min(k[0] for k in keys) - 20:
                raise RuntimeError(f'saver: a long title runs under the keys: it ends at {right}, keys {keys}')
            await self.render('saver-media-long')
            await self.tap(max(4, right // 2), 12)
            if (await probe())[0]:
                raise RuntimeError('saver: a tap beside the keys did not wake the screen')
            await self.call('render_standby', enter=1)
        await self.clock_saver_wakes()
        await self.call('render_standby', enter=0)
        return 0

    async def media_panel(self, grid):
        """A player the way Spotify is used (firmware 0.24.0, app 0.4.42): its card on its cover's ground with the speaker
        in the top bar, the speaker menu, shuffle and repeat, the library from its folders to a page of covers, a tap
        that plays, and the card of a player at rest. The app's side is played by the add-on's own code (media_library,
        picture_question, picture_paint); Home Assistant's answers have the shape of the Spotify integration's."""
        from core import extras, state_message
        import media_library
        import speakers
        import media_art
        from PIL import Image as PILImage, ImageDraw as PILDraw
        calls = []
        self.client.subscribe_service_calls(calls.append)
        ENTITY = 'media_player.spotify'
        PLAYING = 444983
        def spotify(state='playing', features=PLAYING, **more):
            attributes = {'friendly_name': 'Spotify', 'supported_features': features, 'source_list': ['Bedroom', 'Kitchen', 'Living room']}
            if state in ('playing', 'paused'):
                attributes.update(source='Kitchen', shuffle=True, repeat='all', volume_level=0.42, media_title='Evening Drive',
                                  media_artist='Nova Coast', media_album_name='Low Sun', media_duration=274,
                                  media_position=81, media_position_updated_at=MOMENT.isoformat(),
                                  entity_picture='/api/media_player_proxy/media_player.spotify?token=x&cache=ram')
            attributes.update(more)
            return {'state': state, 'attributes': attributes, 'last_changed': MOMENT.isoformat()}
        states = {ENTITY: spotify()}
        tiles_in = [{'entity': ENTITY, 'name': 'Spotify', 'slot': 0}]
        record = send_layout.migrate_legacy(dict(title='Music', tiles=tiles_in), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        # The card's ground as the add-on reads it from the cover that plays (media_library.ground_colours).
        ground = {'g': media_library.ground_colours(media_art.png(0)) or '-'}
        async def push():
            values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
            for value in values:
                attributes = states[value['entity']]['attributes']
                more = media_library.player_extras(attributes, PLAYING, ground.get('g'), True)
                # This firmware says speaker_groups: the add-on's speaker menu replaces source_list (speakers.py).
                more.pop('so', None); more.pop('sl', None)
                more.update(speakers.extras(speakers.menu(value['entity'], states, lambda e: 'spotify')))
                value.setdefault('x', {}).update(more)
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await push()
        await self.call('render_page', page=0)
        await self.page_done(0)
        faults = []
        def picture(seed, size=320):
            """A cover drawn for the renders (media_art): no real record's artwork."""
            return media_art.png(seed, size)
        served = {'cover': 0, 'art': 0}
        async def answer_pictures(since):
            """The pictures the screen asked for since `since`: the card's cover and a page's covers."""
            for call, read in self.unanswered(calls, since):
                kinds = {source.kind for source in read.question.sources}
                if kinds == {'library'}:
                    # Each album keeps its own cover: the one the card plays from (Low Sun) is the same picture here.
                    tokens = [int(source.ref.split('/', 1)[1]) for source in read.question.sources]
                    seeds = [int(((shelf.get(ENTITY, t) or {}).get('id') or f':{t}').rsplit(':', 1)[1]) for t in tokens]
                    body, _ = painted(read.question, [picture(n) for n in seeds])
                    url = self.pictures.url(f'{self.item.key}-lib-{served["art"]}.bmp', body)
                    served['art'] += 1
                    await self.reply(read, url)
                elif kinds == {'cover'}:
                    body, _ = painted(read.question, [picture(0)])
                    url = self.pictures.url(f'{self.item.key}-cover-{served["cover"]}.bmp', body)
                    served['cover'] += 1
                    await self.reply(read, url)
                call.data['_answered'] = '1'
        async def call_for(service, since, timeout=8):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                found = [c for c in calls[since:] if c.service == service]
                if found:
                    return found[-1]
                await asyncio.sleep(0.05)
            raise RuntimeError(f'media: the screen never sent {service}: {[c.service for c in calls[since:]]}')
        def answer(sent, ok=True):
            if getattr(sent, 'call_id', 0):
                self.client.send_homeassistant_action_response(sent.call_id, ok, '', b'')
        # The library as Home Assistant's Spotify integration answers it: eight folders at the top, 48 albums in one.
        shelf = media_library.Shelf()
        folders = ['Playlists', 'Artists', 'Albums', 'Liked songs', 'Podcasts', 'Recently played', 'Top Artists', 'Top Tracks']
        classes = ['playlist', 'artist', 'album', 'track', 'podcast', 'track', 'artist', 'track']
        top = {'title': 'Media Library', 'children': [{'title': name, 'media_class': 'directory', 'children_media_class': kind,
               'media_content_type': f'spotify://{name}', 'media_content_id': name, 'can_play': False, 'can_expand': True}
               for name, kind in zip(folders, classes)]}
        albums = {'title': 'Albums', 'children': [{'title': title, 'media_class': 'album', 'media_content_type': 'spotify://album',
                  'media_content_id': f'spotify:album:{n}', 'can_play': True, 'can_expand': True, 'thumbnail': f'https://i.scdn.co/image/{n}'}
                  for n, title in enumerate(([title for title, _ in media_art.ALBUMS[:7]] + [media_art.LONG_ALBUM] + [title for title, _ in media_art.ALBUMS[7:]]) * 2)
                  if n < 48]}
        async def answer_browse(since):
            sent = await call_for('esphome.screen_browse', since)
            data = dict(sent.data)
            token = int(data['folder'])
            folder = media_library.folder_of(top if token == 0 else albums)
            items = media_library.entries(folder, shelf, ENTITY)
            pages = media_library.pages(items)
            await self.send({**media_library.message(ENTITY, token, folder['title'], int(data['page']), pages, len(items)), 'view': int(data['view'])})
            return token
        await asyncio.sleep(1.0)
        spots = await self.slots()
        # The card: a tap on the tile opens it, on the cover's ground, the speaker in the pill.
        since = len(calls)
        await self.tap(*spots[ENTITY])
        card = await self.media_until(lambda c: c['open'] and c['pill'], 'the card never opened with its speaker pill')
        faults += [f'card: {f}' for f in card['faults'].split(';') if f]
        await asyncio.sleep(0.6)
        await answer_pictures(since)
        await asyncio.sleep(2.5)
        await answer_pictures(since)
        await self.render('media-card')
        # Every page of the player has the one top bar (detail_bar.h): the back key where the card has it.
        media_bars = {'media-card': await self.bars_probe()}
        # The speaker menu: a tap on the pill, a row per speaker, the one it plays on ticked; a row chooses it.
        await self.tap(*card['pill'][:2])
        card = await self.media_until(lambda c: c['menu'] and len(c['rows']) == 3, 'the speaker menu never opened with three rows')
        await self.render('media-speakers')
        since = len(calls)
        await self.tap(*card['rows'][0][:2])
        # A speaker goes to the app, which moves Spotify there with select_source (speakers.plan).
        sent = await call_for('esphome.screen_speaker', since)
        if {k: v for k, v in dict(sent.data).items() if k in ('entity', 'speaker', 'op')} != {'entity': ENTITY, 'speaker': 'Bedroom', 'op': 'pick'}:
            faults.append(f'a speaker was picked as {dict(sent.data)}')
        answer(sent)
        states[ENTITY] = spotify(source='Bedroom')
        await push()
        card = await self.media_until(lambda c: c['open'] and not c['menu'], 'the menu never closed')
        # Shuffle and repeat, where the row has room: the first key after next is shuffle.
        # The library: its key at the end of the volume row (the top right before 0.39.0), then the eight folders as cards.
        since = len(calls)
        await self.tap(*card['library_key'][:2])
        await answer_browse(since)
        card = await self.media_until(lambda c: c['library'] and c['items'] == 8, 'the library never showed its eight folders')
        await self.render('media-library')
        media_bars['media-library'] = await self.bars_probe()
        # Albums: a page of covers, then their picture.
        since = len(calls)
        await self.tap(*card['cells'][2][:2])
        await answer_browse(since)
        card = await self.media_until(lambda c: c['library'] and c['items'] == 48, 'the albums never came')
        if card['covers']:
            await asyncio.sleep(0.5)
            await answer_pictures(since)
            card = await self.media_until(lambda c: c['shown'] == c['covers'], 'the covers never showed', timeout=20)
        await self.render('media-albums')
        media_bars['media-albums'] = await self.bars_probe()
        if card['pager']:
            since2 = len(calls)
            await self.tap(*card['pager'][1][:2])
            card = await self.media_until(lambda c: c['page'].startswith('1/'), 'the next page never came')
            if card['covers']:
                await asyncio.sleep(0.5)
                await answer_pictures(since2)
                card = await self.media_until(lambda c: c['shown'] == c['covers'], 'the covers of page 2 never showed', timeout=20)
            await self.render('media-albums-2')
            media_bars['media-albums-2'] = await self.bars_probe()
        # The back key of every page where the card has it, and the albums' pager the tile pages' bar across the foot.
        card_back = self.top_back(media_bars['media-card'])
        width, height = self.canvas
        for name, items in media_bars.items():
            back = self.top_back(items)
            if not back or not card_back or back['key'] != card_back['key']:
                faults.append(f'{name}: the back key stands at {back and back["key"]}, the card has it at {card_back and card_back["key"]}')
        for name in ('media-albums', 'media-albums-2'):
            bar = self.pager_of(media_bars.get(name, []))
            if name in media_bars and (not bar or bar[0]['key'][0] != 0 or bar[1]['key'][2] != width - 1 or bar[0]['key'][3] != height - 1):
                faults.append(f'{name}: the pager is not the band across the foot of the glass: {bar and (bar[0]["key"], bar[1]["key"])}')
        # A tap on a cover plays it where the player plays now.
        since = len(calls)
        await self.tap(*card['cells'][0][:2])
        sent = await call_for('esphome.screen_play', since)
        data = dict(sent.data)
        if data.get('source') or not data.get('item'):
            faults.append(f'a tap on a cover asked to play {data}')
        card = await self.media_until(lambda c: c['marked'] == int(data['item']), 'the tapped cover was never marked')
        await self.render('media-albums-starting')
        # Back twice: the folders, then the card again.
        since = len(calls)
        await self.tap(*card['lib_back'][:2])
        await answer_browse(since)
        card = await self.media_until(lambda c: c['library'] and c['items'] == 8, 'back never went to the folders')
        await self.tap(*card['lib_back'][:2])
        card = await self.media_until(lambda c: c['open'] and not c['library'], 'back never went to the card')
        # A player that is on and can be turned off (a TV): its power key at the top right (firmware 0.39.0, GitHub #146).
        # Nothing plays and there is no cover, so the card is plain black.
        states[ENTITY] = spotify('on', features=PLAYING | 256, volume_level=0.28, friendly_name='TV', device_class='tv', source_list=[])
        cover_ground = ground.pop('g', None)
        await push()
        await asyncio.sleep(1.0)
        await self.render('media-power')
        if cover_ground is not None:
            ground['g'] = cover_ground
        # At rest, as Spotify playing nowhere: only SELECT_SOURCE, no track; the card offers the library.
        states[ENTITY] = spotify('idle', features=2048)
        ground.pop('g')
        await push()
        await asyncio.sleep(1.0)
        await self.render('media-rest')
        card = await self.media_until(lambda c: c['open'] and len(c['keys']) >= 1, 'the card at rest has no Library key')
        faults += [f'card at rest: {f}' for f in card['faults'].split(';') if f]
        # Its Library key opens the library; a cover then asks for a speaker first, and plays on the one chosen.
        since = len(calls)
        await self.tap(*card['keys'][-1][:2])
        await answer_browse(since)
        card = await self.media_until(lambda c: c['library'] and c['items'] == 8, 'the library never opened at rest')
        since = len(calls)
        await self.tap(*card['cells'][2][:2])
        await answer_browse(since)
        card = await self.media_until(lambda c: c['library'] and c['items'] == 48, 'the albums never came at rest')
        await self.tap(*card['cells'][1][:2])
        card = await self.media_until(lambda c: c['menu'] and len(c['rows']) == 3, 'a cover at rest never asked for a speaker')
        await self.render('media-rest-speakers')
        since = len(calls)
        await self.tap(*card['rows'][2][:2])
        sent = await call_for('esphome.screen_play', since)
        if dict(sent.data).get('source') != 'Living room':
            faults.append(f'a start at rest went out as {dict(sent.data)}')
        await asyncio.sleep(0.6)
        # Favourites (firmware 0.24.0): an album on one cell, a playlist on two with its own speaker, one without a picture.
        await self.tap(*card['lib_back'][:2]) if card.get('lib_back') else None
        await asyncio.sleep(0.4)
        library = await self.media_probe()
        if library['library']:
            await self.tap(*library['lib_back'][:2])
            await asyncio.sleep(0.4)
        library = await self.media_probe()
        if library['open'] and library['back']:
            await self.tap(*library['back'][:2])
            await asyncio.sleep(0.6)
        states[ENTITY] = spotify(source='Kitchen')
        favorites = [
            {'entity': ENTITY, 'name': '', 'slot': 0, 'options': {'display': 'favorite', 'play': {'id': 'spotify:album:1', 'type': 'spotify://album',
             'title': 'Low Sun', 'thumb': 'https://i.scdn.co/image/1', 'class': 'album'}}},
            {'entity': ENTITY, 'name': 'Deep Focus', 'slot': 1, 'options': {'display': 'favorite', 'play': {'id': 'spotify:playlist:2', 'type': 'spotify://playlist',
             'title': 'Deep Focus', 'thumb': 'https://i.scdn.co/image/2', 'class': 'playlist'}, 'speaker': 'Bedroom'}},
            {'entity': ENTITY, 'name': '', 'slot': grid.columns, 'options': {'display': 'favorite', 'size': 'wide', 'play': {'id': 'spotify:playlist:3', 'type': 'spotify://playlist',
             'title': 'Sunday Morning', 'thumb': 'https://i.scdn.co/image/3', 'class': 'playlist'}, 'speaker': 'Kitchen'}},
            {'entity': ENTITY, 'name': '', 'slot': 2 * grid.columns, 'options': {'display': 'favorite', 'play': {'id': 'spotify:artist:4', 'type': 'spotify://artist',
             'title': 'Nova Coast', 'class': 'artist'}}},
            {'entity': ENTITY, 'name': 'Spotify', 'slot': 2 * grid.columns + 1, 'options': {'display': 'cover'}}]
        favorites = [tile for tile in favorites if tile['slot'] < grid.columns * grid.rows]
        record = send_layout.migrate_legacy(dict(title='Favourites', tiles=favorites), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        started = {'id': None}
        WORDS = {'album': 'Album', 'playlist': 'Playlist', 'artist': 'Artist'}
        async def push_favorites():
            values = [state_message(index, {**tile, 'name': tile['name'] or (tile['options'].get('play') or {}).get('title', '')}, states, extras(tile, states))
                      for index, tile in enumerate(tiles)]
            for value, tile in zip(values, tiles):
                attributes = states[value['entity']]['attributes']
                value.setdefault('x', {}).update(media_library.player_extras(attributes, PLAYING, '2B484F,121E20', True))
                play = tile['options'].get('play')
                # Home Assistant's word for the player's state rides along, as the add-on sends it (core.state_word):
                # a favourite says what it plays all the same.
                value['x']['w'] = 'Playing' if states[value['entity']]['state'] == 'playing' else 'Idle'
                if play:
                    mine = started['id'] == play['id']
                    value['x'].update(media_library.favorite_extras(play, tile['options'].get('speaker'), attributes if mine else {},
                                                                    (play['type'], play['id']) if mine else None, WORDS[play['class']]))
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await push_favorites()
        await asyncio.sleep(0.8)
        # Before their pictures come, the favourites wait with the spinner every picture card has (a moment, one snapshot).
        (await self.snapshot(self.out / 'media-favorites-waiting.ppm')).save(self.out / 'media-favorites-waiting.png')
        (self.out / 'media-favorites-waiting.ppm').unlink(missing_ok=True)
        # A favourite without a picture never waits for one.
        start = len(self.lines)
        await self.call('render_cards')
        await self.until(lambda l: 'cards ' in l, 10, 'render_cards', start)
        async def answer_strip(since):
            for call, read in self.unanswered(calls, since):
                if read.owner.kind != 'tile':
                    continue
                # The tiles by their index in the layout (`tile:<index>`), each with its own picture.
                indexes = [int(source.ref) for source in read.question.sources]
                # Low Sun and the player that plays from it share the card's cover; the playlists have their own.
                seeds = {0: 0, 1: 2, 2: 6, 4: 0}
                body, _ = painted(read.question, [picture(seeds.get(i, i + 3)) for i in indexes])
                url = self.pictures.url(f'{self.item.key}-strip-{served["art"]}.bmp', body)
                served['art'] += 1
                await self.reply(read, url)
                call.data['_answered'] = '1'
        since = 0
        await asyncio.sleep(1.0)
        await answer_strip(since)
        await asyncio.sleep(2.0)
        await answer_strip(since)
        await asyncio.sleep(1.5)
        await self.render('media-favorites')
        # Every card of the page in slot order (they are all the same player): its box.
        start = len(self.lines)
        await self.call('render_cards')
        line = await self.until(lambda l: 'cards ' in l, 10, 'render_cards', start)
        boxes = [tuple(int(n) for n in item.split('|')[5].split(',')) for item in line.split('cards ', 1)[1].strip().split(';') if '|' in item]
        # A tap on the playlist on two cells: it asks the app to play that tile.
        playlist = next((i for i, tile in enumerate(tiles) if tile['options'].get('size') == 'wide'), None)
        if playlist is not None and boxes:
            since = len(calls)
            # The widest card, a little left of its key.
            wide = max(boxes, key=lambda b: b[2] - b[0])
            await self.tap((wide[0] + wide[2]) // 2 - 40, (wide[1] + wide[3]) // 2)
            sent = await call_for('esphome.screen_play', since)
            if dict(sent.data).get('tile') != str(playlist):
                faults.append(f'a favourite asked to play {dict(sent.data)}, not tile {playlist}')
            # While it starts its key turns (an animation: one snapshot, never two equal ones) and its line says so.
            await asyncio.sleep(0.6)
            start = len(self.lines)
            await self.call('render_cards')
            line = await self.until(lambda l: 'cards ' in l, 10, 'render_cards', start)
            if 'Starting on Kitchen' not in line or 'Playlist · Bed' not in line:
                faults.append(f'a favourite that starts does not say so: {line.split("cards ", 1)[1][:200]}')
            (await self.snapshot(self.out / 'media-favorites-starting.ppm')).save(self.out / 'media-favorites-starting.png')
            (self.out / 'media-favorites-starting.ppm').unlink(missing_ok=True)
            started['id'] = tiles[playlist]['options']['play']['id']
            states[ENTITY] = spotify(source='Kitchen', media_title='Coffee in the Garden', media_artist='Willow & Fern', media_playlist='Sunday Morning')
            await push_favorites()
            await asyncio.sleep(1.0)
            await answer_strip(since)
            await asyncio.sleep(1.5)
            await self.render('media-favorites-playing')
        await self.media_group(grid, calls, call_for, answer, faults, region, bars)
        self.failures += [f'media: {f}' for f in faults]
        self.warnings.append(f'media: card, speakers, library, albums, play, rest, favourites, group, inputs; {served["cover"]} covers, {served["art"]} pictures')
        return 1

    async def _menu_next(self, card):
        """The menu's next page, when there is one (its pager says '3 / 3' on the last)."""
        before = card['rows']
        await self.tap(*card['menu_pager'][1][:2])
        await asyncio.sleep(0.5)
        after = await self.media_probe()
        return after['rows'] != before

    async def media_group(self, grid, calls, call_for, answer, faults, region, bars):
        """A Sonos the way it groups (firmware 0.26.0, speakers.py): its card with the input key, the pill naming the
        group, the speaker menu with a tick and a volume for each speaker in the group and a plus for the others, a plus
        that joins, and the inputs. Home Assistant's states have the shape of the Sonos integration's."""
        from core import extras, state_message
        import media_library
        import speakers
        names = {'living_room': 'Living room', 'kitchen': 'Kitchen', 'bedroom': 'Bedroom', 'bathroom': 'Bathroom'}
        group = ['media_player.living_room', 'media_player.kitchen']
        def sonos(key, members, volume):
            on = f'media_player.{key}' in members
            return {'state': 'playing' if on else 'idle', 'last_changed': MOMENT.isoformat(), 'attributes': {
                'friendly_name': names[key], 'supported_features': 8321599, 'volume_level': volume, 'group_members': members if on else [],
                'source_list': ['TV', 'Radio One', 'Radio Two'], **({'media_title': 'Evening Drive', 'media_artist': 'Nova Coast',
                'media_album_name': 'Low Sun', 'media_duration': 274, 'media_position': 81, 'media_position_updated_at': MOMENT.isoformat()} if on else {})}}
        volumes = {'living_room': 0.32, 'kitchen': 0.24, 'bedroom': 0.2, 'bathroom': 0.15}
        def house(members):
            return {f'media_player.{k}': sonos(k, members, v) for k, v in volumes.items()}
        states = house(group)
        ENTITY = 'media_player.living_room'
        record = send_layout.migrate_legacy(dict(title='Sonos', tiles=[{'entity': ENTITY, 'name': 'Living room', 'slot': 0}]), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        async def push():
            values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(tiles)]
            for value in values:
                more = media_library.player_extras(states[value['entity']]['attributes'], 8321599, None, True)
                more.pop('so', None); more.pop('sl', None)
                more.update(speakers.extras(speakers.menu(value['entity'], states, lambda e: 'sonos')))
                value.setdefault('x', {}).update(more)
            await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await push()
        await asyncio.sleep(1.5)
        spots = await self.slots()
        await self.tap(*spots[ENTITY])
        card = await self.media_until(lambda c: c['open'] and c['pill'] and c['input_key'], 'the Sonos card never opened with its pill and input key')
        faults += [f'group card: {f}' for f in card['faults'].split(';') if f]
        await asyncio.sleep(0.8)
        await self.render('media-group-card')
        await self.tap(*card['pill'][:2])
        card = await self.media_until(lambda c: c['menu'] and c['rows'], 'the speaker menu never opened')
        await self.render('media-group-speakers')
        if len(card['sliders']) < 1 or not card['joins']:
            faults.append(f'the group menu shows {len(card["sliders"])} volumes and {len(card["joins"])} keys')
        # The plus of the last speaker, outside the group, on the last page joins it.
        while card['menu_pager'] and await self._menu_next(card):
            card = await self.media_until(lambda c: c['menu'] and c['joins'], 'the next page never came')
        await self.render('media-group-speakers-last')
        since = len(calls)
        await self.tap(*card['joins'][-1][:2])
        target = 'Bedroom'
        if target:
            sent = await call_for('esphome.screen_speaker', since)
            if {k: v for k, v in dict(sent.data).items() if k in ('speaker', 'op')} != {'speaker': target, 'op': 'join'}:
                faults.append(f'a plus asked {dict(sent.data)}')
            answer(sent)
            found = speakers.menu(ENTITY, states, lambda e: 'sonos')
            steps, _ = speakers.plan(ENTITY, found, speakers.find(found, target), 'join', states)
            if steps != [('media_player', 'join', {'entity_id': ENTITY, 'group_members': ['media_player.bedroom']})]:
                faults.append(f'the app would join with {steps}')
            states = house(group + ['media_player.bedroom'])
            await push()
            await asyncio.sleep(1.0)
            await self.render('media-group-joined')
        # Beside the menu closes it; the input key opens the inputs, and one goes out as Home Assistant's select_source.
        await self.tap(3, self.canvas[1] - 3)
        card = await self.media_until(lambda c: c['open'] and not c['menu'], 'the speaker menu never closed')
        await self.tap(*card['input_key'][:2])
        card = await self.media_until(lambda c: c['menu'] and len(c['rows']) >= 1, 'the inputs never opened')
        await self.render('media-inputs')
        since = len(calls)
        await self.tap(*card['rows'][0][:2])
        sent = await call_for('media_player.select_source', since)
        if dict(sent.data) != {'entity_id': ENTITY, 'source': 'TV'}:
            faults.append(f'an input went out as {dict(sent.data)}')
        answer(sent)
        # The same player as a tile over the whole page (firmware 0.39.0, GitHub #146): the volume row is volume down,
        # the slider and volume up, as on the card.
        await asyncio.sleep(0.6)
        card = await self.media_probe()
        if card['menu']:
            await self.tap(3, self.canvas[1] - 3)
            card = await self.media_until(lambda c: not c['menu'], 'the inputs never closed')
        if card['open'] and card['back']:
            await self.tap(*card['back'][:2])
            await self.media_until(lambda c: not c['open'], 'the card never closed')
        record = send_layout.migrate_legacy(dict(title='Sonos', tiles=[{'entity': ENTITY, 'name': 'Living room', 'slot': 0, 'options': {'size': 'full'}}]), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        await push()
        await asyncio.sleep(1.5)
        await self.render('media-full')

    async def automation_panel(self, grid):
        """An automation (firmware 0.7.0, GitHub #62) the way it is used: a tap switches it on or off and holding runs its
        actions; a tile set to run does it the other way round and looks like a script's button, coloured only while
        the actions run. Home Assistant's answers and states come back through the add-on's own messages (core.extras
        sends when it last ran and whether it runs now)."""
        from core import extras, state_message
        calls = []
        self.client.subscribe_service_calls(calls.append)
        def automation(state, name, current=0, last='2026-09-15T07:30:00+00:00'):
            return {'state': state, 'attributes': {'friendly_name': name, 'current': current, 'last_triggered': last,
                                                   'mode': 'single', 'id': name.lower()},
                    'last_changed': MOMENT.isoformat()}
        states = {'automation.curtains': automation('on', 'Curtains'),
                  'automation.holiday': automation('off', 'Holiday lights'),
                  'automation.doorbell': automation('on', 'Doorbell chime'),
                  'automation.night': automation('off', 'Night mode'),
                  'automation.garden': automation('unavailable', 'Garden'),
                  'automation.away': automation('on', 'Away')}
        order = list(states)
        tiles_in = [dict(entity=e, name=states[e]['attributes']['friendly_name'], slot=i) for i, e in enumerate(order)]
        tiles_in[2]['options'] = {'tap': 'run'}
        tiles_in[3]['options'] = {'tap': 'run'}
        record = send_layout.migrate_legacy(dict(title='Automations', tiles=tiles_in[:grid.columns * grid.rows]), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        shown = {'record': record, 'tiles': tiles, 'bars': bars}
        async def push():
            values = [state_message(index, tile, states, extras(tile, states)) for index, tile in enumerate(shown['tiles'])]
            await self.sender.synchronize(self.inbox.object_id, shown['record'], region, values, shown['bars'])
        await push()
        await self.call('render_page', page=0)
        await self.page_done(0)
        faults = []
        async def call_for(service, since):
            end = time.monotonic() + 8
            while time.monotonic() < end:
                found = [c for c in calls[since:] if c.service == service]
                if found:
                    return found[-1]
                await asyncio.sleep(0.05)
            raise RuntimeError(f'automation: the screen never sent {service}: {[c.service for c in calls[since:]]}')
        def answer(sent, ok=True):
            self.client.send_homeassistant_action_response(sent.call_id, ok, '', b'')
        def sent_only(sent, entity):
            if dict(sent.data) != {'entity_id': entity}:
                faults.append(f'{sent.service} went out as {dict(sent.data)}')
        async def expect(entity, value=None, lit=None, icon=None, where=''):
            card = (await self.cards()).get(entity)
            if card is None:
                faults.append(f'{where}: {entity} is not on the glass')
                return
            if value is not None and card['value'] != value:
                faults.append(f'{where}: {entity} says "{card["value"]}", not "{value}"')
            if icon is not None and card['icon'] != icon:
                faults.append(f'{where}: {entity} draws icon {card["icon"]}, not {icon}')
            if lit is not None and (card['circle'] != grey) == (not lit):
                faults.append(f'{where}: {entity} is {"grey" if card["circle"] == grey else "coloured"} ({card["circle"]}), expected {"coloured" if lit else "grey"}')
            return card
        await asyncio.sleep(1.6)
        await self.render('automation-tiles')
        spots = await self.slots()
        start = await self.cards()
        grey = start['automation.holiday']['circle']
        await expect('automation.curtains', 'On', True, 'F06A9', 'start')
        await expect('automation.holiday', 'Off', False, 'F16A7', 'start')
        # A run button: grey at rest although the automation is on, and when it last ran under its name.
        await expect('automation.doorbell', lit=False, icon='F06A9', where='start')
        if start['automation.doorbell']['value'] in ('On', 'Off', ''):
            faults.append(f'start: the run button says "{start["automation.doorbell"]["value"]}" instead of when it last ran')
        # A run button of an automation that is off says so: a tap still runs it, nothing starts it on its own.
        await expect('automation.night', 'Off', False, 'F16A7', 'start')
        # Unavailable: in the unavailable grey, not the colour of an automation that is on, and taps send nothing.
        if 'automation.garden' in start and start['automation.garden']['circle'] == start['automation.curtains']['circle']:
            faults.append('start: an unavailable automation is coloured like one that is on')
        # Tap on an automation that switches: it turns off at once (optimistic) and automation.turn_off goes out, as Home
        # Assistant's toggle sends it (turn_on or turn_off by the state shown, never toggle; optimistic_lvgl.h, toggle_tap).
        since = len(calls)
        await self.tap(*spots['automation.curtains'])
        sent = await call_for('automation.turn_off', since)
        sent_only(sent, 'automation.curtains')
        await asyncio.sleep(0.1)
        await expect('automation.curtains', 'Off', False, where='right after the tap')
        await self.snapshot(self.out / 'automation-toggle-tapped.png')
        answer(sent)
        states['automation.curtains'] = automation('off', 'Curtains')
        await push()
        await asyncio.sleep(0.6)
        await expect('automation.curtains', 'Off', False, 'F16A7', 'after Home Assistant')
        # Tap again: back on.
        since = len(calls)
        await self.tap(*spots['automation.curtains'])
        sent = await call_for('automation.turn_on', since)
        answer(sent)
        states['automation.curtains'] = automation('on', 'Curtains')
        await push()
        await asyncio.sleep(0.6)
        await expect('automation.curtains', 'On', True, 'F06A9', 'switched back on')
        # Hold it: its actions run (automation.trigger with the entity alone) and it stays on.
        since = len(calls)
        await self.hold(*spots['automation.curtains'])
        sent = await call_for('automation.trigger', since)
        sent_only(sent, 'automation.curtains')
        if [c for c in calls[since:] if c.service in ('automation.toggle', 'automation.turn_on', 'automation.turn_off')]:
            faults.append('holding a switching tile also switched it')
        answer(sent)
        await asyncio.sleep(0.4)
        await expect('automation.curtains', 'On', True, where='after holding')
        # The run button: a tap runs its actions; while they run it is coloured and says so.
        since = len(calls)
        await self.tap(*spots['automation.doorbell'])
        sent = await call_for('automation.trigger', since)
        sent_only(sent, 'automation.doorbell')
        if [c for c in calls[since:] if c.service.endswith(('.toggle', '.turn_on', '.turn_off'))]:
            faults.append('a tap on a run button also switched it')
        answer(sent)
        states['automation.doorbell'] = automation('on', 'Doorbell chime', current=1, last='2026-09-15T08:08:00+00:00')
        await push()
        await asyncio.sleep(0.6)
        await expect('automation.doorbell', 'Running...', True, where='while its actions run')
        await self.render('automation-running')
        states['automation.doorbell'] = automation('on', 'Doorbell chime', current=0, last='2026-09-15T08:08:00+00:00')
        await push()
        await asyncio.sleep(0.6)
        done = await expect('automation.doorbell', lit=False, where='after its actions ran')
        if done and done['value'] in ('Running...', 'On', 'Off'):
            faults.append(f'after its actions ran the run button says "{done["value"]}"')
        # Hold the run button: it switches off, at once, and says Off.
        since = len(calls)
        await self.hold(*spots['automation.doorbell'])
        sent = await call_for('automation.turn_off', since)
        sent_only(sent, 'automation.doorbell')
        if [c for c in calls[since:] if c.service == 'automation.trigger']:
            faults.append('holding a run button also ran it')
        await expect('automation.doorbell', 'Off', False, where='right after holding the run button')
        answer(sent)
        states['automation.doorbell'] = automation('off', 'Doorbell chime', last='2026-09-15T08:08:00+00:00')
        await push()
        await asyncio.sleep(0.6)
        await expect('automation.doorbell', 'Off', False, 'F16A7', 'run button switched off')
        await self.render('automation-run-off')
        # A run button of an automation that is off still runs on a tap.
        since = len(calls)
        await self.tap(*spots['automation.night'])
        sent = await call_for('automation.trigger', since)
        answer(sent)
        # Unavailable: nothing goes out.
        if 'automation.garden' in spots:
            since = len(calls)
            await self.tap(*spots['automation.garden'])
            await self.hold(*spots['automation.garden'])
            await asyncio.sleep(0.4)
            if [c for c in calls[since:] if c.service.startswith('automation.')]:
                faults.append('an unavailable automation sent an action')
        await asyncio.sleep(1.6)
        await self.render('automation-tiles-end')
        # Double-width cards carry the switch (the default control) beside the name; the run button's switch switches
        # it while a tap on the card runs it.
        wide_in = [dict(entity='automation.curtains', name='Curtains', options={'size': 'wide'}),
                   dict(entity='automation.doorbell', name='Doorbell chime', options={'size': 'wide', 'tap': 'run'}),
                   dict(entity='automation.away', name='Away', options={'size': 'wide', 'controls': 'run'})][:grid.rows]
        for row, tile in enumerate(wide_in):
            tile['slot'] = row * grid.columns
        shown['record'] = send_layout.migrate_legacy(dict(title='Automations', tiles=wide_in), grid)
        shown['tiles'] = send_layout.compile_tiles(shown['record']['layout'], grid)
        shown['bars'] = [[{'k': 'clock'}] for _ in shown['record']['layout']['pages']]
        await push()
        await self.call('render_page', page=0)
        await self.page_done(0)
        await asyncio.sleep(1.6)
        await self.render('automation-wide')
        # The control at the right end of a double-width card: its switch switches, its Run key runs, and a tap on
        # the card itself does what the tile's tap says.
        wide = await self.cards()
        def control(entity):
            x1, y1, x2, y2 = wide[entity]['box']
            return x2 - (y2 - y1) * 2 // 5, (y1 + y2) // 2
        since = len(calls)
        await self.tap(*control('automation.curtains'))
        sent = await call_for('automation.turn_off', since)
        sent_only(sent, 'automation.curtains')
        answer(sent)
        if len(wide_in) > 2:
            since = len(calls)
            await self.tap(*control('automation.away'))
            sent = await call_for('automation.trigger', since)
            sent_only(sent, 'automation.away')
            answer(sent)
            # The Run key runs and switches nothing. Beside the action stands the screen's own line in the logbook, which
            # goes with every action of a finger (action_log.h).
            if [c for c in calls[since:] if c.service not in ('automation.trigger', 'logbook.log')]:
                faults.append(f'the Run key also sent {[c.service for c in calls[since:]]}')
        since = len(calls)
        x1, y1, x2, y2 = wide['automation.doorbell']['box']
        await self.tap(x1 + (x2 - x1) // 3, (y1 + y2) // 2)
        sent = await call_for('automation.trigger', since)
        answer(sent)
        await asyncio.sleep(2)
        since = len(calls)
        await self.tap(*control('automation.doorbell'))
        sent = await call_for('automation.turn_on', since)
        answer(sent)
        self.failures += [f'automation: {f}' for f in faults]
        self.warnings.append(f'automation: tap/hold on a switching tile and a run button, running, off, unavailable; {len(calls)} calls')
        return 1

    # ---- One top bar and one pager on every page (detail_bar.h, page_bar.h) ----
    async def bars_probe(self):
        """Every top bar and pager key that shows, in drawing order: the glyph, the key's box and the glyph's ink on the
        glass, dimmed or not (render_bars)."""
        start = len(self.lines)
        await self.call('render_bars')
        await self.until(lambda l: 'bars end ' in l, 10, 'render_bars', start)
        items = []
        for line in self.lines[start:]:
            m = re.search(r'bars item \d+ ([0-9A-F]+) key=(-?\d+),(-?\d+),(-?\d+),(-?\d+) ink=(-?\d+),(-?\d+),(-?\d+),(-?\d+) dim=(\d)', line)
            if m:
                n = [int(v) for v in m.groups()[1:9]]
                items.append({'glyph': m[1], 'key': tuple(n[:4]), 'ink': tuple(n[4:]), 'dim': m[10] == '1',
                              'centre': ((n[0] + n[2]) // 2, (n[1] + n[3]) // 2)})
        return items

    async def bars_until(self, test, what, timeout=8):
        end = time.monotonic() + timeout
        while True:
            items = await self.bars_probe()
            if test(items):
                return items
            if time.monotonic() > end:
                raise RuntimeError(f'bars: {what}: {[(i["glyph"], i["key"]) for i in items]}')
            await asyncio.sleep(0.15)

    def top_back(self, items):
        """The back key of the page on top: the last one drawn."""
        backs = [i for i in items if i['glyph'] == 'F004D']
        return backs[-1] if backs else None

    def pager_of(self, items):
        """The pager on top: the last pair of a chevron-left and a chevron-right key side by side on one line, as wide as
        each other and each at least three times as wide as it is high (the halves of a bar; a row's chevron, a d-pad
        key or a key of the tile pages' bar left under a page that covers it does not pair)."""
        half = lambda i: i['glyph'] in ('F0141', 'F0142') and i['key'][2] - i['key'][0] >= 3 * (i['key'][3] - i['key'][1])
        found = None
        for n, prev in enumerate(items):
            if prev['glyph'] != 'F0141' or not half(prev):
                continue
            for nxt in items[n + 1:n + 4]:
                if (nxt['glyph'] == 'F0142' and half(nxt) and nxt['key'][1] == prev['key'][1] and nxt['key'][3] == prev['key'][3]
                        and abs((nxt['key'][2] - nxt['key'][0]) - (prev['key'][2] - prev['key'][0])) <= 1 and nxt['key'][0] > prev['key'][2]):
                    found = (prev, nxt)
                    break
        return found

    async def bars_round(self, grid):
        """The routes a finger takes a page deeper and back, through the touchscreen: a light group's card, its lamps,
        its effects and their picker, a select with many options, the weather, the settings page, and the tile pages'
        own pager. On every page the back key must stand where it stands on every other, the keys at the right mirror
        it, and every pager across the foot of the glass must be the tile pages' bar, key for key."""
        from core import extras, state_message
        import light_groups
        from datetime import timedelta
        calls = []
        self.client.subscribe_service_calls(calls.append)
        GROUP, SELECT, WEATHER = 'light.living_room', 'select.radio_station', 'weather.home'
        lamps = [f'light.lamp_{n}' for n in range(1, 13)]
        states = {GROUP: {'state': 'on', 'attributes': {'friendly_name': 'Living room', 'entity_id': lamps, 'brightness': 180,
                                                        'supported_color_modes': ['hs'], 'color_mode': 'hs', 'hs_color': [30, 60],
                                                        'supported_features': 4, 'effect_list': ['None', 'Rainbow', 'Candle'], 'effect': 'None'}}}
        for n, lamp in enumerate(lamps):
            states[lamp] = {'state': 'on' if n % 3 else 'off', 'attributes': {'friendly_name': f'Lamp {n + 1}', 'brightness': 40 + 15 * n,
                                                                             'supported_color_modes': ['hs'], 'color_mode': 'hs', 'hs_color': [20 * n, 70]}}
        states[SELECT] = {'state': 'Station 3', 'attributes': {'friendly_name': 'Radio', 'options': [f'Station {n}' for n in range(1, 31)]}}
        states[WEATHER] = {'state': 'rainy', 'attributes': {'friendly_name': 'Home', 'temperature': 14.0, 'temperature_unit': '°C'}}
        conditions = ['sunny', 'partlycloudy', 'rainy', 'cloudy', 'lightning-rainy', 'snowy', 'fog']
        forecast = [{'datetime': (MOMENT + timedelta(days=i)).isoformat(), 'condition': conditions[i % 7], 'temperature': 21 - i % 7,
                     'templow': 11 + i % 5, 'precipitation': i % 3, 'precipitation_probability': 10 * (i % 9)} for i in range(14)]
        tiles_in = [{'entity': GROUP, 'name': 'Living room', 'slot': 0}, {'entity': SELECT, 'name': 'Radio', 'slot': 1},
                    {'entity': WEATHER, 'name': 'Home', 'slot': 2 if grid.slots > 2 else grid.slots},
                    {'entity': 'light.lamp_1', 'name': 'Lamp 1', 'slot': grid.slots + (1 if grid.slots > 2 else 1)}]
        record = send_layout.migrate_legacy(dict(title='Bars', pages=2, page_titles=['Bars', 'More'], tiles=tiles_in), grid)
        tiles = send_layout.compile_tiles(record['layout'], grid)
        region = dict(keepalive=120, clock_24h=True, numbers='point', group_min=1, percent_space=False)
        bars = [[{'k': 'clock'}] for _ in record['layout']['pages']]
        values = []
        for index, tile in enumerate(tiles):
            weather = tile['entity'] == WEATHER
            value = state_message(index, tile, states, extras(tile, states, forecast if weather else None, None, None, MOMENT))
            group = light_groups.lamps(tile['entity'], states)
            if group:
                value.setdefault('x', {})['lamps'] = group
            values.append(value)
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        await self.call('render_page', page=0)
        await self.page_done(0)
        await asyncio.sleep(1.0)
        spots = await self.slots()
        width, height = self.canvas
        seen, faults = {}, []

        async def look(name, items=None):
            items = items or await self.bars_probe()
            seen[name] = items
            await self.render(f'bars-{name}')
            return items

        async def back_to_tiles():
            for _ in range(6):
                items = await self.bars_probe()
                back = self.top_back(items)
                if not back:
                    return
                await self.tap(*back['centre'])
                await asyncio.sleep(0.4)
            raise RuntimeError('bars: back never reached the tile pages')

        # The tile pages' own pager: the reference every other bar across the foot of the glass is held to.
        tiles_bar = self.pager_of(await self.bars_until(lambda i: self.pager_of(i), 'the tile pages show no pager'))
        await look('tiles')
        # A light group: held, its colour card; the lamps key, its lamps page; the sparkles key, its effects page.
        await self.hold(*spots[GROUP])
        items = await self.bars_until(lambda i: self.top_back(i) and any(x['glyph'] == 'F1253' for x in i), 'the colour card never opened with its lamps key')
        await look('colour-card', items)
        lamps_key = [x for x in items if x['glyph'] == 'F1253'][-1]
        await self.tap(*lamps_key['centre'])
        await asyncio.sleep(0.6)
        items = await self.bars_until(lambda i: self.pager_of(i) is not None, 'the lamps page never showed its pager')
        await look('group', items)
        group_bar = self.pager_of(items)
        await self.tap(*group_bar[1]['centre'])
        await asyncio.sleep(0.6)
        items = await self.bars_until(lambda i: self.pager_of(i) and not self.pager_of(i)[0]['dim'], 'the lamps page never turned')
        await look('group-2', items)
        await self.tap(*self.top_back(items)['centre'])
        await asyncio.sleep(0.6)
        items = await self.bars_until(lambda i: any(x['glyph'] == 'F0674' for x in i), 'back never went to the colour card')
        sparkles = [x for x in items if x['glyph'] == 'F0674'][-1]
        await self.tap(*sparkles['centre'])
        await asyncio.sleep(0.6)
        # The effects page covers the colour card: two back keys in the tree, the page's on top.
        items = await self.bars_until(lambda i: len([x for x in i if x['glyph'] == 'F004D']) >= 2, 'the effects page never opened')
        await look('effects', items)
        # Its first row (the light's effect) opens the picker, with the check key at the top right.
        rows = [x for x in items if x['glyph'] == 'F0674' and x['key'][2] - x['key'][0] >= 3 * (x['key'][3] - x['key'][1])]
        if not rows:
            faults.append('effects: no row for the effect')
        else:
            await self.tap(*rows[0]['centre'])
            await asyncio.sleep(0.6)
            items = await self.bars_until(lambda i: any(x['glyph'] == 'F012C' for x in i), 'the picker never opened')
            await look('picker', items)
        await back_to_tiles()
        # A select with thirty options: its card, a page of options and the pager under it.
        await self.tap(*spots[SELECT])
        await asyncio.sleep(0.6)
        items = await self.bars_until(lambda i: self.top_back(i), 'the select card never opened')
        await look('select', items)
        if self.pager_of(items):
            await self.tap(*self.pager_of(items)[1]['centre'])
            await asyncio.sleep(0.8)
            items = await self.bars_until(lambda i: self.pager_of(i) and not self.pager_of(i)[0]['dim'], 'the options never turned a page')
            await look('select-2', items)
        await back_to_tiles()
        # The weather: fourteen days, a page of them and the pager under the card.
        await self.tap(*spots[WEATHER])
        await asyncio.sleep(0.8)
        items = await self.bars_until(lambda i: self.top_back(i), 'the weather card never opened')
        await look('weather', items)
        await back_to_tiles()
        # The settings page: held on the top bar, as a person opens it.
        await self.call('render_finger', x=width // 2, y=max(4, height // 30), down=True)
        await asyncio.sleep(2.2)
        await self.call('render_finger', x=width // 2, y=max(4, height // 30), down=False)
        await asyncio.sleep(0.6)
        items = await self.bars_probe()
        if not self.top_back(items):
            self.warnings.append('bars: holding the top bar did not open the settings page; opened it with open_settings')
            await self.call('open_settings', page=0)
            await asyncio.sleep(0.6)
        items = await self.bars_until(lambda i: self.top_back(i), 'the settings page never opened')
        await look('settings', items)
        # Its groups, one after the other, until one holds more rows than fit: its pager must be the tile pages' bar.
        back_at = next(n for n, x in enumerate(items) if x is self.top_back(items))
        groups = [x for x in items[back_at:] if x['glyph'] == 'F0142' and x['key'][2] - x['key'][0] >= 3 * (x['key'][3] - x['key'][1])]
        for row in groups:
            await self.tap(*row['centre'])
            await asyncio.sleep(0.6)
            inside = await self.bars_probe()
            bar = self.pager_of(inside)
            at = lambda item: next(n for n, x in enumerate(inside) if x is item)
            if bar and at(bar[0]) > at(self.top_back(inside)):
                await look('settings-paged', inside)
                await self.tap(*bar[1]['centre'])
                await asyncio.sleep(0.6)
                await look('settings-paged-2')
                break
            await self.tap(*self.top_back(inside)['centre'])
            await asyncio.sleep(0.5)
        await back_to_tiles()

        # The checks: one back key, keys at the right that mirror it, and one pager.
        backs = {name: self.top_back(items)['key'] for name, items in seen.items() if self.top_back(items)}
        reference = backs.get('colour-card')
        for name, key in backs.items():
            if key != reference:
                faults.append(f'{name}: the back key stands at {key}, the colour card has it at {reference}')
        if reference:
            for name, items in seen.items():
                outer = [x for x in items if x['glyph'] != 'F004D' and x['key'][1] == reference[1] and x['key'][3] == reference[3]]
                if outer:
                    edge = max(x['key'][2] for x in outer)
                    if width - 1 - edge != reference[0]:
                        faults.append(f'{name}: the outer key at the right ends at {edge}, {width - 1 - edge} from the edge; the back key keeps {reference[0]}')
        for name in ('group', 'group-2', 'settings', 'settings-paged', 'settings-paged-2'):
            if name not in seen:
                continue
            items = seen[name]
            bar = self.pager_of(items)
            # The settings page has a pager only when its rows do not fit; the tile pages' own under it does not count.
            at = lambda item: next(n for n, x in enumerate(items) if x is item)
            if bar and at(bar[0]) < at(self.top_back(items)):
                bar = None
            if not bar:
                if name in ('group', 'group-2', 'settings-paged', 'settings-paged-2'):
                    faults.append(f'{name}: no pager')
                continue
            for mine, theirs, side in ((bar[0], tiles_bar[0], 'back'), (bar[1], tiles_bar[1], 'forward')):
                if mine['key'] != theirs['key'] or mine['ink'] != theirs['ink']:
                    faults.append(f'{name}: its {side} key is {mine["key"]} with ink {mine["ink"]}, the tile pages have {theirs["key"]} with ink {theirs["ink"]}')
        report = ['bars ' + ' '.join(f'{n}={k}' for n, k in backs.items())]
        for name, items in seen.items():
            bar = self.pager_of(items)
            report.append(f'{name}: back={self.top_back(items)["key"] if self.top_back(items) else None} pager={(bar[0]["key"], bar[1]["key"]) if bar else None} '
                          f'right={[(x["glyph"], x["key"]) for x in items if x["glyph"] in ("F0674", "F1253", "F012C", "F0425")]}')
        (self.out / 'bars.txt').write_text('\n'.join(report + faults) + '\n')
        self.failures += [f'bars: {f}' for f in faults]
        return len(seen)

    async def drive(self):
        self.client = APIClient('127.0.0.1', self.item.port, None)
        for _ in range(240):
            if self.process.poll() is not None:
                raise RuntimeError(f'the program exited with {self.process.returncode}')
            try:
                await self.client.connect(login=True)
                break
            except Exception:
                await asyncio.sleep(0.5)
        else:
            raise RuntimeError('the API never came up')
        entities, services = await self.client.list_entities_services()
        self.services = {s.name: s for s in services}
        self.inbox = next(e for e in entities if type(e).__name__ == 'TextInfo' and e.name == 'Tile settings')
        dark = next(e for e in entities if getattr(e, 'name', '') == 'Dark mode')
        self.dark_switch = dark
        self.swipe_switch = next(e for e in entities if getattr(e, 'name', '') == 'Swipe between pages')
        self.subscribe_logs()
        # The board's setting Greys (features/paper-greys.yaml), where the board has it: set as this run wants it, off
        # or on, since the program keeps its switches over a restart. On, the program prints four greys from here, as a
        # screen does when its owner turns the switch: the pictures and the audit are the four inks' (build.inks).
        greys = next((e for e in entities if getattr(e, 'name', '') == 'Greys' and type(e).__name__ == 'SwitchInfo'), None)
        if self.greys and (greys is None or not self.build.greys):
            raise RuntimeError('--greys: this board has no setting Greys (features/paper-greys.yaml)')
        if greys is not None:
            self.client.switch_command(greys.key, bool(self.greys))
            await asyncio.sleep(0.5)
            if self.greys:
                self.build.inks = PAPER_INKS[0] = self.build.greys
        if 'render_skip_calibration' in self.services:
            await self.call('render_skip_calibration')
        await self.call('render_time', epoch=int(MOMENT.timestamp()))
        # The starting screen with its Tessera lockup, before any layout (firmware 0.3.8+). The plugin round leaves the
        # starting steps out: they are not its subject, and each takes its 25 s of snapshots (a spinner never settles).
        if self.only != 'plugin':
            await self.render('starting')
        # Each step of it as the screen says it (firmware 0.38.0), from Wi-Fi to an update, then back as it was.
        if 'render_boot' in self.services and self.only not in ('plugin', 'dock', 'pager', 'climate', 'paper'):  # the Dock's round needs no boot screens
            for name, given in BOOT_STATES:
                await self.call('render_boot', **{**BOOT_DEFAULTS, **given})
                await self.render(name)
            await self.call('render_boot', **{**BOOT_DEFAULTS, 'ha': -1})
        side = json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board]['orientations']
        side = side['portrait' if self.item.rotation else 'landscape']
        grid = send_layout.Grid(*(self.build.grid or (side['columns'], side['rows'])))
        many = self.only == 'dock'  # every page the screen holds, to see the dock full
        record, values, bars, region = send_layout.configuration(grid, now=MOMENT, titles=DOCK_TITLES if many else PAGE_TITLES,
                                                                 pages=len(DOCK_TITLES) if many else None)
        if many:  # the third page left out of the Dock in its page settings: the Dock shows the other seven
            record['layout']['pages'][2]['navigation']['showInDock'] = False
            # Some pages with an icon of their own (Living room, Bedroom, Garden): the Dock shows those instead of a picture.
            for page, icon in ((1, 'sofa'), (3, 'bed'), (4, 'flower')):
                if page < len(record['layout']['pages']):
                    record['layout']['pages'][page]['icon'] = icon
        self.sender = send_layout.api_sender(self.client, services)
        await self.sender.synchronize(self.inbox.object_id, record, region, values, bars)
        tiles = len(values)
        end = time.monotonic() + 30
        while True:
            p = await self.probe()
            if p[3] == tiles and p[1] == 0:
                break
            if time.monotonic() > end:
                raise RuntimeError(f'the layout never arrived: {p}, {tiles} tiles expected')
            await asyncio.sleep(0.2)
        pages = p[5]
        self.canvas = (side['width'], side['height'])
        self.hello_record()
        if self.only == 'alarm':
            return 1, await self.alarm_panel(grid)
        if self.only == 'lock':
            return 1, await self.lock_panel(grid)
        if self.only == 'automation':
            return 1, await self.automation_panel(grid)
        if self.only == 'marquee':
            return 1, await self.marquee_round(grid)
        if self.only == 'remote':
            return 1, await self.remote_panel(grid)
        if self.only == 'bedside':
            return 1, await self.bedside_clock(grid)
        if self.only == 'media':
            return 1, await self.media_panel(grid)
        if self.only == 'mediatiles':
            return 1, await self.media_tiles(grid)
        if self.only == 'saver':
            return 1, await self.saver_panel()
        if self.only == 'doorbell':
            return 1, await self.doorbell_round()
        if self.only == 'climate':
            return 1, await self.climate_panel(grid)
        if self.only == 'humidifier':
            return 1, await self.humidifier_panel(grid)
        if self.only == 'vacuum':
            return 1, await self.vacuum_panel(grid)
        if self.only == 'vacuumtile':
            return 1, await self.vacuum_tiles(grid)
        if self.only == 'bars':
            return 1, await self.bars_round(grid)
        if self.only == 'weather':
            return 1, await self.weather_panel(grid)
        if self.only == 'calendar':
            return 1, await self.calendar_panel(grid)
        if self.only == 'emoji':
            return 1, await self.calendar_panel(grid, emoji=True)
        if self.only == 'todo':
            return 1, await self.todo_panel(grid)
        if self.only == 'text':
            return 1, await self.text_panel(grid)
        if self.only == 'pager':
            return 1, await self.pager_round(grid)
        if self.only == 'dock':
            return 1, await self.dock(pages)
        if self.only == 'plugin':
            return 1, await self.plugin_round(grid)
        if self.only == 'standby':
            return 1, await self.standby_round()
        if self.only == 'paper':
            return pages, await self.look_book(pages)
        if self.only == 'alertlife':
            return 1, await self.alert_life_round()
        checks = await self.self_test()
        await self.moments(pages)
        await self.dock(pages)
        shown = []
        for page in range(pages):
            tiles, image = await self.page_picture(page, f'page-{page + 1}')
            shown.append((f'page-{page + 1}', tiles, image))
        self.distinct_pages(shown)
        await self.call('render_page', page=0)
        await self.page_done(0)
        page1 = await self.render('_page-1', keep=False)
        for name, given in ALERTS:
            await self.alert(name, page1, **given)
        if 'camera' in json.loads((REPO / 'screen_manager/app/boards.json').read_text())[self.item.board]:
            await self.send({'v': 1, 'op': 'camera', 't': 'alert', 'e': 'camera.front_door', 'u': ''})
            await self.alert('alert-camera', page1, title='Someone is at the door', subtitle='Front door', icon='doorbell',
                             color='orange', button_text='Coming')
            await self.send({'v': 1, 'op': 'camera', 't': 'alert', 'e': 'camera.front_door', 'u': ''})
            await self.alert('alert-camera-choice', page1, title='Someone is at the door', subtitle='Front door', icon='doorbell',
                             button_text='Open', button_color='green', button2_text='Not now')
        self.client.switch_command(dark.key, True)
        end = time.monotonic() + 10
        while (await self.snapshot(self.out / '_dark.ppm')).tobytes() == page1.tobytes():
            if time.monotonic() > end:
                raise RuntimeError('Dark mode never changed the screen')
            await asyncio.sleep(0.2)
        (self.out / '_dark.ppm').unlink(missing_ok=True)
        await self.render('page-1-dark')
        self.client.switch_command(dark.key, False)
        await self.appearance_edits(grid)
        checks += await self.hello_again(grid)
        checks += await self.pages_from_the_loop(grid)
        checks += await self.detail_navigation(grid, entities)
        checks += await self.rectangular_tiles(grid)
        checks += await self.bedside_clock(grid)
        checks += await self.alarm_panel(grid)
        return pages, checks

    async def run(self):
        self.out.mkdir(parents=True, exist_ok=True)
        for old in self.out.glob('*.png'):
            old.unlink()
        # The host keeps a screen's settings between runs; every run starts from the firmware's own defaults.
        (Path.home() / '.esphome' / 'prefs' / f'{self.item.name}.prefs').unlink(missing_ok=True)
        log = open(self.out / 'program.log', 'w')
        self.process = subprocess.Popen([str(self.build.program)], stdout=log, stderr=subprocess.STDOUT, cwd=self.build.work)
        try:
            pages, checks = await self.drive()
            # The card look's own checks in the program (docs/THEME.md "A card's look"): a card painted outside its look,
            # the look changed inside a card's scope, a trade of a card's styles that does not undo exactly.
            failed = [line for line in self.lines if '[card_look' in line and 'FAIL' in line]
            if failed:
                raise RuntimeError(f'card look: {failed[0]} ({len(failed)} in all)')
            return f'{pages} pages, {checks} page checks'
        finally:
            try:
                await self.client.disconnect()
            except Exception:
                pass
            self.process.terminate()
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            (self.out / 'log.txt').write_text('\n'.join(self.lines) + '\n')


def sheet(out, keys):
    """One picture of every variant's page 1, alerts and Dark mode side by side, for a look at a glance."""
    names = ['page-1', 'alert-plain', 'alert-long', 'alert-button', 'alert-camera', 'page-1-dark']
    rows = [(key, [out / key / f'{name}.png' for name in names]) for key in keys]
    cell, gap = 320, 12
    width = len(names) * (cell + gap) + gap
    heights = []
    for _, paths in rows:
        sizes = [Image.open(p).size for p in paths if p.exists()]
        heights.append(max((round(h * cell / w) for w, h in sizes), default=0))
    image = Image.new('RGB', (width, sum(h + 30 + gap for h in heights) + gap), (236, 236, 236))
    draw, y = ImageDraw.Draw(image), gap
    for (key, paths), height in zip(rows, heights):
        draw.text((gap, y), key, fill=(20, 20, 20))
        for i, path in enumerate(paths):
            if path.exists():
                with Image.open(path) as shot:
                    image.paste(shot.resize((cell, round(shot.height * cell / shot.width)), Image.LANCZOS), (gap + i * (cell + gap), y + 20))
        y += height + 30 + gap
    image.save(out / 'sheet.png')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('variants', nargs='*', help='variants to run (default: all of them)')
    parser.add_argument('--tree', type=Path, default=REPO, help='the source tree to build (default: this checkout)')
    parser.add_argument('--out', type=Path, default=REPO / '.esphome' / 'render' / 'out')
    parser.add_argument('--work', type=Path, help='where the host builds go (default: .esphome/render/build)')
    parser.add_argument('--camera', default='960x540', help='the camera picture of the camera alert, WxH')
    parser.add_argument('--only', choices=['alertlife', 'marquee', 'alarm', 'lock', 'automation', 'remote', 'bedside', 'media', 'mediatiles', 'saver', 'humidifier', 'climate', 'weather', 'calendar', 'emoji', 'todo', 'text', 'bars', 'dock', 'pager', 'vacuum', 'vacuumtile', 'doorbell', 'standby', 'paper'], help='after the demo layout arrives, run only this stage')
    parser.add_argument('--plugin', type=Path, help='a plugin folder (docs/PLUGINS.md) to build into the variants, then run the plugin '
                        'round alone: tests/fixtures/plugins/host_probe proves the plugin host on the real firmware')
    parser.add_argument('--grid', help='another grid than the board\'s own, COLUMNSxROWS (2x4), as New screen builds a screen '
                        'with one of its choice: the cells of a page for the way each variant hangs')
    parser.add_argument('--greys', action='store_true', help='with the board\'s setting Greys on (docs/PAPER.md, "Four greys"): '
                        'a board of e-paper that prints four greys when its owner asks is rendered in them, switched '
                        'while the program runs, as on a screen; without it such a board is rendered in black and white')
    parser.add_argument('--port-base', type=int, help='the first API port (default host.PORT_BASE); another worktree may use it')
    args = parser.parse_args()
    # The programs write their pictures from their own folder, so every path they get is absolute.
    args.out = args.out.resolve()
    if args.port_base:
        host.PORT_BASE = args.port_base
    items = [host.variant(key) for key in args.variants] or host.variants()
    if args.plugin:
        # Its own build folder and port, so a plain render of the same board and a render with a plugin never meet.
        items = [dataclasses.replace(item, key=f'{item.key}-plugin', port=item.port + 100) for item in items]
    busy = [str(item.port) for item in items if not free(item.port)]
    if busy:
        raise SystemExit(f'ports {", ".join(busy)} are in use; stop what listens there first')
    esphome = shlex.split(os.environ.get('ESPHOME', 'esphome'))
    running = too_old(esphome)
    camera = tuple(int(n) for n in args.camera.split('x'))
    pictures = Pictures()
    results, failed, skipped = {}, [], []
    tree = args.tree.resolve()
    for item in items:
        # A board that asks for a newer ESPHome than the one running (its board file's min_version; the reTerminal
        # Sticky asks for 2026.11.0 while the app's is older) cannot be built here. In a run of every board it is
        # skipped, as tools/check.sh skips its firmware build; asked for by name it fails, and says what it needs.
        floor = host.esphome_floor(tree, item.file)
        if running < floor:
            wants, has = '.'.join(map(str, floor)), '.'.join(map(str, running))
            if args.variants:
                failed.append(item.key)
                results[item.key] = {'status': 'build failed', 'log': f'asks for ESPHome {wants}, this is {has}'}
                print(f'{item.key}: BUILD FAILED\nits board asks for ESPHome {wants} and this is {has}: run uv run --no-project '
                      f'--python 3.13 --with esphome=={wants} --with pillow python tools/render/run.py {item.key}', flush=True)
            else:
                skipped.append(item.key)
                results[item.key] = {'status': 'SKIP', 'summary': f'asks for ESPHome {wants}, this is {has}'}
                print(f'{item.key}: SKIP (asks for ESPHome {wants}, this is {has})', flush=True)
            continue
        build = host.Build(item, tree=tree, work=args.work, esphome=esphome, plugin=args.plugin,
                           grid=[int(n) for n in args.grid.split('x')] if args.grid else None)
        started = time.monotonic()
        ok, output = build.compile()
        if not ok:
            failed.append(item.key)
            results[item.key] = {'status': 'build failed', 'log': output[-3000:]}
            print(f'{item.key}: BUILD FAILED\n{output[-2000:]}', flush=True)
            continue
        built = time.monotonic()
        run = Run(build, args.out / item.key, pictures, camera, 'plugin' if args.plugin else args.only, greys=args.greys)
        try:
            summary = asyncio.run(run.run())
        except Exception as error:  # a program that crashed or stopped answering
            run.failures.append(f'{type(error).__name__}: {error}')
            summary = 'stopped'
        # The ink audit of a board whose glass is ink (Run.audit): each fault once, beside the pictures and among
        # the failures. A round's other checks were written for a glass that is lit; this one is the glass of ink's.
        ink = sorted(set(run.ink_faults))
        if build.inks:
            run.out.mkdir(parents=True, exist_ok=True)
            (run.out / 'ink-audit.txt').write_text(''.join(f'{fault}\n' for fault in ink)
                                                   + f'{run.ink_judged} texts judged: {len(ink)} on a raster or a picture\n')
        run.failures += [f'ink: {fault}' for fault in ink]
        status = 'FAIL' if run.failures else 'PASS'
        if run.failures:
            failed.append(item.key)
        results[item.key] = {'status': status, 'summary': summary, 'failures': run.failures, 'notes': run.warnings,
                             'build_s': round(built - started, 1), 'render_s': round(time.monotonic() - built, 1)}
        print(f'{item.key}: {status} ({summary}; build {built - started:.0f} s, render {time.monotonic() - built:.0f} s)', flush=True)
        for line in run.failures:
            print(f'  {line}', flush=True)
    rendered = [item.key for item in items if (args.out / item.key / 'page-1.png').exists()]
    if rendered:
        sheet(args.out, rendered)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'summary.json').write_text(json.dumps({'tree': str(tree), 'results': results}, indent=1) + '\n')
    last = f'{len(items) - len(failed) - len(skipped)} of {len(items)} variants passed'
    if skipped:
        last += f', {len(skipped)} skipped for a newer ESPHome ({", ".join(skipped)})'
    (args.out / 'summary.txt').write_text(''.join(f"{key}: {result['status']} {result.get('summary', '')}\n"
                                                  + ''.join(f'  {line}\n' for line in result.get('failures', []))
                                                  for key, result in results.items()) + last + '\n')
    print(f'{last}; renders in {args.out}', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
