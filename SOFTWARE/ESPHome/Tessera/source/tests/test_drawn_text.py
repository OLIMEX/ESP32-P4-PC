"""A text as a screen can draw it (screen_manager/app/drawn_text.py; docs/ICONS.md, "An icon in a text").

A calendar of birthdays writes "🎂 Anna", and the screens' text fonts carry letters and no pictures: LVGL drew a box.
- A known emoji is the icon of the fixed set that stands for it, on a screen that says `text_icons`.
- On any other screen, and for a character nothing stands for, it is left out with the space it leaves.
- What goes back to Home Assistant as it was sent (core.short) is only cut.
"""
import asyncio
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'screen_manager' / 'app'))
import calendar_feed  # noqa: E402
import core  # noqa: E402
import drawn_text  # noqa: E402
import header_bar  # noqa: E402
import i18n  # noqa: E402
import tile_icons  # noqa: E402
import todo_feed  # noqa: E402
from drawn_text import drawing, words  # noqa: E402

def icon(name):
    return chr(int(tile_icons.GLYPHS[name], 16))


CAKE, PARTY = icon('cake-variant'), icon('party-popper')


class Table(unittest.TestCase):
    def test_every_icon_is_in_the_set_every_board_carries(self):
        # So a text reads the same on a 4 MB board as on a P4: no entry waits for an icon of a screen's own.
        for emoji, name in drawn_text.EMOJI.items():
            self.assertIn(name, tile_icons.GLYPHS, emoji)

    def test_an_emoji_is_one_character_the_fonts_lack(self):
        for emoji in list(drawn_text.EMOJI) + list(drawn_text.EMOJI_AS_TEXT):
            self.assertEqual(len(emoji), 1, emoji)
            self.assertNotIn(emoji, drawn_text.GLYPHS, emoji)
            self.assertFalse(emoji in drawn_text.EMOJI and emoji in drawn_text.EMOJI_AS_TEXT, emoji)

    def test_the_emoji_of_a_calendar_have_an_icon(self):
        for emoji, name in (('🎂', 'cake-variant'), ('🎉', 'party-popper'), ('🎁', 'gift'), ('⭐', 'star'), ('✈', 'airplane'),
                            ('🚗', 'car'), ('🏠', 'home'), ('💼', 'briefcase'), ('🐶', 'dog'), ('🐱', 'cat'), ('🎄', 'tree'),
                            ('☀', 'weather-sunny'), ('❄', 'snowflake'), ('🌧', 'weather-rainy'), ('📞', 'phone'),
                            ('🎵', 'music-note'), ('🍕', 'silverware-fork-knife'), ('☕', 'coffee-maker'), ('👶', 'baby-carriage'),
                            ('📅', 'calendar'), ('🔔', 'bell'), ('⚠', 'alert-outline'), ('✅', 'check-circle'), ('❌', 'close'),
                            ('🔥', 'fire')):
            self.assertEqual(drawn_text.EMOJI[emoji], name)

    def test_the_text_fonts_carry_none_of_the_icons(self):
        # An icon's character is of the private planes: no text font and no script has it, so only the fallback draws it.
        for code in tile_icons.GLYPHS.values():
            self.assertNotIn(chr(int(code, 16)), drawn_text.GLYPHS)
            self.assertGreaterEqual(int(code, 16), 0xF0000)


