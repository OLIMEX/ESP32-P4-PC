"""Serialised ESPHome CLI jobs. YAML/secrets stay local; no shell or arbitrary commands."""
import asyncio
from collections import deque
from copy import deepcopy
import glob
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import time
import yaml
import zipfile
import atomic
import build_cache
import build_files
import build_logs
import build_memory
import build_server
import chip_revision
from core import BOARD_KEYS, REF, REPO, SHAPES, channel, hotspot_name, inks_at_first, installation_yaml, old_hotspot_name, our_ref, ref
from i18n import t

LOG = logging.getLogger('screen_manager')

# What a build gets of the container's environment. ESPHome runs the Python of every external component while it
# builds a screen, a plugin's too, inside this app's container (docs/PLUGINS.md, "Where a plugin's code runs"), so a
# build never gets the whole environment: the Supervisor's token in it would hand any plugin the app's own standing
# with Home Assistant. The names and the families the compilers, ESPHome, ESP-IDF, PlatformIO, ccache, pip, git and
# Python read pass; nothing else does, and a name that spells a token or a password never, whatever family it is in.
BUILD_ENV_NAMES = frozenset({'PATH', 'HOME', 'LANG', 'LANGUAGE', 'TZ', 'TMPDIR', 'TMP', 'TEMP', 'TERM', 'USER', 'LOGNAME',
                             'SHELL', 'VIRTUAL_ENV', 'NO_COLOR', 'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy',
                             'https_proxy', 'no_proxy', 'REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE'})
BUILD_ENV_PREFIXES = ('ESPHOME_', 'ESP_IDF_', 'IDF_', 'PLATFORMIO_', 'CCACHE_', 'CMAKE_', 'NINJA_', 'PIP_', 'PYTHON', 'XDG_',
                      'LC_', 'GIT_', 'SSL_', 'ESP_SCREENS_')
BUILD_ENV_NEVER = ('TOKEN', 'SECRET', 'PASSWORD', 'PASSWD', 'CREDENTIAL')


def build_environment(environ):
    """What a build gets of `environ` (the container's): BUILD_ENV_NAMES and the BUILD_ENV_PREFIXES families, never a
    name of BUILD_ENV_NEVER or the Supervisor's own (SUPERVISOR_, HASSIO_)."""
    out = {}
    for key, value in environ.items():
        upper = key.upper()
        if upper.startswith(('SUPERVISOR_', 'HASSIO_')) or any(word in upper for word in BUILD_ENV_NEVER):
            continue
        if key in BUILD_ENV_NAMES or key.startswith(BUILD_ENV_PREFIXES):
            out[key] = value
    return out

# libyaml parses a 300 KB profile roughly ten times faster than the pure-Python loader.
class LenientLoader(yaml.CSafeLoader if getattr(yaml, '__with_libyaml__', False) else yaml.SafeLoader):
    """Reads profile metadata without resolving !secret or !include."""
LenientLoader.add_multi_constructor('!', lambda loader, suffix, node: None)

def profile_meta(text):
    """{'node', 'friendly'} from profile YAML, or None when it has no esphome block."""
    data = yaml.load(text, Loader=LenientLoader)
    block = data.get('esphome') if isinstance(data, dict) else None
    if not isinstance(block, dict):
        return None
    substitutions = data.get('substitutions') if isinstance(data.get('substitutions'), dict) else {}
    def resolve(value):
        if isinstance(value, str) and value.startswith('${') and value.endswith('}'):
            value = substitutions.get(value[2:-1])
        return value if isinstance(value, str) else None
    # 'screen': the profile pulls this project's board package, so it is one of ours (not any ESPHome device).
    packages = data.get('packages') if isinstance(data.get('packages'), dict) else {}
    ours = any(isinstance(entry, dict) and REPO in str(entry.get('url', '')) for entry in packages.values())
    # The board package the profile builds from ("packages/guition.yaml"): what the screen looks like follows
    # from it (core.SHAPES), so the editor draws the right screen before it has ever been flashed.
    package = None
    for entry in packages.values():
        if isinstance(entry, dict) and REPO in str(entry.get('url', '')):
            files = entry.get('files')
            first = files[0] if isinstance(files, list) and files else files
            if isinstance(first, str):
                package = first
                break
    api = data.get('api') if isinstance(data.get('api'), dict) else {}
    encryption = api.get('encryption') if isinstance(api.get('encryption'), dict) else {}
    key = encryption.get('key')
    # The angle the profile was built at (app 0.2.107), which says which way the screen hangs: only a screen
    # standing up carries the line, so nothing here means the board file's own default, lying down. A profile that
    # writes it as ${SOMETHING} is left to the board file as well, because only the build can resolve that.
    rotation = substitutions.get('LVGL_ROTATION')
    rotation = int(rotation) if isinstance(rotation, (int, str)) and str(rotation).strip().lstrip('-').isdigit() else None
    # The grid it was built with (rows since app 0.4.31, columns and rows either way since app 0.4.85): only a screen built
    # with another grid than its board file's carries the lines, so nothing here means the board's own grid. The grid it
    # starts with: a screen that takes another (firmware 0.53.0+) says the one it runs on itself.
    def count(key):
        value = substitutions.get(key)
        return int(value) if isinstance(value, (int, str)) and str(value).strip().isdigit() and int(value) > 0 else None
    built = {name: count(key) for name, key in (('columns', 'GRID_COLS'), ('rows', 'GRID_ROWS'),
                                               ('columns_portrait', 'GRID_COLS_PORTRAIT'), ('rows_portrait', 'GRID_ROWS_PORTRAIT'))}
    return {'node': resolve(block.get('name')), 'friendly': resolve(block.get('friendly_name')),
            'screen': ours, 'api_key': key if isinstance(key, str) else None, 'package': package,
            'rotation': rotation, 'built_grid': {name: value for name, value in built.items() if value}}

# What New screen offers, board by board in the catalog's order (boards.yaml, written into boards.json with what each
# board's files say): what it is called and printed on it, how far it has been tried, its glass (canvas, density,
# the size in inches) and the two ways it can hang with the cells of a page for each, what it can do, and the choices
# made when a screen of it is built. The editor draws the whole choice from this, so no board is written into the
# page's code or its translations. A board whose glass is square has the same entry twice and the editor leaves the
# orientation out; the shapes of a board a screen is already built from travel with that screen instead
# (core.shape_of).
def _board_choice(shape):
    return {'square': shape['width'] == shape['height'], 'orientations': shape.get('orientations', {}),
            'width': shape['width'], 'height': shape['height'], 'dpi': shape.get('dpi'), 'look': shape.get('look', 'standard'),
            'camera': bool(shape.get('camera')), 'dimmable': shape.get('dimmable', True),
            'can_standby': shape.get('can_standby', True), 'chip': shape.get('chip'),
            # Whether it opens a Wi-Fi hotspot when it cannot reach its network (app 0.4.32): New screen says what to do.
            'hotspot': shape.get('hotspot', True),
            # How many tiles and pages a screen of it takes (firmware 0.34.0+, boards.json): New screen says so.
            'max_tiles': shape.get('max_tiles', 64), 'max_pages': shape.get('max_pages', 8),
            # Its fonts and its grid's sizes (boards.json): a preview screen made of it draws its mockup with them, as
            # the editor draws a real screen of the board (app 0.4.74), and the bits a pixel of its icon fonts, by which
            # it sizes and places an icon in its circle (docs/ICONS.md, "An icon in its circle").
            'fonts': shape.get('fonts', {}), 'spacing': shape.get('spacing', {}), 'icon_bpp': shape.get('icon_bpp'),
            # The inks a new screen of it prints with (core.inks_at_first, docs/PAPER.md): 2 or 4 for e-paper, 0 for a
            # glass that is lit. A preview screen made of it shows its Preview as that glass prints it
            # (web/src/stores/screen.ts inksOf).
            'inks': inks_at_first(shape),
            **shape.get('catalog', {})}

BOARD_CHOICES = {board: _board_choice(SHAPES[board]) for board in BOARD_KEYS}

def _version(text):
    return tuple(int(part) for part in re.findall(r'\d+', text or '')[:3])

def offered(running=None):
    """The boards New screen offers: every board of the catalog this app's own ESPHome can build. A board states the
    oldest ESPHome that builds it (boards.json `esphome`, its files' `min_version`), and one that asks for a newer
    ESPHome than this app runs is left out, since its build would only end in ESPHome's refusal. `running` is this
    app's ESPHome ("2026.9.0"); when nobody can say which it is, every board is offered."""
    have = _version(build_cache.esphome_version() if running is None else running)
    return {board: choice for board, choice in BOARD_CHOICES.items()
            if not have or have >= _version(SHAPES[board].get('esphome'))}

# A terminal's colour and line codes (ninja's "erase to the end of the line", GCC's colours), which a log has no use for.
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')


def terminal_line(text):
    """A line of ESPHome's output as a terminal shows it (app 0.4.63): ninja writes its count again and again over one
    line, each update after a carriage return, so only the last one stands; its colour codes go."""
    parts = [part for part in ANSI.sub('', text.rstrip('\r\n')).split('\r') if part.strip()]
    return parts[-1].rstrip() if parts else ''


def _secrets_loader(text, folder, depth):
    class Loader(yaml.SafeLoader):
        def flatten_mapping(self, node):
            for index, (key, value) in enumerate(node.value):
                if key.tag == 'tag:yaml.org,2002:merge' and value.tag == '!include':
                    node.value[index] = (key, _included_secrets(folder, self.construct_scalar(value), depth, value.start_mark))
            super().flatten_mapping(node)
    # A key whose whole value is an include is no secret this app can use: it reads as missing, never as an error.
    Loader.add_constructor('!include', lambda loader, node: None)
    return Loader(text)


