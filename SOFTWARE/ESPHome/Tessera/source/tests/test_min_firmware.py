"""The first firmware of a feature or a setting (core.py, every `<NAME>_MIN_FIRMWARE`): what the add-on waits for
before it sends a feature, and what the skill and the docs print ("Firmware X or newer"). Each one is a firmware this
app has shipped: never above FIRMWARE_VERSION, the shared firmware of this release (docs/SETTINGS.md, "The add-on")."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import core  # noqa: E402


def version(value):
    """(0, 2, 100) from '0.2.100' or from the tuple itself."""
    return tuple(int(part) for part in value.split('.')) if isinstance(value, str) else tuple(value)


class FirstFirmware(unittest.TestCase):
    def test_every_one_is_a_firmware_this_app_has_shipped(self):
        written = set(re.findall(r'(?m)^([A-Z][A-Z0-9_]*_MIN_FIRMWARE) = ', (ROOT / 'screen_manager/app/core.py').read_text()))
        found = {name: getattr(core, name) for name in dir(core) if name.endswith('_MIN_FIRMWARE')}
        self.assertEqual(set(found), written, 'every one is a constant of core.py itself')
        self.assertIn('HOME_BUTTON_MIN_FIRMWARE', found)
        shipped = version(core.FIRMWARE_VERSION)
        for name, value in sorted(found.items()):
            with self.subTest(name=name):
                first = version(value)
                self.assertEqual(len(first), 3, 'major, minor and patch')
                self.assertGreater(first, (0, 0, 0))
                self.assertLessEqual(first, shipped, f'{name} is a firmware after FIRMWARE_VERSION {core.FIRMWARE_VERSION}')


if __name__ == '__main__':
    unittest.main()
