"""Generate the host's LVGL setup with ESPHome, using the firmware YAML.

Only the display/touch transport and action wiring are host-owned. Styles, widgets,
font bitmaps and font rasterization come from the same sources as the device.
Unknown ESPHome code-generation shapes fail the build instead of silently falling
back to a second renderer.
"""
import copy
import re
import subprocess
import sys
from pathlib import Path

import yaml
import esphome
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'components/smart_display'))
import profiles
import screen_text_gen
from preview_profiles import density, variants

OUT = ROOT / 'web/wasm/generated'
WORK = ROOT / '.esphome/wasm-codegen'


class Extend(str):
    """The id of an `- id: !extend <id>` item: it adds to the item with that id instead of being one of its own."""


class FontLoader(yaml.SafeLoader):
    pass


FontLoader.add_constructor('!extend', lambda loader, node: Extend(loader.construct_scalar(node)))


def extended(items):
    """A list as ESPHome merges it: an `!extend` item merges into the item with its id (its lists add on), wherever
    in the packages either one stands. A feature adds glyphs to a shared icon font this way (audio-player.yaml)."""
    from esphome.components.packages import merge_config
    plain = [dict(item) for item in items if not isinstance(item.get('id'), Extend)]
    by_id = {item.get('id'): item for item in plain}
    for item in items:
        if isinstance(item.get('id'), Extend):
            if item['id'] not in by_id:
                raise RuntimeError(f'!extend {item["id"]}: no font with that id in the profile')
            target = by_id[item['id']]
            target.update(merge_config(target, {k: v for k, v in item.items() if k != 'id'}))
    return plain


def section(text, key):
    return re.search(r'^' + key + r':\n.*?(?=^[a-z_]+:|\Z)', text, re.M | re.S)[0]


