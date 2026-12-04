"""Where a glass that is lit and a glass of ink part (docs/GLASS_KINDS.md): in one layer, and nowhere else.

The firmware is one set of pages, cards and controls for every glass. What differs between a lit glass and a glass of
ink differs in a few named files:

  glass_kind.h           the one fact (the panel's inks) and what follows from it, each under its own name
  theme.h                the tones: a role as a colour or as an ink
  theme_parts.h          the parts a card is made of, and the one fork between the two stylesheets
  theme_lit.h            every part on a glass that is lit
  theme_ink.h            every part on a glass of ink
  still_glass_lvgl.h     the form LVGL's own widgets take on a glass where nothing moves
  screen_motion.h        the one place that asks whether the glass is still

Everything else asks for a part (theme::state_disc, theme::mark, theme::gone) or a consequence (screen_motion::still,
theme::shades) and never which glass it is on. These tests hold that: a new card cannot quietly write "if paper", and
the two stylesheets cannot drift apart. tests/test_theme_parts.cpp holds what each part is on each glass,
tests/test_glass_kind.cpp the fact and its consequences, tests/test_glass_lit.cpp that a lit build carries no ink.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPONENT = ROOT / 'components' / 'smart_display'
PACKAGES = ROOT / 'packages'

# The layer: the only files that may know which glass this is.
LAYER = {'glass_kind.h', 'theme.h', 'theme_parts.h', 'theme_lit.h', 'theme_ink.h', 'still_glass_lvgl.h'}
# Asking outright which glass this is, in any spelling.
ASKS_THE_GLASS = re.compile(r'\b(?:theme::inked\s*\(|glass_kind::ink\s*\(|glass_kind::inks\s*\(|theme::paper\b|paper::\w+\s*\(|'
                            r'on_ink::|on_lit::|theme::PAPER_RIM\b|theme::Ink::|theme::ink_value\s*\(|theme::set_paper\b)')
# The consequences, and who may ask each. The binder (packages/core.yaml) hands them to the parts that depend on them;
# hw.cpp hands still to the capability record, whose motion follows from it (hw.h).
CONSEQUENCES = {
    'glass_kind::still': {'screen_motion.h', 'still_glass_lvgl.h', 'hw.cpp'},
    'glass_kind::keeps': {'core.yaml'},
    'glass_kind::lit': {'core.yaml'},
}
# theme::shades() is for leaving something out, or putting it elsewhere, where the glass shows no shade. It is no way
# to choose a colour or a ground: those come from a part. Each asker and what it leaves out or moves.
SHADES = {
    'climate_card_lvgl.h': 'a humidity ring at half strength round the number',
    'runtime_tiles.h': 'a favourite as a card on its picture',
    'tile_picture_lvgl.h': 'a picture under a tile\'s words',
    'saver_lvgl.h': 'the screensaver\'s words on the picture itself (they stand on a band)',
    'weather_chart.h': 'the two tones of a weather icon, a grey cloud before a sun (each condition has its own glyph)',
    'media_card_lvgl.h': 'the soft edges of a rolling line (it does not roll on ink anyway)',
    'tile_widgets_lvgl.h': 'a graph\'s soft edges: its fill fading down, its ends fading out',
}
# screen_motion::still() is for what draws again by itself (docs/GLASS_KINDS.md, "What moves"). Each asker and what
# stands still there, so a new one is a decision someone made.
MOVES = {
    'runtime_tiles.h': 'what counts each second (a time left, a picture\'s pace, the second hand, a start\'s wait, the '
                       'network told again), a name and a second line that roll, the swipe\'s glow, and a clock '
                       'face\'s minute hand where the app does not say (it asks for a drawing every minute)',
    'module_dock.h': 'the strip\'s glide to its next view when a key at an end of the dots is pressed',
    'module_doorbell.cpp': 'the bars that run while someone talks at the door',
    'energy_view.cpp': 'the dots that travel along a flow of power',
    'module_clock_faces.cpp': 'a face\'s seconds hand, and the slow drift of a face',
    'travel_stripe_lvgl.h': 'the stripe that glides along a cover while it travels',
    'media_card_lvgl.h': 'a title that rolls',
    'clock_tile_lvgl.h': 'a clock tile\'s seconds hand',
    'picture_rounds_lvgl.h': 'the screensaver\'s photos that drift',
    'tile_controls_lvgl.h': 'the spinner, which says busy by turning',
    'tile_widgets_lvgl.h': 'the fade of a press as the finger lifts',
}
# A few ask it for a form: a control whose lit form works by moving (a finger drags through a gradient and watches it
# follow) takes another where a change is a print. Each and what it takes instead.
FORMS = {
    'light_controls.h': 'named keys for a colour and a white shade in place of the two sliders a finger drags',
    'light_card_lvgl.h': 'no icon on the foot of a level, where its minus key stands',
}
# lv_anim_start is screen_motion::start()'s to call, which on a still glass stands an animation at its end. What starts
# LVGL's own animation all the same, and why.
ANIMATES = {
    'screen_motion.h': 'the animation itself, on a glass that moves',
    'settings_screen.h': 'the hold that opens Settings: it keeps time for a finger held long enough, which is no motion',
}


def code(path):
    """A file's code without its comments: a comment may name anything."""
    text = path.read_text()
    if path.suffix == '.yaml':
        return '\n'.join(re.sub(r'(?<!:)//.*', '', re.sub(r'^\s*#.*', '', line)) for line in text.splitlines())
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    return '\n'.join(re.sub(r'(?<!:)//.*', '', line) for line in text.splitlines())


