"""Design study (11-29): soft edges for a rolling name and a graph, tools/render/edge_study.h drawn by real LVGL.

Host only: no firmware, storage or device changes. Every board here gets its own fonts, density and grid.
Run with ESPHome's Python:  python tools/render/edge_study.py
"""
import json, os, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import profiles
WORK = ROOT / '.esphome/edge-study'
OUT = Path(os.environ.get('EDGE_RENDER_OUT', str(WORK / 'out'))).resolve()
BOARDS = ('guition', 'jc8012p4a1')
NAMES = {'guition': 'Guition 4″ 480×480', 'jc8012p4a1': 'Guition P4 10.1″ 1280×800'}
VARIANTS = {'A': 'A  today', 'B': 'B  soft edges', 'C': 'C  graph to the rim'}


def project():
    shapes = json.loads((ROOT / 'screen_manager/app/boards.json').read_text())
    chars = ''.join(chr(i) for i in range(32, 127))
    fonts, boards = [], []
    for b in BOARDS:
        s = profiles.substitutions(f'checkout/{b}.yaml'); side = shapes[f'checkout/{b}.yaml']['orientations']['landscape']
        for role, key, file, glyphs in (('name', 'LABEL', 'Roboto-700.ttf', chars), ('note', 'SUBLABEL', 'Roboto-400.ttf', chars),
                                        ('icon', 'ICON_MINI', 'materialdesignicons-webfont.ttf', chr(0xF140B))):
            fonts.append(f'  - file: "{ROOT}/fonts/{file}"\n    id: {b}_{role}\n    size: {s["FONT_" + key + "_SIZE"]}\n'
                         f'    bpp: 4\n    glyphs: {json.dumps(glyphs, ensure_ascii=False)}\n')
        nums = [side['width'], side['height'], round(float(s['DISPLAY_DPI'])), side['columns'], side['rows'],
                *[int(s[k]) for k in ('GRID_MARGIN', 'GRID_GAP_X', 'GRID_GAP_Y')]]
        fs = ', '.join(f'id({b}_{r})->get_lv_font()' for r in ('name', 'note', 'icon'))
        boards.append('{"' + b + '", "' + s['LOOK'] + '", ' + ', '.join(map(str, nums)) + ', {' + fs + '}}')
    (WORK / 'study.h').write_text((ROOT / 'tools/render/edge_study.h').read_text().replace('"../../components/', f'"{ROOT}/components/'))
    lam = 'std::vector<edge_study::Board> boards = {' + ', '.join(boards) + '};\n'
    lam += f'for (auto &b : boards) for (int dark=0;dark<2;++dark) edge_study::render(b,"{OUT}",dark);\n'
    lam += f'for (auto &b : boards) for (int dark=0;dark<2;++dark) edge_study::render_video(b,"{OUT}",dark);\nexit(0);'
    return f'''esphome:
  name: edge-study
  includes: ["{WORK}/study.h"]
  platformio_options:
    build_flags: [-DLV_USE_SNAPSHOT=1]
  on_boot:
    priority: -100
    then:
      - lambda: |-
{chr(10).join('          ' + line for line in lam.splitlines())}
host:
logger:
  level: WARN
display:
  - platform: sdl
    id: glass
    dimensions:
      width: 1280
      height: 1280
    auto_clear_enabled: false
    update_interval: never
font:
{''.join(fonts)}
lvgl:
  default_font: guition_note
  displays: glass
  pages:
    - id: study
      pad_all: 0
      scrollable: false
      widgets:
        - label:
            hidden: true
            text: ""
        - line:
            hidden: true
            points: ["0, 0", "1, 1"]
'''


def video():
    """Each video-<board> folder of frames into an mp4 at 30 frames a second, small glass doubled pixel for pixel."""
    for folder in sorted(OUT.glob('video-*')):
        if not folder.is_dir(): continue
        first = Image.open(folder / '0000.ppm'); scale = 2 if first.width < 600 else 1
        w, h = first.width * scale // 2 * 2, first.height * scale // 2 * 2
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '30', '-i', str(folder / '%04d.ppm'),
                        '-vf', f'scale={w}:{h}:flags=neighbor', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '12',
                        str(OUT / f'{folder.name}.mp4')], check=True)


def sheet():
    for path in OUT.glob('*.ppm'):
        with Image.open(path) as im: im.save(path.with_suffix('.png'))
        path.unlink()
    font = ImageFont.truetype(str(ROOT / 'fonts/Roboto-500.ttf'), 26)
    small = ImageFont.truetype(str(ROOT / 'fonts/Roboto-400.ttf'), 20)
    for b in BOARDS:
        for dark in ('', '-dark'):
            cells = [[Image.open(OUT / f'{b}-{v}-{f}{dark}.png').convert('RGB') for f in ('rest', 'roll')] for v in VARIANTS]
            scale = 2 if cells[0][0].width < 600 else 1
            w, h = cells[0][0].width * scale, cells[0][0].height * scale
            canvas = Image.new('RGB', (2 * w + 3 * 24 + 220, len(cells) * (h + 24) + 100), '#f5f6f8')
            d = ImageDraw.Draw(canvas)
            d.text((24, 20), f'{NAMES[b]}{" · dark" if dark else ""}', font=font, fill='#17202c')
            d.text((244, 64), 'at rest', font=small, fill='#56616d'); d.text((244 + w + 24, 64), 'rolling', font=small, fill='#56616d')
            for i, (label, row) in enumerate(zip(VARIANTS.values(), cells)):
                y = 100 + i * (h + 24)
                d.text((24, y + h // 2 - 12), label, font=small, fill='#17202c')
                for j, im in enumerate(row):
                    canvas.paste(im.resize((w, h), Image.Resampling.NEAREST), (244 + j * (w + 24), y))
            canvas.save(OUT / f'sheet-{b}{dark}.png')


def main():
    WORK.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    for folder in ('video-' + b + d for b in BOARDS for d in ('', '-dark')): (OUT / folder).mkdir(exist_ok=True)
    config = WORK / 'edge-study.yaml'; config.write_text(project())
    esphome = os.environ.get('ESPHOME', str(Path(sys.executable).with_name('esphome')))
    result = subprocess.run(esphome.split() + ['compile', str(config)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (WORK / 'build.log').write_text(result.stdout)
    if result.returncode: print(result.stdout[-7000:]); raise SystemExit(result.returncode)
    program = WORK / '.esphome/build/edge-study/.pioenvs/edge-study/program'
    env = {**os.environ, 'SDL_VIDEODRIVER': 'dummy', 'SDL_RENDER_DRIVER': 'software'}
    result = subprocess.run([str(program)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
    (WORK / 'render.log').write_text(result.stdout)
    if result.returncode: print(result.stdout[-4000:]); raise SystemExit(result.returncode)
    sheet(); video(); print(OUT)


if __name__ == '__main__':
    main()
