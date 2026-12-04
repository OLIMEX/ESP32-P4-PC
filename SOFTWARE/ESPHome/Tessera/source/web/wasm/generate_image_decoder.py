"""Compile ESPHome's BMP decoder unchanged apart from platform includes."""
from pathlib import Path
import re
import sys
import esphome

ROOT = Path(__file__).resolve().parents[2]
esp = Path(esphome.__file__).parent
source = esp / 'components/runtime_image'
out = ROOT / 'web/wasm/generated/image'
out.mkdir(parents=True, exist_ok=True)
# The fixed-capacity vector the decoder keeps its scaling tables in (ESPHome 2026.11 and later), taken from ESPHome's
# core/helpers.h as the font takes ConstVector there (generate_host_ui.py).
vector = re.search(r'template<typename T> class FixedVector \{.*?\n\};', (esp / 'core/helpers.h').read_text(), re.S)
if not vector:
    sys.exit("ESPHome's core/helpers.h has no FixedVector in a form the preview's generator knows "
             '(web/wasm/generate_image_decoder.py): read the class there and take it as the decoder needs it')
(out / 'fixed_vector.h').write_text(
    '// Generated from the pinned ESPHome core/helpers.h.\n#pragma once\n'
    '#include <cstddef>\n#include <cstdint>\n#include <cstdlib>\n#include <initializer_list>\n#include <new>\n'
    '#include <type_traits>\n#include <utility>\n#include <vector>\n'
    '#define ESPHOME_ABORT_WITH_REASON(reason) abort()\n'
    'namespace esphome {\n' + vector[0] + '\n}\n')
for name in ('bmp_decoder.h', 'bmp_decoder.cpp', 'image_decoder.h', 'image_decoder.cpp', 'image_format.h'):
    text = (source / name).read_text()
    text = re.sub(r'^#include "esphome/[^\n]+\n', '', text, flags=re.M)
    (out / name).write_text('// Generated from the pinned ESPHome runtime_image component.\n'
                            '#include "../../image_buffer.h"\n#include "fixed_vector.h"\n' + text)
(out / 'runtime_image.h').write_text('#pragma once\n#include "../../image_buffer.h"\n')