def sources():
    yield from sorted(COMPONENT.glob('*.h'))
    yield from sorted(COMPONENT.glob('*.cpp'))
    yield from sorted(PACKAGES.rglob('*.yaml'))


class OneLayer(unittest.TestCase):
    def test_nothing_outside_the_layer_asks_which_glass_it_is_on(self):
        for path in sources():
            # hw.cpp reads the inks for the hello to the app, which is how the app and the editor learn the kind.
            if path.name in LAYER or path.name == 'hw.cpp':
                continue
            for number, line in enumerate(code(path).splitlines(), 1):
                found = ASKS_THE_GLASS.search(line)
                self.assertIsNone(found, f'{path.relative_to(ROOT)}:{number}: `{found and found.group(0)}` asks which glass this is. '
                                         'Ask theme_parts.h for the part instead (a new part goes into both stylesheets), '
                                         'or screen_motion::still() for what moves: docs/GLASS_KINDS.md')
        hw = code(COMPONENT / 'hw.cpp')
        self.assertEqual(len(ASKS_THE_GLASS.findall(hw)), 1, 'hw.cpp reads glass_kind::inks() once, for the hello')

    def test_each_consequence_is_asked_where_it_belongs(self):
        for name, allowed in CONSEQUENCES.items():
            for path in sources():
                if path.name == 'glass_kind.h' or name not in code(path):
                    continue
                self.assertIn(path.name, allowed, f'{path.relative_to(ROOT)} asks {name}(): {sorted(allowed)} do, and hand it on '
                                                  '(screen_motion::still(), the binder\'s hooks): docs/GLASS_KINDS.md')

    def test_shades_is_asked_by_the_few_that_leave_something_out(self):
        askers = {path.name for path in sources() if path.name not in LAYER and 'theme::shades()' in code(path)}
        self.assertEqual(askers, set(SHADES), 'theme::shades() is for leaving a part out where the glass shows no shade, never for '
                                              'a colour or a ground (those are parts of theme_parts.h). A new asker is named in '
                                              'SHADES with what it leaves out.')

    def test_still_is_asked_for_what_moves_and_by_the_few_that_take_a_form(self):
        self.assertFalse(set(MOVES) & set(FORMS), 'an asker either stops what moves or takes a form')
        askers = {path.name for path in sources() if path.name != 'screen_motion.h' and 'screen_motion::still()' in code(path)}
        self.assertEqual(askers, set(MOVES) | set(FORMS), 'screen_motion::still() is for what draws again by itself (MOVES), and for '
                                                          'the few controls that take a form of their own where a change is a '
                                                          'print (FORMS). A new asker is named in one of them, with what it does: '
                                                          'docs/GLASS_KINDS.md, "What moves"')

    def test_an_animation_starts_through_screen_motion(self):
        starts = re.compile(r'\blv_anim_start\s*\(')
        found = {}
        for path in sources():
            for number, line in enumerate(code(path).splitlines(), 1):
                if starts.search(line):
                    found.setdefault(path.name, []).append(number)
        self.assertEqual(set(found), set(ANIMATES), 'an animation starts through screen_motion::start(), which stands it at its end '
                                                    'on a still glass; LVGL\'s own call is for what ANIMATES names: '
                                                    f'docs/GLASS_KINDS.md, "What moves" ({found})')
        self.assertEqual(len(found['screen_motion.h']), 1, 'screen_motion::start() calls LVGL once, on a glass that moves')

    def test_the_binder_hands_the_kind_on_and_names_no_paper(self):
        core = code(PACKAGES / 'core.yaml')
        self.assertIn('glass.keeps = []() { return glass_kind::keeps(); };', core)
        self.assertIn('settings_screen::lit = glass_kind::lit();', core)
        self.assertNotIn('set_paper', core, 'the theme reads the kind of glass itself (theme::inked)')
        self.assertIn('glass_moment::finger(true', core)
        self.assertIn('glass_moment::finger(false', core)
        self.assertFalse((COMPONENT / 'paper_screen.h').exists(), 'glass_kind.h is the one way to the paper glass')

    def test_what_takes_the_whole_glass_says_so(self):
        """Another page, a card that opens and a card that goes each take the whole glass from what stood there. They
        say so (glass_moment::whole), without knowing who listens: on a glass of ink the printer makes that print a
        whole one, because a page printed as a part still shows the page before it on a large panel (docs/PAPER.md,
        "Printing"). What else takes the glass under a finger needs no call: the printer sees it by itself
        (paper_print.h, view_area; tests/test_paper_print.cpp)."""
        def body(name, opening):
            text = (COMPONENT / name).read_text()
            start = text.index(opening)
            return text[start:text.index('\ninline ', start + len(opening))]
        turn = body('runtime_tiles.h', 'inline void show_page(int &page')
        self.assertRegex(turn, r'if\(applied_page>=0 && page!=applied_page\)glass_moment::whole\(',
                         'a turn of the page, whoever turned it, before the page is placed')
        self.assertLess(turn.index('glass_moment::whole('), turn.index('apply_page(page)'),
                        'also on the way that places a page without a kept set of cards')
        opens = body('detail_show_lvgl.h', 'inline void show_detail(unsigned index){')
        block = opens[opens.index('if(!detail_root||lv_obj_has_flag(detail_root,LV_OBJ_FLAG_HIDDEN)||detail_index!=index){'):]
        self.assertIn('glass_moment::whole(', block[:block.index('detail_index=index;')],
                      'a card that opens, and not one that is built again while it is open')
        self.assertRegex(body('detail_lvgl.h', 'inline void hide_detail(){'),
                         r'if\(detail_root&&!lv_obj_has_flag\(detail_root,LV_OBJ_FLAG_HIDDEN\)\)glass_moment::whole\(',
                         'a card that goes, only when one stands')


