"""The board profiles as the tests and tools read them (app 0.2.84+, packages layered since app 0.2.127).

A screen is an entry (`checkout/cyd.yaml` or `packages/cyd.yaml` for a CYD, `checkout/guition.yaml` or
`packages/guition.yaml` for a Guition, ...) that includes `packages/core.yaml`, which every board shares, and the
board's own file under `packages/boards/`. The board file includes packages of its own in turn: its look
(`packages/looks/`) and its features (`packages/features/`). docs/PROFILES.md says how.

`files(name)` is that whole chain, `text(name)` all of it one file after the other, so a check that looks for a line
finds it wherever it lives. `substitutions(name)` is every `${NAME}` the chain defines, with the precedence ESPHome
gives them (the entry over the board over the board's own packages over the core) and worked out the way ESPHome
works them out (Jinja, for the sizes a look computes). `resolved(name)` is `text(name)` with those filled in, for a
check that needs the numbers or the whole lambda. None of this is what ESPHome builds: that is the merge ESPHome's
packages component makes; the firmware check in tools/check.sh compiles the real thing.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'packages/core.yaml'

# The boards that ship: boards.yaml, the catalog, in the order New screen offers them. Each entry is keyed by the word
# ESP Screens knows a board by and names its file under packages/boards/. A screen installed from ESP Screens builds
# from packages/<key>.yaml over GitHub, and a build from a checkout from checkout/<key>.yaml (checkout/README.md).
# Adding a board is one entry there (docs/ADDING_A_BOARD.md).
CATALOG = yaml.safe_load((ROOT / 'boards.yaml').read_text())
BOARD_TABLE = tuple((board, entry['file'], f'checkout/{board}.yaml') for board, entry in CATALOG.items())
BOARDS = {board: ROOT / 'packages/boards' / file for board, file, _ in BOARD_TABLE}
# The names the entry files are known by: the checkout profiles in the order above, then the published packages.
PROFILES = tuple(profile for _, _, profile in BOARD_TABLE)
PACKAGES = tuple(f'packages/{board}.yaml' for board, _, _ in BOARD_TABLE)
NAMES = PROFILES + PACKAGES

# The boards a check builds instead of all of them (app 0.4.32): the list keeps growing, and most boards share the same
# code. Four that differ where a build can break: the CYD (ESP32, 4 MB without a hotspot, SPI glass and the tightest
# flash budget) and the Guition 4848S040 (ESP32-S3, square RGB glass, the bench board) always, then the 10.1-inch Guition
# (ESP32-P4, MIPI-DSI, the largest glass and grid) and the 7-inch Waveshare (ESP32-S3 with a 4 MB app slot, 800 x 480).
SAMPLE = ('cyd', 'guition', 'jc8012p4a1', 'waveshare7')
# The boards a change that reaches every board builds on an ESPHome older than the add-on's, the packages' min_version
# (app 0.4.41): what an older ESPHome refuses is a newer option or API in the shared YAML and C++, the same on every
# board, so one board says it: the Guition 4848S040, since the CYD's own file asks for the add-on's ESPHome (0.4.91,
# its flash). tools/affected_boards.py --older-sample adds a board for a changed file that one doesn't build (a
# feature package, another board's file), and CI builds every board on both ESPHomes each night.
MIN_VERSION_SAMPLE = ('guition',)
# The boards a render check draws the UI on: the smallest glass, one in the middle and the largest.
RENDER_SAMPLE = ('cyd', 'guition', 'jc8012p4a1')
ENTRIES = {**{profile: board for board, _, profile in BOARD_TABLE},
           **{f'packages/{board}.yaml': board for board, _, _ in BOARD_TABLE}}


def board_of(name):
    return ENTRIES[str(name).replace(str(ROOT) + '/', '')]


def packages_of(path, *, all_variants=False):
    """The files a file's `packages:` block includes, in its order, resolved against that file's folder."""
    block = re.search(r'^packages:\n(.*?)(?=^[a-z_0-9]+:|\Z)', Path(path).read_text(), re.M | re.S)
    if not block:
        return []
    includes = re.findall(r'!include (\S+)', block[1])
    if all_variants:
        # Metadata must also know components/settings in opt-in transports. This only
        # enumerates sibling YAML files; normal resolution still uses the board's default.
        found = []
        for include in includes:
            if '${' in include:
                pattern = re.sub(r'\$\{\w+\}', '*', include)
                found.extend(sorted(Path(path).parent.glob(pattern)))
            else:
                found.append(Path(path).parent / include)
        return [item.resolve() for item in found]
    if any('${' in include for include in includes):
        # A path worked out from the file's own substitutions, as ESPHome does it: the board file's own values, which
        # a screen's YAML may change when it is built.
        values = evaluate(substitutions_of(path))
        includes = [_render(include, values, strict=False) for include in includes]
    return [(Path(path).parent / include).resolve() for include in includes]


def chain(path, *, all_variants=False):
    """A file and everything it includes, depth first: each package's own packages before it, the file itself last.
    That is the order ESPHome merges them in, and the reverse of the order their substitutions win."""
    found = []
    for package in packages_of(path, all_variants=all_variants):
        for item in chain(package, all_variants=all_variants):
            if item not in found:
                found.append(item)
    found.append(Path(path).resolve())
    return found


def flash_mb(board):
    """The flash chip a board's firmware is built for, in MB: the `flash_size` of the `esp32:` block in the board's
    files, the last one that says it, and ESPHome's own 4 MB when none does (the CYD's esp32dev). A size named by a
    substitution (the Waveshare 4.3's FLASH_SIZE, a choice of New screen) is the board file's own value of it."""
    found = 4
    for path in chain(BOARDS[board]):
        block = re.search(r'(?m)^esp32:[ \t]*\n((?:[ \t]+.*\n|[ \t]*\n)*)', path.read_text())
        block = [None, resolve(block[1], board_values(board))] if block and '${' in block[1] else block
        size = re.search(r'(?m)^  flash_size:[ \t]*"?(\d+)MB"?', block[1]) if block else None
        if size:
            found = int(size[1])
    return found


def esphome_floor(board, tree=ROOT):
    """The oldest ESPHome a board builds with, as "2026.11.0": the newest `esphome: min_version` that its files (the
    board file and everything it includes) and the core state. One rule for every reader: New screen leaves out a board
    the app's ESPHome is too old for (boards.json `esphome`, firmware.offered), and tools/check.sh and the host render
    skip its build on an older ESPHome. `tree` is another checkout of the same boards (tools/render/run.py --tree)."""
    tree = Path(tree)
    paths = [*chain(tree / 'packages/boards' / CATALOG[board]['file']), tree / 'packages/core.yaml']
    found = [tuple(map(int, match.groups())) for path in paths if path.exists()
             for match in re.finditer(r'(?m)^  min_version: (\d+)\.(\d+)\.(\d+)', path.read_text())]
    return '.'.join(map(str, max(found))) if found else ''


def hotspot(board):
    """Whether a screen of this board gets the Wi-Fi fallback hotspot and its captive portal (app 0.4.5+). On 4 MB of
    flash both update slots are 1.94 MB (1.75 MB before the wide table), and the hotspot takes some 90 KB of one; a
    screen whose Wi-Fi changed is
    installed again over USB instead (docs/EASY_SETUP.md). Every board with more flash keeps it."""
    return flash_mb(board) > 4


def _modules():
    """components/smart_display/modules.py, the firmware's own table of tiers and modules, read where it lives."""
    import importlib.util
    path = Path(__file__).resolve().parents[1] / 'components' / 'smart_display' / 'modules.py'
    spec = importlib.util.spec_from_file_location('smart_display_modules', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tier(board):
    """The UI tier of a board (docs/MODULES.md): lite below 8 MB of flash, full above, as the firmware works it out."""
    return _modules().tier_for_flash(flash_mb(board))


def modules(board):
    """The modules a screen of this board has, by its tier (docs/MODULES.md)."""
    return _modules().modules_for(tier(board))


def wide_slots(board):
    """Whether a board's flash takes the wide table (firmware 0.33.1+ of those boards): its files include packages/hardware/flash-4mb.yaml,
    as every board with 4 MB of flash does. Its update slots are then 2,031,616 bytes in place of ESPHome's 1,835,008,
    and a screen's own YAML lets ESP Screens replace the table of one that is out there over Wi-Fi
    (`ota: allow_partition_access`, docs/FLASH_LAYOUT.md)."""
    return any(path.name == 'flash-4mb.yaml' for path in chain(BOARDS[board]))


def look(board):
    """The look a board includes, `standard` or `compact` (packages/looks/, exactly one per board)."""
    looks = [path.stem for path in chain(BOARDS[board]) if path.parent.name == 'looks']
    if len(looks) != 1:
        raise ValueError(f'{board} includes {len(looks)} looks: {looks}')
    return looks[0]


def battery(board):
    """Whether a screen of this board has a battery the top bar can show (firmware 0.41.0, docs/BATTERY.md): one of its
    files has a sensor in Home Assistant's `battery` device class, which the firmware finds itself
    (runtime_tiles::find_battery). A screen with a battery of its own, in its Override YAML, says so in its hello."""
    return any(re.search(r'^\s+device_class: battery\s*$', path.read_text(), re.M) for path in chain(BOARDS[board]))


def features(board):
    """What a screen of this board brings that a plugin may need (plugin API 0.8, plugin_manifest.FEATURES): each a
    component under its promised id in one of its files, `ts_speaker`, `ts_microphone`, `ts_media_player` (the board's
    own, or features/audio.yaml's), and a board-only feature by a name in its files: a substitution (`CAMERA_I2C`) or
    a component at the top (`esp32_hosted`, Bluetooth through the ESP32-C6). The app reads it from boards.json, so such a
    plugin fits without one that brings it."""
    sys.path.insert(0, str(ROOT / 'screen_manager/app'))
    import plugin_manifest
    files = list(chain(BOARDS[board]))
    text = '\n'.join(path.read_text() for path in files)
    named = {key for path in files for key in substitutions_of(path)} | set(re.findall(r'(?m)^([a-z][a-z0-9_]*):', text))
    return [name for name, (domain, ident) in plugin_manifest.FEATURES.items()
            if (ident in named if domain is None else re.search(rf'^\s+(?:- )?id: {ident}\s*$', text, re.M))]


def files(name):
    """The entry, the core, and the board file's chain (its look, its features, itself), in that order."""
    board = BOARDS[board_of(name)]
    return [ROOT / name, CORE, *chain(board)]


def text(name):
    return '\n'.join(path.read_text() for path in files(name))


def substitutions_of(path):
    """The `substitutions:` block of one file as written, block scalars included."""
    return substitutions_in(Path(path).read_text())


def substitutions_in(text):
    """The `substitutions:` block of a file's text as written (substitutions_of for text from elsewhere, such as the
    same file in an older commit). YAML reads the values, so either kind of quote is gone."""
    block = re.search(r'^substitutions:\n(.*?)(?=^[a-z_0-9]+:|\Z)', text, re.M | re.S)
    if not block:
        return {}
    values = yaml.safe_load('substitutions:\n' + block[1])['substitutions'] or {}
    return {key: '' if value is None else str(value) for key, value in values.items()}


def raw_substitutions(path):
    """Every substitution a file and its packages define, as written, with the one that wins: the file's own over its
    packages', a later package's over an earlier one's (ESPHome's packages component, "higher-priority sources win")."""
    values = dict(substitutions_of(path))
    # A package that is not there yet adds nothing; tools/check_packages.py is what says it is missing.
    for package in reversed([p for p in packages_of(path) if p.exists()]):
        for key, value in raw_substitutions(package).items():
            values.setdefault(key, value)
    return values


_JINJA = None


def _jinja():
    """A Jinja environment set up the way ESPHome sets up its own (esphome/components/substitutions/jinja.py):
    `${` and `}` around an expression, an unknown name an error, and the math module at hand."""
    global _JINJA
    if _JINJA is None:
        try:
            import jinja2
        except ImportError as error:  # pragma: no cover - a setup problem, said plainly
            raise SystemExit('tools/profiles.py needs jinja2 to work out the sizes a look computes: pip install jinja2 '
                             '(or run with PYTHON=.venv-portal/bin/python)') from error
        import math
        _JINJA = jinja2.Environment(variable_start_string='${', variable_end_string='}', block_start_string='<%',
                                    block_end_string='%>', undefined=jinja2.StrictUndefined)
        _JINJA.globals.update({'math': math, 'ord': ord, 'chr': chr, 'len': len})
    return _JINJA


EXPRESSION = re.compile(r'\$\{([^{}]*)\}')


def _render(source, values, strict):
    """`${NAME}` and `${ expression }` in a text filled in from values. strict=False leaves anything it cannot work out
    as it is (a text); 'names' does that only for a name nobody defines and raises on a broken expression (a
    substitution's value); True raises on both."""
    import jinja2

    def one(match):
        try:
            return str(_jinja().from_string('${' + match[1] + '}').render(values))
        except jinja2.UndefinedError:
            if strict is True:
                raise
            return match[0]
        except (jinja2.TemplateSyntaxError, TypeError, ValueError):
            # In a text, not every ${...} is an expression ESPHome reads: a comment may say "the place named ${...}"
            # or show one as an example. A substitution's own value is always read (strict).
            if strict:
                raise
            return match[0]
    return EXPRESSION.sub(one, source)


def _names(value):
    """The substitutions an expression in a value reads."""
    from jinja2 import TemplateSyntaxError, meta
    found = set()
    for match in EXPRESSION.finditer(value):
        try:
            found |= meta.find_undeclared_variables(_jinja().parse('${' + match[1] + '}'))
        except TemplateSyntaxError:
            pass  # words in a comment, not an expression
    return found


def evaluate(values):
    """The substitutions worked out: a value's `${...}` filled in once every name it reads is worked out itself, so
    a size computed from LOOK_SCALE never sees LOOK_SCALE's own expression. A name nobody defines stays as written."""
    done, busy = {}, set()

    def value_of(key):
        if key in done:
            return done[key]
        if key in busy:
            raise ValueError(f'substitution {key} refers to itself')
        busy.add(key)
        raw = values[key]
        context = {name: value_of(name) for name in _names(raw) if name in values}
        done[key] = _render(raw, context, strict='names')
        busy.discard(key)
        return done[key]
    for key in values:
        value_of(key)
    return done


def substitutions(name):
    """Every substitution a screen built from this entry sees, worked out."""
    return evaluate(raw_substitutions(ROOT / name) if (ROOT / name).exists() else {})


def board_values(board):
    """A board's substitutions as a screen of that board sees them, through its checkout entry."""
    return substitutions(PROFILES[[b for b, _, _ in BOARD_TABLE].index(board)])


def resolve(source, values):
    """`${NAME}` and `${ expression }` filled in, until nothing is left to fill (a hook's code names sizes of its own)."""
    for _ in range(4):
        before = source
        source = _render(source, values, strict=False)
        if source == before:
            break
    return source


def resolved(name):
    return resolve(text(name), substitutions(name))


def glyphs(source, font):
    """The characters `font` carries in `source` (packages/core.yaml or a profile's text): its glyph list and those of its
    extras, or None. Each list is read as YAML: it holds a ']' and a backslash of its own (firmware 0.36.0+), so a
    pattern up to the first ']' cuts it. The bits a pixel are the core's `${FONT_TEXT_BPP}` as written, or the number
    a board fills in (resolved(): 4 on a glass that is lit, 1 on paper)."""
    flow = r'(\[(?:\'[^\']*\'|"(?:[^"\\]|\\.)*"|[^\]\'"])*\])'
    block = re.search(r'id: ' + font + r'\n    size: [^\n]+\n    bpp: (?:\$\{FONT_TEXT_BPP\}|\d+)\n    glyphs: ' + flow
                      + r'((?:\n    extras:)?(?:\n      - file: [^\n]+\n        glyphs: ' + flow + r')*)', source)
    if not block:
        return None
    lists = [block.group(1)] + re.findall(r'glyphs: ' + flow, block.group(2))
    # "${SCRIPT_GLYPHS}" is the letters of another script, there only on a screen built in such a language.
    return {char for found in lists for item in yaml.safe_load(found) if '${' not in item for char in item}


def merged(name):
    """Closer to what ESPHome builds: the chain's files without their substitutions blocks, every ${NAME} filled in.
    For a check that counts things, so a hook's definition in a board or feature file is not counted next to its use."""
    without = [re.sub(r'^substitutions:\n(.*?)(?=^[a-z_0-9]+:|\Z)', '', path.read_text(), count=1, flags=re.M | re.S) for path in files(name)]
    return resolve('\n'.join(without), substitutions(name))
