"""A board's own steps (docs/BOARD_STEPS.md): board_steps.py whole (the check of a board's steps, a step's state from
what the screen says and what a person said, what is kept), the steps boards.yaml lists, the hello's `steps` as the app
reads it, the editor's table of kinds beside the app's, the chips' firmware in the app (tools/build_chips.py --check,
docs/SECOND_CHIP.md) and the numbers of the chips' frame types wherever they are written."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import board_steps  # noqa: E402
import page_delivery  # noqa: E402

# tools/build_chips.py by its path: tools/ on the path would put its i18n.py before the app's.
_spec = importlib.util.spec_from_file_location('build_chips', ROOT / 'tools/build_chips.py')
build_chips = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_chips)

BUZZER = {'id': 'buzzer', 'kind': 'chip_firmware', 'chip': 'indicator-rp2040'}


def ts_table(path, name):
    """The keys of a TypeScript object a file exports or keeps under `name` (`const NAME: Record<...> = { a: A,
    "b-c": B }`), in their order: a word or a quoted text before each colon at the table's top level."""
    import re
    code = re.sub(r'//[^\n]*|/\*.*?\*/', '', path.read_text(), flags=re.S)
    found = re.search(rf'\bconst\s+{name}\b[^=]*=\s*\{{', code)
    if not found:
        return []
    depth, at = 1, found.end()
    while depth and at < len(code):
        depth += {'{': 1, '}': -1}.get(code[at], 0)
        at += 1
    body, top, depth = code[found.end():at - 1], [], 0
    for char in body:   # only what stands at the table's own level: a value's own brackets are its business
        if char in '{[(':
            depth += 1
        top.append(char if depth == 0 else ' ')
        if char in '}])':
            depth -= 1
    keys = re.findall(r'(?:^|,)\s*(?:"([^"]+)"|\'([^\']+)\'|([A-Za-z_$][\w$]*))\s*:', ''.join(top))
    return [a or b or c for a, b, c in keys]


def frame_types(header):
    """The frame types of chip_protocol.h, {name: number}, from its `enum Type`."""
    import re
    body = re.search(r'\benum\s+Type\b[^{]*\{(.*?)\}', re.sub(r'//[^\n]*', '', header), re.S).group(1)
    return {name: int(number, 0) for name, number in re.findall(r'\b([A-Z_]+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)', body)}


def tool_types(source, types):
    """The numbers a Python file gives frame types, {name: number}: every assignment at its top that names one of
    `types` (`HELLO, BEGIN = 0x01, 0x10` or `HELLO = 0x01`), with each name it assigns there."""
    import ast
    found = {}
    for node in ast.parse(source).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target, value = node.targets[0], node.value
        names = [target] if isinstance(target, ast.Name) else list(getattr(target, 'elts', []))
        values = [value] if isinstance(target, ast.Name) else list(getattr(value, 'elts', []))
        if any(isinstance(n, ast.Name) and n.id in types for n in names) and len(names) == len(values):
            found.update({n.id: ast.literal_eval(v) for n, v in zip(names, values) if isinstance(n, ast.Name)})
    return found


def model_types(source, types):
    """The numbers a TypeScript file gives frame types, {name: number}: every `NAME = 0x..` of a `const` statement that
    names one of `types`."""
    import re
    found = {}
    for statement in re.findall(r'\bconst\s+([^;]*);', re.sub(r'//[^\n]*', '', source)):
        pairs = re.findall(r'\b([A-Za-z_]\w*)\s*=\s*(0x[0-9A-Fa-f]+|\d+)\b', statement)
        if any(name in types for name, _ in pairs):
            found.update({name: int(number, 0) for name, number in pairs})
    return found


class TheCheck(unittest.TestCase):
    def test_a_board_without_steps_has_none(self):
        self.assertEqual(board_steps.checked(None), [])
        self.assertEqual(board_steps.checked([]), [])

    def test_a_step_needs_an_id_a_kind_and_what_its_kind_needs(self):
        self.assertEqual(board_steps.checked([BUZZER]), [BUZZER])
        for wrong in ('buzzer', [{'kind': 'chip_firmware'}], [{'id': 'Buzzer', 'kind': 'chip_firmware', 'chip': 'indicator-rp2040'}],
                      [{'id': 'buzzer', 'kind': 'unheard_of'}], [{'id': 'buzzer', 'kind': 'chip_firmware'}],
                      [{'id': 'buzzer', 'kind': 'chip_firmware', 'chip': 'no-such-chip'}],
                      [{'id': 'buzzer', 'kind': 'chip_firmware', 'chip': '../boards'}], [BUZZER, BUZZER]):
            with self.assertRaises(ValueError, msg=wrong):
                board_steps.checked(wrong)