class TwoStylesheets(unittest.TestCase):
    def setUp(self):
        self.parts = (COMPONENT / 'theme_parts.h').read_text()
        self.lit = (COMPONENT / 'theme_lit.h').read_text()
        self.ink = (COMPONENT / 'theme_ink.h').read_text()

    def test_every_part_is_in_both_stylesheets(self):
        forked = set(re.findall(r'THEME_ON_GLASS\((\w+)\(', self.parts))
        self.assertGreater(len(forked), 40, 'the parts of theme_parts.h')
        for name in sorted(forked):
            for sheet, text in (('theme_lit.h', self.lit), ('theme_ink.h', self.ink)):
                self.assertRegex(text, rf'(?m)^(?:inline|constexpr) [\w:]+ {name}\(', f'{sheet} has no `{name}`: a part is in both stylesheets')

    def test_the_doc_lists_every_part(self):
        # docs/GLASS_KINDS.md, "Tones, then parts", has a row for each part, with what it is on each glass: the one place
        # a card's author reads what there is to ask for.
        doc = (ROOT / 'docs' / 'GLASS_KINDS.md').read_text()
        table = doc.split('| A card wants | It asks |', 1)[1].split('\n\n', 1)[0]
        listed = []
        for row in table.splitlines()[2:]:
            cells = row.split(' | ')
            self.assertEqual(len(cells), 4, f'GLASS_KINDS.md: a row of the parts has four cells: {row}')
            listed += sorted(set(re.findall(r'`(\w+)\(', cells[1])))  # a part's overloads share its row
        forked = set(re.findall(r'THEME_ON_GLASS\((\w+)\(', self.parts))
        self.assertEqual(len(listed), len(set(listed)), 'GLASS_KINDS.md lists each part once')
        self.assertEqual(sorted(set(listed) - forked), [], 'GLASS_KINDS.md lists a part theme_parts.h does not have')
        self.assertEqual(sorted(forked - set(listed)), [], 'a part of theme_parts.h has no row in docs/GLASS_KINDS.md, '
                                                           '"Tones, then parts": add it with what it is on each glass')

    def test_a_stylesheet_has_no_part_the_vocabulary_lacks(self):
        forked = set(re.findall(r'THEME_ON_GLASS\((\w+)\(', self.parts))
        # What a stylesheet keeps for itself: the tones it builds its parts from.
        own = {'theme_lit.h': {'tone', 'calendar_past'}, 'theme_ink.h': {'paper', 'ink', 'under'}}
        for sheet, text in (('theme_lit.h', self.lit), ('theme_ink.h', self.ink)):
            for name in set(re.findall(r'(?m)^(?:inline|constexpr) [\w:]+ (\w+)\(', text)) - own[sheet]:
                self.assertIn(name, forked, f'{sheet}: `{name}` is no part of theme_parts.h, so no card can ask for it')

    def test_the_fork_is_one_macro_and_a_lit_build_has_one_arm(self):
        self.assertIn('#define THEME_ON_GLASS(part) (inked() ? on_ink::part : on_lit::part)', self.parts)
        self.assertIn('#define THEME_ON_GLASS(part) (on_lit::part)', self.parts)
        self.assertRegex(self.parts, r'#ifdef GLASS_MAY_BE_INK\n#include "theme_ink\.h"', 'the ink stylesheet only where the build may be ink')
        # ESPHome includes every header of a component by itself too. Read alone the three part files are empty: each
        # is fenced by a word only its reader says, and none uses `#pragma once`, which would make a first, empty
        # reading the last.
        self.assertIn('#if defined(THEME_READS_ITS_PARTS) && !defined(THEME_PARTS_READ)', self.parts)
        self.assertIn('#if defined(THEME_READS_A_STYLESHEET) && !defined(THEME_LIT_STYLESHEET)', self.lit)
        self.assertIn('#if defined(THEME_READS_A_STYLESHEET) && defined(GLASS_MAY_BE_INK) && !defined(THEME_INK_STYLESHEET)', self.ink)
        for name, text in (('theme_parts.h', self.parts), ('theme_lit.h', self.lit), ('theme_ink.h', self.ink)):
            self.assertNotIn('#pragma once', text, f'{name} is read where the theme reads it, and is empty anywhere else')
        # Nothing in the vocabulary decides by itself: every line that names a stylesheet goes through the fork.
        for number, line in enumerate(code(COMPONENT / 'theme_parts.h').splitlines(), 1):
            if 'on_ink::' in line or 'on_lit::' in line:
                self.assertIn('#define THEME_ON_GLASS', line, f'theme_parts.h:{number}: a part names its stylesheet through THEME_ON_GLASS')
        self.assertNotIn('inked()', code(COMPONENT / 'theme_lit.h'), 'the lit stylesheet does not ask: it is the lit one')
        self.assertNotIn('inked()', code(COMPONENT / 'theme_ink.h'), 'the ink stylesheet does not ask: it is the ink one')

    def test_the_still_pass_is_only_in_a_build_that_may_be_ink(self):
        still = (COMPONENT / 'still_glass_lvgl.h').read_text()
        self.assertRegex(still, r'#include "glass_kind\.h"\n\n#ifdef GLASS_MAY_BE_INK')
        self.assertIn('inline void watch() {}', still, 'an empty call on a build that is never ink')


if __name__ == '__main__':
    unittest.main()
