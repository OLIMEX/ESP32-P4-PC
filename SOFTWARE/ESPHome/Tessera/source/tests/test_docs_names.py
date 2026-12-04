"""The docs name files that exist, and the index names every doc.

AGENTS.md sends whoever changes something to a doc first and to the files that doc names next, so a doc that names a
file that was moved, renamed or never written sends them nowhere. This test reads AGENTS.md, the READMEs and every
doc under docs/ (not docs/open-issues, which tells of what was) and holds two things:

- A name in backticks that is a path into this repository (it starts with one of its folders), or a bare name of a
  source file (.h, .cpp, .py, .vue), is a file or a folder of this checkout. A doc may name a file of another
  repository, of the ESP-IDF, of Home Assistant or of a time that is over: such a name stands in ELSEWHERE with where
  it is, so the next reader of this test knows too.
- docs/README.md, which AGENTS.md says lists every doc, names every file under docs/.

A failure names the doc and the line. Put the name right there, or add it to ELSEWHERE with its reason.

The heads of the firmware's files are docs too: AGENTS.md says every file in components/smart_display opens with what
it is and which test proves it. So the head of each (its first comment, a Python file's docstring) names files that
exist, as a doc does (HEAD_ELSEWHERE for the few of ESPHome, LVGL, the ESP-IDF or another repository), and names
tests/test_<its name>.cpp or .py where there is one.
"""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / 'AGENTS.md', *sorted(ROOT.glob('README*.md')), *sorted((ROOT / 'docs').glob('*.md'))]
# This repository's own folders: a path in backticks that starts with one of them is a claim about this checkout.
OURS = ('components/', 'packages/', 'screen_manager/', 'web/', 'tools/', 'tests/', 'docs/', 'catalogue/', 'chips/',
        'checkout/', 'diagnostics/', '.github/')
# The extensions of the files this repository's code is written in: a bare name with one of them is a claim too.
SOURCE = ('.h', '.cpp', '.hpp', '.py', '.vue')
PATH = ('.h', '.cpp', '.hpp', '.py', '.vue', '.yaml', '.yml', '.ts', '.mjs', '.json', '.sh', '.md', '.c', '.html',
        '.css', '.toml', '.txt')
# Folders that are no part of what a doc can point at.
LEFT_OUT = {'.git', 'node_modules', '.esphome', '.claude', '__pycache__', '.venv', '.venv-portal', '.pytest_cache',
            '.preview-cache', 'dist'}

PLUGINS = "the plugins repository's (tessera-plugins)"
CAMERA_PLUGIN = "the Screen camera plugin's, in the plugins repository"
IDF = "a board support header of Espressif's or the maker's, named as the source of a pin or a timing"
WEBSITE = "the website's repository"
ELSEWHERE = {
    # Paths that look like this repository's and are not.
    'tools/check.py': PLUGINS,
    'tools/store_image.py': PLUGINS,
    'docs/FETCH.md': PLUGINS,
    'components/esp_video_camera/': CAMERA_PLUGIN,
    'components/sc202cs/': CAMERA_PLUGIN,
    'components/ov02c10/': CAMERA_PLUGIN,
    'components/screen_camera/': CAMERA_PLUGIN,
    'components/screen_video/': CAMERA_PLUGIN,
    'components/esp_h264_placeholder/': CAMERA_PLUGIN,
    'tests/test_frame_reader.cpp': CAMERA_PLUGIN,
    'checkout/secrets.yaml': 'git-ignored: whoever builds from a clone writes it (docs/PROFILES.md)',
    'packages/cells/': 'history: where the cells were before a screen made them at boot (docs/RESPONSIVE.md)',
    # Bare names of source files that are no file here.
    'frame_rate.h': CAMERA_PLUGIN,
    'camera_sensor.h': CAMERA_PLUGIN,
    'frame_hub.h': CAMERA_PLUGIN,
    'frame_reader.h': CAMERA_PLUGIN,
    'sensors.py': CAMERA_PLUGIN,
    'video_encoder.cpp': CAMERA_PLUGIN,
    'rtsp_server.cpp': CAMERA_PLUGIN,
    'opus_sound.cpp': CAMERA_PLUGIN,
    'screen_video.cpp': CAMERA_PLUGIN,
    'esp32_p4_function_ev_board.h': IDF,
    'esp32_p4_re_terminal_d1001.h': IDF,
    'm5stack_tab5.h': IDF,
    'backlight_fade.h': 'history: the LEDC fader of firmware 0.2.13 to 0.2.56 (docs/GUITION.md)',
    # docs/PLATFORM_PLAN.md tells a design and its steps: the names it had for what a step was to make.
    'test_boards.py': "the platform plan's name for a test a step may add",
}
# Names in the heads of the firmware's files that are no file of this checkout, and whose they are.
HEAD_ELSEWHERE = {
    'esphome.h': "ESPHome's header of a build, which includes every component's",
    'lv_obj_private.h': "LVGL's",
    'lv_obj_style_private.h': "LVGL's",
    'ppa_ll.h': "the ESP-IDF's low layer of the PPA",
    'resampler_speaker.cpp': "ESPHome's resampler speaker, read for the start it races (speaker_feed.h)",
    'services.py': "Home Assistant's text component, read for its checks",
    'docs/FIRMWARE_API.md': PLUGINS,
}
COMPONENT = ROOT / 'components' / 'smart_display'
# A name with a line or a member after it: path:12, file.h::name, file.md#part.
TAIL = re.compile(r'(:\d+(-\d+)?|::\w+|#\w[\w-]*)$')
# What is no name of one file: a pattern, a placeholder, a command with its arguments, an address.
NO_NAME = re.compile(r'[<>*${}\s|]|\.\.\.|^~|^/|^\.esphome|^http|^github:')