def _included_secrets(folder, name, depth, mark):
    if depth >= 4:
        raise yaml.constructor.ConstructorError(None, None, 'secrets include each other too deep', mark)
    path = Path(folder) / name
    try:
        loader = _secrets_loader(path.read_text(), path.parent, depth + 1)
    except (OSError, UnicodeError) as error:
        raise yaml.constructor.ConstructorError(None, None, f'cannot read the included {name} ({error})', mark) from None
    try:
        root = loader.get_single_node()
        if root is None:
            return yaml.MappingNode('tag:yaml.org,2002:map', [])
        if not isinstance(root, yaml.MappingNode):
            raise yaml.constructor.ConstructorError(None, None, f'the included {name} is not a list of keys', mark)
        loader.flatten_mapping(root)   # its own includes, counted from its own folder
        return root
    finally:
        loader.dispose()


def read_secrets(text, folder):
    """ESPHome's secrets.yaml as ESPHome reads it. A file may take its keys from another one with
    `<<: !include ../secrets.yaml`, one file of secrets for Home Assistant and ESPHome (GitHub #351); a key of its own
    wins over an included one. `folder` is where the file stands, which an include counts from. Raises yaml.YAMLError
    for text that is not YAML, an include that cannot be read, or includes more than four deep."""
    loader = _secrets_loader(text, folder, 0)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


