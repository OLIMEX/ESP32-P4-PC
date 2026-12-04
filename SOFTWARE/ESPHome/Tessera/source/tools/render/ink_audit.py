"""The ink audit: the first rule of a glass of ink, held for a picture (docs/GLASS_KINDS.md, "The audit").

A glyph or a word stands on ink or on paper, never on a raster and never on a picture. On a glass that prints with two
inks a tone between them is a pattern of dots, and a letter in or on such a pattern is broken: every fault the first
paper screen showed was one of these (a faded key, a tint under an icon, words on a cover).

And a second rule, since 2026-11-29: a key shows where a finger taps it. A key whose ground is the tone of the card it
lies on, with no line around it, is paper on paper: a plus sign or a mode's glyph standing loose (a thermostat tile's
keys and its mode bar, the keys at the top of a card, a robot's room keys were so).

It needs two things of a picture, and run.py gives both for every picture of a board whose glass is ink:

  seen     what the host program saw LVGL draw (components/smart_display/ink_audit.h), in drawing order:
           'T' the box a text's ink lies in, 'G' a ground that covers what is under it, 'P' a picture,
           'B' a key that is bare: paper on paper with no rim
  raster   where the paper glass's own ink step printed a raster (tools/render/paper_ink_tool.cpp, `raster`):
           a picture of the glass, white where a pixel lay between two inks in an even stretch of its tone, and a
           dark grey (under 128) where that raster is the page's ground: on a panel of two inks the speck, two
           dots of ink in sixteen. A word of ink on that ground is no fault: it is what the page is, under the top
           bar's title and a tile without a card. A word on it that is not the ink at the other end of the scale
           (a faint word, a grey one) is. On a panel of four greys the page is an even grey and no raster; the
           tool gives the same mark to a raster a third or less of a grey's step from an end of the scale, which
           the page was at first (the wash the fault's words still name)

Free of the render and of ESPHome, so tests/test_ink_audit.py runs it on pictures of its own.
"""
from collections import Counter


def flat(glass, box, reach=3):
    """Whether the glass around `box` is one tone: the ring `reach` pixels wide around it, nine tenths of it at least.
    A text on a picture has the picture's grain around it; one on paper or on ink has that tone."""
    outer = (max(0, box[0] - reach), max(0, box[1] - reach), min(glass.width - 1, box[2] + reach), min(glass.height - 1, box[3] + reach))
    ring = Counter()
    pixels = glass.load()
    for y in range(outer[1], outer[3] + 1):
        for x in range(outer[0], outer[2] + 1):
            if not (box[0] <= x <= box[2] and box[1] <= y <= box[3]):
                ring[pixels[x, y]] += 1
    return not ring or ring.most_common(1)[0][1] * 10 >= sum(ring.values()) * 9


def read(text):
    """The host program's lines as (kind, (x1, y1, x2, y2), words), in the order they were drawn."""
    seen = []
    for line in text.splitlines():
        kind, x1, y1, x2, y2, *words = line.split(' ', 5)
        box = (int(x1), int(y1), int(x2), int(y2))
        if box[2] >= box[0] and box[3] >= box[1]:
            seen.append((kind, box, words[0] if words else ''))
    return seen


def named(words):
    """What a key says, for a person: its words, or its glyph as a code point (an icon font's glyph is no letter)."""
    words = words.strip()
    if not words:
        return 'without words'
    if all(ord(c) < 0x2000 for c in words):
        return f'"{words[:30]}"'
    return ' '.join(f'U+{ord(c):04X}' for c in words[:3])


def inside(inner, outer):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3]


def faults(name, raster, seen, glass=None):
    """What breaks the rule in one picture, as lines for a person, and how many texts were judged. `glass` is the
    picture itself, as LVGL drew it.

    A text is judged where it shows: one that a later ground or picture covers whole is not on the glass. It stands on
    a picture when a picture drawn before it lies under its middle, no ground drawn between the two covers it (a
    band of black under a screensaver's words is such a ground), and the glass around the text is not one tone: a
    picture's box may be larger than what it shows (a map with room under it), and words in that room stand on paper. It stands in a raster when the ink step printed a
    raster inside its box: its own colour is a tone between ink and paper, or its ground is. A raster under a text is
    most of its box, and letters of a raster are a tenth of it or more. Under a twentieth of the box (and under six
    pixels) is no fault: that is the rim of what lies beside the text or around it, the soft edge of the disc a glyph
    stands in, the end of the area under a graph's line."""
    found, judged, said = [], 0, set()
    # A key drawn more than once for a picture is judged as it was drawn last: its own ground of an earlier pass is no
    # cover of it.
    last = {box: at for at, (kind, box, _) in enumerate(seen) if kind == 'B'}
    for at, (kind, box, words) in enumerate(seen):
        if kind == 'B':
            # A key that is paper on paper with no line around it (ink_audit.h, `bare`): a glyph with no tap surface.
            # Not one a later ground covers: a card that opened over it, or a disc of ink that is the key's own shape.
            # Nor what is as large as the glass: a page or a sheet takes a tap to close, and is no key.
            sheet = (box[2] - box[0] + 1) * 5 >= raster.width * 4 and (box[3] - box[1] + 1) * 5 >= raster.height * 4
            if last[box] == at and not sheet and not any(k in 'GP' and inside(box, b) for k, b, _ in seen[at + 1:]):
                found.append(f'{name}: the key {named(words)} is paper on paper with no rim at {box[0]},{box[1]} '
                             f'({box[2] - box[0] + 1} x {box[3] - box[1] + 1})')
            continue
        if kind != 'T' or (words, box) in said:
            continue
        said.add((words, box))
        if any(k in 'GP' and inside(box, b) for k, b, _ in seen[at + 1:]):
            continue
        judged += 1
        middle = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
        under = [n for n, (k, b, _) in enumerate(seen[:at]) if k == 'P' and b[0] <= middle[0] <= b[2] and b[1] <= middle[1] <= b[3]]
        if under and not any(k == 'G' and inside(box, b) for k, b, _ in seen[under[-1] + 1:at]) and not (glass and flat(glass, box)):
            found.append(f'{name}: "{words[:40]}" stands on a picture at {box[0]},{box[1]}')
            continue
        core = (max(0, box[0] + 1), max(0, box[1] + 1), min(raster.width, box[2]), min(raster.height, box[3]))
        if core[2] <= core[0] or core[3] <= core[1]:
            continue
        marks = raster.crop(core).histogram()
        dots, most = sum(marks[128:]), max(6, (core[2] - core[0]) * (core[3] - core[1]) // 20)
        if dots > most:
            found.append(f'{name}: "{words[:40]}" stands in a raster at {box[0]},{box[1]} '
                         f'({dots} pixels of it in a box of {box[2] - box[0] + 1} x {box[3] - box[1] + 1})')
        elif glass and sum(marks[64:128]) > most:
            # On the page's ground (the speck of two inks, or in four greys a raster as pale): only a word of the ink at the other
            # end of the scale may stand there. The ground is light in the light look and dark in the dark one; the
            # word must be the opposite end.
            tones = glass.convert('L').crop(core).histogram()
            light = sum(tones[128:]) > sum(tones[:128])
            if (sum(tones[:41]) if light else sum(tones[215:])) < 3:
                found.append(f'{name}: "{words[:40]}" is not ink on the wash at {box[0]},{box[1]}: only a word of '
                             'ink may stand on the page\'s ground')
    return found, judged
