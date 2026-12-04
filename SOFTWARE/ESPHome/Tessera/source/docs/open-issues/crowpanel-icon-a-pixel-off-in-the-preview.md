# A CrowPanel 10.1 icon stands a pixel off in the preview

## The symptom

In the WebAssembly preview, a card's icon on the CrowPanel 10.1 (118 dpi, standard look), lying down, stands one pixel
right of and one pixel below the place LVGL's centring and `center_icon` give it, in a circle of 37 px. Every other
board, and the same board standing up with a circle of 62 px, has the icon exactly there. Measured 2026-11-28 on
epaper at 7c889ac4 (preview built with ESPHome 2026.11.1 and LVGL 9.6.0).

## What we know

- The label of the icon is 18 px wide and high (the keys' face, after `center_icon` stepped the bulb down) and stands
  at (10, 10) in its circle, where `pw / 2 - w / 2 + dx` (lv_obj_pos.c, `lv_obj_refr_pos`) gives (9, 9): `dx` and `dy`
  are 0 for that glyph, as ESPHome built it (offset 3, 2; box 12 x 15; advance 18), and the preview's own font table
  (`web/wasm/generated/standard_118/fonts.h`) has the same numbers.
- It is not the glyph: a thermometer, which does not step down, stands at (5, 4) where the arithmetic gives (4, 3).
- It is not time: the place is the same after 12 and after 200 frames.
- The Hosyond 4.0 (compact look, 146 dpi) has a circle of 37 px with the same label of 18 px, and stands at (9, 9).
- So the circle's content box is one pixel larger than its 37 px on that board, or the circle is scrolled by one
  pixel. The default LVGL theme pads a plain object by `PAD_DEF`, scaled by the display's dpi and size class, which is
  the one thing here that differs between the two boards; a label wider than a padded circle's content can leave the
  circle scrolled (lv_obj_scroll.c, `lv_obj_readjust_scroll`).

## Ruled out

- The editor's arithmetic: tests/test_icon_glyphs.py holds `circleIcon` to `center_icon` compiled with LVGL's centring
  on every icon and board, and both agree; the preview's label sits a pixel past both.

## Candidates

1. The circle is scrolled by (-1, -1): the theme's padding leaves a content box smaller than the label, and LVGL keeps
   or sets a scroll when the label changes size.
2. Something sets a padding on one side of the circle on this board only.

## The deciding experiment

Report `lv_obj_get_scroll_x/y` and `lv_obj_get_content_width/height` of every object in `preview_layout()`
(web/wasm/firmware_preview.cpp), rebuild the preview, and read them for the CrowPanel's circle. If it is the scroll, the
fix belongs in the firmware (the circle takes no padding and does not scroll), and the real CrowPanel should be read too:
its display's dpi, which the theme scales by, may differ from the preview's.

## Pointers

- `center_icon` in components/smart_display/runtime_tiles.h; `circleIcon` in web/src/model/card-layout.ts
- tests/test_icon_glyphs.py (the rule on every icon), tests/test_editor_parity.py `CardHead` (the preview's faces and
  boxes; it compares no place, because of this file)
- docs/ICONS.md, "An icon in its circle"