def generate(dpi, look, profile):
    global OUT, WORK
    OUT = ROOT / f"web/wasm/generated/{look}_{dpi}"
    WORK = ROOT / f".esphome/wasm-codegen/{look}_{dpi}"
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    # The standard look is density-derived; canvas dimensions and number of cells remain runtime inputs. A profile is
    # one board's, built with that board's own density (preview_profiles.density).
    raw = profiles.raw_substitutions(ROOT / profile)
    raw['DISPLAY_DPI'] = density(dpi, raw)
    values = profiles.evaluate(raw)
    values.update(CAMERA_PAINT_FILL='', CALIBRATION_PAINT_FILL='')
    core = profiles.resolve(profiles.CORE.read_text(), values)
    # Looks may add their own fonts. Let ESPHome merge the profile's font
    # packages, rather than assuming every font lives in the shared core.
    from esphome.components.packages import merge_config
    font_config = {}
    for path in profiles.files(profile):
        resolved = profiles.resolve(path.read_text(), values)
        if re.search(r'^font:\n', resolved, re.M):
            font_config = merge_config(font_config, yaml.load(section(resolved, 'font'), Loader=FontLoader))
    fonts = extended(font_config['font'])
    for font in fonts:
        for part in [font] + font.get('extras', []):  # the hearts come from a font of their own (firmware 0.36.0+)
            part['file'] = str((ROOT / profile).parent / part['file'])
    class Loader(yaml.SafeLoader):
        pass
    for tag in ('!extend', '!lambda'):
        Loader.add_constructor(tag, lambda loader, node: loader.construct_scalar(node))
    lvgl = yaml.load(section(core, 'lvgl'), Loader=Loader)['lvgl']
    home = copy.deepcopy(next(p for p in lvgl['pages'] if p['id'] == 'home_page'))
    keep = {'lbl_room', 'lbl_time', 'tile_scroll', 'page_prev', 'page_number', 'page_next'}
    home['widgets'] = [w for w in home['widgets'] if next(iter(w.values())).get('id') in keep]
    # The cards are no YAML widgets: the firmware makes them at boot, one per cell of the runtime grid
    # (runtime_tiles::make_cells), and the host runs that same boot line below.
    for widget in home['widgets']:
        data = next(iter(widget.values()))
        data.pop('on_click', None)  # host connects the same firmware navigation guard
    # The core's pictures (the Tessera mark on the start screen and as the home key) through ESPHome's own image
    # conversion, like the fonts.
    images = yaml.load(section(core, 'image'), Loader=Loader)['image']
    for image in images:
        image['file'] = str((ROOT / profile).parent / image['file'])
    project = {
        'esphome': {'name': 'wasm-ui', 'build_path': str(WORK / 'build')},
        'host': {},
        'display': [{'platform': 'sdl', 'id': 'host_display', 'dimensions': {'width': 720, 'height': 720}}],
        'font': fonts,
        'image': images,
        'lvgl': {'id': 'screen_lvgl', 'displays': ['host_display'], 'default_font': lvgl['default_font'],
                 'theme': lvgl['theme'], 'style_definitions': lvgl['style_definitions'], 'pages': [home]},
    }
    config = WORK / 'host.yaml'
    config.write_text(yaml.safe_dump(project, sort_keys=False, allow_unicode=True))
    subprocess.run([sys.executable, '-m', 'esphome', 'compile', str(config), '--only-generate'], check=True)
    src = (WORK / 'build/src/main.cpp').read_text()

    # Keep ESPHome's font renderer itself, including its bitmap stride and baseline
    # calculations. Only its unused hardware includes are replaced for the host.
    esp = Path(esphome.__file__).parent
    font_h = (esp / 'components/font/font.h').read_text()
    font_cpp = (esp / 'components/font/font.cpp').read_text()
    helpers = (esp / 'core/helpers.h').read_text()
    # ESPHome's view of an array the font keeps its glyphs in. Since 2026.11 the class has a second parameter (whether
    # it owns its array) with a specialisation after it; the font uses the plain one, which is the first of the two.
    vector = re.search(r'template<typename T(?:, bool Owning = false)?> class ConstVector \{.*?\n\};', helpers, re.S)
    if not vector:
        sys.exit("ESPHome's core/helpers.h has no ConstVector in a form the preview's generator knows "
                 '(web/wasm/generate_host_ui.py): read the class there and take it as the font needs it')
    vector = vector[0]
    font_h = re.sub(r'#include "esphome/[^\n]+\n', '', font_h)
    font_cpp = re.sub(r'#include "esphome/[^\n]+\n', '', font_cpp)
    (OUT.parent / 'font.h').write_text('#include <cstdint>\n#include <cstring>\n#include <cstddef>\n#include <algorithm>\n'
                              '#define USE_LVGL_FONT\nnamespace esphome {\n' + vector + '\n}\n' + font_h)
    (OUT.parent / 'font.cpp').write_text('#include "../../../components/smart_display/host_shims.h"\n' + font_cpp)

    arrays = re.findall(r'(?:alignas\([^\n]+\) )?static constexpr uint8_t \w+\[\] PROGMEM = \{.*?\};', src, re.S)
    # An image's pixels are arrays too: keep them apart, and describe each to LVGL as Image::get_lv_image_dsc() does.
    # Since ESPHome 2026.11 the constructor ends with the byte order of RGB565 (big_endian), false as LVGL reads it,
    # which is the order the descriptor below names.
    pictures = re.findall(r'new\((\w+)\) image::Image\((\w+), (\d+), (\d+), image::IMAGE_TYPE_(\w+), image::TRANSPARENCY_(\w+)'
                          r'(?:, (true|false))?\);', src)
    if len(pictures) != len(images) or any((kind, alpha, big) not in (('RGB565', 'ALPHA_CHANNEL', ''), ('RGB565', 'ALPHA_CHANNEL', 'false'))
                                           for *_, kind, alpha, big in pictures):
        raise RuntimeError('ESPHome image codegen changed: check the image descriptors')
    picture_data = {data for _, data, *_ in pictures}
    picture_arrays = [a for a in arrays if re.search(r'uint8_t (\w+)\[\]', a)[1] in picture_data]
    arrays = [a for a in arrays if a not in picture_arrays]
    # A font's glyph table: `static const font::Glyph x[] = {...};` until ESPHome 2026.9, constexpr and in PROGMEM
    # since 2026.11.
    glyphs = re.findall(r'static (?:const|constexpr) font::Glyph \w+\[\](?: PROGMEM)? = \{.*?\};', src, re.S)
    constructors = re.findall(r'new\((\w+)\) font::Font\(([^;]+)\);', src)
    if len(constructors) != len(fonts) or len(glyphs) != len(fonts) or len(arrays) != len(fonts):
        raise RuntimeError('ESPHome font codegen changed: check arrays and constructors')
    font_data = ['// Generated by ESPHome from packages/core.yaml; do not edit.', '#include "../font.h"', 'using namespace esphome;']
    font_data.extend(a.replace(' PROGMEM', '') for a in arrays)
    font_data.extend(g.replace(' PROGMEM', '') for g in glyphs)
    font_data.extend(f'static font::Font font_{name}({args});\nstatic const lv_font_t *{name} = font_{name}.get_lv_font();' for name, args in constructors)
    font_data.extend(a.replace(' PROGMEM', '') for a in picture_arrays)
    for name, data, width, height, *_ in pictures:
        font_data.append(f'static const lv_image_dsc_t dsc_{name} = {{{{.magic = LV_IMAGE_HEADER_MAGIC, .cf = LV_COLOR_FORMAT_RGB565A8, '
                         f'.w = {width}, .h = {height}, .stride = {int(width) * 2}}}, {int(width) * 2 * int(height)}, {data}}};\n'
                         f'static const lv_image_dsc_t *{name} = &dsc_{name};')
    (OUT / 'fonts.h').write_text('\n'.join(font_data) + '\n')

    start = src.index('new(_lv_theme_style_obj_main_default)')
    end = src.index('screen_lvgl->set_page_wrap', start)
    styles = src[start:end]
    # Since ESPHome 2026.11 the LVGL component itself is made between the theme's styles and the style definitions: its
    # construction, its registration with the application and the byte order of its display. They are a screen's
    # display, which the host replaces (firmware_preview.cpp), so they stay out; every other line is a style's.
    styles = re.sub(r'^[ \t]*(?:new\(screen_lvgl\) |screen_lvgl->|App\.register_component_\(screen_lvgl,)[^\n]*\n', '',
                    styles, flags=re.M)
    others = [line.strip() for line in styles.splitlines()
              if line.strip() and not re.match(r'(?:lv_style_\w+|new\(\w+\) lv_style_t)\(', line.strip())]
    if others:
        raise RuntimeError('ESPHome style codegen changed: the styles hold other code, ' + '; '.join(others[:3]))
    style_names = re.findall(r'new\((\w+)\) lv_style_t\(\);', styles)
    styles = re.sub(r'new\((\w+)\) lv_style_t\(\);', '', styles)
    start = src.index('lv_obj_add_style(home_page->obj', end)
    # The final object is page_next's chevron; the next statements wire the
    # display/input transport, which belongs to the host.
    end = src.index('lv_label_set_text(', src.index('page_next = lv_obj_create', start))
    end = src.index(';', end) + 1
    setup = src[start:end].replace('home_page->obj', 'root')
    setup = re.sub(r'^\s*#line[^\n]*\n', '\n', setup, flags=re.M)
    objects = re.findall(r'(\w+) = lv_\w+_create\(', setup)
    if not all(name in objects for name in keep) or 'tile1' in objects or re.search(r'\bscreen_lvgl\b|\bApp\.', setup):
        raise RuntimeError('ESPHome widget codegen changed: check the home page objects')
    # The boot lines that make the cards, as the shared core runs them: their styles, then one card per cell.
    cards = re.findall(r'runtime_tiles::card_look = \{[^;]+\};|runtime_tiles::make_cells\([^;]+\);', core)
    if len(cards) != 2:
        raise RuntimeError('packages/core.yaml changed how it makes the cards: check card_look and make_cells')
    cards = [re.sub(r'id\((\w+)\)->get_lv_font\(\)', r'\1', re.sub(r'id\((\w+)\)(?!->)', r'\1', line)) for line in cards]
    # Font assignments in current ESPHome use LVGL's proxy; the host calls LVGL
    # directly, so use the very same Font object's get_lv_font() above.
    output = ['// Generated from the firmware YAML by ESPHome. No host tile renderer.', '#include "fonts.h"',
              *[f'static lv_style_t storage_{n}; static lv_style_t *{n} = &storage_{n};' for n in style_names],
              *[f'static lv_obj_t *{n};' for n in objects],
              'static void setup_firmware_ui(lv_obj_t *root) {', styles, setup, '}',
              'static void setup_firmware_cells() {', *cards, '}']
    # Read the paint mapping and font bindings rather than maintaining a second
    # list: these are the actual on_boot statements from the shared core.
    paints = re.search(r'theme::paints = \[\]\(\) \{(.*?)\n\s*\};', core, re.S)[1]
    paints = re.sub(r'id\((\w+)\)', r'\1', paints)
    # The fonts the core hands the shared code: the runtime's, every page's top bar (detail_bar) and the effects page's.
    bindings = re.findall(r'(?:runtime_tiles|detail_bar|effects_page|settings_screen)::\w+ = id\(\w+\)->get_lv_(?:font|image_dsc)\(\);', core)
    # Settings use the same fonts and long-press strip as the physical screen. Keep its geometry and
    # touch tolerances sourced from the resolved boot code, so profile updates also reach the preview.
    settings_hold = re.search(r'settings_screen::attach_hold\([^;]+;', core)[0]
    settings_hold = settings_hold.replace('id(home_page)->obj', 'lv_screen_active()')
    settings_limits = re.findall(r'settings_screen::(?:hold_limit|tap_limit) = [^;]+;', core)
    touch = re.findall(r'screen_input::(?:touch_guard|edge_swipe)\.configure\([^;]+\);|screen_input::edge_snap_band = [^;]+;', values.get('BOOT_TOUCH', ''))
    output += ['static void bind_firmware_ui() {', 'theme::paints = []() {' + paints + '};', 'theme::paints();',
               *[re.sub(r'id\((\w+)\)->get_lv_(?:font|image_dsc)\(\)', r'\1', b) for b in bindings],
               *touch,
               *settings_limits, settings_hold,
               'lv_obj_remove_flag(lv_screen_active(), LV_OBJ_FLAG_CLICKABLE);',
               'lv_obj_remove_flag(tile_scroll, LV_OBJ_FLAG_CLICKABLE);',
               f'runtime_tiles::grid_bind(tile_scroll, {values["GRID_MARGIN"]}, {values["PAGE_BAR_H"]});', '}']
    (OUT / 'ui.h').write_text('\n'.join(line.rstrip() for line in '\n'.join(output).splitlines()) + '\n')
    # Every language, one chosen while the preview runs (preview_language): the editor shows the screens' own.
    (OUT.parent / 'text.h').write_text('#include <string>\n' + screen_text_gen.host_definitions())
    print('Generated firmware UI, translations and all', len(fonts), 'ESPHome fonts')