class TheState(unittest.TestCase):
    def state(self, seen, answers=None):
        steps = board_steps.view([BUZZER], seen, answers or {})
        return steps[0]['state'] if steps else None

    def test_the_screen_says_when_a_chips_firmware_is_on(self):
        have = board_steps.chip('indicator-rp2040')['version']
        self.assertEqual(self.state({}), 'open')
        self.assertEqual(self.state({'buzzer': have}), 'done')
        # Something older than the app has is offered again; a person's "done" is no proof where the screen can tell.
        self.assertEqual(self.state({'buzzer': '0.0.1'}), 'update')
        self.assertEqual(self.state({}, {'buzzer': 'done'}), 'open')
        self.assertEqual(self.state({}, {'buzzer': 'later'}), 'later')
        self.assertEqual(self.state({'buzzer': have}, {'buzzer': 'later'}), 'done')

    def test_a_screen_that_says_nothing_of_steps_is_not_asked(self):
        # Its firmware is from before its board had steps, or it has been away since the app started: nobody could tell
        # when the step is done, so it is not offered.
        self.assertIsNone(self.state(None))
        self.assertIsNone(page_delivery.steps_of({'features': []}))
        self.assertEqual(page_delivery.steps_of({'steps': {}}), {})
        self.assertEqual(page_delivery.steps_of({'steps': {'buzzer': '1.0.0', 'x': 3, 4: 'y'}}), {'buzzer': '1.0.0'})

    def test_the_editor_gets_what_it_needs_to_do_it(self):
        step = board_steps.view([BUZZER], {}, {})[0]
        record = board_steps.chip('indicator-rp2040')
        self.assertEqual({key: step[key] for key in ('id', 'kind', 'found', 'chip', 'version', 'size', 'usb', 'drive')},
                         {'id': 'buzzer', 'kind': 'chip_firmware', 'found': '', 'chip': 'indicator-rp2040', 'version': record['version'],
                          'size': record['size'], 'usb': record['usb'], 'drive': record['drive']})
        # Relative, so it works behind ingress; and the file is the one the record names.
        self.assertEqual(step['file'], 'api/chips/indicator-rp2040/firmware')
        data, name = board_steps.chip_file('indicator-rp2040')
        self.assertEqual((len(data), name), (record['size'], step['download']))
        self.assertIsNone(board_steps.chip_file('no-such-chip'))
        self.assertIsNone(board_steps.chip('../boards'))

    def test_versions_compare_as_numbers(self):
        self.assertLess(board_steps.version_tuple('1.9.0'), board_steps.version_tuple('1.10.0'))
        self.assertEqual(board_steps.version_tuple('soon'), ())


class WhatIsKept(unittest.TestCase):
    def test_later_is_kept_over_a_restart_and_goes_with_the_screen(self):
        folder = tempfile.mkdtemp()
        kept = board_steps.BoardSteps(folder)
        kept.answer([BUZZER], 'hall', 'buzzer', 'later')
        self.assertEqual(board_steps.BoardSteps(folder).of('hall'), {'buzzer': 'later'})
        kept.answer([BUZZER], 'hall', 'buzzer', '')
        self.assertEqual(board_steps.BoardSteps(folder).of('hall'), {})
        kept.answer([BUZZER], 'hall', 'buzzer', 'later')
        kept.forget_screen('hall')
        self.assertEqual(board_steps.BoardSteps(folder).of('hall'), {})

    def test_only_a_step_of_the_board_and_a_word_that_exists(self):
        kept = board_steps.BoardSteps(tempfile.mkdtemp())
        for step, said in (('other', 'later'), ('buzzer', 'never'), ('buzzer', 'done')):
            with self.assertRaises(ValueError):
                kept.answer([BUZZER], 'hall', step, said)
        with self.assertRaises(ValueError):
            kept.answer(None, 'hall', 'buzzer', 'later')