def checkout():
    """Every file and every folder of this checkout, as paths from its root."""
    files, folders = set(), set()
    for here, subs, names in os.walk(ROOT):
        subs[:] = [s for s in subs if s not in LEFT_OUT]
        base = Path(here).relative_to(ROOT).as_posix()
        base = '' if base == '.' else base + '/'
        folders.update(base + s for s in subs)
        files.update(base + n for n in names)
    return files, folders


def names(doc):
    """Each name in backticks of `doc` that claims a file or a folder: (line number, the name)."""
    for number, line in enumerate(doc.read_text(encoding='utf-8').split('\n'), 1):
        for token in re.findall(r'`([^`\n]+)`', line):
            token = TAIL.sub('', token.strip().rstrip('.,:;'))
            if len(token) < 4 or NO_NAME.search(token):
                continue
            if token.startswith(OURS) and (token.endswith('/') or token.endswith(PATH)):
                yield number, token
            elif '/' not in token and token.endswith(SOURCE) and re.fullmatch(r'[A-Za-z0-9][\w.+-]*', token):
                yield number, token


def head(path):
    """The opening comment of a file of the component: its first block of comment lines, after `#pragma once`, the
    preprocessor's lines and the opening of a namespace; of a Python file its docstring and the comments above it."""
    text = path.read_text(encoding='utf-8')
    if path.suffix == '.py':
        found = re.match(r'\s*((?:#[^\n]*\n\s*)*)(?:("""|\'\'\')(.*?)\2)?', text, re.S)
        return (found.group(1) or '') + (found.group(3) or '')
    lines, block = [], False
    for line in text.split('\n'):
        line = line.strip()
        if block:
            lines.append(line)
            block = '*/' not in line
        elif line.startswith('//') or line.startswith('/*'):
            lines.append(line)
            block = line.startswith('/*') and '*/' not in line
        elif lines:
            break
        elif line and not line.startswith('#') and not re.fullmatch(r'namespace\b[\w:\s]*\{', line):
            break
    return '\n'.join(lines)


def head_names(text):
    """The names of files in a head: paths into this repository, and bare names of source files."""
    for token in re.findall(r'(?<![\w/.-])([A-Za-z0-9_.][\w.*+/-]*\w/?)', text):
        token = TAIL.sub('', token)
        if NO_NAME.search(token):
            continue
        if token.startswith(OURS) and (token.endswith('/') or token.endswith(PATH)):
            yield token
        elif '/' not in token and token.endswith(SOURCE) and re.fullmatch(r'[A-Za-z0-9][\w+-]*\.\w+', token):
            yield token


