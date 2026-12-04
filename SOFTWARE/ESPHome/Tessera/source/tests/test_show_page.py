"""Open a page from Home Assistant (app 0.2.102, firmware 0.2.87): `esphome.<screen>_show_page` puts one page of
tiles in front the way a Go to page tile does, on every board the same way, and the skill and the guide say so."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import profiles  # noqa: E402
sys.path.insert(0, str(ROOT / 'screen_manager/app'))
import claude_skill  # noqa: E402
from core import FIRMWARE_VERSION, SHOW_PAGE_MIN_FIRMWARE, event_page_ids, layout_snapshot  # noqa: E402
import page_layout  # noqa: E402

PROFILES = ('checkout/cyd.yaml', 'checkout/guition.yaml', 'packages/cyd.yaml', 'packages/guition.yaml')


def action(text, name):
    """One API action of a profile, up to the next one."""
    found = re.search(rf'^    - action: {name}\n(.*?)(?=^    - action: |^    #|^[a-z_]+:)', text, re.M | re.S)
    return found[1] if found else ''


class ShowPage(unittest.TestCase):
    def setUp(self):
        self.profiles = {name: profiles.text(name) for name in PROFILES}

    def test_the_firmware_that_carries_the_action_is_this_release_or_older(self):
        version = lambda text: tuple(int(part) for part in text.split('.'))
        self.assertLessEqual(version(SHOW_PAGE_MIN_FIRMWARE), version(FIRMWARE_VERSION))

    def test_every_board_opens_a_page_the_way_a_touch_on_a_go_to_page_tile_does(self):
        for name, text in self.profiles.items():
            block = action(text, 'show_page')
            self.assertTrue(block, f'{name}: no show_page action')
            # Text, so that it takes a page's id as well as a number: Home Assistant hands `page: 4` over as "4".
            self.assertIn('page: string', block, name)
            self.assertIn('page_protocol::ask(page)', block, name)
            # Neither an id nor a number: nothing happens, and the screen stays as it was.
            self.assertLess(block.index('if (!ask.asked)'), block.index('screen_standby::the().use(millis());'), name)
            # Opened for someone to look at: Back to page 1 counts from now, and a dimmed screen lights up, first: a
            # layout that came while it stood dark is prepared only once it is lit, and the page waits for that.
            self.assertLess(block.index('screen_standby::the().wake(millis());'), block.index('runtime_tiles::navigation_ready()'), name)
            self.assertIn('runtime_tiles::wanted_page = ask;', block, name)
            self.assertIn('id(open_page).execute(runtime_tiles::asked_page(ask));', block, name)
            opened = re.search(r'^  - id: open_page\n(.*?)(?=^  - id: )', text, re.M | re.S)
            self.assertTrue(opened, name)
            opened = opened[1]
            self.assertIn('screen_standby::the().use(millis());', block, name)
            # The settings page and every card close, as go_home does; the page is drawn the way a swipe draws it.
            self.assertIn('settings_screen::close();', opened, name)
            # An id whose page is gone opens nothing, before anything closes: never another page.
            self.assertLess(opened.index('if (page < 1)'), opened.index('settings_screen::close();'), name)
            self.assertIn('runtime_tiles::go_to_page(std::clamp((int) page, 1, pages) - 1, false);', opened, name)
            # 1 is the first page, and a number past the last page lands on the last page, never outside.
            self.assertIn('std::clamp((int) page, 1, pages) - 1', opened, name)
            self.assertIn('runtime_tiles::page_count()', opened, name)
            # A page that waited opens once the pages are ready, from the 1 s interval.
            self.assertIn('runtime_tiles::wanted_page.asked && runtime_tiles::navigation_ready()', text, name)

    def test_the_skill_and_the_guide_explain_it(self):
        text = claude_skill.text()
        self.assertIn('## Open a page on a screen', text)
        section = text.split('## Open a page on a screen', 1)[1].split('\n## ', 1)[0]
        for needle in ('esphome.<device_name>_show_page', f'firmware {SHOW_PAGE_MIN_FIRMWARE} or newer', 'page: 4',
                       '1 for the first page', 'switch.<screen>_back_to_page_1',
                       # The id is the way to name a page: it stays with the page, a number is only its place.
                       '**Use the page\'s id, always**', "**The page's id (preferred)**", 'page: "3f9a0c1d2e4b5a67"',
                       '`page_list`', 'it never opens another page instead'):
            self.assertIn(needle, section)
        self.assertIn('open a page', claude_skill.DESCRIPTION)
        # claude.ai takes at most 200 characters, and the boards are the catalog's.
        self.assertLessEqual(len(claude_skill.DESCRIPTION), 200)
        # A line of boards is named once: reTerminal for the D1001 and the Sticky (claude_skill._lines).
        self.assertIn('CYD, Guition, Waveshare, Hosyond, Sunton, M5Stack Tab5, reTerminal, CrowPanel, SenseCAP, Freenove and WT32', claude_skill.DESCRIPTION)
        self.assertEqual(claude_skill._lines(['CYD', 'reTerminal D1001', 'M5Stack Tab5', 'reTerminal Sticky']),
                         ['CYD', 'reTerminal', 'M5Stack Tab5'])
        guide = (ROOT / 'README_EXTENDED.md').read_text(encoding='utf-8')
        self.assertIn('## Open a page from an automation', guide)
        self.assertIn(f'esphome.<screen>_show_page`** (firmware {SHOW_PAGE_MIN_FIRMWARE}+)', guide)


class PageIds(unittest.TestCase):
    """A page is named by its id from outside the layout (docs/PAGES.md, "A page's id"): the sensor lists every page's
    id, and an event that names a page by its id reaches that page wherever it stands now."""
    IDS = ['1111111111111111', '2222222222222222', 'abcdef0123456789']

    def test_the_sensor_lists_every_page_with_its_id_title_and_number(self):
        layout = {'title': 'Hall', 'tiles': []}
        snapshot = layout_snapshot({'name': 'Hall', 'node': 'hall'}, layout, None, [(self.IDS[0], ''), (self.IDS[2], 'Coming home')])
        self.assertEqual(snapshot['page_list'], [{'number': 1, 'id': self.IDS[0], 'title': ''},
                                                 {'number': 2, 'id': self.IDS[2], 'title': 'Coming home'}])
        # A layout from before pages has no ids to list, and says what it always did.
        self.assertNotIn('page_list', layout_snapshot({'name': 'Hall', 'node': 'hall'}, layout))

    def test_a_stored_document_gives_its_pages_in_order(self):
        page = lambda page_id, title: {'id': page_id, 'topbar': {'title': title}}
        record = {'format': page_layout.FORMAT, 'layout': {'pages': [page(self.IDS[0], {'source': 'screen'}),
                                                                        page(self.IDS[1], {'source': 'text', 'text': 'Coming home'})]}}
        self.assertEqual(page_layout.page_list(record), [(self.IDS[0], ''), (self.IDS[1], 'Coming home')])
        self.assertEqual(page_layout.page_list({'format': 'legacy', 'tiles': []}), [])
        self.assertEqual(page_layout.page_list(None), [])

    def test_an_event_names_a_page_by_its_id_wherever_the_page_stands(self):
        data = {'entity': 'light.hall', 'page': 'abcdef0123456789', 'from_page': ' 2222222222222222 '}
        self.assertEqual(event_page_ids(data, self.IDS), {'entity': 'light.hall', 'page': 3, 'from_page': 2})
        # The first page goes: the same ids, the pages one place earlier.
        self.assertEqual(event_page_ids(data, self.IDS[1:]), {'entity': 'light.hall', 'page': 2, 'from_page': 1})
        # A number stays a number, and an event that names no page stays as it was.
        self.assertEqual(event_page_ids({'page': 2}, self.IDS), {'page': 2})
        self.assertEqual(event_page_ids({'entity': 'light.hall'}, self.IDS), {'entity': 'light.hall'})
        # An id that is no page of the screen is refused, never taken for another page.
        with self.assertRaises(ValueError):
            event_page_ids({'page': 'ffffffffffffffff'}, self.IDS)
        with self.assertRaises(ValueError):
            event_page_ids({'page': self.IDS[0]}, [])


if __name__ == '__main__':
    unittest.main()


class FromTheLoop(unittest.TestCase):
    """A page is built on the loop's next pass, never at the bottom of the API's call that asked for it: on top of the API
    and the parser a page and its cards came within 40 bytes of the loop task's 16 KB on a Guition 10.1
    (docs/ARCHITECTURE.md, "The loop's stack"). The host render's pages_from_the_loop round proves the order; here, the
    scripts that build a page for an API call start with a delay of 0 ms, and the latest ask wins."""

    def test_the_page_builders_an_api_call_reaches_start_from_the_loop(self):
        import yaml

        class Loader(yaml.SafeLoader):
            pass
        Loader.add_multi_constructor('!', lambda loader, suffix, node: None)
        core = yaml.load((ROOT / 'packages/core.yaml').read_text(), Loader=Loader)
        scripts = {script['id']: script for script in core['script']}
        for name in ('open_page', 'show_tile_page_soon'):
            first = scripts[name]['then'][0]
            self.assertEqual(first, {'delay': '0ms'}, f'{name} starts on the loop\'s next pass (delay: 0ms)')
            self.assertEqual(scripts[name].get('mode'), 'restart', f'{name}: a second ask before the pass replaces the first')
        # The way home waits its pass in screen_standby.h (go_home, due): its script is that call, and the standby's one
        # timer runs it. tests/test_screen_standby.cpp proves nothing is built before the pass.
        self.assertEqual(scripts['go_home']['then'], [{'lambda': 'screen_standby::the().go_home(millis());'}])
        self.assertEqual(scripts['standby_wait'].get('mode'), 'restart')
        self.assertEqual(scripts['standby_wait']['then'][1], {'lambda': 'screen_standby::the().due(millis());'})
        text = (ROOT / 'packages/core.yaml').read_text()
        self.assertIn('runtime_tiles::layout_changed = []() { id(show_tile_page_soon).execute(); };', text,
                      "a layout's commit asks for its page from the loop")

    def test_standby_goes_to_page_1_before_its_screensaver_opens(self):
        """GitHub #457: with Back to page 1 on standby, a go_home one pass behind the screensaver closed its camera or
        media view 0.2 s after it opened. The order is screen_standby.h's (enter, due): the settings page and the cards
        close, page 1 comes, and the screensaver opens last, all of it one pass after the call that asked.
        tests/test_screen_standby.cpp runs it (page_1_comes_before_the_screensaver); here, that the YAML has no way
        home of its own left that could come behind it."""
        text = (ROOT / 'packages/core.yaml').read_text()
        header = (ROOT / 'components/smart_display/screen_standby.h').read_text()
        test = (ROOT / 'tests/test_screen_standby.cpp').read_text()
        self.assertIn('static void page_1_comes_before_the_screensaver()', test)
        self.assertIn('      if (land || go) home();\n      if (land) glass.apply();', header,
                      'one page 1 however many asked, and the standby shows itself after it')
        for gone in ('go_home_now', 'dim_display', 'script.execute: go_home'):
            self.assertNotIn(gone, text, f'{gone}: the way home and the standby are screen_standby.h\'s')
