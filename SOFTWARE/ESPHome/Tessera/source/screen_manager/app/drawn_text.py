"""A text as a screen can draw it (docs/ICONS.md, "An icon in a text"; docs/RESPONSIVE.md, "Fonts").

The screens' text fonts carry `GLYPHS` and nothing else, and LVGL draws a box for a character a font lacks. So a text
that is only shown (a tile's name, an event's title, a track's title and artist, a room) goes through `words`:

- a character of the set stays;
- a known emoji becomes the Material Design icon that stands for it (`EMOJI`), as that icon's own character, when the
  screen being written for draws icons in a text (the word `text_icons` in its Screen features, firmware 0.70.0:
  components/smart_display/text_icons.h hangs an icon font behind each text font) and carries that icon
  (tile_icons.carried: the fixed set, or one of the screen's own);
- a letter with an accent the fonts lack folds to what they have;
- anything else is left out, with the space it leaves doubled or at an end.

A firmware that does not say the word gets the same text without the icons, so nothing changes for it but the box.
What goes back to Home Assistant as it was sent (a select's option, a light's effect, a player's source) is not such a
text: the screen sends those words back, so they go through core.short, which only cuts.

Nothing here knows a screen: the manager sets what the screen being served draws around what it sends to it
(`drawing(icons, in_text)`), as tile_icons.carrying did before it.
"""
import contextvars
import unicodedata

import i18n
import tile_icons

# The characters the screens' text fonts carry (the five glyph lists of packages/core.yaml; tests/test_header_bar.py
# keeps them equal): every letter European languages write with since app 0.2.90, and every printable ASCII character
# and three hearts since firmware 0.36.0.
GLYPHS = frozenset('<>—&@!,.?"%()+-_:°0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz/…·•\'#*=;²³µ–$^~|`[]{}\\×©®™¢¥§♡♥❤ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿĄąĆćĘęŁłŃńŚśŹźŻżČčĎďĚěŇňŘřŠšŤťŮůŽžĹĺĽľŔŕŐőŰűĂăȘșȚțĐđĀāĒēĢģĪīĶķĻļŅņŪūĖėĮįŲųĞğİıŞşĊċĠġĦħŴŵŶŷĿŀŒœŸ„“”‘’«»‹›¿¡€£')
# The letters of firmware from before the languages (0.2.75 and older), which gets what it can draw.
LEGACY_GLYPHS = frozenset("<>—&@!,.?\"%()+-_:°0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyzäöüÄÖÜß/…·'#*=;²³µéèëêïîóôàáâçñúû–")
# The letters of a language written in another script, which a screen built in that language carries beside GLYPHS
# (packages/core.yaml's SCRIPT_GLYPHS_<SCRIPT>, a test keeps the two equal; docs/TRANSLATING.md, "Letters"): its
# translation file's `_meta.script` names the list.
SCRIPT_GLYPHS = {'cyrillic': frozenset('АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдежзийклмнопрстуфхцчшщъыьэюяЁё№')}

# Characters that only steer how the one before them is drawn: the variation selectors after an emoji's base ("❤️" is
# U+2764 U+FE0F) and the joiner between emoji. The screens have no glyph for them, so they go (app 0.4.60), from a
# text that only core.short cuts too.
STEERING = dict.fromkeys(map(ord, '︎️‍'))