class Words(unittest.TestCase):
    def test_a_screen_that_never_said_so_gets_the_text_without(self):
        self.assertEqual(words('🎂 Anna', 80), 'Anna')
        self.assertEqual(words('A 🎉 B', 80), 'A B')
        self.assertEqual(words('Anna 🎂', 80), 'Anna')
        self.assertEqual(words('Anna🎂Bob', 80), 'AnnaBob')
        self.assertEqual(words('🎂', 80), '')

    def test_a_screen_that_draws_icons_gets_the_icon(self):
        with drawing({}, True):
            self.assertEqual(words('🎂 Anna', 80), f'{CAKE} Anna')
            self.assertEqual(words('A 🎉 B', 80), f'A {PARTY} B')
            # Its variation selector goes with the emoji it steered, and the space after it stays one.
            self.assertEqual(words('✈️ Lisbon', 80), f'{icon('airplane')} Lisbon')
            # An emoji nothing stands for is left out there too.
            self.assertEqual(words('🦷 Dentist', 80), 'Dentist')
            self.assertEqual(words('Trip 🇳🇱 home', 80), 'Trip home')
            self.assertEqual(words('👍🏽 Done', 80), 'Done')
        self.assertFalse(drawn_text.icons_in_text(), 'the screen is this task\'s alone')

    def test_twice_is_once(self):
        with drawing({}, True):
            once = words('🎂 Anna 🎉 and 🦷', 80)
            self.assertEqual(words(once, 80), once)
        # An icon's character in a text for a screen that draws none is no letter of its fonts: it goes.
        self.assertEqual(words(f'{CAKE} Anna', 80), 'Anna')

    def test_an_icon_the_set_lacks_needs_the_screen_to_carry_it(self):
        # No entry of the table is such an icon; were one added, it follows the screen's own icons like any other.
        table = dict(drawn_text.EMOJI)
        try:
            drawn_text.EMOJI['🦷'] = 'tooth'
            with drawing({}, True):
                self.assertEqual(words('🦷 Dentist', 80), 'Dentist')
            with drawing({'tooth': 'F08C3'}, True):
                self.assertEqual(words('🦷 Dentist', 80), f'{chr(0xF08C3)} Dentist')
                self.assertEqual(words(words('🦷 Dentist', 80), 80), f'{chr(0xF08C3)} Dentist')
            with drawing({'tooth': 'F08C3'}, False):
                self.assertEqual(words('🦷 Dentist', 80), 'Dentist')
        finally:
            drawn_text.EMOJI.clear()
            drawn_text.EMOJI.update(table)

    def test_the_hearts_are_the_heart_the_fonts_have(self):
        self.assertEqual(words('I 💙 you', 80), 'I ❤ you')
        self.assertEqual(words('I ❤️ you ♥', 80), 'I ❤ you ♥')

    def test_what_the_fonts_have_stays_and_a_letter_folds(self):
        plain = 'Café “Sun” 25 m³ bbno$ [x] {y}'
        self.assertEqual(words(plain, 80), plain)
        self.assertEqual(words('Ǻngström', 80), 'Angström')
        self.assertEqual(words('Ắnh ﬁn', 80), 'Anh fin')
        self.assertEqual(words('é', 80), 'é', 'a letter and its accent apart are the one letter')
        self.assertEqual(words('a b', 80), 'a b', 'a no-break space is a space')
        self.assertEqual(words('12 μg/m³', 80), '12 µg/m³')
        self.assertEqual(words('line\nline', 80), 'line\nline')
        self.assertEqual(words('音乐 Room', 80), 'Room')
        self.assertEqual(words('two  spaces', 80), 'two  spaces', 'a space nothing left is nobody\'s to tidy')

    def test_the_cut_never_breaks_a_character(self):
        with drawing({}, True):
            # An icon is four bytes, as the emoji it stands for: two fit in nine, and no half of a third.
            self.assertEqual(words('🎂🎂🎂', 9), CAKE + CAKE)
            # A snowflake is three bytes and its icon four: the cut is made after the icon is in.
            self.assertEqual(words('❄❄', 7), icon('snowflake'))
            for limit in range(0, 24):
                text = words('é🎂 Anna ❄ 🎉', limit)
                self.assertLessEqual(len(text.encode()), limit)
        self.assertEqual(words('ééé', 5), 'éé')

    def test_a_screen_of_another_script_keeps_its_letters(self):
        token = i18n.SCREEN.set({'language': 'ru', 'legacy': False})
        try:
            if i18n.screen_script() == 'cyrillic':
                self.assertEqual(words('🎂 Анна', 80), 'Анна')
        finally:
            i18n.SCREEN.reset(token)
        self.assertEqual(words('Анна x', 80), 'x')

    def test_a_firmware_from_before_the_languages_gets_its_letters(self):
        token = i18n.SCREEN.set(i18n.LEGACY)
        try:
            self.assertEqual(words('🎂 Šódź ❤', 80), 'Sódz')
        finally:
            i18n.SCREEN.reset(token)


