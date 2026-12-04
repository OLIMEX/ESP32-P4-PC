// The Dock's drawer in numbers, run: every rule of components/smart_display/dock_layout.h on every glass that has a
// Dock (the sizes and densities of boards.json, lying and stood up), for one to eight pages.
//
// What it holds: the drawer leaves a finger's room of the page above it wherever a layout can, a small glass stood up
// takes one row and leafs, every page has its place in a view, and a glass whose two rows fitted keeps exactly the
// drawer it had (before() is the arithmetic of module_dock.h up to firmware 0.68.0, kept here to say so).
#include "components/smart_display/dock_layout.h"
#include <cassert>
#include <cstdio>

struct Glass {
  const char *name;
  int width, height, dpi, line;  // line: the height of a page's name in the board's small face
};
// One of each size and density that has a Dock (screen_manager/app/boards.json, modules with "dock").
static const Glass GLASSES[] = {
    {"3.5 inch stood up, 144 dpi", 320, 480, 144, 17},  {"3.5 inch stood up, 165 dpi", 320, 480, 165, 19},
    {"3.5 inch lying, 144 dpi", 480, 320, 144, 17},     {"3.5 inch lying, 165 dpi", 480, 320, 165, 19},
    {"4 inch square, 170 dpi", 480, 480, 170, 19},      {"4 inch square, 172 dpi", 480, 480, 172, 19},
    {"7.5 inch paper stood up", 480, 800, 124, 14},     {"7 inch stood up", 480, 800, 133, 16},
    {"5 inch stood up", 480, 800, 187, 22},             {"4.3 inch stood up", 480, 800, 217, 24},
    {"reTerminal Sticky stood up", 480, 800, 235, 26},  {"10.1 inch stood up, 118 dpi", 600, 1024, 118, 13},
    {"7 inch 1024 stood up", 600, 1024, 170, 19},       {"4 inch 720 square", 720, 720, 255, 29},
    {"7 inch 720 stood up", 720, 1280, 210, 24},        {"5 inch 720 stood up", 720, 1280, 294, 34},
    {"7.5 inch paper lying", 800, 480, 124, 14},        {"7 inch lying", 800, 480, 133, 16},
    {"5 inch lying", 800, 480, 187, 22},                {"4.3 inch lying", 800, 480, 217, 24},
    {"reTerminal Sticky lying", 800, 480, 235, 26},     {"10.1 inch stood up, 149 dpi", 800, 1280, 149, 17},
    {"8 inch stood up", 800, 1280, 189, 22},            {"10.1 inch lying, 118 dpi", 1024, 600, 118, 13},
    {"7 inch 1024 lying", 1024, 600, 170, 19},          {"7 inch 720 lying", 1280, 720, 210, 24},
    {"5 inch 720 lying", 1280, 720, 294, 34},           {"10.1 inch lying, 149 dpi", 1280, 800, 149, 17},
    {"8 inch lying", 1280, 800, 189, 22},
};

struct Before {
  int cols, rows, height;
};
// The drawer as module_dock.h worked it out up to firmware 0.68.0: two rows whenever the pages did not fit in one.
static Before before(int glass, int H, int pages, int line) {
  const int W = std::min(glass, ui::mm(120));
  const int pad = ui::mm(4), gap = ui::mm(3), inset = ui::mm(1) + ui::mm(1) / 2;
  const int grab = ui::mm(6), dots_h = ui::mm(4), room_w = W - 2 * pad;
  auto item_w_of = [&](int cols) { return (room_w - (cols - 1) * gap) / cols; };
  auto item_h_of = [&](int cols) { return inset + (item_w_of(cols) - 2 * inset) * H / glass + ui::mm(1) + line + inset; };
  auto rows_of = [&](int cols) { return pages > cols ? 2 : 1; };
  auto drawer_of = [&](int cols) {
    return grab + rows_of(cols) * item_h_of(cols) + (rows_of(cols) - 1) * gap + (pages > 2 * cols ? dots_h : 0) + pad;
  };
  const int most = std::max(1, (room_w + gap) / (ui::mm(13) + gap));
  const int fewest = (room_w + gap + ui::mm(32) + gap - 1) / (ui::mm(32) + gap);
  int cols = std::min(std::max({1, (pages + 1) / 2, fewest}), most);
  while (cols < most && drawer_of(cols) > H / 2) ++cols;
  return {cols, rows_of(cols), drawer_of(cols)};
}

static const Glass &glass_of(int width, int height, int dpi) {
  for (const auto &g : GLASSES)
    if (g.width == width && g.height == height && g.dpi == dpi) return g;
  assert(!"no such glass in the table");
  return GLASSES[0];
}
static dock_layout::Drawer on(const Glass &g, int pages) {
  ui::configure(g.dpi, "standard");
  return dock_layout::drawer(g.width, g.height, pages, g.line);
}

