"""Tiers and modules (docs/MODULES.md).

A screen's tier follows from its flash (components/smart_display/modules.py): lite below 8 MB, full above. A module
lives in components/smart_display/module_<name>.h, and the shared code reaches it only inside `#ifdef` of its define, so
a lite screen compiles none of it. These tests keep it that way: every module has its code and its define, nothing
outside a module's guard names it, every 4 MB board is lite, and boards.json says what the firmware works out.
"""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import profiles  # noqa: E402

BOARDS = [b for b in profiles.NAMES if '/' not in b]
COMPONENT = ROOT / 'components/smart_display'
spec = importlib.util.spec_from_file_location('smart_display_modules', COMPONENT / 'modules.py')
modules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modules)


def unguarded(text, define, needle):
    """Lines of `text` that name `needle` outside an `#ifdef define` ... `#endif`."""
    depth, guarded, found = 0, [], []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith('#if'):
            depth += 1
            guarded.append(stripped in (f'#ifdef {define}', f'#if defined({define})'))
        elif stripped.startswith('#endif'):
            depth -= 1
            guarded.pop()
        elif needle in line and not any(guarded):
            found.append(number)
    return found


def said_features(text):
    """Every feature a screen says in its hello (`features.add("<name>")`), with the defines it is said inside: the
    `#ifdef X` or `#if defined(X)` around it, and not in their `#else`."""
    found, guards = [], []   # guards: the defines each open #if says, emptied in its #else
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('#if'):
            # What holds inside it for certain: every define of `#ifdef X` or `#if defined(X) && ...`; nothing of a
            # negation or of an `||`.
            sure = not stripped.startswith('#ifndef') and '!' not in stripped and '||' not in stripped
            named = re.findall(r'^#ifdef\s+(\w+)', stripped) + re.findall(r'\bdefined\s*\(\s*(\w+)\s*\)', stripped)
            guards.append(set(named) if sure else set())
        elif stripped.startswith(('#else', '#elif')):
            guards[-1] = set()
        elif stripped.startswith('#endif'):
            guards.pop()
        for name in re.findall(r'\bfeatures\.add\("(\w+)"\)', line):
            found.append((name, set().union(*guards) if guards else set()))
    return found


