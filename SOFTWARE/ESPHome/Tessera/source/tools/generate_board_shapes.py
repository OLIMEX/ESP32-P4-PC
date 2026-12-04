"""Write screen_manager/app/boards.json: what every board looks like, straight from its own YAML.

A board says what its panel is (PANEL_W, PANEL_H, the pixels the glass really has), which LVGL angle lays
that panel out lying down (ROTATION_LANDSCAPE), how a page is divided each way (GRID_COLS x GRID_ROWS lying down,
GRID_COLS_PORTRAIT x GRID_ROWS_PORTRAIT standing up) and the grids it may be given each way instead (`min` and `max`,
looks/shared/grid.yaml, firmware 0.53.0+), its density and its look. The manager needs the same numbers
to draw a screen in the editor before it has ever been flashed, so they are worked out here instead of typed a
second time; `--check` fails when the file is out of date, which tools/check.sh runs. A screen that is online
reports its own shape as well (firmware 0.2.80), and that one wins: it knows how it was built and turned.

Every board gets both orientations under `orientations`, and keeps the landscape numbers at the top level, so
everything that only ever knew one shape per board reads the same file as before.

usage: generate_board_shapes.py [--check]
"""
import json
import math
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'screen_manager' / 'app'))
import alert_layout  # noqa: E402
import board_steps  # noqa: E402
import font_metrics  # noqa: E402
import profiles  # noqa: E402

OUT = profiles.ROOT / 'screen_manager' / 'app' / 'boards.json'


def orientations(values):
    """{'landscape': ..., 'portrait': ...}: the canvas, the grid and the LVGL angle of each way a board can hang.

    The canvas is the panel turned by that angle, because LVGL turns the picture and the touch together: a quarter
    turn swaps the sides, a half turn keeps them. Standing up is a quarter further than lying down: the one line that
    differs between the two builds (LVGL_ROTATION in the board file), and the turn a screen makes when the editor
    stands it up (runtime_tiles::hang, firmware 0.53.0+).

    Square glass has no second way to hang, so its portrait entry is its landscape entry, angle included: choosing
    to stand a square screen up then builds exactly the same firmware instead of turning the picture for nothing.
    """
    panel = (int(values['PANEL_W']), int(values['PANEL_H']))
    angle = int(values['ROTATION_LANDSCAPE']) % 360
    wide = (panel[1], panel[0]) if angle in (90, 270) else panel
    # The grids a screen may be given that way (firmware 0.53.0+, looks/shared/grid.yaml): the least and the most.
    least = [int(values['GRID_MIN_COLUMNS']), int(values['GRID_MIN_ROWS'])]
    lying = {'width': wide[0], 'height': wide[1],
             'columns': int(values['GRID_COLS']), 'rows': int(values['GRID_ROWS']), 'rotation': angle,
             'min': least, 'max': [int(values['GRID_MAX_COLUMNS']), int(values['GRID_MAX_ROWS'])]}
    if wide[0] == wide[1]:
        return {'landscape': lying, 'portrait': dict(lying)}
    return {'landscape': lying,
            'portrait': {'width': wide[1], 'height': wide[0],
                         'columns': int(values['GRID_COLS_PORTRAIT']), 'rows': int(values['GRID_ROWS_PORTRAIT']),
                         'rotation': (angle + 90) % 360,
                         'min': list(least), 'max': [int(values['GRID_MAX_COLUMNS_PORTRAIT']), int(values['GRID_MAX_ROWS_PORTRAIT'])]}}


def section_metrics(values):
    """The band of a section's title in the glass's pixels (module_sections.h band, title_top) and the font's room above
    its capitals: the inset is the grid's gap (the panel's padding) plus a card's own padding."""
    core = (profiles.ROOT / 'packages/core.yaml').read_text()
    font, size = profiles.ROOT / font_metrics.font_file(core, 'label', values), int(values['FONT_LABEL_SIZE'])
    inset = int(values['GRID_GAP_Y']) + int(values['TILE_PAD'])
    ink = font_metrics.ink_top(font, size)
    return {'band': inset - ink + font_metrics.line_height(font, size), 'title_top': inset - ink, 'ink_top': ink,
            'line': font_metrics.line_height(font, size)}


def label_weight(values):
    """The weight of a tile's name on this board (Roboto-700 bold, Roboto-500 medium on the compact look), read from the
    file its font is built from, so the editor's mockup draws the name as the glass does."""
    core = profiles.CORE.read_text()
    return int(re.fullmatch(r'fonts/Roboto-(\d+)\.ttf', font_metrics.font_file(core, 'label', values))[1])


