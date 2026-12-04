"""A board's ESPHome floor (docs/ADDING_A_BOARD.md, "A board's own ESPHome"): the oldest ESPHome that builds it is one
rule, profiles.esphome_floor, the newest `esphome: min_version` of the board's files and the core's. New screen reads it
from boards.json (firmware.offered), tools/check.sh (board_needs) and the host render (tools/render/host.py) skip a
board's build on an older ESPHome by it, and none of them works it out again."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(1, str(ROOT / 'tools/render'))
import host  # noqa: E402
import profiles  # noqa: E402

SHAPES = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())
MIN_VERSION = re.compile(r'(?m)^  min_version: (\d+)\.(\d+)\.(\d+)')


def stated(path):
    return [tuple(map(int, found)) for found in MIN_VERSION.findall(Path(path).read_text())]


class TheFloor(unittest.TestCase):
    def test_it_is_the_newest_min_version_of_the_boards_files_and_the_cores(self):
        core = max(stated(profiles.CORE))
        for board, path in profiles.BOARDS.items():
            with self.subTest(board=board):
                newest = max([core, *(found for item in profiles.chain(path) for found in stated(item))])
                self.assertEqual(profiles.esphome_floor(board), '.'.join(map(str, newest)))
        # A board file of its own floor (the CYD's, for its flash), one without (the Guition 4848S040: the core's), a
        # board of paper that states it in its board file (the Sticky) and one that states it in its hardware file (the
        # E1001).
        self.assertEqual(profiles.esphome_floor('cyd'), '2026.9.0')
        self.assertEqual(profiles.esphome_floor('guition'), '.'.join(map(str, core)))
        self.assertEqual(profiles.esphome_floor('reterminalsticky'), '2026.11.0')
        self.assertEqual(profiles.esphome_floor('reterminale1001'), '2026.11.0')
        self.assertNotIn('min_version', profiles.BOARDS['reterminale1001'].read_text())

    def test_a_package_of_the_board_counts_as_its_board_file_does(self):
        # A feature or hardware file that asks for a newer ESPHome raises the floor of every board that includes it,
        # and a board file that states an older one than the core's does not lower it.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            file = profiles.CATALOG['guition']['file']
            (tree / 'packages/boards').mkdir(parents=True)
            (tree / 'packages/features').mkdir()
            (tree / 'packages/core.yaml').write_text('esphome:\n  min_version: 2026.6.2\n')
            (tree / 'packages/features/newer.yaml').write_text('esphome:\n  min_version: 2026.10.1\n')
            (tree / 'packages/boards' / file).write_text(
                'packages:\n  newer: !include ../features/newer.yaml\nesphome:\n  min_version: 2026.1.0\n')
            self.assertEqual(profiles.esphome_floor('guition', tree), '2026.10.1')
            self.assertEqual(host.esphome_floor(tree, file), (2026, 10, 1))

    def test_every_reader_takes_it(self):
        for board in profiles.BOARDS:
            with self.subTest(board=board):
                self.assertEqual(SHAPES[board]['esphome'], profiles.esphome_floor(board), 'boards.json is generated from it')
                self.assertEqual(host.esphome_floor(profiles.ROOT, profiles.CATALOG[board]['file']),
                                 tuple(map(int, profiles.esphome_floor(board).split('.'))))
        check = (ROOT / 'tools/check.sh').read_text()
        needs = re.search(r'(?ms)^board_needs\(\) \{.*?^\}', check)[0]
        self.assertIn('profiles.esphome_floor(', needs, 'tools/check.sh reads the same floor')
        self.assertNotIn('min_version: ', needs, 'and reads no min_version line of its own')
        for path in ('tools/generate_board_shapes.py', 'tools/render/host.py'):
            self.assertNotRegex((ROOT / path).read_text(), r"min_version: \(", f'{path} reads no min_version of its own')


if __name__ == '__main__':
    unittest.main()