class Short(unittest.TestCase):
    def test_a_word_that_goes_back_is_only_cut(self):
        # A select's option, an effect, a source: the screen sends the word back, so nothing is taken out of it but the
        # characters that steer an emoji, which went before (app 0.4.60).
        with drawing({}, True):
            self.assertEqual(core.short('🌙 Night', 48), '🌙 Night')
            self.assertEqual(core.short('❤️ Mix', 48), '❤ Mix')
        self.assertEqual(core.short('音乐', 4), '音')


class Callers(unittest.TestCase):
    TILE = {'entity': 'sensor.day', 'name': '🎂 Anna', 'options': {}}
    STATES = {'sensor.day': {'state': '🎉 Party 🦷', 'attributes': {'friendly_name': 'Day'}},
              'select.mode': {'state': '🌙 Night', 'attributes': {'options': ['☀ Day', '🌙 Night']}},
              'media_player.room': {'state': 'playing', 'attributes': {'media_title': '🎵 Song', 'source': '📻 Radio',
                                                                       'media_artist': 'Anna ⭐'}}}

    def test_a_tile_s_name_and_a_sensor_s_state(self):
        message = core.state_message(0, self.TILE, self.STATES)
        self.assertEqual((message['name'], message['state']), ('Anna', 'Party'))
        with drawing({}, True):
            message = core.state_message(0, self.TILE, self.STATES)
        self.assertEqual((message['name'], message['state']), (f'{CAKE} Anna', f'{PARTY} Party'))

    def test_an_option_and_a_source_go_as_they_are(self):
        with drawing({}, True):
            select = core.state_message(0, {'entity': 'select.mode', 'name': 'Mode ⭐', 'options': {}}, self.STATES)
            player = core.state_message(0, {'entity': 'media_player.room', 'name': '', 'options': {}}, self.STATES)
        self.assertEqual(select['state'], '🌙 Night')
        self.assertEqual(select['a']['options'], ['☀ Day', '🌙 Night'])
        self.assertEqual(select['name'], f'Mode {icon('star')}')
        self.assertEqual(player['a']['media_title'], f'{icon('music-note')} Song')
        self.assertEqual(player['a'].get('source', '📻 Radio'), '📻 Radio')
        self.assertEqual(core.media_extras(self.STATES['media_player.room']['attributes']).get('artist'), 'Anna')

    def test_the_top_bar(self):
        self.assertEqual(header_bar.clean_text('🎂 Anna'), 'Anna')
        with drawing({}, True):
            self.assertEqual(header_bar.clean_text('🎂 Anna'), f'{CAKE} Anna')
        self.assertIs(header_bar.GLYPHS, drawn_text.GLYPHS)

    def test_a_calendar_s_events(self):
        from datetime import datetime, timezone
        now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
        fetched = {'calendar.birthdays': [{'start': '2026-11-30T11:00:00+00:00', 'end': '2026-11-30T13:00:00+00:00',
                                           'summary': '🎂 Anna', 'location': '🏠 Home', 'description': 'Bring 🦷\nand 🎁'}]}
        states = {'calendar.birthdays': {'state': 'on', 'attributes': {'friendly_name': '🎂 Birthday'}}}
        tile = {'entity': 'calendar.birthdays', 'name': '', 'options': {}}

        def card(compact=False):
            return calendar_feed.card(tile, fetched, states, {}, timezone.utc, now, compact=compact)
        plain = card()
        self.assertEqual(plain['e'][0][4:6], ['Anna', 'Home'])
        self.assertEqual(plain['c'][0][1], 'Birthday')
        self.assertEqual(plain['n'], 'Bring and')
        with drawing({}, True):
            drawn, small = card(), card(compact=True)
            detail = calendar_feed.detail(tile, fetched, timezone.utc, now.date(), 0, 11 * 60, 13 * 60)
        self.assertEqual(drawn['e'][0][4:6], [f'{CAKE} Anna', f'{icon("home")} Home'])
        self.assertEqual(drawn['n'], f'Bring and {icon('gift')}')
        self.assertEqual(drawn['c'][0][1], f'{CAKE} Birthday')
        self.assertEqual(small['e'][0][4], f'{CAKE} Anna')
        if detail:
            self.assertEqual(detail['t'], f'{CAKE} Anna')
        # What a booking is called goes back to Home Assistant as it was written.
        self.assertEqual(calendar_feed.plain('🎂 Booked\nnow', 40), '🎂 Booked now')

    def test_a_long_title_ends_in_dots_after_the_icon_is_in(self):
        with drawing({}, True):
            text = calendar_feed.cut('🎂 ' + 'Anna ' * 20, 24)
        self.assertTrue(text.startswith(f'{CAKE} Anna') and text.endswith('…'))
        self.assertLessEqual(len(text.encode()), 24)

    def test_a_to_do_item(self):
        self.assertEqual(todo_feed.cut(drawn_text.drawable('🎂 Cake for Anna'), todo_feed.SUMMARY_BYTES), 'Cake for Anna')