class DocsNames(unittest.TestCase):
    def test_a_file_a_doc_names_is_a_file_of_this_checkout(self):
        files, folders = checkout()
        bare = {f.rsplit('/', 1)[-1] for f in files}
        lost, used = [], set()
        for doc in DOCS:
            for number, name in names(doc):
                if name in ELSEWHERE:
                    used.add(name)
                    continue
                clean = name.rstrip('/')
                if '/' in name:
                    # As written from the root, or from the folder the sentence is about (`components/Library.vue`
                    # in a sentence on web/src).
                    found = (clean in files or clean in folders
                             or any(f.endswith('/' + clean) for f in files) or any(d.endswith('/' + clean) for d in folders))
                else:
                    found = name in bare
                if not found:
                    lost.append(f'{doc.relative_to(ROOT)}:{number}: {name}')
        self.assertEqual(lost, [], 'a doc names a file that is not in this checkout: put the name right in the doc, '
                                   'or add it to ELSEWHERE in tests/test_docs_names.py with where it is')
        self.assertEqual(sorted(set(ELSEWHERE) - used), [], 'ELSEWHERE names something no doc names any more')

    def test_a_file_a_firmware_head_names_is_a_file_of_this_checkout(self):
        files, folders = checkout()
        bare = {f.rsplit('/', 1)[-1] for f in files}
        lost, used = [], set()
        sources = sorted(p for p in COMPONENT.iterdir() if p.suffix in ('.h', '.cpp', '.py'))
        self.assertGreater(len(sources), 200, 'the component\'s files are read')
        for path in sources:
            for name in head_names(head(path)):
                if name in HEAD_ELSEWHERE:
                    used.add(name)
                    continue
                clean = name.rstrip('/')
                found = clean in files or clean in folders if '/' in name else name in bare
                if not found:
                    lost.append(f'{path.relative_to(ROOT)}: {name}')
        self.assertEqual(lost, [], 'the head of a firmware file names a file that is not in this checkout: put the name '
                                   'right in the head, or add it to HEAD_ELSEWHERE in tests/test_docs_names.py with whose it is')
        self.assertEqual(sorted(set(HEAD_ELSEWHERE) - used), [], 'HEAD_ELSEWHERE names something no head names any more')

    def test_a_firmware_head_names_its_test(self):
        missing = []
        for path in sorted(p for p in COMPONENT.iterdir() if p.suffix in ('.h', '.cpp', '.py')):
            text = head(path)
            if not text.strip():
                missing.append(f'{path.name}: no head')
            for test in (f'test_{path.stem}.cpp', f'test_{path.stem}.py'):
                if (ROOT / 'tests' / test).exists() and test not in text:
                    missing.append(f'{path.name}: tests/{test}')
        self.assertEqual(missing, [], 'every file in components/smart_display opens with what it is and which test proves it '
                                      '(AGENTS.md): name the test in its head')

    def test_the_apps_esphome_is_the_one_its_image_starts_from(self):
        # Three texts a user reads say which ESPHome the app builds with. It is written once, in the first line of
        # screen_manager/Dockerfile that starts from ESPHome's image, and these follow it (they said 2026.9.0 for a
        # morning after the image went to 2026.11.1).
        image = re.search(r'(?m)^FROM ghcr\.io/esphome/esphome:(\S+)', (ROOT / 'screen_manager' / 'Dockerfile').read_text())
        self.assertIsNotNone(image, 'screen_manager/Dockerfile starts from ESPHome\'s image')
        said = (('README.md', r'builds with its own \*\*ESPHome (\S+?)\*\*'),
                ('docs/EASY_SETUP.md', r'includes the tested ESPHome (\S+) CLI'),
                ('docs/TROUBLESHOOTING.md', r"the app's (\d[\d.]+\d) needs"))
        for doc, pattern in said:
            found = re.search(pattern, (ROOT / doc).read_text(encoding='utf-8'))
            self.assertIsNotNone(found, f'{doc} says which ESPHome the app builds with')
            self.assertEqual(found.group(1), image.group(1), f'{doc} names the ESPHome of screen_manager/Dockerfile')

    def test_the_index_names_every_doc(self):
        index = (ROOT / 'docs' / 'README.md').read_text(encoding='utf-8')
        missing = [doc.name for doc in sorted((ROOT / 'docs').glob('*.md'))
                   if doc.name != 'README.md' and f']({doc.name})' not in index]
        self.assertEqual(missing, [], 'docs/README.md lists every doc (AGENTS.md): add a line for each of these')


if __name__ == '__main__':
    unittest.main()