def alert_lines(values):
    """The line heights of the alert card's two fonts on this board, which its layout needs (title and subtitle)."""
    core = profiles.CORE.read_text()
    return {'title_line': font_metrics.line_height(profiles.ROOT / font_metrics.font_file(core, 'headline', values),
                                                   int(values['FONT_HEADLINE_SIZE'])),
            'line': font_metrics.line_height(profiles.ROOT / font_metrics.font_file(core, 'sublabel_big', values),
                                             int(values['FONT_SUBLABEL_BIG_SIZE']))}


STATUSES = ('stable', 'new', 'experimental')


def catalog_of(board, values, lying):
    """What New screen and the screen list say about a board: its entry in boards.yaml, with what its files say.

    The size in inches is the glass's diagonal over its density, the touch controller the platform of its
    touchscreen, and a board that reads a resistive panel asks for a touch calibration on its first start
    (features/resistive-touch.yaml). A choice is a substitution the board file offers, whose first value is the one
    the board file sets; a choice that is not, or an unknown status, stops the build of this file.
    """
    entry = profiles.CATALOG[board]
    for key in ('name', 'model', 'status'):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise SystemExit(f'boards.yaml: {board} needs a {key}')
    if entry['status'] not in STATUSES:
        raise SystemExit(f'boards.yaml: {board} status is one of {", ".join(STATUSES)}')
    # Recommended (app 0.4.102): the project's pick, which New screen shows first and apart; only a stable board is one.
    recommended = entry.get('recommended', False)
    if not isinstance(recommended, bool) or (recommended and entry['status'] != 'stable'):
        raise SystemExit(f'boards.yaml: {board} recommended is true or false, and true only for a stable board')
    choices = {}
    for key, options in (entry.get('choices') or {}).items():
        options = [str(option) for option in options or []]
        if key not in values:
            raise SystemExit(f'boards.yaml: {board} offers {key}, which its board file does not have')
        if len(options) < 2 or len(set(options)) != len(options) or options[0] != values[key].strip('"'):
            raise SystemExit(f'boards.yaml: {board} {key} lists the board file\'s own value ({values[key]}) first, '
                             'then at least one other')
        choices[key] = options
    chain = profiles.chain(profiles.BOARDS[board])
    text = '\n'.join(path.read_text() for path in chain)
    touch = re.search(r'(?m)^touchscreen:\n\s*- platform: (\w+)', text)
    # A board's extras (docs/SETTINGS.md, "A board's own settings"): the entities of its files, by the name ESPHome gives
    # them in an id ("Wake when moved" is wake_when_moved), that the app shows under Screen settings. One the board's files
    # do not have stops the build of this file.
    named = {re.sub(r'[^a-z0-9_-]', '_', name.replace(' ', '_').lower())
             for name in re.findall(r'(?m)^[ \t]+name:[ \t]*"([^"]+)"', text)}
    settings = [str(key) for key in entry.get('settings') or []]
    for key in settings:
        if not re.fullmatch(r'[a-z0-9_]+', key) or key not in named:
            raise SystemExit(f'boards.yaml: {board} lists the setting {key}, which no entity of its files is named')
    # A board's own steps (docs/BOARD_STEPS.md): checked by the code that serves them, so a step of a kind nobody wrote,
    # or for a chip the app has no firmware for, stops the build of this file.
    try:
        steps = board_steps.checked(entry.get('steps'))
    except ValueError as error:
        raise SystemExit(f'boards.yaml: {board}: {error}') from None
    return {'order': list(profiles.CATALOG).index(board), 'name': entry['name'].strip(), 'model': entry['model'].strip(),
            'status': entry['status'], 'recommended': recommended,
            'inch': round(math.hypot(lying['width'], lying['height']) / float(values['DISPLAY_DPI']), 1),
            # A controller can use a driver's protocol under another platform name (ST7121 on st7123).
            'touch': values.get('TOUCH_CONTROLLER', touch[1].split('_')[0].upper() if touch else '').strip('"'),
            'calibrate': any(path.name == 'resistive-touch.yaml' for path in chain),
            'choices': choices, 'settings': settings, **({'steps': steps} if steps else {})}