if __name__ == '__main__':
    expected = re.search(r'FROM ghcr.io/esphome/esphome:([^\s]+)', (ROOT / 'screen_manager/Dockerfile').read_text())[1]
    if version('esphome') != expected:
        raise SystemExit(f'Use ESPHome {expected}, matching the add-on, to regenerate the preview.')
    targets = variants()
    for dpi, look, profile in targets:
        generate(dpi, look, profile)
    lines = ['// Generated firmware profile dispatch.', '#include "font.h"',
             'struct FirmwareUi { lv_obj_t *room, *time, *prev, *next, *number; void (*bind)(); void (*cells)(); const char *look; };']
    if len({dpi for dpi, _, _ in targets}) != len(targets):
        raise RuntimeError('Multiple looks at the same density: extend the host profile selector before building.')
    for dpi, look, _ in targets:
        ns = f'{look}_{dpi}'
        lines += [f'namespace {ns} {{', f'#include "{ns}/ui.h"', '}']
    lines += ['static FirmwareUi setup_firmware_ui(lv_obj_t *root, int dpi) {']
    for dpi, look, _ in targets:
        ns = f'{look}_{dpi}'
        lines += [f'if (dpi == {dpi}) {{ using namespace {ns}; setup_firmware_ui(root);',
                  f'return {{lbl_room, lbl_time, page_prev, page_next, page_number, bind_firmware_ui, setup_firmware_cells, "{look}"}}; }}']
    lines += ['return {};', '}']
    (OUT.parent / 'profiles.h').write_text('\n'.join(lines) + '\n')