class TheCatalog(unittest.TestCase):
    def test_every_step_of_a_board_is_one_the_app_serves_and_the_screen_reports(self):
        shapes = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())
        english = json.loads((ROOT / 'screen_manager/translations/en.json').read_text())['editor']['steps']
        found = 0
        import yaml
        catalog = yaml.safe_load((ROOT / 'boards.yaml').read_text())
        for board, shape in shapes.items():
            if board not in catalog:
                continue
            steps = (shape.get('catalog') or {}).get('steps') or []
            self.assertEqual(board_steps.checked(steps), steps, board)
            for step in steps:
                found += 1
                # Its words, and where its kind is seen by the screen, the board file's line that says so.
                for key in ('menu', 'title', 'lead', 'note', 'done_title', 'done_lead', 'update_title', 'update_lead'):
                    self.assertIn(key, english[step['id']], (board, step['id']))
                self.assertIn(step['kind'], english['kinds'])
                if board_steps.KINDS[step['kind']]['seen']:
                    file = ROOT / 'packages/boards' / catalog[board]['file']
                    self.assertRegex(file.read_text(), rf'HELLO_BOARD_STEPS:.*steps\["{step["id"]}"\]', board)
        self.assertGreater(found, 0)
        self.assertIn('{ ${HELLO_BOARD_STEPS} }', (ROOT / 'packages/core.yaml').read_text())

    def test_the_editor_knows_every_kind_the_app_serves(self):
        # The kinds are two tables, one per half: KINDS in board_steps.py checks a step and says what the editor gets,
        # KINDS in web/src/components/steps/kinds.ts is the component that does it. The editor shows no step of a kind
        # it does not know, so a kind in one table alone is a step nobody sees, or a component nobody gets.
        with tempfile.TemporaryDirectory() as folder:   # the reader, on a table made for it
            made = Path(folder) / 'kinds.ts'
            made.write_text('// KINDS = { old: X }\nexport const KINDS: Record<string, Component> = {\n  chip_firmware: '
                            'ChipFirmware, "by-hand": defineComponent({ props: { step: Object } }), \'two\': [a, b],\n};\n')
            self.assertEqual(ts_table(made, 'KINDS'), ['chip_firmware', 'by-hand', 'two'])
        editor = ts_table(ROOT / 'web/src/components/steps/kinds.ts', 'KINDS')
        self.assertEqual(sorted(editor), sorted(board_steps.KINDS),
                         'a kind of step is a row of KINDS in screen_manager/app/board_steps.py and its component in '
                         'KINDS of web/src/components/steps/kinds.ts, both (docs/BOARD_STEPS.md, "A new kind")')
        # A step's picture is kept by its id (ICONS beside KINDS): an id no board lists is a picture nobody sees.
        ids = {step['id'] for shape in json.loads((ROOT / 'screen_manager/app/boards.json').read_text()).values()
               for step in (shape.get('catalog') or {}).get('steps') or []}
        self.assertLessEqual(set(ts_table(ROOT / 'web/src/components/steps/kinds.ts', 'ICONS')), ids,
                             'ICONS in web/src/components/steps/kinds.ts names a step no board in boards.yaml has')

    def test_the_chips_firmware_in_the_app_is_built_from_the_sources_as_they_are(self):
        self.assertEqual([found for found in map(build_chips.check, build_chips.chips()) if found], [])
        # And the chip says the version its record names.
        for folder in build_chips.chips():
            about = json.loads((folder / 'chip.json').read_text())
            self.assertEqual(board_steps.chip(about['name'])['version'], (folder / 'version.txt').read_text().strip())

    def test_the_page_and_the_tool_speak_the_chips_words(self):
        # Every frame type is one number, written in chip_protocol.h (which both chips build) and again where Python
        # and the browser speak to a chip over its USB port: each name they give a type has the header's number, and
        # docs/SECOND_CHIP.md names every type the header has.
        types = frame_types((ROOT / 'components/chip_link/chip_protocol.h').read_text())
        self.assertLessEqual({'HELLO', 'BEGIN', 'AUDIO', 'END', 'VOLUME', 'TRY', 'HELLO_BACK', 'STATUS'}, set(types))
        tool = tool_types((ROOT / 'tools/chip.py').read_text(), types)
        model = model_types((ROOT / 'web/src/model/board-steps.ts').read_text(), types)
        self.assertGreaterEqual(set(tool), {'HELLO', 'BEGIN', 'AUDIO', 'END', 'VOLUME', 'TRY', 'HELLO_BACK', 'STATUS'},
                                'tools/chip.py speaks every frame a chip and a screen send each other')
        self.assertGreaterEqual(set(model), {'HELLO', 'TRY', 'HELLO_BACK'}, 'the editor asks a chip who it is and plays its notes')
        for where, said in (('tools/chip.py', tool), ('web/src/model/board-steps.ts', model)):
            for name, number in said.items():
                self.assertEqual(number, types.get(name), f'{where} gives the frame type {name} {number:#04x}: '
                                                          'components/chip_link/chip_protocol.h is where it is written')
        doc = (ROOT / 'docs/SECOND_CHIP.md').read_text()
        self.assertEqual([name for name in types if f'`{name}`' not in doc], [],
                         'docs/SECOND_CHIP.md names every frame type of chip_protocol.h, in its table "The line"')

    def test_the_readers_of_the_numbers(self):
        self.assertEqual(frame_types('enum Type : uint8_t {\n  HELLO = 0x01,  // who\n  // To the chip.\n  END = 0x12,\n};\n'
                                     'enum State : uint8_t { STATE_IDLE = 0 };'), {'HELLO': 0x01, 'END': 0x12})
        known = {'HELLO': 0x01, 'END': 0x12, 'STATUS': 0x90}
        self.assertEqual(tool_types('CHIP_IDS = {(1, 2)}\nHELLO, END = 0x01, 0x13\nSTATUS = 0x90\nOTHER = 3\n', known),
                         {'HELLO': 0x01, 'END': 0x13, 'STATUS': 0x90})
        self.assertEqual(model_types('export const HELLO = 0x01, END = 0x12;\nconst size = 0xff;\n', known),
                         {'HELLO': 0x01, 'END': 0x12})

if __name__ == '__main__':
    unittest.main()