def chip_of(board):
    """The chip a board's firmware is built for, as esptool names it ("ESP32", "ESP32-S3", "ESP32-P4"): the `variant`
    of the `esp32:` block in the board's files. The browser flasher under New screen and Firmware & USB
    compares it with the chip on the USB cable before anything is built, as ESPHome's own dashboard does, and refuses a
    board of another chip. Another block's variant (a P4 board's Wi-Fi co-processor under `esp32_hosted:`) is not it.
    """
    found = None
    for path in profiles.chain(profiles.BOARDS[board]):
        block = re.search(r'(?m)^esp32:[ \t]*\n((?:[ \t]+.*\n|[ \t]*\n)*)', path.read_text())
        variant = re.search(r'(?m)^[ \t]+variant:[ \t]*"?(\w+)"?', block[1]) if block else None
        if variant:
            found = variant[1].lower()
    if not found or not re.fullmatch(r'esp32\w*', found):
        raise SystemExit(f'{board}: no esp32 variant in its files')
    return 'ESP32' + ('-' + found[5:].upper() if found[5:] else '')


def camera_of(values, side):
    """The pixel box of each picture a board draws, on the glass of one orientation.

    Full screen is that orientation's canvas: a screen standing up wants a picture standing up, and sending it the
    other one would letterbox it into a third of the glass. The alert's picture gets the frame the firmware makes for
    it on that canvas for a camera's 16:9 (screen_alert::layout, firmware 0.2.103+), which alert_layout.py works out
    the same way, from the look, the density and the two fonts of the card. ESP Screens works out the frame for a
    picture of other proportions itself (picture_question.alert_box), with the line heights written here as `alert`.
    """
    lines = alert_lines(values)
    card = alert_layout.layout(side['width'], side['height'], lines['title_line'], lines['line'], True,
                               round(float(values['DISPLAY_DPI'])), values['LOOK'].strip('"'))
    boxes = {'full': [side['width'], side['height']]}
    # Glass too low for a picture in the alert leaves it out there, and ESP Screens then sends none (picture_question.box).
    if card.image_w > 0 and card.image_h > 0:
        boxes['thumb'] = [card.image_w, card.image_h]
    return boxes


# The fonts a screen's own icons join (screen_icons.FONTS, docs/ICONS.md).
ICON_FONTS = ('materialdesign_icons', 'materialdesign_icons_mini', 'watch_icon')


def added_icons(board):
    """{font: [codepoint]} of the glyphs this board's packages add to the icon fonts with `!extend`, beyond the fixed
    set of packages/core.yaml (a call's keys in features/audio-player.yaml). ESPHome stops at a glyph a font is given
    twice, so a screen's own icons leave these out of that font (screen_icons.font_lines)."""
    flow = r'(\[(?:\'[^\']*\'|"(?:[^"\\]|\\.)*"|[^\]\'"])*\])'
    source, found = profiles.merged(f'packages/{board}.yaml'), {}
    for font in ICON_FONTS:
        points = {f'{ord(char):05X}' for flow_list in re.findall(r'id: !extend ' + font + r'\n\s+glyphs: ' + flow, source)
                  for item in yaml.safe_load(flow_list) for char in item}
        if points:
            found[font] = sorted(points)
    return found


