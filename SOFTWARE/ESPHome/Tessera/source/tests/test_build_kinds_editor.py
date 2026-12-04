"""The kinds and the outcomes of a build, as the editor's types copy them from the build line (docs/BUILDS.md).

build_queue.KINDS names every kind of build and ENDS every way one can end; the editor writes them a second time in
web/src/types.ts: `Build.by` (Manager.builds, the build on its way for each screen) and `LineBuild.by` (the line), and
`LineState`, what a build of the line says it is. A kind or an outcome added on one side and not the other shows in the
editor as nothing at all, so this test reads the TypeScript and holds it to the Python.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import build_queue  # noqa: E402

TYPES = (ROOT / 'web/src/types.ts').read_text()


def union(pattern, what):
    """The string literals of a TypeScript union in types.ts, cut out as it stands."""
    found = re.search(pattern, TYPES, re.S)
    if not found:
        raise AssertionError(f'web/src/types.ts: {what} not found; update tests/test_build_kinds_editor.py to where it went')
    return found.group(1), re.findall(r'"([a-z_]+)"', found.group(1))


class BuildKinds(unittest.TestCase):
    def test_a_line_states_are_the_two_before_an_end_and_every_end(self):
        _, states = union(r'export type LineState = ([^;]+);', 'LineState')
        self.assertEqual(len(states), len(set(states)), 'LineState names a state twice')
        self.assertEqual(set(states), {build_queue.WAITING, build_queue.RUNNING, *build_queue.ENDS},
                         'LineState is not build_queue.WAITING, RUNNING and ENDS')

    def test_a_builds_kind_is_a_kind_of_the_line_without_the_check(self):
        # A YAML check builds nothing and has no record in Manager.builds, so Build.by leaves it out on purpose; the line
        # (LineBuild) has every kind.
        _, kinds = union(r'export type Build = \{[^}]*?\bby: ([^;]+);', 'Build.by')
        self.assertEqual(len(kinds), len(set(kinds)), 'Build.by names a kind twice')
        self.assertEqual(set(kinds), set(build_queue.KINDS) - {'check'}, 'Build.by is not build_queue.KINDS without check')
        line, _ = union(r'export type LineBuild = \{[^}]*?\bby: ([^;]+);', 'LineBuild.by')
        self.assertIn('Build["by"]', line, 'LineBuild.by is no longer Build["by"] and the check')
        self.assertEqual(re.findall(r'"([a-z_]+)"', line.replace('Build["by"]', '')), ['check'],
                         'LineBuild.by is not Build["by"] and "check"')


if __name__ == '__main__':
    unittest.main()