class ModuleTests(unittest.TestCase):
    def test_every_module_has_its_code_and_a_known_tier(self):
        for name, module in modules.MODULES.items():
            self.assertIn(module['min_tier'], modules.TIERS, name)
            self.assertTrue((COMPONENT / f'module_{name}.h').exists(), f'module_{name}.h is missing')
            self.assertRegex(module['define'], r'^SD_MOD_[A-Z_]+$')
            self.assertIs(type(module['preview']), bool, f'{name}: say whether the editor\'s firmware preview is built with it')
            self.assertIs(type(module['hello']), tuple, f'{name}: say the features its screens say in their hello, () for none')
            for feature in module['hello']:
                self.assertRegex(feature, r'^[a-z][a-z0-9_]*$', name)

    def test_the_reader_of_the_hello_knows_its_guards(self):
        said = said_features('\n'.join([
            'features.add("plugins");',
            '#ifdef SD_MOD_SECTIONS', 'features.add("sections");', '#else', 'features.add("flat");', '#endif',
            '#if defined(USE_SPEAKER) && defined(SCREEN_PICTURES)', '  #ifdef SD_MOD_CALL',
            '  if (on) features.add("call");', '  #endif', '#endif',
            '#if defined(SD_MOD_TODO) || defined(SD_MOD_CALL)', 'features.add("either");', '#endif',
            '#ifndef SD_MOD_DOCK', 'features.add("lite");', '#endif']))
        self.assertEqual(said, [('plugins', set()), ('sections', {'SD_MOD_SECTIONS'}), ('flat', set()),
                                ('call', {'USE_SPEAKER', 'SCREEN_PICTURES', 'SD_MOD_CALL'}), ('either', set()),
                                ('lite', set())])

    def test_a_module_says_its_hello_features_inside_its_define_alone(self):
        # The add-on sends what only a module draws to a screen whose hello says its feature (docs/MODULES.md, "Adding a
        # module"). Said outside the define, a lite screen would say it and get what it cannot draw; said under another
        # module's define, or not in the table, the add-on's check and the table part ways.
        said = said_features((ROOT / 'packages/core.yaml').read_text())
        owners = {}
        for name, module in modules.MODULES.items():
            for feature in module['hello']:
                self.assertNotIn(feature, owners, f'{feature} is the hello feature of {owners.get(feature)} and {name}')
                owners[feature] = name
                places = [guards for said_name, guards in said if said_name == feature]
                self.assertTrue(places, f'packages/core.yaml says no {feature} in the hello: modules.py says the screens '
                                        f'of {name} do (features.add("{feature}") inside #ifdef {module["define"]})')
                for guards in places:
                    self.assertIn(module['define'], guards, f'packages/core.yaml says {feature} outside #ifdef '
                                                            f'{module["define"]}: a lite screen would say it')
        defines = {module['define']: name for name, module in modules.MODULES.items()}
        for feature, guards in said:
            for define in guards & set(defines):
                self.assertIn(feature, modules.MODULES[defines[define]]['hello'],
                              f'packages/core.yaml says {feature} inside #ifdef {define}: name it in the hello column of '
                              f'{defines[define]} in modules.py')

    def test_no_module_is_reached_outside_its_guard(self):
        # The code of the core, the board files and the packages: a module's namespace or header named anywhere
        # without its #ifdef would put it into a lite screen's build (or break it).
        sources = [p for p in COMPONENT.glob('*.[hc]*') if p.suffix in ('.h', '.cpp')]
        sources += list((ROOT / 'packages').rglob('*.yaml'))
        for name, module in modules.MODULES.items():
            for path in sources:
                text = path.read_text()
                for needle in (f'{name}::', f'module_{name}.h'):
                    lines = unguarded(text, module['define'], needle)
                    self.assertEqual(lines, [], f'{path.relative_to(ROOT)} names {needle} outside #ifdef {module["define"]}')

    def test_every_4mb_board_is_lite_and_the_rest_full(self):
        for board in BOARDS:
            expected = 'lite' if profiles.wide_slots(board) or profiles.flash_mb(board) < 8 else 'full'
            self.assertEqual(profiles.tier(board), expected, board)
        self.assertEqual(profiles.tier('cyd'), 'lite')
        self.assertEqual(profiles.modules('cyd'), [])

    def test_boards_json_says_what_the_firmware_works_out(self):
        shapes = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())
        for board in BOARDS:
            self.assertEqual(shapes[board]['tier'], profiles.tier(board), board)
            self.assertEqual(shapes[board]['modules'], profiles.modules(board), board)

    def test_the_component_sets_the_defines_from_the_flash(self):
        init = (COMPONENT / '__init__.py').read_text()
        self.assertIn('modules.tier_for_flash(_flash_mb(config))', init)
        self.assertIn('cg.add_define(modules.MODULES[name]["define"])', init)
        self.assertEqual(modules.tier_for_flash(4), 'lite')
        self.assertEqual(modules.tier_for_flash(8), 'full')
        self.assertEqual(modules.tier_for_flash(None), 'full')


class Preview(unittest.TestCase):
    """The editor's firmware preview is built with the modules the table says, by the table (web/wasm/build.py)."""

    def test_the_preview_build_names_no_module_by_hand(self):
        root = COMPONENT.parents[1]
        for script in ('web/wasm/build.py', 'web/wasm/toolchain.py', 'web/wasm/generate_renderer_manifest.py'):
            text = (root / script).read_text()
            self.assertNotRegex(text, r"SD_MOD_[A-Z]", f'{script} names a module: it reads modules.py\'s preview column')
            self.assertNotRegex(text, r'module_[a-z_]+\.cpp"', f'{script} names a module\'s source file by hand')
            self.assertIn('preview_modules()', text)

    def test_every_source_file_of_a_module_is_one_of_its_units(self):
        # The preview compiles a module by its units (modules.units_of): a module of two files (the vacuum card and its
        # larger tile) that named only one drew a headline in the preview where a screen draws its tile.
        named = {unit for name in modules.MODULES for unit in modules.units_of(name)}
        for path in COMPONENT.glob('module_*.cpp'):
            self.assertIn(path.stem.removeprefix('module_'), named, f'{path.name} belongs to no module\'s units')
        for name in modules.MODULES:
            for unit in modules.units_of(name):
                self.assertTrue((COMPONENT / f'module_{unit}.cpp').is_file() or unit == name, f'{name}: module_{unit}.cpp')

    def test_what_the_app_says_the_preview_draws_it_is_built_with(self):
        # The add-on tells the editor that its preview draws sections (server.py, the preview's pages carry them).
        self.assertIn('sections', modules.preview_modules())
        # And that it draws a vacuum's larger tile and its card (server.py firmware_preview, vacuum_card_drawn).
        self.assertIn('vacuum_card', modules.preview_modules())
        self.assertEqual(modules.preview_modules(), [name for name, module in modules.MODULES.items() if module['preview']])


if __name__ == '__main__':
    unittest.main()