int main() {
  int changed = 0, cases = 0;
  for (const auto &g : GLASSES) {
    for (int pages = 1; pages <= 8; ++pages) {
      const auto d = on(g, pages);
      const auto was = before(g.width, g.height, pages, g.line);
      const int room = g.height - ui::touch_min();
      ++cases;
      // A finger's room of the page stays above the drawer, wherever two rows or one can leave it.
      if (d.height > room) {
        std::printf("%s, %d pages: the drawer is %d of %d px\n", g.name, pages, d.height, g.height);
        assert(d.rows == 1);  // one row is the least a drawer can be
        assert(!"no glass that ships has a drawer of one row that fills the glass");
      }
      // Where two rows left that room, nothing changed: the same columns, rows and height, to the pixel.
      if (was.height <= room) {
        assert(d.cols == was.cols && d.rows == was.rows && d.height == was.height);
      } else {
        ++changed;
        // Only two glasses, both small and stood up: the 3.5-inch boards at 165 dpi and the reTerminal Sticky.
        assert(g.height > g.width && ((g.width == 320 && g.dpi == 165) || (g.width == 480 && g.dpi == 235)));
        assert(was.rows == 2 && d.rows == 1);
        assert(d.views > 1);  // the pages that stood in the second row are a view further
      }
      // Every page has a place, and no view stands empty.
      assert(d.views * d.per_view() >= pages && (d.views - 1) * d.per_view() < pages);
      assert(d.rows == 1 || pages > d.cols);  // a second row only for pages that do not fit in the first
      // The pictures stand inside the drawer, in the glass's proportions, and the drawer is made of its parts.
      assert(d.cols * d.item_w + (d.cols - 1) * d.gap <= d.width - 2 * d.pad);
      assert(d.pic_w == d.item_w - 2 * d.inset && d.pic_h == d.pic_w * g.height / g.width);
      assert(d.band == d.rows * d.item_h + (d.rows - 1) * d.gap);
      assert(d.height == d.grab + d.band + (d.views > 1 ? d.dots_h : 0) + d.pad);
      // No picture under 13 mm but where a single one is all the drawer holds, and the drawer no wider than 12 cm.
      assert(d.cols == 1 || d.item_w >= ui::mm(13));
      assert(d.width == std::min(g.width, ui::mm(120)));
    }
  }
  // The glasses the change is for, as the real firmware logged them (tools/render/run.py --only dock, 2026-11-28):
  // a 3.5-inch board stood up had a drawer of 516 of its 480 px, a reTerminal Sticky stood up one of 822 of its 800.
  {
    const auto &g = glass_of(320, 480, 165);
    ui::configure(g.dpi, "standard");
    assert(before(g.width, g.height, 7, g.line).height == 516);
    const auto d = on(g, 7);
    assert(d.rows == 1 && d.cols == 2 && d.views == 4);
    assert(d.height <= g.height - ui::touch_min());
  }
  {
    const auto &g = glass_of(480, 800, 235);
    ui::configure(g.dpi, "standard");
    assert(before(g.width, g.height, 7, g.line).height == 822);
    const auto d = on(g, 7);
    assert(d.rows == 1 && d.cols == 2 && d.views == 4);
    assert(d.height <= g.height - ui::touch_min());
    // Two pages fit in its one row: no dots, no leafing.
    const auto two = on(g, 2);
    assert(two.rows == 1 && two.views == 1 && two.height == two.grab + two.item_h + two.pad);
  }
  // The same 3.5-inch board lying keeps its two rows of four, 274 of its 320 px: exactly a finger's room above it.
  {
    const auto &g = glass_of(480, 320, 165);
    const auto d = on(g, 7);
    assert(d.rows == 2 && d.cols == 4 && d.views == 1 && d.height == 274);
    assert(d.height == g.height - ui::touch_min());
  }
  // A 10.1-inch glass holds eight pages at once, two rows of four, within half the glass.
  {
    const auto &g = glass_of(1280, 800, 149);
    const auto d = on(g, 8);
    assert(d.rows == 2 && d.cols == 4 && d.views == 1 && d.height <= g.height / 2);
  }
  // One page is one picture, in every glass.
  for (const auto &g : GLASSES) {
    const auto d = on(g, 1);
    assert(d.rows == 1 && d.views == 1);
  }
  // Only small glasses stood up changed: the 3.5-inch boards and the Sticky.
  std::printf("dock layout: %d cases, %d of them a drawer that was higher than its glass left room for\n", cases, changed);
  assert(changed > 0);
  return 0;
}