def shapes():
    """{entry file: shape} for every entry a screen's YAML can include, plus the board names themselves."""
    found = {}
    for board in profiles.BOARDS:
        # What a screen of this board sees: its board file over its look and features over the core's defaults.
        values = profiles.board_values(board)
        both = orientations(values)
        lying = both['landscape']
        shape = {'board': board,
                 # The landscape numbers stay the board's own: a screen that says nothing about itself is taken to
                 # hang the way its board file is written, and that is lying down.
                 'width': lying['width'], 'height': lying['height'],
                 'columns': lying['columns'], 'rows': lying['rows'],
                 'orientations': both,
                 'dpi': round(float(values['DISPLAY_DPI'])), 'look': values['LOOK'].strip('"'),
                 # Whether the backlight takes levels (app 0.2.105): on a board whose backlight is one line, a
                 # brightness percentage is a number that lies, so the settings panel shows a switch instead.
                 'dimmable': values.get('BACKLIGHT_DIMMABLE', 'true').strip('"') != 'false',
                 # Whether the screen can go dark at all (app 0.2.106): the Waveshare's backlight boost browns the
                 # board out when it switches on again, so that board has no standby and no night, and the settings
                 # panel leaves those out as the screen itself does.
                 'can_standby': values.get('CAN_STANDBY', 'true').strip('"') != 'false',
                 # The inks of a glass that prints (docs/PAPER.md): 0 for a glass that is lit, 2 for black and
                 # white, 4 for four greys. A glass of ink has no light, so no brightness, dark look or night.
                 # A board whose panel prints greys by a setting (features/paper-greys.yaml) states the inks with
                 # Greys off here, the inks with Greys on as `greys` below and, where a new screen starts with Greys
                 # on, `greys_at_first`: a screen that says `greys` in its features prints those (core.inks_of).
                 'inks': int(str(values.get('PAPER_INKS', '0')).strip('"') or 0),
                 # The oldest ESPHome that builds it (profiles.esphome_floor). New screen leaves out a board the app's
                 # own ESPHome is too old for (firmware.offered).
                 'esphome': profiles.esphome_floor(board),
                 # The alert card's two line heights (firmware 0.2.103+): with the canvas, the density and the look they
                 # are what screen_alert::layout needs to size an alert's picture (picture_question.alert_box).
                 'alert': alert_lines(values),
                 # A section's band (docs/PAGES.md "Sections", module_sections.h): the title's capitals as far from the
                 # panel's top as from its side, so the band is that inset less the font's room above its capitals,
                 # plus the font's line. The mockup's rows and titles take these, so a card is as high as on the glass.
                 'section': section_metrics(values),
                 # The weight of a tile's name (TILE_NAME_FONT_FILE of the look): the mockup draws its names in it.
                 'label_weight': label_weight(values),
                 # The sizes of the faces a card's controls draw their numbers in (app 0.4.32): the editor's mockup picks
                 # among them as runtime_tiles::stepper_keys does, the largest that fits, instead of sizes of its own;
                 # and the icons of a card's keys, which a thermostat's mode bar measures its words beside.
                 'fonts': {name: int(values[key]) for name, key in (('watch_value', 'FONT_WATCH_VALUE_SIZE'),
                                                                   ('sublabel_big', 'FONT_SUBLABEL_BIG_SIZE'),
                                                                   ('sublabel', 'FONT_SUBLABEL_SIZE'),
                                                                   ('icon_mini', 'FONT_ICON_MINI_SIZE'),
                                                                   # A tile's name: the map card draws it (app 0.4.33).
                                                                   ('label', 'FONT_LABEL_SIZE'),
                                                                   # The top bar's page title and home key, which the
                                                                   # mockup's bar takes as the board has them (topbar.ts).
                                                                   ('headline', 'FONT_HEADLINE_SIZE'),
                                                                   ('icon_home', 'FONT_ICON_HOME_SIZE'),
                                                                   # A Big number card: its icon, and the digits a
                                                                   # tall cell gives its number (app 0.4.74).
                                                                   ('watch_icon', 'FONT_WATCH_ICON_SIZE'),
                                                                   ('setpoint', 'FONT_SETPOINT_SIZE'),
                                                                   # A card's icon in its circle, and the name a
                                                                   # compact card with room takes (runtime_tiles
                                                                   # name_font): the mockup draws a card's head with
                                                                   # them as the glass does (app 0.4.90).
                                                                   ('icon', 'FONT_ICON_SIZE'))},
                 # The bits a pixel of its icon fonts (FONT_ICON_BPP: the look's, 1 on paper): ESPHome builds a glyph's
                 # box from them, which the screen sizes and centres an icon in its circle by, and so does the editor
                 # (docs/ICONS.md, "An icon in its circle").
                 'icon_bpp': int(str(values['FONT_ICON_BPP']).strip('"')),
                 # The glass's grid in its own pixels (the look's GRID_MARGIN, GRID_GAP_X and TILE_PAD): the editor's
                 # mockup works out a card's width from them as runtime_tiles::rest_content_width does (app 0.4.32).
                 # And its height (app 0.4.74): the tile area runs from under the top bar (SCROLL_Y) to the page bar
                 # (PAGE_BAR_H) or the margin, its rows GRID_GAP_Y apart, so the mockup's page has the glass's
                 # proportions; `circle` is a card's icon circle (TILE_ICON_SIZE), which a Big number card halves.
                 'spacing': {name: int(values[key]) for name, key in (('margin', 'GRID_MARGIN'), ('gap', 'GRID_GAP_X'),
                                                                  ('gap_y', 'GRID_GAP_Y'), ('tile_pad', 'TILE_PAD'),
                                                                  ('top', 'SCROLL_Y'), ('page_bar', 'PAGE_BAR_H'),
                                                                  ('circle', 'TILE_ICON_SIZE'), ('radius', 'TILE_RADIUS'))},
                 # What New screen offers and the screen list names (boards.yaml with what the board's files say).
                 'catalog': catalog_of(board, values, lying),
                 # The chip it is built for, for the browser flasher's check of the board on the cable.
                 'chip': chip_of(board),
                 # Whether a screen's own YAML gets the Wi-Fi fallback hotspot and captive_portal (app 0.4.5+): not on
                 # a board with 4 MB of flash, where it would take some 90 KB of the update slot (profiles.hotspot).
                 # The manager writes a new screen's YAML by it and takes both out of an older one before it builds.
                 'hotspot': profiles.hotspot(board),
                 # Whether a screen of this board may take icons of its own (docs/ICONS.md): not on 4 MB of flash, full as it is.
                 'own_icons': profiles.flash_mb(board) > 4,
                 # Whether its flash takes the wide table (firmware 0.33.1+, profiles.wide_slots): the manager then
                 # writes `allow_partition_access` into a screen's own YAML and sends a screen that still has
                 # ESPHome's table the wide one after an update (docs/FLASH_LAYOUT.md).
                 'wide_slots': profiles.wide_slots(board),
                 # Its UI tier and the modules that come with it (docs/MODULES.md): what the editor and the add-on may
                 # offer a screen of this board beyond what every board has.
                 'tier': profiles.tier(board),
                 'modules': profiles.modules(board),
                 # Whether it has a battery (firmware 0.41.0, profiles.battery): the editor offers the top bar's battery
                 # item on a screen of this board before it ever connected; a screen's hello says `battery` itself.
                 'battery': profiles.battery(board),
                 # What it brings that a plugin may need (plugin API 0.8, profiles.features): speaker, microphone, media
                 # player, each a promise about one ESPHome id (plugins.Plugins reads it as the board's own).
                 'features': profiles.features(board),
                 # The most tiles and pages a screen of this board takes (firmware 0.34.0+, SCREEN_MAX_TILES and
                 # SCREEN_MAX_PAGES in its board file, page_protocol.h): what New screen and the docs say a board holds.
                 # A screen says its own in its hello, which is what a save is held to (docs/TILE_MEMORY.md).
                 'max_tiles': int(values['SCREEN_MAX_TILES'].strip('"')),
                 'max_pages': int(values['SCREEN_MAX_PAGES'].strip('"')),
                 # And the items one page's top bar takes (SCREEN_MAX_BAR_ITEMS, header_bar.h); the width decides what shows.
                 'max_bar_items': int(values['SCREEN_MAX_BAR_ITEMS'].strip('"')),
                 # The firmware a screen of this board builds today: the core's version, or the board file's own when
                 # a fix for this board alone went out after it (docs/BOARD_RELEASES.md). The
                 # update offer goes by it, so a fix for one board is not an update for every other one.
                 'firmware': values['SCREEN_FIRMWARE_VERSION'].strip('"')}
        # A board that draws camera pictures includes features/camera.yaml, which states the canvas they fill
        # (CAMERA_FULL_*). Without it the board has no camera at all, like the CYD: the manager then refuses a camera
        # tile instead of sending a picture that never arrives.
        if 'CAMERA_FULL_W' in values and 'CAMERA_FULL_H' in values:
            # Each orientation gets the boxes for its own glass, because a picture is shaped for the canvas it lands
            # on; the landscape boxes stay at the top level with the other landscape numbers.
            for side in both.values():
                side['camera'] = camera_of(values, side)
            shape['camera'] = dict(both['landscape']['camera'])
        # The inks with the board's setting Greys on (features/paper-greys.yaml, PAPER_GREYS); only on a board whose
        # panel has that choice.
        greys = int(str(values.get('PAPER_GREYS', '0')).strip('"') or 0)
        if greys:
            shape['greys'] = greys
            # And whether a new screen of it starts with Greys on (PAPER_GREYS_AT_FIRST, the switch's restore mode):
            # the inks of a screen that has not said its own yet (core.inks_at_first).
            if values.get('PAPER_GREYS_AT_FIRST', '').strip('"') == 'RESTORE_DEFAULT_ON':
                shape['greys_at_first'] = True
        # The icons its packages add to the icon fonts themselves; only on a board that has any.
        icons = added_icons(board)
        if icons:
            shape['added_icons'] = icons
        found[board] = shape
    for entry, board in profiles.ENTRIES.items():
        found[entry] = found[board]
    return dict(sorted(found.items()))


def main():
    text = json.dumps(shapes(), indent=1, sort_keys=True) + '\n'
    if '--check' in sys.argv:
        current = OUT.read_text() if OUT.exists() else ''
        if current != text:
            print(f'{OUT.relative_to(profiles.ROOT)} is out of date; run tools/generate_board_shapes.py')
            return 1
        print(f'{OUT.relative_to(profiles.ROOT)} matches the board files')
        return 0
    OUT.write_text(text)
    print(f'wrote {OUT.relative_to(profiles.ROOT)}: {", ".join(sorted(profiles.BOARDS))}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