class Firmware:
    OVERRIDE_SUFFIX = '.local.yaml'
    OVERRIDE_LIMIT = 12 * 1024  # bytes; checked here, far below the request body limit (128 KB since app 0.2.78)
    PROTECTED_OVERRIDE_KEYS = frozenset({'esphome', 'api', 'ota', 'wifi', 'packages',
                                         'external_components', 'captive_portal'})
    # LANGUAGE follows Settings -> Language & region (app 0.2.90), which writes it into the profile itself.
    # LVGL_ROTATION follows the orientation chosen when the screen is made (app 0.2.107), written into the profile
    # the same way, and the editor turns a screen later without a build (app 0.4.85, firmware 0.53.0+). A profile's own
    # substitutions beat a package's, so an override that set it would quietly lose against a screen built standing up
    # and quietly win on one built lying down. That is worse than being told, so it is refused here with its own
    # sentence rather than the general "these stay managed" one: people were told to override display settings (GitHub
    # #12 and #15), and the sentence has to say where the choice lives now.
    # CHIP_REVISION is read from the chip itself and written into the profile before each build (chip_revision.py).
    PROTECTED_SUBSTITUTIONS = frozenset({'DEVICE_NAME', 'DEVICE_FRIENDLY_NAME', 'SCREEN_FIRMWARE_VERSION', 'LANGUAGE',
                                         'LVGL_ROTATION', chip_revision.KEY})
    # ESPHome's "Factory format" (bootloader, partition table and app from address 0), the file ESPHome Web
    # flashes on a board. A build writes it next to firmware.bin: under .pioenvs/<node>/ with PlatformIO,
    # under build/ with ESPHome's native ESP-IDF toolchain.
    FACTORY_IMAGES = build_files.in_build('firmware.factory.bin')
    # The image an update over Wi-Fi sends, beside it.
    OTA_IMAGES = build_files.in_build('firmware.ota.bin')
    # One update slot of ESPHome's own table for 4 MB of flash, in bytes: what a screen that still has that table can
    # take. A board whose flash takes the wide table (boards.json `wide_slots`, app 0.4.56) builds for slots of
    # 2,031,616 bytes, and a firmware larger than this goes to a screen with the old table over a bridge
    # (docs/FLASH_LAYOUT.md).
    NARROW_SLOT = 0x1C0000
    WIDE_SLOT = 2031616
    # The bridge of a screen: the smallest firmware that takes the wide table (`bridge`), written beside the screen's
    # own YAML while its flash is widened and removed after. No screen has a dot in its name, so no profile is hidden.
    BRIDGE_SUFFIX = '.bridge.yaml'
    # The plugins of a screen (docs/PLUGINS.md): one file only this app writes, beside its YAML and attached once under
    # `packages:` as `tessera_plugins: !include <name>.plugins.yaml`, the way Override YAML is attached. ESPHome Device
    # Builder, another computer that shares the folder, and this app's own updates all build the same plugins from it.
    PLUGINS_SUFFIX = '.plugins.yaml'
    PLUGINS_LIMIT = 16 * 1024
    # The compiler cache's limit (app 0.2.89+); past it ccache drops the oldest entries. Some seventeen full builds of
    # both boards took 0.6 GB on a Mac.
    CCACHE_SIZE = '1G'
    # Where Linux says how much memory is free, read before a build (build_memory, app 0.4.65); a test points elsewhere.
    MEMINFO = '/proc/meminfo'
    # And where a container's own memory limit is kept, which /proc/meminfo leaves out (build_memory.available_mb).
    CGROUP = '/sys/fs/cgroup'

    def __init__(self, root, data):
        self.root, self.data = Path(root).resolve(), Path(data)
        self.job = None
        self.task = None
        self.logs = build_logs.Tee(300)  # also written to disk while a build runs (build_logs.py)
        self.process = None
        self.installed = set()  # profiles this process flashed successfully; the page nudges pairing for them
        # Factory image per profile from its last successful build in this process; only these are downloaded,
        # so a download is never older than the profile's latest build. Downloaded ones get their own pairing nudge.
        self.images = {}
        self.downloaded = set()
        self._names = {}  # file -> (stat signature, meta or None); parsed only when the file changes
        self.language = None  # the language builds speak: the manager's Settings -> Language & region (app 0.2.90)
        # What the app knows of a profile's chip without a cable (chip_revision.known): the manager's, from the screen's
        # "Screen chip" sensor or its Override YAML. A callable of the profile's file name; None on its own (a test).
        self.chip_of = None
        # The app's build line (build_queue.BuildQueue), which alone starts a job here; None on its own (a test).
        self.builds = None
        # The build server builds go to first when it is on (build_server.BuildServer, docs/BUILDS.md "On a build
        # server"), and per profile the images of its last build there: what `esphome upload --file` sends.
        self.server = None
        self.served = {}
        self.fresh = set()   # profiles whose next build starts from an empty build folder, on the server too

    def profiles(self):
        if not self.root.exists(): return []
        return [{'file': p.name} for p in sorted(self.root.glob('*.yaml'))
                if p.name != 'secrets.yaml' and not p.name.endswith((self.OVERRIDE_SUFFIX, self.BRIDGE_SUFFIX, self.PLUGINS_SUFFIX))
                and p.is_file() and not p.is_symlink()]

    def profile_names(self):
        """{file: {'node': esphome name, 'friendly': friendly name}} for every readable profile.

        Parsing is cached per file on inode, mtime and size, so a request only pays for changed
        profiles. The dict is rebuilt from the current directory listing, so deleted files drop out.
        """
        found, cache = {}, {}
        for entry in self.profiles():
            path = self.root / entry['file']
            try:
                st = path.stat()
                key = (st.st_ino, st.st_mtime_ns, st.st_size)
                cached = self._names.get(entry['file'])
                if cached and cached[0] == key:
                    meta = cached[1]
                else:
                    meta = profile_meta(path.read_text())
            except (OSError, yaml.YAMLError, UnicodeError):
                continue
            cache[entry['file']] = (key, meta)
            if meta:
                found[entry['file']] = meta
        self._names = cache
        return found

    def ports(self):
        return sorted(set(glob.glob('/dev/serial/by-id/*') or glob.glob('/dev/ttyUSB*') + glob.glob('/dev/ttyACM*')))

    def profile(self, name):
        # A screen's own YAML, or the bridge this app wrote beside it (BRIDGE_SUFFIX).
        if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_-]+(\.bridge)?\.yaml', name):
            raise ValueError(t('addon.errors.firmware.choose_profile'))
        p = self.root / name
        if p.is_symlink() or p.resolve().parent != self.root or not p.is_file():
            raise ValueError(t('addon.errors.firmware.profile_missing'))
        return p

    def wifi_status(self):
        # Return availability only; never send secret values to the browser.
        path = self.root / 'secrets.yaml'
        if not path.exists():
            return {'state': 'new', 'missing': ['wifi_ssid', 'wifi_password']}
        try:
            text = path.read_text()
            values = read_secrets(text, self.root)
            # An empty file, or one of comments only (as ESPHome's Device Builder leaves it), has no keys yet, as ESPHome
            # reads it too (#263). A document of its own, even `~` or `[]`, is not a file of secrets and stays untouched.
            if values is None and yaml.compose(text) is None:
                values = {}
            if not isinstance(values, dict):
                return {'state': 'invalid'}
            missing = [key for key in ('wifi_ssid', 'wifi_password')
                       if not isinstance(values.get(key), str)]
            if isinstance(values.get('wifi_ssid'), str) and not values['wifi_ssid'].strip():
                missing.append('wifi_ssid')
            return {'state': 'missing' if missing else 'ready', 'missing': missing}
        except (OSError, yaml.YAMLError, UnicodeError):
            return {'state': 'invalid'}

    def status(self):
        # A profile of one of this project's boards also names the chip it is built for (boards.json), which the
        # browser flasher under Firmware & USB compares with the chip on the cable before it builds anything.
        chips = {file: SHAPES.get(meta.get('package') or '', {}).get('chip') for file, meta in self.profile_names().items()}
        profiles = [{**entry, 'chip': chips[entry['file']]} if chips.get(entry['file']) else entry
                    for entry in self.profiles()]
        return {'available': bool(shutil.which('esphome')), 'profiles': profiles,
                'ports': self.ports(), 'job': self.job, 'logs': list(self.logs), 'wifi': self.wifi_status(),
                'downloads': sorted(self.images), 'boards': offered()}

    def store_wifi(self, data):
        """Put wifi_ssid/wifi_password in secrets.yaml when they are missing. Existing values and
        every other secret stay as they are; the browser never sees stored values."""
        wifi = self.wifi_status()
        if wifi['state'] == 'ready':
            return
        if wifi['state'] == 'invalid':
            raise ValueError(t('addon.errors.firmware.secrets_invalid'))
        values = {}
        for key in wifi['missing']:
            value = data.get(key)
            if not isinstance(value, str) or (key == 'wifi_ssid' and not value.strip()):
                raise ValueError(t('addon.errors.firmware.wifi_needed'))
            values[key] = value
        path = self.root / 'secrets.yaml'
        if wifi['state'] == 'new':
            self._write_secrets(path, yaml.safe_dump(values, width=4096))
            return
        # An existing file with missing keys: replace only that key's own line, or append it.
        text = path.read_text()
        for key, value in values.items():
            line = yaml.safe_dump({key: value}, width=4096).strip()
            pattern = re.compile(rf'^{key}\s*:.*$', re.M)
            if pattern.search(text):
                text = pattern.sub(lambda match: line, text, count=1)
            else:
                text = text + ('' if not text or text.endswith('\n') else '\n') + line + '\n'
        check = self._parsed(text)
        if not isinstance(check, dict) or any(check.get(key) != value for key, value in values.items()):
            raise ValueError(t('addon.errors.firmware.wifi_not_set'))
        self._write_secrets(path, text)

    def _parsed(self, text):
        # The file as it would be written: a text the appended lines made unreadable is never written, and says so.
        try:
            return read_secrets(text, self.root)
        except yaml.YAMLError:
            return None

    def change_wifi(self, data):
        """Another network or password (app 0.4.32): both lines in secrets.yaml replaced in place, every other line and
        comment kept. A file that is not valid YAML is left alone, as store_wifi leaves it."""
        wifi = self.wifi_status()
        if wifi['state'] == 'invalid':
            raise ValueError(t('addon.errors.firmware.secrets_invalid'))
        ssid, password = data.get('wifi_ssid'), data.get('wifi_password')
        if not isinstance(ssid, str) or not ssid.strip() or not isinstance(password, str):
            raise ValueError(t('addon.errors.firmware.wifi_needed'))
        path = self.root / 'secrets.yaml'
        text = path.read_text() if path.exists() else ''
        for key, value in (('wifi_ssid', ssid), ('wifi_password', password)):
            line = yaml.safe_dump({key: value}, width=4096).strip()
            pattern = re.compile(rf'^{key}\s*:.*$', re.M)
            if pattern.search(text):
                text = pattern.sub(lambda match: line, text, count=1)
            else:
                text = text + ('' if not text or text.endswith('\n') else '\n') + line + '\n'
        check = self._parsed(text)
        if not isinstance(check, dict) or check.get('wifi_ssid') != ssid or check.get('wifi_password') != password:
            raise ValueError(t('addon.errors.firmware.wifi_not_set'))
        self._write_secrets(path, text)

    def create(self, data):
        """Write the device profile, its empty local override, and any missing wifi secrets."""
        content = installation_yaml(data)
        self.root.mkdir(parents=True,exist_ok=True)
        profile = self.root / (data['name']+'.yaml')
        if profile.exists() or profile.is_symlink():
            raise ValueError(t('addon.errors.firmware.name_exists'))
        override = self.root / (data['name'] + self.OVERRIDE_SUFFIX)
        if override.exists() or override.is_symlink():
            raise ValueError(t('addon.errors.firmware.override_exists'))
        self.store_wifi(data)
        try:
            with profile.open('x') as f:
                os.chmod(profile,0o600);f.write(content)
        except FileExistsError:
            raise ValueError(t('addon.errors.firmware.name_exists'))
        try:
            with override.open('x') as f:
                os.chmod(override, 0o600); f.write('{}\n')
        except FileExistsError:
            raise ValueError(t('addon.errors.firmware.override_exists'))
        key = yaml.load(content, Loader=LenientLoader)['api']['encryption']['key']
        # The key is what Home Assistant asks for when pairing; the page shows it once.
        return {'file': profile.name, 'node': data['name'], 'api_key': key}

    def set_language(self, name, language):
        """Let the screen's next build speak `language` (app 0.2.90): the LANGUAGE line of the profile's substitutions,
        changed or added without reformatting the user's YAML. A profile that doesn't build from ESP Screens' packages is
        left alone, as is an English one without the line (English is the packages' own default). True when it changed."""
        return self._set_substitution(name, 'LANGUAGE', language, default='en', what='language')

    def set_chip_revision(self, name, revision):
        """Build the profile for the chip's silicon revision (docs/CHIP_REVISIONS.md): the CHIP_REVISION line of its
        substitutions, changed or added as the language is. True when it changed."""
        revision = chip_revision.valid(revision)
        if revision is None:
            return False
        changed = self._set_substitution(name, chip_revision.KEY, str(revision), what='chip revision')
        if changed:
            LOG.info('%s: built for chip revision v%d.%d from now on', name, revision // 100, revision % 100)
        return changed

    def chip_revision(self, name):
        """The revision a profile's own YAML builds for, or None when it has no line (the board's default builds)."""
        try:
            data = yaml.load(self.profile(name).read_text(), Loader=LenientLoader)
        except (OSError, ValueError, yaml.YAMLError):
            return None
        substitutions = data.get('substitutions') if isinstance(data, dict) else None
        return chip_revision.valid(substitutions.get(chip_revision.KEY)) if isinstance(substitutions, dict) else None

    def _set_substitution(self, name, key, value, default=None, what='setting'):
        """One substitution of an existing profile, changed or added without reformatting the user's YAML.

        A profile that doesn't build from ESP Screens' packages is left alone, as is one that already says this, one
        that says nothing while `default` is what it would say anyway (the packages' own default needs no line), and
        one whose substitutions this can't edit safely (an !include, a {...} mapping). The result is read back and
        written only when this one name is the one thing that changed. True when it changed."""
        profile = self.profile(name)
        raw = profile.read_bytes().decode('utf-8')
        if 'homeassistant_espscreen' not in raw and 'packages/core.yaml' not in raw:
            return False
        newline = '\r\n' if '\r\n' in raw else '\n'
        text = raw.replace('\r\n', '\n')
        if not text.endswith('\n'):
            text += '\n'
        before = yaml.load(text, Loader=LenientLoader)
        if not isinstance(before, dict):
            return False
        substitutions = before.get('substitutions')
        if 'substitutions' in before and not isinstance(substitutions, dict):
            LOG.warning('%s: its substitutions are not a plain block, so its %s stays as it is', profile.name, what)
            return False
        substitutions = substitutions or {}
        if substitutions.get(key) == value or (value == default and key not in substitutions):
            return False
        line = f'{key}: {json.dumps(value)}'
        block = re.search(r'(?m)^substitutions:[ \t]*(?:#.*)?\n', text)
        if block:
            # The block: indented lines, blank ones and comments, up to the next key at the start of a line.
            body = re.compile(r'(?:(?:[ \t]+.*|[ \t]*|#.*)\n)*').match(text, block.end())
            indent = re.search(r'(?m)^([ \t]+)\S', body.group(0))
            indent = indent.group(1) if indent else '  '
            current = re.search(rf'(?m)^[ \t]+["\']?{re.escape(key)}["\']?[ \t]*:.*$', body.group(0))
            if current:
                lines = body.group(0)[:current.start()] + indent + line + body.group(0)[current.end():]
            else:
                lines = indent + line + '\n' + body.group(0)
            updated = text[:body.start()] + lines + text[body.end():]
        elif 'substitutions' in before:
            LOG.warning('%s: its substitutions are not a plain block, so its %s stays as it is', profile.name, what)
            return False
        else:
            # After the comments (and a document start) at the top of the file.
            head = re.match(r'(?:(?:#.*|[ \t]*|---[ \t]*)\n)*', text)
            updated = text[:head.end()] + f'substitutions:\n  {line}\n\n' + text[head.end():]
        after = yaml.load(updated, Loader=LenientLoader)
        def rest(data):
            data = dict(data)
            rest_substitutions = {k: v for k, v in (data.get('substitutions') or {}).items() if k != key}
            data.pop('substitutions', None)
            return data, rest_substitutions
        if not isinstance(after, dict) or (after.get('substitutions') or {}).get(key) != value or rest(after) != rest(before):
            LOG.warning('%s: its %s could not be written without changing more, so it stays as it is', profile.name, what)
            return False
        self._atomic_write(profile, updated.replace('\n', newline))
        self._names.pop(profile.name, None)
        return True

    def follow_release(self):
        """Every screen's YAML on what the app's channel builds from (core.ref), at the start of the app: its own release
        tag for the stable app, dev for the dev channel. A build Home Assistant's firmware update or ESPHome Device
        Builder starts then makes the firmware this app knows too. An app with no channel changes nothing. The names
        of the profiles that changed. A missing Override YAML is written again first, for the same builds (start)."""
        for entry in self.profiles():
            try:
                self.restore_override(entry['file'])
            except (OSError, ValueError) as error:
                LOG.warning('Could not write the missing Override YAML of %s (%s)', entry['file'], error)
        if not channel():
            return []
        moved = []
        for entry in self.profiles():
            try:
                if self.set_branch(entry['file'], ref()):
                    moved.append(entry['file'])
            except (OSError, ValueError, yaml.YAMLError) as error:
                LOG.warning('Could not write the branch into %s (%s)', entry['file'], error)
        return moved

    def set_branch(self, name, branch):
        """Let the screen's next build come from `branch`: core.ref(), the stable app's own release tag, or dev for the
        dev channel (docs/RELEASING.md, "Testing dev"). The `ref:` of the package from this repository, and GITHUB_REF of
        the substitutions, which the package fetches its components and fonts with. Only a `ref:` the app may move
        (core.our_ref: main, dev or one of its release tags) is changed, on its own line; another tag, a commit, another
        branch or a fork is the owner's own choice and stays, and so does the rest of the file. The result is read back
        and written only when that line is the one thing that changed. True when the profile changed."""
        if not our_ref(branch):
            return False
        profile = self.profile(name)
        raw = profile.read_bytes().decode('utf-8')
        newline = '\r\n' if '\r\n' in raw else '\n'
        text = raw.replace('\r\n', '\n')
        before = yaml.load(text, Loader=LenientLoader)
        packages = before.get('packages') if isinstance(before, dict) else None
        ours = [key for key, entry in packages.items() if isinstance(entry, dict) and REPO in str(entry.get('url', ''))] \
            if isinstance(packages, dict) else []
        if not ours or any(not our_ref(packages[key].get('ref')) for key in ours):
            return False
        changed = False
        line = re.compile(r'(?m)^([ \t]+ref:[ \t]*)(["\']?)(main|dev|screens-v\d+\.\d+\.\d+)\2([ \t]*(?:#.*)?)$')
        for key in ours:
            if packages[key]['ref'] == branch:
                continue
            expected = deepcopy(before)
            expected['packages'][key]['ref'] = branch
            for match in line.finditer(text):
                candidate = text[:match.start(3)] + branch + text[match.end(3):]
                if yaml.load(candidate, Loader=LenientLoader) == expected:
                    text, before, changed = candidate, expected, True
                    break
            else:
                LOG.warning('%s: its ref could not be changed without changing more, so it builds from %s',
                            profile.name, packages[key]['ref'])
                return False
        if changed:
            self._atomic_write(profile, text.replace('\n', newline))
            self._names.pop(profile.name, None)
        return self._set_substitution(profile.name, 'GITHUB_REF', branch, default=REF, what='branch') or changed

    def rename_hotspot(self, name):
        """Give the Wi-Fi fallback hotspot of a profile this app wrote before 0.4.63 its name with the screen in it
        (core.hotspot_name): "Tessera Living room" instead of "living-room Setup", so a house full of screens that lost a
        changed network shows which hotspot is which. Only the name this app wrote is replaced, on its own line, and the
        result is written only when that is the one thing that changed. True when it changed."""
        profile = self.profile(name)
        raw = profile.read_bytes().decode('utf-8')
        newline = '\r\n' if '\r\n' in raw else '\n'
        text = raw.replace('\r\n', '\n')
        before = yaml.load(text, Loader=LenientLoader)
        if not isinstance(before, dict):
            return False
        wifi, subs = before.get('wifi'), before.get('substitutions')
        ap = wifi.get('ap') if isinstance(wifi, dict) else None
        if not isinstance(ap, dict) or not isinstance(subs, dict):
            return False
        device, friendly = subs.get('DEVICE_NAME'), subs.get('DEVICE_FRIENDLY_NAME')
        if not isinstance(device, str) or not isinstance(friendly, str) or not friendly.strip():
            return False
        old, new = old_hotspot_name(device), hotspot_name(friendly)
        if ap.get('ssid') != old or old == new:
            return False
        quote = lambda s: json.dumps(s, ensure_ascii=False)
        line = re.compile(rf'(?m)^([ \t]+ssid:[ \t]*)(?:{re.escape(quote(old))}|{re.escape(old)}|\'{re.escape(old)}\')([ \t]*(?:#.*)?)$')
        found = [m for m in line.finditer(text)]
        updated = None
        for match in found:
            candidate = text[:match.start()] + match[1] + quote(new) + match[2] + text[match.end():]
            after = yaml.load(candidate, Loader=LenientLoader)
            expected = deepcopy(before)
            expected['wifi']['ap']['ssid'] = new
            if after == expected:
                updated = candidate
                break
        if updated is None:
            LOG.warning('%s: its Wi-Fi hotspot could not be renamed without changing more, so it keeps its name', profile.name)
            return False
        self._atomic_write(profile, updated.replace('\n', newline))
        self._names.pop(profile.name, None)
        return True

    def drop_hotspot(self, name):
        """Take the Wi-Fi fallback hotspot (`wifi: ap:`) and `captive_portal:` out of a profile whose board has no room
        for them (boards.json `hotspot`, app 0.4.5+), so its next build leaves both out as a new screen's does. ESPHome
        lays the screen's own YAML over the packages, so a package cannot remove them; this app wrote them there.

        Only a profile that builds from ESP Screens' board packages is touched, and only when both go: an `ap:` left
        without a captive portal is refused by ESPHome, a captive portal without an `ap:` does nothing. The lines are
        cut from the text, never reformatted, and the result is written only when those two keys are the one thing
        that changed. True when it changed."""
        profile = self.profile(name)
        meta = self.profile_names().get(profile.name) or {}
        if SHAPES.get(meta.get('package') or '', {}).get('hotspot', True):
            return False
        raw = profile.read_bytes().decode('utf-8')
        newline = '\r\n' if '\r\n' in raw else '\n'
        text = raw.replace('\r\n', '\n')
        if not text.endswith('\n'):
            text += '\n'
        before = yaml.load(text, Loader=LenientLoader)
        wifi = before.get('wifi') if isinstance(before, dict) else None
        if not isinstance(wifi, dict) or 'ap' not in wifi or 'captive_portal' not in before:
            return False
        updated = text
        # `captive_portal:` at the start of a line, with whatever is indented under it.
        updated = re.sub(r'(?m)^captive_portal:.*\n(?:[ \t]+\S.*\n)*', '', updated, count=1)
        # `ap:` inside the top-level wifi block, with every line indented deeper than it.
        block = re.search(r'(?m)^wifi:[ \t]*(?:#.*)?\n((?:[ \t]+.*\n|[ \t]*\n)*)', updated)
        ap = re.search(r'(?m)^([ \t]+)ap:.*\n', block[1]) if block else None
        if ap:
            deeper = re.compile(rf'(?:{re.escape(ap[1])}[ \t]+\S.*\n|[ \t]*\n(?={re.escape(ap[1])}[ \t]+\S))*')
            end = deeper.match(block[1], ap.end()).end()
            body = block[1][:ap.start()] + block[1][end:]
            updated = updated[:block.start(1)] + body + updated[block.end(1):]
        after = yaml.load(updated, Loader=LenientLoader)
        expected = {k: v for k, v in before.items() if k != 'captive_portal'}
        expected['wifi'] = {k: v for k, v in wifi.items() if k != 'ap'}
        if after != expected:
            LOG.warning('%s: its Wi-Fi hotspot could not be taken out without changing more, so it stays', profile.name)
            return False
        self._atomic_write(profile, updated.replace('\n', newline))
        self._names.pop(profile.name, None)
        return True

    def wide_slots(self, name):
        """Whether this profile's board builds for the wide partition table (boards.json `wide_slots`, app 0.4.56)."""
        meta = self.profile_names().get(self.profile(name).name) or {}
        return bool(SHAPES.get(meta.get('package') or '', {}).get('wide_slots'))

    def allow_table_update(self, name):
        """Let the screen's next build take a partition table over Wi-Fi (app 0.4.56): `allow_partition_access: true` in
        the `platform: esphome` item of the profile's own `ota:`, as a new screen's YAML has it (core.installation_yaml).
        Only for a board whose flash takes the wide table, and only there: ESPHome's default for the option would win
        over the same line in a package.

        A profile that already says something about it, one with more than one such item, and one whose `ota:` this
        cannot edit safely are left alone; that screen then keeps the table it has. The line is added to the text,
        never reformatted, and written only when it is the one thing that changed. True when it changed."""
        profile = self.profile(name)
        if not self.wide_slots(profile.name):
            return False
        raw = profile.read_bytes().decode('utf-8')
        newline = '\r\n' if '\r\n' in raw else '\n'
        text = raw.replace('\r\n', '\n')
        if not text.endswith('\n'):
            text += '\n'
        before = yaml.load(text, Loader=LenientLoader)
        ota = before.get('ota') if isinstance(before, dict) else None
        ours = [item for item in ota if isinstance(item, dict) and item.get('platform') == 'esphome'] if isinstance(ota, list) else []
        if len(ours) != 1 or 'allow_partition_access' in ours[0]:
            return False
        block = re.search(r'(?m)^ota:[ \t]*(?:#.*)?\n((?:[ \t]+.*\n|[ \t]*\n)*)', text)
        item = re.search(r'(?m)^([ \t]*)-([ \t]+)platform:[ \t]*["\']?esphome["\']?[ \t]*(?:#.*)?\n', block[1]) if block else None
        if not item:
            LOG.warning('%s: its ota block could not be read line by line, so its flash keeps the table it has', profile.name)
            return False
        line = f'{item[1]} {item[2]}allow_partition_access: true\n'
        updated = text[:block.start(1)] + block[1][:item.end()] + line + block[1][item.end():] + text[block.end(1):]
        after = yaml.load(updated, Loader=LenientLoader)
        expected = {**before, 'ota': [{**entry, 'allow_partition_access': True} if entry is ours[0] else entry for entry in ota]}
        if after != expected:
            LOG.warning('%s: its ota block could not be changed without changing more, so its flash keeps the table it has', profile.name)
            return False
        self._atomic_write(profile, updated.replace('\n', newline))
        self._names.pop(profile.name, None)
        return True

    async def clean_build(self, name):
        """An empty build folder for this profile's next build (BuildQueue, a build marked `fresh`): the build folder is
        this app's own (/data/build/<profile>, build_env), and ESPHome makes it anew, as after its own Clean. The compile
        cache outside it stays, so the build takes minutes, not the first build's quarter of an hour."""
        profile = self.profile(name)
        self.fresh.add(profile.name)   # and the build server's folder for it (compile_on_server)
        build = self.data / 'build' / profile.name.removesuffix('.yaml')
        if build.is_dir() and not build.is_symlink():
            self.logs.append('A plugin part changed: this build starts from an empty build folder.')
            await asyncio.to_thread(shutil.rmtree, build, True)
            LOG.info('Build folder of %s emptied for a changed plugin part', name)

    def image_size(self, name):
        """The size in bytes of the image this profile's last build sends over Wi-Fi, or None when there is none."""
        build = self.data / 'build' / self.profile(name).name.removesuffix('.yaml')
        found = [path for pattern in self.OTA_IMAGES for path in build.glob(pattern)
                 if path.is_file() and not path.is_symlink()]
        return max(found, key=lambda path: path.stat().st_mtime_ns).stat().st_size if found else None

    def image_room(self, name, word=None):
        """{size, slot} of a 4 MB board's last build against the slot its screen has (`word`, the screen's Screen
        flash), for the editor's room for a plugin (web/src/model/plugins.ts headroomKb); None for a board with more
        flash, where a plugin fits without a thought, or before a build."""
        if not self.wide_slots(name):
            return None
        size = self.image_size(name)
        return {'size': size, 'slot': self.WIDE_SLOT if word in (None, 'wide') else self.NARROW_SLOT} if size else None

    def ota_port(self, name):
        """The port a profile's screen takes updates on: its own `ota:` item's, or ESPHome's 3232."""
        try:
            data = yaml.load(self.profile(name).read_text(), Loader=LenientLoader)
        except (OSError, yaml.YAMLError, UnicodeError):
            return 3232
        ota = data.get('ota') if isinstance(data, dict) else None
        for item in ota if isinstance(ota, list) else []:
            if isinstance(item, dict) and item.get('platform') == 'esphome' and type(item.get('port')) is int:
                return item['port']
        return 3232

    def bridge(self, name):
        """Write the bridge of a profile and return its file name (app 0.4.56).

        A screen with ESPHome's own table for 4 MB of flash cannot take a firmware larger than that table's slot, and
        firmware from before 0.33.1 cannot take a new table. The bridge is the step between: the smallest firmware that
        can (packages/bridge.yaml: Wi-Fi, updates, and the code that keeps the settings), small enough for any slot.
        The updater installs it, sends the wide table, and installs the screen's own firmware over it.

        It is the screen's own name, Wi-Fi and `ota:`, word for word, and nothing else of its YAML. No `api:`, on
        purpose: Home Assistant removes the entities a device stops offering, so the bridge must not talk to it. The
        screen is simply away for the minute this takes. A profile that keeps one of those blocks somewhere else (an
        include) cannot be bridged, and says so."""
        profile = self.profile(name)
        if profile.name.endswith(self.BRIDGE_SUFFIX) or not self.wide_slots(profile.name):
            raise ValueError(t('addon.errors.firmware.choose_profile'))
        text = profile.read_bytes().decode('utf-8').replace('\r\n', '\n')
        if not text.endswith('\n'):
            text += '\n'
        data = yaml.load(text, Loader=LenientLoader)
        data = data if isinstance(data, dict) else {}
        meta = profile_meta(text) or {}
        ota = data.get('ota')
        ours = [item for item in ota if isinstance(item, dict) and item.get('platform') == 'esphome'] if isinstance(ota, list) else []
        blocks = {}
        for key in ('substitutions', 'ota', 'wifi'):
            found = re.search(rf'(?m)^{key}:[ \t]*(?:#.*)?\n(?:(?:[ \t]+.*|[ \t]*)\n)*', text)
            blocks[key] = found[0].rstrip('\n') + '\n' if found else ''
        if (not meta.get('node') or not isinstance(data.get('wifi'), dict) or len(ours) != 1
                or ours[0].get('allow_partition_access') is not True or not blocks['ota'] or not blocks['wifi']):
            raise ValueError(t('addon.errors.firmware.profile_invalid'))
        content = f'''# ESP Screens - the bridge of {profile.name}: the smallest firmware that takes the wide partition table. The app
# writes this file while it widens the flash of this screen and removes it again (docs/FLASH_LAYOUT.md).
{blocks['substitutions']}esphome:
  name: {json.dumps(meta['node'])}
  friendly_name: {json.dumps(meta.get('friendly') or meta['node'], ensure_ascii=False)}

packages:
  bridge:
    url: {REPO}
    ref: {ref()}
    files: [packages/bridge.yaml]
    refresh: 0s

{blocks['ota']}{blocks['wifi']}'''
        check = yaml.load(content, Loader=LenientLoader)
        if (not isinstance(check, dict) or set(check) - {'substitutions', 'esphome', 'packages', 'ota', 'wifi'}
                or check.get('ota') != data['ota'] or check.get('wifi') != data['wifi']
                or check.get('substitutions') != data.get('substitutions')):
            raise ValueError(t('addon.errors.firmware.profile_invalid'))
        path = self.root / (profile.stem + self.BRIDGE_SUFFIX)
        if path.is_symlink():
            raise ValueError(t('addon.errors.firmware.override_symlink'))
        self._atomic_write(path, content)
        return path.name

    async def drop_bridge(self, name):
        """Remove a profile's bridge and what it built."""
        profile = self.profile(name)
        path = self.root / (profile.stem + self.BRIDGE_SUFFIX)
        if path.is_file() and not path.is_symlink():
            path.unlink()
        build = self.data / 'build' / path.name.removesuffix('.yaml')
        if build.is_dir() and not build.is_symlink():
            await asyncio.to_thread(shutil.rmtree, build, True)
        self._names.pop(path.name, None)

    def _override_path(self, name):
        profile = self.profile(name)
        path = self.root / (profile.stem + self.OVERRIDE_SUFFIX)
        if path.is_symlink():
            raise ValueError(t('addon.errors.firmware.override_symlink'))
        return profile, path

    def _atomic_write(self, path, text):
        atomic.write_text(path, text)

    def _write_secrets(self, path, text):
        """secrets.yaml whole or not at all (atomic.write_text): a stop during the write never leaves the Wi-Fi of every
        screen half written. A file that is there keeps its mode; a new one is the owner's alone."""
        mode = (path.stat().st_mode & 0o777) if path.exists() else 0o600
        atomic.write_text(path, text, mode)

    def _ensure_override_include(self, profile):
        """Attach an existing profile to its sidecar without reformatting user YAML."""
        return self._ensure_include(profile, 'local_overrides', profile.stem + self.OVERRIDE_SUFFIX)

    def _ensure_include(self, profile, key, filename):
        """`key: !include filename` at the end of the profile's top-level `packages:`, written once."""
        text = profile.read_text()
        if re.search(rf'(?m)^\s*{key}:\s*!include\s+{re.escape(filename)}\s*$', text):
            return False
        if re.search(rf'(?m)^\s*{key}\s*:', text):
            raise ValueError(t('addon.errors.plugins.other_include' if key == 'tessera_plugins' else 'addon.errors.firmware.other_include'))
        try:
            parsed = yaml.load(text, Loader=LenientLoader)
        except yaml.YAMLError as error:
            raise ValueError(t('addon.errors.firmware.profile_invalid')) from error
        packages = parsed.get('packages') if isinstance(parsed, dict) else None
        if not isinstance(packages, dict):
            raise ValueError(t('addon.errors.firmware.no_packages'))
        match = re.search(r'(?m)^packages:\s*\n', text)
        if not match:
            raise ValueError(t('addon.errors.firmware.no_packages'))
        next_top = re.search(r'(?m)^[^\s#][^\n]*\n', text[match.end():])
        if not next_top and not text.endswith('\n'):
            text += '\n'
        end = match.end() + next_top.start() if next_top else len(text)
        # Right under the block's last line, before the blank lines that close it.
        while end > match.end() and text[:end].endswith('\n\n'):
            end -= 1
        addition = f'  {key}: !include {filename}\n'
        self._atomic_write(profile, text[:end] + addition + text[end:])
        self._names.pop(profile.name, None)
        return True

    def _validate_override(self, content):
        if not isinstance(content, str):
            raise ValueError(t('addon.errors.firmware.yaml_needed'))
        if len(content.encode('utf8')) > self.OVERRIDE_LIMIT:
            raise ValueError(t('addon.errors.firmware.override_too_large'))
        if not content.strip():
            content = '{}\n'
        try:
            parsed = yaml.load(content, Loader=LenientLoader)
        except yaml.YAMLError as error:
            # PyYAML's own description of the problem stays in English.
            problem = getattr(error, 'problem', None) or t('addon.errors.firmware.invalid_yaml')
            mark = getattr(error, 'problem_mark', None)
            if mark:
                raise ValueError(t('addon.errors.firmware.yaml_error_line', line=mark.line + 1, problem=problem)) from error
            raise ValueError(t('addon.errors.firmware.yaml_error', problem=problem)) from error
        if not isinstance(parsed, dict):
            raise ValueError(t('addon.errors.firmware.override_object'))
        protected = sorted(set(parsed) & self.PROTECTED_OVERRIDE_KEYS)
        if protected:
            raise ValueError(t('addon.errors.firmware.sections_managed', names=', '.join(protected)))
        substitutions = parsed.get('substitutions')
        if isinstance(substitutions, dict):
            # The one people are most likely to have written themselves gets the sentence that says where it went.
            if 'LVGL_ROTATION' in substitutions:
                raise ValueError(t('addon.errors.firmware.orientation_managed'))
            protected = sorted(set(substitutions) & self.PROTECTED_SUBSTITUTIONS)
            if protected:
                raise ValueError(t('addon.errors.firmware.substitutions_managed', names=', '.join(protected)))
        return content if content.endswith('\n') else content + '\n'

    def files(self, name):
        """A screen's files to build it with ESPHome on your own computer, as a zip: its YAML as this app keeps it,
        its Override YAML, and a secrets.yaml with only the secrets the two name (normally the Wi-Fi), never the rest
        of Home Assistant's shared secrets file. Like the YAML itself, it holds the screen's keys and the Wi-Fi
        password, so it is handed out over ingress only, as the factory image is."""
        profile, override = self._override_path(name)
        text = profile.read_text()
        local = override.read_text() if override.exists() else '{}\n'
        plugins = self.root / (profile.stem + self.PLUGINS_SUFFIX)
        extra = [(plugins.name, plugins.read_text())] if plugins.is_file() and not plugins.is_symlink() else []
        wanted = sorted(set(re.findall(r'!secret\s+([A-Za-z0-9_]+)', text + '\n' + local)))
        secrets = {}
        path = self.root / 'secrets.yaml'
        if wanted and path.is_file() and not path.is_symlink():
            try:
                values = read_secrets(path.read_text(), self.root)
            except (OSError, yaml.YAMLError, UnicodeError):
                values = None
            if isinstance(values, dict):
                secrets = {key: values[key] for key in wanted if key in values}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for file, content in ((profile.name, text), (override.name, local), *extra,
                                  ('secrets.yaml', yaml.safe_dump(secrets, width=4096, allow_unicode=True) if secrets else '{}\n')):
                entry = zipfile.ZipInfo(f'{profile.stem}/{file}', date_time=time.localtime()[:6])
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.external_attr = 0o600 << 16
                bundle.writestr(entry, content)
        return buffer.getvalue(), f'{profile.stem}.zip'

    def override(self, name):
        profile, path = self._override_path(name)
        attached = bool(re.search(rf'(?m)^\s*local_overrides:\s*!include\s+{re.escape(path.name)}\s*$',
                                  profile.read_text()))
        content = path.read_text() if path.exists() else '{}\n'
        return {'file': profile.name, 'override_file': path.name, 'attached': attached,
                'exists': path.exists(), 'content': content}

    def restore_override(self, name):
        """Write an empty Override YAML when the screen's YAML includes one that isn't there. True when it wrote it."""
        profile, path = self._override_path(name)
        if path.exists() or not re.search(rf'(?m)^\s*local_overrides:\s*!include\s+{re.escape(path.name)}\s*$',
                                          profile.read_text()):
            return False
        self._atomic_write(path, '{}\n')
        LOG.info('%s included %s, which was gone: wrote it again, empty', profile.name, path.name)
        return True

    def save_override(self, name, content):
        profile, path = self._override_path(name)
        content = self._validate_override(content)
        # A substitution the screen's own YAML sets wins over the override's, which is a package: a choice made under
        # New screen (a CYD's display controller, app 0.2.129) would quietly beat the same line here. Said instead.
        mine = (yaml.load(content, Loader=LenientLoader) or {}).get('substitutions')
        own = (yaml.load(profile.read_text(), Loader=LenientLoader) or {}).get('substitutions')
        clash = sorted(set(mine) & set(own)) if isinstance(mine, dict) and isinstance(own, dict) else []
        if clash:
            raise ValueError(t('addon.errors.firmware.substitutions_in_profile', names=', '.join(clash)))
        # The sidecar first: a profile must never include a file that isn't there.
        self._atomic_write(path, content)
        self._ensure_override_include(profile)
        return self.override(profile.name)

    def _plugins_path(self, name):
        profile = self.profile(name)
        path = self.root / (profile.stem + self.PLUGINS_SUFFIX)
        if path.is_symlink():
            raise ValueError(t('addon.errors.firmware.override_symlink'))
        return profile, path

    def plugins_file(self, name):
        """The plugins file of a screen and whether its YAML attaches it (docs/PLUGINS.md)."""
        profile, path = self._plugins_path(name)
        attached = bool(re.search(rf'(?m)^\s*tessera_plugins:\s*!include\s+{re.escape(path.name)}\s*$',
                                  profile.read_text()))
        return {'file': profile.name, 'plugins_file': path.name, 'attached': attached, 'exists': path.exists(),
                'content': path.read_text() if path.exists() else ''}

    def save_plugins(self, name, content):
        """Write the screen's plugins file (plugins.sidecar), then attach it: never an include of a missing file."""
        profile, path = self._plugins_path(name)
        if not isinstance(content, str) or len(content.encode()) > self.PLUGINS_LIMIT:
            raise ValueError(t('addon.errors.plugins.file'))
        try:
            parsed = yaml.load(content, Loader=LenientLoader)
        except yaml.YAMLError as error:
            raise ValueError(t('addon.errors.plugins.file')) from error
        if not isinstance(parsed, dict) or set(parsed) - {'packages', 'external_components', 'font'}:
            raise ValueError(t('addon.errors.plugins.file'))
        self._atomic_write(path, content)
        self._ensure_include(profile, 'tessera_plugins', path.name)
        return self.plugins_file(profile.name)

    def install(self, data, prepared=None):
        """Profile plus, when a USB port is chosen, the build and flash in one go. With the target
        'download' it builds only, and the owner flashes the image from their own computer. `prepared(result)` runs
        once the profile is written and before its build is asked for: what else the first build takes (the plugins
        New screen's wizard chose) is written there.

        The target is checked before anything is written, so a refused install leaves no half-made profile behind. In
        the app the job waits its turn in the build line (`builds`, build_queue.BuildQueue.attended) and `build` is
        that build; on its own (a test) the job starts at once and `job` is ESPHome's."""
        target = data.get('target') or ''
        if target:
            if target != 'download' and (not isinstance(target, str) or target not in self.ports()):
                raise ValueError(t('addon.errors.firmware.usb_port'))
            if self.builds is None and self.task and not self.task.done():
                raise ValueError(t('addon.errors.firmware.busy_wait'))
            if not shutil.which('esphome'):
                raise ValueError(t('addon.errors.firmware.no_esphome'))
        result = self.create(data)
        if prepared is not None:
            prepared(result)
        if target:
            request = {'file': result['file'], 'action': 'download'} if target == 'download' else \
                {'file': result['file'], 'action': 'install', 'target': target}
            if self.builds is None:
                result['job'] = self.start(request)
            else:
                result['build'] = self.builds.view(self.builds.attended(request))
        return result

    async def delete_profile(self, name):
        """Everything New screen wrote for one screen: its YAML, its local override and its build folder.

        The mirror of `create` (app 0.2.112). `profile` refuses a name that is a symbolic link or points
        outside the ESPHome folder, so only this app's own files go. A profile with a build on its way keeps it: that
        build would otherwise compile a file that is no longer there. Builds of other profiles go on (on its own, without
        the build line, any job that runs keeps every profile)."""
        if self.builds is None:
            if self.task and not self.task.done():
                raise ValueError(t('addon.errors.firmware.busy_wait'))
        elif self.builds.on_the_way(file=name):
            raise ValueError(t('addon.errors.firmware.busy_wait'))
        profile = self.profile(name)
        override = self.root / (profile.stem + self.OVERRIDE_SUFFIX)
        plugins = self.root / (profile.stem + self.PLUGINS_SUFFIX)
        removed = [profile.name]
        profile.unlink()
        for sidecar in (override, plugins):
            if sidecar.is_file() and not sidecar.is_symlink():
                sidecar.unlink()
                removed.append(sidecar.name)
        # The build folder is this app's own (/data/build/<profile>, build_env), so nothing in the ESPHome
        # folder depends on it; a big one is removed off the loop, which keeps the screens going.
        build = self.data / 'build' / profile.stem
        if build.is_dir() and not build.is_symlink():
            await asyncio.to_thread(shutil.rmtree, build, True)
            removed.append(f'build/{profile.stem}')
        self._names.pop(profile.name, None)
        self.images.pop(profile.name, None)
        self.installed.discard(profile.name)
        self.downloaded.discard(profile.name)
        LOG.info('Removed the profile %s and what it built', profile.name)
        return removed

    def factory_image(self, profile):
        """The factory image in this profile's own build folder, or None. The newest wins: a renamed node
        leaves its old folder behind."""
        build = self.data / 'build' / profile.stem
        found = [path for pattern in self.FACTORY_IMAGES for path in build.glob(pattern)
                 if path.is_file() and not path.is_symlink()]
        return max(found, key=lambda path: path.stat().st_mtime_ns) if found else None

    def image(self, name):
        """(path, file name) of the image a profile's last build made, for the page's download.

        Only an image built by this process counts, and a new job for the profile withdraws it first, so the
        owner never gets firmware from before a change or a failed build."""
        profile = self.profile(name)
        if (self.job and self.job.get('file') == profile.name and self.job.get('state') == 'running') or \
                (self.builds is not None and any(b.action != 'validate' for b in self.builds.on_the_way(file=profile.name))):
            raise ValueError(t('addon.errors.firmware.still_building'))
        path = self.images.get(profile.name)
        if not path or not path.is_file():
            raise ValueError(t('addon.errors.firmware.build_first'))
        self.downloaded.add(profile.name)
        return path, profile.stem + '.factory.bin'

    def flashed(self, name):
        """The page wrote this profile's image onto a screen from the browser (Web Serial): from now on it is an
        installed screen that waits for pairing, like one flashed from Home Assistant's own USB port, not a file
        someone still has to put on it. Only a profile whose image this process built and served counts."""
        profile = self.profile(name)
        if profile.name not in self.images or profile.name not in self.downloaded:
            raise ValueError(t('addon.errors.firmware.build_first'))
        self.downloaded.discard(profile.name)
        self.installed.add(profile.name)
        LOG.info('%s was installed from the browser', profile.name)
        return {'file': profile.name, 'installed': True}

    def redact(self, text):
        text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
        for value in self._secret_values:
            if len(value) >= 3: text=text.replace(value,'[redacted]')
        return re.sub(r'(?i)((?:password|encryption.key|token|ssid)\s*[:=]\s*).+',r'\1[redacted]',text)[:1500]

    def check(self, data):
        """What a job asks, checked without writing or starting anything: its profile, its action, ESPHome and where it
        goes. The build line (build_queue) asks before a job waits its turn, so a wrong address is said at once."""
        if not isinstance(data, dict):
            raise ValueError(t('addon.errors.firmware.choose_profile'))
        profile = self.profile(data.get('file'))
        action = data.get('action')
        # 'widen' sends the partition table of the profile's last build (app 0.4.56), nothing else; 'upload' sends the
        # firmware of its last build (a build made ahead while another screen was checked, docs/BUILDS.md "Building ahead").
        if action not in ('validate','build','install','download','widen','upload'): raise ValueError(t('addon.errors.firmware.unknown_action'))
        if not shutil.which('esphome'): raise ValueError(t('addon.errors.firmware.no_esphome'))
        target = data.get('target') or ''
        if not isinstance(target, str): raise ValueError(t('addon.errors.firmware.host'))
        if action == 'widen' and target.startswith('/dev/'):
            raise ValueError(t('addon.errors.firmware.host'))  # ESPHome sends a table over Wi-Fi only
        if action in ('install', 'widen', 'upload'):
            if target.startswith('/dev/'):
                if target not in self.ports(): raise ValueError(t('addon.errors.firmware.usb_port'))
            elif not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}',target):
                raise ValueError(t('addon.errors.firmware.host'))
        return profile, action, target

    def start(self, data):
        """Run one job now. Only the build line (build_queue) calls this in the app: it waits for the slot to be free."""
        if self.task and not self.task.done(): raise ValueError(t('addon.errors.firmware.busy'))
        profile, action, target = self.check(data)
        # What a build writes into the screen's own YAML first. Not for a table, which goes with the build that was
        # made, and not for a bridge, which this app wrote whole.
        managed = action not in ('validate', 'widen', 'upload') and not profile.name.endswith(self.BRIDGE_SUFFIX)
        # ESPHome Device Builder lists the Override YAML as a device of its own (`<name>.local`, GitHub #219), and
        # deleting that one leaves the screen's YAML including a file that is gone: every build stops at "file not
        # found". An empty override, the one New screen writes, makes it build again.
        if not profile.name.endswith(self.BRIDGE_SUFFIX):
            try:
                self.restore_override(profile.name)
            except (OSError, ValueError) as error:
                LOG.warning('Could not write the missing Override YAML of %s (%s)', profile.name, error)
        # Every build speaks the language of Settings -> Language & region, also for a profile made or changed since
        # that language was set (app 0.2.90).
        if managed and callable(self.language):
            try:
                self.set_language(profile.name, self.language())
            except (OSError, ValueError, yaml.YAMLError) as error:
                LOG.warning('Could not write the language into %s (%s)', profile.name, error)
        # The silicon revision of the screen's chip (docs/CHIP_REVISIONS.md): what the installer read from the chip on the
        # cable and sent with this job, else what the screen's own sensor or its Override YAML says. A port of Home
        # Assistant's machine is read in `run`, right before the build, and wins over both.
        if managed:
            revision = chip_revision.valid(data.get('chip_revision'))
            if revision is None and callable(self.chip_of):
                try:
                    revision = self.chip_of(profile.name)
                except Exception as error:  # noqa: BLE001 - the build goes on with what the YAML says
                    LOG.warning('Could not tell the chip revision of %s (%s)', profile.name, error)
            if revision is not None:
                try:
                    self.set_chip_revision(profile.name, revision)
                except (OSError, ValueError, yaml.YAMLError) as error:
                    LOG.warning('Could not write the chip revision into %s (%s)', profile.name, error)
        # What the app's channel builds from (core.ref): the stable app's own release tag, dev for an app added from the
        # `#dev` URL. An app with no channel (a local copy, a fork) leaves it as it is.
        if managed and channel():
            try:
                self.set_branch(profile.name, ref())
            except (OSError, ValueError, yaml.YAMLError) as error:
                LOG.warning('Could not write the branch into %s (%s)', profile.name, error)
        # A board without room for the Wi-Fi fallback hotspot builds without it, also a screen made before (app 0.4.5).
        dropped = False
        if managed:
            try:
                dropped = self.drop_hotspot(profile.name)
            except (OSError, ValueError, yaml.YAMLError) as error:
                LOG.warning('Could not take the Wi-Fi hotspot out of %s (%s)', profile.name, error)
            # A hotspot that says which screen it is, also on a screen made before (app 0.4.63).
            if not dropped:
                try:
                    self.rename_hotspot(profile.name)
                except (OSError, ValueError, yaml.YAMLError) as error:
                    LOG.warning('Could not rename the Wi-Fi hotspot of %s (%s)', profile.name, error)
            # A board whose flash takes the wide table lets its table be replaced over Wi-Fi, also a screen made before
            # (app 0.4.56).
            try:
                self.allow_table_update(profile.name)
            except (OSError, ValueError, yaml.YAMLError) as error:
                LOG.warning('Could not let %s take a partition table over Wi-Fi (%s)', profile.name, error)
        self._secret_values=set()
        # Collect scalar literals, including !secret values, without executing YAML tags.
        def collect(node):
            if isinstance(node,yaml.ScalarNode):
                if node.value: self._secret_values.add(node.value)
            elif isinstance(node,yaml.SequenceNode):
                for child in node.value: collect(child)
            elif isinstance(node,yaml.MappingNode):
                for key,value in node.value:
                    if key.value in ('password','key','ssid','token') or profile.name=='secrets.yaml':collect(value)
                    elif isinstance(value,(yaml.MappingNode,yaml.SequenceNode)):collect(value)
        collect(yaml.compose(profile.read_text()))
        secret_file=self.root/'secrets.yaml'
        if secret_file.exists():
            node=yaml.compose(secret_file.read_text())
            if isinstance(node,yaml.MappingNode):
                for _,v in node.value:collect(v)
        override_file = self.root / (profile.stem + self.OVERRIDE_SUFFIX)
        if override_file.exists() and not override_file.is_symlink():
            collect(yaml.compose(override_file.read_text()))
        if action not in ('widen', 'upload'):
            self.images.pop(profile.name, None)  # until this job succeeds, the old image may no longer match the profile
        self.logs.clear()
        if dropped:
            self.logs.append(f'{profile.name}: the Wi-Fi fallback hotspot and captive portal are left out on this board '
                             '(no room in its update slot); a screen whose Wi-Fi changed is installed again over USB.')
        self.job={'file':profile.name,'action':action,'target':target,'state':'running','started':time.time()}
        self.task=asyncio.create_task(self.run(profile,action,target))
        return dict(self.job)

    def _changed(self):
        """ESPHome's step or the build's memory changed: the page hears of it with the build line's next live answer."""
        if self.builds is not None:
            self.builds.changed()

    def build_env(self, profile, jobs=None):
        """The ESPHome CLI's environment: everything it downloads or builds goes in the app's own /data, which an app
        update or restart keeps and a backup leaves out (config.yaml backup_exclude), none of it in the ESPHome folder.

        - build/<profile>: the screen's build folder.
        - esphome: ESPHome's memory of each build (storage/) and what it fetched from GitHub (app 0.2.89+). It used to
          be the ESPHome folder's .esphome, which the ESPHome Device Builder app deletes whenever it starts, so every
          screen's next update was built from scratch.
        - idf: ESP-IDF, its tools and the compiler cache, with which ESPHome 2026.7+ builds an ESP32 instead of
          PlatformIO (app 0.2.89+); by default they would go in the container's own cache, gone at every restart.
        - platformio: PlatformIO, for anything ESPHome still builds with it.

        `jobs` is how many compilers run at once (build_memory, app 0.4.65): as many as the machine has cores when
        nothing says otherwise, as PlatformIO ran them (ESP-IDF's ninja would start two more, and each takes a few
        hundred MB next to Home Assistant on a small Raspberry Pi; ESPHome's own limit, which the official ESPHome app
        sets too), fewer when the memory that is free says so. A limit the owner set in the add-on's environment stands.
        The ccache options let a compile cache GitHub made answer here (build_cache, app 0.4.49).

        Of the container's own environment only what the build tools read goes in (build_environment): ESPHome runs a
        plugin's Python during the build, and the app's token for Home Assistant is not its to have."""
        return {**build_environment(os.environ), 'ESPHOME_BUILD_PATH': str(self.data / 'build' / profile.stem),
                'ESPHOME_DATA_DIR': str(self.data / 'esphome'), 'ESPHOME_ESP_IDF_PREFIX': str(self.data / 'idf'),
                'CCACHE_MAXSIZE': os.environ.get('CCACHE_MAXSIZE', self.CCACHE_SIZE),
                **{key: os.environ.get(key, value) for key, value in build_cache.CCACHE_ENV.items()},
                'ESPHOME_DEFAULT_COMPILE_PROCESS_LIMIT': str(jobs or os.environ.get('ESPHOME_DEFAULT_COMPILE_PROCESS_LIMIT')
                                                             or os.cpu_count() or 1),
                'PLATFORMIO_CORE_DIR': str(self.data / 'platformio'), 'NO_COLOR': '1'}

    def memory_plan(self):
        """How many compilers this build starts with and why (build_memory.plan), from the machine's cores and the memory
        free now; the owner's own limit in the environment caps it as before."""
        limit = os.environ.get('ESPHOME_DEFAULT_COMPILE_PROCESS_LIMIT')
        return build_memory.plan(os.cpu_count() or 1, build_memory.available_mb(self.MEMINFO, self.CGROUP),
                                 int(limit) if limit and limit.isdigit() else None)

    def memory_note(self, memory):
        """The log's line about the memory a build has, for the plan's reason (the editor says the same in its card)."""
        free = f'{memory["free_mb"] / 1024:.1f} GB' if memory['free_mb'] is not None else 'an unknown amount'
        if memory['reason'] == 'tight':
            return (f'Building needs about {memory["need_mb"] / 1024:.1f} GB of free memory and this machine has {free}: '
                    'trying with one compiler at a time.')
        if memory['reason'] == 'low':
            return (f'This machine has {free} of memory free, so the build runs {memory["jobs"]} compiler(s) at a time '
                    f'instead of {memory["cores"]}. That takes longer, but it fits.')
        if memory['reason'] == 'retry':
            return ('The compiler ran out of memory and was stopped. Building again with one compiler at a time, from '
                    'where it stopped. That takes longer, but it fits.')
        if memory['reason'] == 'limit':
            return ('The compiler ran out of memory, also with one compiler at a time. Stop a few add-ons for a while or '
                    'give the machine more memory, then try again.')
        return (f'The compiler ran out of memory: building the firmware needs about {memory["need_mb"] / 1024:.1f} GB of '
                f'free memory and this machine has {free}. Stop a few add-ons for a while or give the machine more '
                'memory, then try again.')

    async def retire_platformio(self):
        """PlatformIO's ESP32 toolchains and ESP-IDF, with which ESPHome built the screens before 2026.7 (app 0.2.88 and
        older), take gigabytes that no screen uses any more. They go once: before the first build with ESPHome's own
        ESP-IDF, which creates /data/idf. Anything that still needs PlatformIO downloads its own part again."""
        old = self.data / 'platformio'
        if old.is_dir() and not (self.data / 'idf').exists():
            self.logs.append('Removing PlatformIO from before ESPHome 2026.7: the screens build with ESP-IDF now.')
            await asyncio.to_thread(shutil.rmtree, old, True)

    async def seed_cache(self, profile, env):
        """The board's compile cache from GitHub before a build (build_cache, app 0.4.49); without one, or past five
        minutes of downloading, the build runs as it always did."""
        try:
            meta = profile_meta(profile.read_text())
        except (OSError, yaml.YAMLError):
            return
        board = (SHAPES.get((meta or {}).get('package')) or {}).get('board')
        if not board:
            return
        folder = Path(env.get('CCACHE_DIR') or Path(env['ESPHOME_ESP_IDF_PREFIX']) / 'ccache')
        outcome = await build_cache.seed(board, folder, self.logs.append, env)
        if outcome not in ('off', 'already here'):
            self.logs.append(f'Prebuilt compile cache: {outcome}')
            LOG.info('Prebuilt compile cache for %s (%s): %s', profile.name, board, outcome)

    async def esphome(self, stage, cmd, env):
        """One ESPHome command, its output into the log line by line. (exit code, whether a line of a compile said a
        compiler was stopped for lack of memory: build_memory.killed)."""
        self.logs.append('ESPHome: '+stage)
        killed = False
        self.process=await asyncio.create_subprocess_exec(*cmd,cwd=self.root,env=env,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,limit=1024*1024,start_new_session=True)
        async with asyncio.timeout(7200):
            async for line in self.process.stdout:
                text = self.redact(terminal_line(line.decode(errors='replace')))
                killed = killed or (stage == 'compile' and build_memory.killed(text))
                self.logs.append(text)
            code = await self.process.wait()
            return code, killed or (stage == 'compile' and build_memory.killed_exit(code))

    async def compile_on_server(self, profile, env):
        """The compile of a job on the build server when it is on (build_server.py): True when its images are staged
        here, so the job goes on to its upload with them; False when the build runs here after all, with the reason in
        the log and on the job (`fallback`), so the page says why. A build that failed on the server fails the job."""
        self.served.pop(profile.name, None)
        server = self.server
        if server is None or not server.wanted():
            return False
        name = (server.server or {}).get('name') or 'the build server'
        self.job.update(where='server', server=name, remote='bundle')
        self._changed()

        def phase(step):
            self.job['remote'] = step
            self._changed()

        def log(line):
            text = self.redact(terminal_line(line))
            if text:
                self.logs.append(text)
        try:
            fresh = profile.name in self.fresh
            self.served[profile.name] = await server.compile(profile, self.root, self.data, env, log, phase, fresh)
            self.fresh.discard(profile.name)
            return True
        except build_server.Failed as error:
            raise RuntimeError(str(error)) from None
        except build_server.Fallback as fallback:
            detail = f' ({self.redact(fallback.detail)})' if fallback.detail else ''
            self.logs.append(f'Build server: {build_server.FALLBACK_NOTES.get(fallback.reason, fallback.reason)}{detail} '
                             'Building here instead.')
            LOG.info('%s builds here: the build server %s (%s)', profile.name, fallback.reason, fallback.detail)
            self.job.update(where='here', remote=None, fallback=fallback.reason)
            self._changed()
            await self.seed_cache(profile, env)
            return False

    def served_file(self, profile, action, target):
        """`--file` for an upload of what the build server built last for this profile: the factory image over USB
        (ESPHome writes it from address 0), the update image over Wi-Fi, the partition table for `widen`. Nothing for a
        build made here, which ESPHome finds in its own build folder."""
        images = self.served.get(profile.name) or {}
        path = images.get('table') if action == 'widen' else images.get('factory') if target.startswith('/dev/') \
            else images.get('ota')
        return ['--file', str(path)] if path and Path(path).is_file() else []

    async def run(self, profile, action, target):
        env = self.build_env(profile)
        try:
            if action == 'install' and target.startswith('/dev/') and not profile.name.endswith(self.BRIDGE_SUFFIX):
                # The chip on Home Assistant's own USB port, read before the build so the firmware fits its silicon
                # (docs/CHIP_REVISIONS.md). A chip that does not answer leaves the YAML as it is; the upload says more.
                revision = await chip_revision.read_usb(target)
                if revision is not None:
                    self.logs.append(f'The chip on {target} is revision v{revision // 100}.{revision % 100}.')
                    try:
                        self.set_chip_revision(profile.name, revision)
                    except (OSError, ValueError, yaml.YAMLError) as error:
                        LOG.warning('Could not write the chip revision into %s (%s)', profile.name, error)
            if action not in ('validate', 'widen', 'upload'):
                await self.retire_platformio()
                # A build the server makes needs no compile cache here; one that falls back gets it then.
                if not (self.server and self.server.wanted()):
                    await self.seed_cache(profile, env)
            stages = ['config'] if action=='validate' else ['upload'] if action in ('widen', 'upload') else ['compile'] + (['upload'] if action=='install' else [])
            memory = None
            for stage in stages:
                cmd=['esphome']+(['--quiet'] if stage=='config' else [])+[stage]+(['--partition-table'] if action=='widen' else [])+[str(profile)]
                if stage=='upload': cmd += ['--device',target] + self.served_file(profile, action, target)
                self.job['stage']=stage
                self._changed()
                if stage == 'compile' and await self.compile_on_server(profile, env):
                    continue
                if stage == 'compile':
                    # As many compilers at once as the memory that is free takes (build_memory, app 0.4.65). The job
                    # carries the plan, so the editor can say why this build is slower than the machine's cores allow.
                    memory = self.job['memory'] = self.memory_plan()
                    self._changed()
                    env = self.build_env(profile, memory['jobs'])
                    if memory['reason']:
                        self.logs.append(self.memory_note(memory))
                code, killed = await self.esphome(stage, cmd, env)
                if code and killed and memory['jobs'] > 1:
                    # Linux stopped a compiler for lack of memory: once more with one at a time, from where it stopped
                    # (ninja keeps every file that was done). The job says so, and the editor's bar goes on from there.
                    memory = self.job['memory'] = {**memory, 'jobs': 1, 'reason': 'retry'}
                    self.logs.append(self.memory_note(memory))
                    code, killed = await self.esphome(stage, cmd, self.build_env(profile, 1))
                if code and killed:
                    # One compiler alone is more than this machine has: say so in plain words, not the compiler's. With
                    # the numbers when they explain it ('out'); without them when the machine said enough was free and
                    # something else ran short, such as a limit on this app's own memory ('limit').
                    short = memory['free_mb'] is not None and memory['free_mb'] < memory['need_mb']
                    memory = self.job['memory'] = {**memory, 'reason': 'out' if short else 'limit'}
                    raise RuntimeError(self.memory_note(memory))
                if code: raise RuntimeError('ESPHome '+stage+' failed; see the log.')
            image = self.factory_image(profile) if action not in ('validate', 'widen', 'upload') else None
            if action == 'download' and not image:
                raise RuntimeError('ESPHome built no factory image (firmware.factory.bin) to download; see the log.')
            self.job['state']='success'; self.logs.append('Succeeded: '+action)
            if action in ('install', 'upload'): self.installed.add(profile.name)
            if image: self.images[profile.name] = image
        except asyncio.CancelledError:
            self.job['state']='interrupted'
            raise
        except Exception as error:
            self.job['state']='failed';self.logs.append(self.redact(str(error)))
        finally:
            if self.process and self.process.returncode is None:
                os.killpg(self.process.pid,signal.SIGTERM)
                try: await asyncio.wait_for(self.process.wait(),10)
                except TimeoutError: os.killpg(self.process.pid,signal.SIGKILL);await self.process.wait()
            self.process=None
            self.job['finished']=time.time()
