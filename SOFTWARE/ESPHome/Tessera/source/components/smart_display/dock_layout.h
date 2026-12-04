#pragma once
// The Dock's drawer in numbers (module dock, docs/MODULES.md): for a glass, a number of pages and the height of a
// page's name, how many pictures stand side by side and in how many rows, how large each is and how high the drawer
// comes out. Free of LVGL: the module dock draws what this says and knows no size of its own.
//
// The rules:
// - A small drawer, not a sheet: at most 12 cm wide, in the middle of the bottom edge. A 4-inch glass is narrower than
//   that, so there it spans the glass.
// - A picture has the glass's proportions. It is at least 13 mm wide (no more columns than that leaves) and at most
//   32 mm (so a few pages stand side by side in one row instead of two rows of large ones).
// - One row when every page fits in it, two otherwise, with so many columns that the drawer stays within half the
//   glass where the 13 mm allow it.
// - Two rows stand only where they leave a finger's room of the page above the drawer (ui::touch_min()): a tap there
//   closes it, and the drawer's grab line has to be on the glass. A small glass stood up leaves none (a 3.5-inch board
//   is 480 px high there and two rows of its pictures came to 516 px, a reTerminal Sticky's to 822 of its 800): there
//   the drawer is one row.
// - Pages that do not fit in the rows leaf sideways, one view of the drawer's width at a time, with a row of dots.
//
// tests/test_dock_layout.cpp runs these on every glass that has a Dock; `tools/render/run.py waveshare35-portrait
// --only dock` opens, closes and drags the drawer on the real firmware.
#include "ui_scale.h"
#include <algorithm>

namespace dock_layout {
// The drawer's width on a glass that wide.
inline int width(int glass) { return std::min(glass, ui::mm(120)); }

struct Drawer {
  int width = 0;                                          // of the drawer
  int pad = 0, gap = 0, inset = 0, grab = 0, dots_h = 0;  // its own measures, in this glass's pixels
  int cols = 1, rows = 1;                                 // pictures side by side, and rows of them, in one view
  int views = 1;                                          // views the pages take: more than one leafs and shows dots
  int item_w = 0, item_h = 0;                             // a page: its picture with its name under it
  int pic_w = 0, pic_h = 0;                               // the picture alone
  int band = 0;                                           // the rows, with the gap between them
  int height = 0;                                         // of the drawer on the glass
  int per_view() const { return rows * cols; }
};

// `glass` and `H`: the glass across and down. `pages`: at least one. `line`: the height of a page's name.
inline Drawer drawer(int glass, int H, int pages, int line) {
  Drawer d;
  d.width = width(glass);
  d.pad = ui::mm(4);
  d.gap = ui::mm(3);
  d.inset = ui::mm(1) + ui::mm(1) / 2;
  d.grab = ui::mm(6);
  d.dots_h = ui::mm(4);
  const int room_w = d.width - 2 * d.pad;
  auto item_w_of = [&](int cols) { return (room_w - (cols - 1) * d.gap) / cols; };
  auto item_h_of = [&](int cols) { return d.inset + (item_w_of(cols) - 2 * d.inset) * H / glass + ui::mm(1) + line + d.inset; };
  auto rows_of = [&](int cols, int most_rows) { return pages > cols ? most_rows : 1; };
  auto height_of = [&](int cols, int most_rows) {
    const int rows = rows_of(cols, most_rows);
    return d.grab + rows * item_h_of(cols) + (rows - 1) * d.gap + (pages > rows * cols ? d.dots_h : 0) + d.pad;
  };
  const int most = std::max(1, (room_w + d.gap) / (ui::mm(13) + d.gap));
  const int fewest = (room_w + d.gap + ui::mm(32) + d.gap - 1) / (ui::mm(32) + d.gap);
  auto cols_of = [&](int most_rows) {
    int cols = std::min(std::max({1, (pages + most_rows - 1) / most_rows, fewest}), most);
    while (cols < most && height_of(cols, most_rows) > H / 2) ++cols;
    return cols;
  };
  int most_rows = 2;
  d.cols = cols_of(most_rows);
  if (height_of(d.cols, most_rows) > H - ui::touch_min()) {
    most_rows = 1;
    d.cols = cols_of(most_rows);
  }
  d.rows = rows_of(d.cols, most_rows);
  d.views = (pages + d.per_view() - 1) / d.per_view();
  d.item_w = item_w_of(d.cols);
  d.item_h = item_h_of(d.cols);
  d.pic_w = d.item_w - 2 * d.inset;
  d.pic_h = d.pic_w * H / glass;
  d.band = d.rows * d.item_h + (d.rows - 1) * d.gap;
  d.height = height_of(d.cols, most_rows);
  return d;
}
}  // namespace dock_layout