# The one table of emoji and the icon that stands for each: the emoji people write in a calendar's titles and in
# names, each with an icon of the fixed set (tile_icons.GLYPHS, which every board carries; tests/test_drawn_text.py
# holds every name to it), so a text reads the same on every screen that says `text_icons`. Small and useful, not
# complete: an emoji that is not here is left out of the text. One line an icon, its emoji without their variation
# selectors.
EMOJI = {emoji: icon for icon, every in (
    ('cake-variant', '🎂🍰🧁'), ('party-popper', '🎉🎊🥳'), ('gift', '🎁'), ('star', '⭐🌟★☆'), ('creation', '✨'),
    ('airplane', '✈🛫🛬🛩'), ('car', '🚗🚙🚘🚕'), ('bus', '🚌🚍'), ('train', '🚆🚂🚄🚅🚇🚉'), ('bike', '🚲🚴'),
    ('rocket-launch', '🚀'), ('home', '🏠🏡'), ('briefcase', '💼'), ('laptop', '💻'),
    ('dog', '🐶🐕🐩'), ('cat', '🐱🐈'), ('tree', '🌲🌳🎄'), ('flower', '🌸🌹🌷🌺🌻🌼💐'), ('sprout', '🌱'), ('leaf', '🍃🍂🍁'),
    ('weather-sunny', '☀🌞'), ('weather-partly-cloudy', '⛅🌤'), ('weather-cloudy', '☁'), ('weather-rainy', '🌧☔🌦'),
    ('weather-lightning', '⛈🌩'), ('weather-snowy', '🌨⛄☃'), ('snowflake', '❄'), ('weather-night', '🌙🌛🌜'),
    ('weather-windy', '🌬💨'), ('weather-fog', '🌫'), ('lightning-bolt', '⚡'), ('fire', '🔥'), ('water', '💧💦'),
    ('thermometer', '🌡'), ('phone', '📞☎📱'), ('mailbox', '📬📫📪📭'), ('calendar', '📅📆🗓'), ('clipboard-list', '📋📝'),
    ('folder', '📁📂'), ('package', '📦'), ('bell', '🔔'), ('alarm', '⏰'), ('clock-outline', '🕐🕑🕒🕓🕔🕕🕖🕗🕘🕙🕚🕛'),
    ('timer-outline', '⏱⏲⏳⌛'), ('alert-outline', '⚠'), ('alert-circle', '❗❕‼'), ('check', '✔✓'),
    ('check-circle', '✅☑'), ('close', '❌✖✕'), ('information-outline', 'ℹ'), ('plus', '➕'), ('minus', '➖'),
    ('music-note', '🎵♪'), ('music', '🎶♫'), ('guitar-acoustic', '🎸'), ('piano', '🎹'), ('microphone', '🎤'),
    ('headphones', '🎧'), ('radio', '📻'), ('television', '📺'), ('movie-open', '🎬'), ('gamepad-variant', '🎮'),
    ('palette', '🎨'), ('puzzle-outline', '🧩'), ('silverware-fork-knife', '🍽🍴🍕🍔🍝'), ('coffee-maker', '☕'),
    ('kettle', '🫖'), ('baby-carriage', '👶🍼'), ('account', '👤'), ('account-group', '👥'), ('run', '🏃'),
    ('pool', '🏊'), ('weight', '🏋'), ('bed', '🛏🛌'), ('sofa', '🛋'), ('bathtub', '🛁'), ('shower', '🚿'),
    ('toilet', '🚽'), ('door-closed', '🚪'), ('broom', '🧹'), ('trash-can', '🗑'),
    ('recycle', '♻'), ('lightbulb', '💡'), ('power-plug', '🔌'), ('battery', '🔋'), ('lock', '🔒🔐'),
    ('lock-open', '🔓'), ('shield', '🛡'), ('cog', '⚙'), ('cash', '💰💵💶💷'), ('map-marker', '📍'),
    ('eye', '👁👀'), ('sleep', '💤😴'), ('robot', '🤖'), ('wifi', '📶'),
    ('arrow-right', '→➡'), ('arrow-left', '←⬅'), ('arrow-up', '↑⬆'), ('arrow-down', '↓⬇'), ('refresh-auto', '🔄'),
    ('play', '▶'), ('pause', '⏸'), ('stop', '⏹'), ('volume-high', '🔊'), ('volume-off', '🔇'),
) for emoji in every}
# The hearts the text fonts do not carry are the one they do, which every firmware since 0.36.0 draws.
EMOJI_AS_TEXT = {heart: '❤' for heart in '🧡💛💚💙💜🖤🤍🤎💕💖💗💓💞💘💝❣'}

