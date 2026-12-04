#!/usr/bin/env python3
"""Write the firmware-source fingerprint embedded in the host renderer."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

def module_sources(root):
    """The source files of the modules the preview is built with (modules.py's `preview` column), as build.py takes them."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("smart_display_modules", root / "components/smart_display/modules.py")
    modules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modules)
    return [path for name in modules.preview_modules() for unit in modules.units_of(name)
            for path in [root / f"components/smart_display/module_{unit}.cpp"] if path.is_file()]


root = Path(next((arg for arg in sys.argv[1:] if not arg.startswith('--')), Path(__file__).resolve().parents[2])).resolve()
files = [root / "components/smart_display/runtime_tiles.h", root / "components/smart_display/renderer_host_api.h",
         root / "components/smart_display/page_receiver.cpp", root / "components/smart_display/media_library.cpp",
         root / "components/smart_display/tile_panel.cpp",
         root / "components/smart_display/energy_view.cpp",
         root / "components/smart_display/calendar_view.cpp",
         root / "components/smart_display/meter_view.cpp",
         *module_sources(root),
         root / "components/smart_display/plugin_host.cpp",
         root / "components/smart_display/screen_hooks.cpp"]
seen = set()
pending = list(files)
while pending:
    path = pending.pop()
    if path in seen:
        continue
    seen.add(path)
    if not path.is_file():
        raise SystemExit(f"missing firmware renderer source: {path}")
    for name in re.findall(r'^\s*#include\s+"([^"]+)"', path.read_text(errors="replace"), re.M):
        candidate = (path.parent / name).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            pending.append(candidate)
files = sorted(seen)
files += [Path(__file__).resolve(), root / 'components/smart_display/screen_text_gen.py']
files += sorted((root / 'web/wasm/generated').rglob('*.h'))
files += sorted((root / 'web/wasm/host_include').rglob('*.h'))
files += sorted((root / 'web/wasm/generated/image').glob('*.cpp'))
files += [root / 'web/wasm/image_buffer.h', root / 'web/wasm/image_transport.h', root / 'web/wasm/settings_transport.h', root / 'web/wasm/generate_image_decoder.py']
files += [root / 'web/wasm/generated/font.cpp', root / 'web/wasm/generate_host_ui.py', root / 'web/wasm/preview_profiles.py', root / 'web/wasm/build.py', root / 'web/wasm/toolchain.py', root / 'web/wasm/firmware_preview.cpp', root / 'web/wasm/lv_conf.h']
files += sorted((root / 'fonts').glob('*.ttf')) + sorted((root / 'fonts').glob('*.png'))
files = sorted({p for p in files if p.name != 'firmware_renderer_manifest.h'})
digest = sha256()
for path in files:
    if not path.is_file():
        raise SystemExit(f"missing firmware renderer source: {path}")
    digest.update(str(path.relative_to(root)).encode())
    digest.update(path.read_bytes())
# Hash the resolved UI portions, so changing a board's pins does not invalidate
# the renderer but changing its look, glyph set or boot bindings does.
sys.path.insert(0, str(root / 'tools'))
import profiles
from preview_profiles import density, variants
for dpi, look, profile in variants():
    raw = profiles.raw_substitutions(root / profile)
    raw['DISPLAY_DPI'] = density(dpi, raw)
    values = profiles.evaluate(raw)
    resolved = profiles.resolve(profiles.CORE.read_text(), values)
    for section in ('esphome', 'font', 'image', 'lvgl'):
        digest.update(re.search(r'^' + section + r':\n.*?(?=^[a-z_]+:|\Z)', resolved, re.M | re.S)[0].encode())
    for path in profiles.files(profile):
        text = profiles.resolve(path.read_text(), values)
        fonts = re.search(r'^font:\n.*?(?=^[a-z_]+:|\Z)', text, re.M | re.S)
        if fonts:
            digest.update(fonts[0].encode())
# The preview carries every language's screen texts (screen_text_gen.host_definitions).
for path in sorted((root / 'screen_manager/translations').glob('*.json')):
    language = json.loads(path.read_text())
    digest.update(path.name.encode() + json.dumps({key: language.get(key) for key in ('screen', '_meta')}).encode())
# The ceilings the preview is built with (build.py): a board that takes more pages or tiles makes it stale.
shapes = json.loads((root / 'screen_manager/app/boards.json').read_text()).values()
digest.update(json.dumps([max(shape.get(key, 0) for shape in shapes) for key in ('max_pages', 'max_tiles', 'max_bar_items')]).encode())
digest.update(re.search(r'FROM ghcr.io/esphome/esphome:([^\s]+)', (root / 'screen_manager/Dockerfile').read_text())[1].encode())
out = root / "web/wasm/generated/firmware_renderer_manifest.h"
# The number a plugin's module must carry to be loaded into this preview (toolchain.plugin_abi).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import toolchain
plugin_abi = toolchain.plugin_abi()
content = ("// Generated. Do not edit; regenerate with web/wasm/build.sh.\n" + f'#define ESP_SCREEN_FIRMWARE_RENDERER_SOURCE_SHA256 "{digest.hexdigest()}"\n'
           + f'#define ESP_SCREEN_PLUGIN_ABI "{plugin_abi}"\n')
metadata = root / 'web/src/wasm/renderer.json'
metadata_content = json.dumps({
    'firmware': profiles.board_values('guition')['SCREEN_FIRMWARE_VERSION'].strip('"'),
    'profiles': [{'dpi': dpi, 'look': look} for dpi, look, _ in variants()],
    'plugin_abi': plugin_abi,
}, indent=2) + '\n'
if '--check' in sys.argv:
    if not out.exists() or out.read_text() != content or not metadata.exists() or metadata.read_text() != metadata_content:
        raise SystemExit('Stale firmware preview: run web/wasm/build.sh, its runtime tests, and npm run build.')
else:
    out.write_text(content)
    metadata.write_text(metadata_content)
print(digest.hexdigest())