class Feature(unittest.TestCase):
    def test_the_word_in_the_hello_or_in_screen_features(self):
        self.assertEqual(core.TEXT_ICONS_FEATURE, 'text_icons')
        self.assertFalse(core.draws_text_icons({}))
        self.assertFalse(core.draws_text_icons({'features': 'dimmable standby'}))
        self.assertTrue(core.draws_text_icons({'features': 'dimmable standby text_icons'}))
        self.assertTrue(core.draws_text_icons({}, ('bar_cards', 'text_icons')))
        self.assertFalse(core.draws_text_icons(None, None))

    def test_the_firmware_says_it_where_the_app_reads_it(self):
        firmware = (ROOT / 'components/smart_display/settings_screen.h').read_text()
        package = (ROOT / 'packages/core.yaml').read_text()
        self.assertIn('{text_icons::bound, "text_icons"}', firmware)
        self.assertIn('if (text_icons::bound) features.add("text_icons");', package)
        # One rule for every board: the five text fonts, and the three icon fonts that carry the whole set.
        self.assertIn('text_icons::bind({id(headline)->get_lv_font(), id(watch_value)->get_lv_font(), id(label)->get_lv_font(),', package)
        self.assertEqual(package.count('text_icons::bind('), 1)
        self.assertEqual(sum('text_icons::' in path.read_text() for path in (ROOT / 'packages/boards').glob('*.yaml')), 0)

    def test_the_manager_sets_it_around_what_it_sends_a_screen(self):
        server = (ROOT / 'screen_manager/app/server.py').read_text()
        self.assertNotIn('tile_icons.carrying(', server, 'drawn_text.drawing sets the icons and the icons in a text together')
        self.assertGreaterEqual(server.count('with self.drawing(inbox, screen):'), 3)

    def test_a_task_of_its_own_does_not_see_another_screen(self):
        async def other():
            return drawn_text.icons_in_text()

        async def main():
            with drawing({}, True):
                inside = drawn_text.icons_in_text()
            return inside, await asyncio.create_task(other())
        self.assertEqual(asyncio.run(main()), (True, False))


if __name__ == '__main__':
    unittest.main()