_FIXED_CODES = frozenset(tile_icons.GLYPHS.values())

# What the screen being served draws, for this task only: whether its firmware draws an icon that stands in a text.
# Elsewhere (the editor's lists, a screen that never said so) it does not, and the text goes without.
_in_text = contextvars.ContextVar('icons_in_text', default=False)


class drawing:
    """`with drawing(icons, in_text):` the screen these are for carries these icons of its own beside the fixed set
    (tile_icons.carrying) and, with `in_text`, draws an icon that stands in a text."""
    def __init__(self, icons, in_text=False):
        self.carrying, self.in_text, self.token = tile_icons.carrying(icons), bool(in_text), None

    def __enter__(self):
        self.carrying.__enter__()
        self.token = _in_text.set(self.in_text)

    def __exit__(self, *_):
        _in_text.reset(self.token)
        self.carrying.__exit__()


def icons_in_text():
    return _in_text.get()


def one_mu(text):
    """The Greek small letter mu (U+03BC), which Home Assistant writes in "μg/m³", as the micro sign (U+00B5) the
    screens have a glyph for. ESPHome's "µs" and most integrations already use the micro sign."""
    return str(text).replace('μ', 'µ')


def glyphs():
    """The characters the text fonts of the screen being written for carry (i18n.SCREEN), else of every screen."""
    return LEGACY_GLYPHS if i18n.legacy_screen() else GLYPHS | SCRIPT_GLYPHS.get(i18n.screen_script(), frozenset())


def carried(char):
    """Whether `char` is an icon's own character that the screen being served draws in a text: one this module wrote
    into the text before, so a text that went through `drawable` twice is the same."""
    if not icons_in_text() or not 0xF0000 <= ord(char) <= 0xFFFFD:
        return False
    code = f'{ord(char):X}'
    return code in _FIXED_CODES or code in tile_icons.own_icons().values()


def icon(emoji):
    """The character of the icon that stands for `emoji` on the screen being served, or '' where it draws none."""
    code = tile_icons.carried(EMOJI.get(emoji)) if icons_in_text() else None
    return chr(int(code, 16)) if code else ''


def drawable(text):
    """`text` with nothing in it the screen being written for cannot draw."""
    text = one_mu(text)
    known = glyphs()
    if all(char in known or char == '\n' for char in text):
        return text
    out, gap = [], False
    for char in unicodedata.normalize('NFC', text):
        if char not in known and char != '\n':
            # An emoji is its icon or goes; a letter folds to what the fonts have ("ắ" is "a", "ﬁ" is "fi", a
            # no-break space is a space); the rest goes.
            if char in EMOJI:
                char = icon(char)
            elif carried(char):
                pass
            elif char in EMOJI_AS_TEXT:
                char = EMOJI_AS_TEXT[char] if EMOJI_AS_TEXT[char] in known else ''
            else:
                folded = ''.join(c for c in unicodedata.normalize('NFKD', char) if not unicodedata.combining(c))
                char = folded if folded and all(c in known for c in folded) else ''
            if not char:
                gap = True
                continue
        # The space a character that went leaves doubled, or at the start.
        if gap and char == ' ' and (not out or out[-1] == ' '):
            continue
        gap = gap and char == ' '
        out.append(char)
    return ''.join(out).rstrip(' ') if gap else ''.join(out)


def cut(text, limit):
    """`text` in at most `limit` bytes of UTF-8 without breaking a character: an icon is four bytes, as most emoji."""
    return text.encode('utf-8')[:limit].decode('utf-8', errors='ignore')


def short(value, limit):
    """A word that goes back to Home Assistant as it was sent (an option, an effect, a source), cut to `limit` bytes."""
    return cut(one_mu(value).translate(STEERING), limit)


def words(value, limit):
    """A text that is only shown, as the screen being written for can draw it, cut to `limit` bytes."""
    return cut(drawable(value), limit)
