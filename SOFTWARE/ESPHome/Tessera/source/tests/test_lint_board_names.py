"""A board's first name ("My CYD", its board file's DEVICE_FRIENDLY_NAME) is English in the firmware's YAML on purpose:
New screen gives a screen the person's own name. The translations' lint (tools/i18n.py lint) reads those names from the
board files themselves, so a new board needs no line in LINT_KEEP, and LINT_KEEP repeats none of them."""
import unittest

from tool_modules import tool

i18n = tool('i18n')  # the lint's script, not the app's module of the same name
profiles = tool('profiles')


class BoardNames(unittest.TestCase):
    def test_the_lint_reads_every_boards_first_name_from_its_file(self):
        names = {profiles.substitutions_of(path)['DEVICE_FRIENDLY_NAME'] for path in profiles.BOARDS.values()}
        self.assertEqual(i18n.board_names(), names)
        self.assertIn('My reTerminal Sticky', names)

    def test_lint_keep_repeats_no_board_name(self):
        self.assertFalse({text for text in i18n.LINT_KEEP if text.startswith('My ')})

    def test_the_lint_passes(self):
        self.assertEqual(i18n.lint(), 0)


if __name__ == '__main__':
    unittest.main()
