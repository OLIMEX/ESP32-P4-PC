#pragma once
// A robot vacuum's larger tile (docs/VACUUM.md, "A larger tile"): where its parts go. Pure arithmetic, free of LVGL and
// ESPHome, so tests/test_vacuum_tile.cpp checks it on a PC and tests/test_editor_parity.py holds the editor's port
// (web/src/model/vacuum-tile.ts) to it; module_vacuum_tile.cpp paints what it places.
//
// One line that never changes and one ground over it, as a player's tile has its cover over its line. The line stands
// at the bottom: the robot's icon, its name with its battery, its state, and the keys at the right (a word that opens
// the rooms, the second key, the first). The ground over it runs to the card's edges and holds one thing: the map,
// the rooms as icons, the routines as words, or the map with the rooms (as icons where they fit, else as words). How far a run is is a thin line on the seam
// between the two. Nothing stands in a frame of its own, and the cleaning mode is the card's.
//
// A narrow tile gives way in a fixed order: the word that opens the rooms, then the robot's icon with the battery; the
// name, the state and the keys stay. Rooms or routines that do not fit end in a last place that says "+N" and opens
// the card.
#include <algorithm>
#include <cmath>
#include <functional>
#include <string>
#include <vector>
#include "ui_scale.h"

namespace vacuum_tile {

struct Box {
  int x = 0, y = 0, w = 0, h = 0;
  bool empty() const { return w <= 0 || h <= 0; }
  bool has(int px, int py) const { return px >= x && py >= y && px < x + w && py < y + h; }
};
struct Place : Box { int index = 0; };
struct More : Box { int count = 0; };

// The board's faces as the tile writes with them: the name, the small text, the keys' icons, a room's large icon and
// the battery's icon; their line heights, and a width of a text in one of them.
enum Face { LABEL, SMALL, MINI, ICON, WATCH_ICON, FACES };
struct Measure {
  int line[FACES] = {21, 19, 30, 49, 21};
  int circle = 54;  // the tile's icon circle (TILE_ICON_SIZE)
  std::function<int(Face, const std::string &)> width;
};

// What the tile shows: its face, its content box, and what the robot has and says.
struct Input {
  std::string face;                  // map, rooms, routines, map_rooms
  int width = 0, height = 0;         // the tile's content
  std::vector<std::string> rooms, routines;
  bool map = false;                  // the robot's device has a map
  bool second = true;                // the robot has a second key now (vacuum_model::tile_second_key)
  std::string pill;                  // the word that opens the rooms on the card, "" for none
  std::string state;
  int battery = -1;                  // -1 when the robot says none
  int progress = -1;                 // -1 when it says none
  int radius = 22, pad = 12;         // the tile's corner and padding (TILE_RADIUS, TILE_PAD)
  int pad_top = -1;                  // the padding over the content where a low card keeps less of it; -1 for `pad`
};
struct Layout {
  Box foot;                          // the line: the whole width, at the bottom
  Box hero;                          // the ground over it, out to the card's edges (so from -pad)
  Box seam;                          // how far a run is, on the ground's lower edge; empty when the robot says none
  int seam_fill = 0;
  Box circle;                        // the robot's icon; empty where it gave way
  Box text;                          // the name and the state
  bool battery = false;              // the battery beside the name
  Box pill, second, first;
  Box inner;                         // the ground's room for its content
  Box map;
  std::vector<Place> rooms;
  bool words = false;                // the rooms as words (beside or under a map) instead of icons
  int room_circle = 0;
  bool big_icons = false;
  More more;
  std::vector<Place> routines;
  More routines_more;
};

// ---- The look's sizes, from the board's density (ui::px, ui::mm, ui::touch_min) ----
struct Metrics {
  bool large;
  int touch, gap, key, row;
};
inline Metrics metrics() {
  const bool large = ui::large();
  Metrics m{};
  m.large = large;
  m.touch = ui::touch_min();
  m.gap = ui::px(large ? 10 : 6);
  m.key = std::max(m.touch, ui::px(large ? 52 : 40));
  m.row = m.touch;
  return m;
}
inline int pill_w(const Measure &me, const Metrics &m, const std::string &word) { return me.width(LABEL, word) + 2 * (m.key * 42 / 100); }

// ---- Rooms as icons: a disc with the room's icon over its name ----
inline int widest(const Measure &me, const std::vector<std::string> &names) {
  int w = 0;
  for (const auto &n : names) w = std::max(w, me.width(SMALL, n));
  return w;
}
inline int disc_least(const Measure &me) { return me.line[MINI] + ui::px(12); }
inline int room_need_h(const Measure &me, const Metrics &m) { return std::max(disc_least(me) + ui::px(3) + me.line[SMALL], m.touch); }
struct Grid { int cols = 0, rows = 0, w = 0, h = 0, shown = 0; };
// Even rows, every place at least a name wide and a disc and a line high, no taller than 22 mm; a last "+N" for the rest.
inline Grid room_grid(const Measure &me, const Metrics &m, const std::vector<std::string> &rooms, Box r) {
  const int g = ui::px(6), count = static_cast<int>(rooms.size());
  const int need_w = std::max(widest(me, rooms) + ui::px(8), m.touch);
  const int need_h = room_need_h(me, m);
  const int cols_fit = std::max(0, (r.w + g) / (need_w + g)), rows_fit = std::max(0, (r.h + g) / (need_h + g));
  Grid best;
  if (!cols_fit || !rows_fit || !count) return best;
  double score = 1e9;
  for (int rows = 1; rows <= rows_fit; ++rows) {
    const int cols = (count + rows - 1) / rows;
    if (cols > cols_fit || cols * (rows - 1) >= count) continue;
    const int w = (r.w - (cols - 1) * g) / cols, h = std::min((r.h - (rows - 1) * g) / rows, ui::mm(22));
    const double a = static_cast<double>(w) / h, off = a > 1.2 ? a / 1.2 : 1.2 / a;
    if (off < score) { score = off; best = {cols, rows, w, h, count}; }
  }
  if (!best.cols) {
    const int cap = cols_fit * rows_fit;
    if (cap < 2) return Grid{};
    best = {cols_fit, rows_fit, (r.w - (cols_fit - 1) * g) / cols_fit, std::min((r.h - (rows_fit - 1) * g) / rows_fit, ui::mm(22)), cap - 1};
  }
  return best;
}
inline void rooms_in(Layout &l, const Measure &me, const Metrics &m, const std::vector<std::string> &rooms, Box r) {
  const Grid gr = room_grid(me, m, rooms, r);
  if (!gr.cols) return;
  const int g = ui::px(6), used = gr.rows * gr.h + (gr.rows - 1) * g, y0 = r.y + (r.h - used) / 2;
  auto at = [&](int i) { return Box{r.x + (i % gr.cols) * (gr.w + g), y0 + (i / gr.cols) * (gr.h + g), gr.w, gr.h}; };
  for (int i = 0; i < gr.shown; ++i) { Place p; static_cast<Box &>(p) = at(i); p.index = i; l.rooms.push_back(p); }
  if (gr.shown < static_cast<int>(rooms.size())) { static_cast<Box &>(l.more) = at(gr.shown); l.more.count = static_cast<int>(rooms.size()) - gr.shown; }
  l.room_circle = std::min({gr.w - ui::px(8), gr.h - me.line[SMALL] - ui::px(3), me.circle * 5 / 4});
  l.big_icons = l.room_circle >= me.line[ICON] + ui::px(10);
}

// ---- A list of words: the rooms beside or under a map, and the routines. Rows a finger high, side by side where the
// widest fits more than once; a last place says how many more ----
struct Words { std::vector<Place> shown; More more; };
inline Words words_in(const Metrics &m, int count, int need_w, Box r, int max_cols, int max_rows) {
  Words out;
  const int g = ui::px(6);
  const int fit = std::min(max_cols, std::max(0, (r.w + g) / (std::max(need_w, m.touch) + g)));
  const int rows_fit = std::min(max_rows, r.h / m.row), cap = fit * rows_fit;
  if (cap < 1 || count < 1) return out;
  // Where one place is all there is, it shows the first instead of a "+N" alone.
  const int shown = count <= cap ? count : std::max(1, cap - 1), places = std::min(cap, count);
  // Even rows: six words in two rows stand three and three, never four and two.
  const int rows = (places + fit - 1) / fit, cols = (places + rows - 1) / rows;
  const int cw = (r.w - (cols - 1) * g) / cols, y0 = r.y + (r.h - rows * m.row) / 2;
  auto at = [&](int i) { return Box{r.x + (i % cols) * (cw + g), y0 + (i / cols) * m.row, cw, m.row}; };
  for (int i = 0; i < shown; ++i) { Place p; static_cast<Box &>(p) = at(i); p.index = i; out.shown.push_back(p); }
  if (shown < count && shown < cap) { static_cast<Box &>(out.more) = at(shown); out.more.count = count - shown; }
  return out;
}
inline int room_word_w(const Measure &me, const std::vector<std::string> &rooms) { return widest(me, rooms) + ui::px(12); }
inline int routine_word_w(const Measure &me, const std::vector<std::string> &names) { return widest(me, names) + me.width(MINI, "M") + ui::px(20); }

// ---- The map and the rooms on one ground: side by side on a ground lying down, else the map over the rooms ----
inline void map_rooms_in(Layout &l, const Measure &me, const Metrics &m, const Input &in, Box r) {
  const int g = ui::px(8), count = static_cast<int>(in.rooms.size());
  if (!count) { if (in.map) l.map = r; return; }
  if (r.w * 5 >= r.h * 8) {
    // The map no wider than one and a half times its height. It takes three fifths of the width where every room
    // still stands beside it as an icon; else two fifths, and the rooms beside it are words in two columns.
    const int wide = std::min(r.w * 3 / 5, r.h * 3 / 2);
    const Box beside{r.x + wide + g, r.y, r.w - wide - g, r.h};
    if (room_grid(me, m, in.rooms, beside).shown >= count) {
      if (in.map) l.map = {r.x, r.y, wide, r.h};
      rooms_in(l, me, m, in.rooms, beside);
      return;
    }
    const int mw = std::min(r.w * 2 / 5, r.h * 3 / 2);
    const Box side{r.x + mw + g, r.y, r.w - mw - g, r.h};
    if (in.map) l.map = {r.x, r.y, mw, r.h};
    const Words ws = words_in(m, count, room_word_w(me, in.rooms), side, 2, 99);
    l.rooms = ws.shown; l.more = ws.more; l.words = true;
    return;
  }
  // Under the map: the rooms as icons where every one fits in at most two rows and the map keeps 16 mm of height,
  for (int rows = 1; rows <= 2; ++rows) {
    const int strip = rows * room_need_h(me, m) + (rows - 1) * ui::px(6);
    const Box under{r.x, r.y + r.h - strip, r.w, strip};
    if (r.h - strip - g < ui::mm(16) || room_grid(me, m, in.rooms, under).shown < count) continue;
    rooms_in(l, me, m, in.rooms, under);
    if (in.map) l.map = {r.x, r.y, r.w, r.h - strip - g};
    return;
  }
  // else as words: at most two rows, four side by side.
  const int need = room_word_w(me, in.rooms), gw = ui::px(6);
  const int cols = std::min(4, std::max(0, (r.w + gw) / (std::max(need, m.touch) + gw)));
  if (!cols) { if (in.map) l.map = r; return; }
  const int strip = std::min(2, (count + cols - 1) / cols) * m.row;
  const Words ws = words_in(m, count, need, {r.x, r.y + r.h - strip, r.w, strip}, 4, 2);
  l.rooms = ws.shown; l.more = ws.more; l.words = true;
  if (in.map) l.map = {r.x, r.y, r.w, r.h - strip - g};
}

// Where every part of the tile stands in its content box.
inline Layout plan(const Measure &me, const Input &in) {
  const Metrics m = metrics();
  Layout l;
  const int w = in.width, h = in.height;
  const int fh = std::max({me.circle, m.key, me.line[LABEL] + me.line[SMALL] + ui::px(2)});
  // The ground over the line, where the tile is tall enough for one; else the line alone, in the middle.
  const bool ground = h - fh - 2 * in.pad >= m.touch;
  l.foot = {0, ground ? h - fh : (h - fh) / 2, w, fh};
  if (ground) {
    // The ground from the card's own edges (its padding at the sides and at the top) down to a padding over the line;
    // its content a padding inside it.
    const int top = in.pad_top < 0 ? in.pad : in.pad_top;
    l.hero = {-in.pad, -top, w + 2 * in.pad, l.foot.y - in.pad + top};
    l.inner = {0, in.pad - top, w, l.foot.y - 3 * in.pad + top};
    if (in.progress >= 0 && (in.state == "cleaning" || in.state == "paused")) {
      const int sh = std::max(3, ui::px(4));
      l.seam = {l.hero.x, l.hero.y + l.hero.h - sh, l.hero.w, sh};
      l.seam_fill = l.seam.w * std::clamp(in.progress, 0, 100) / 100;
    }
  }
  // The keys at the right of the line, the first one last.
  const int ky = l.foot.y + (fh - m.key) / 2;
  l.first = {w - m.key, ky, m.key, m.key};
  if (in.second) l.second = {w - 2 * m.key - m.gap, ky, m.key, m.key};
  int left = in.second ? l.second.x : l.first.x;
  // What gives way on a narrow line: the word that opens the rooms, then the robot's icon with the battery.
  const int name_least = std::max(me.width(LABEL, "Vacuum"), ui::px(80)), tgap = ui::px(m.large ? 12 : 8);
  const bool icon = left - m.gap - me.circle - tgap >= name_least;
  const int tx = icon ? me.circle + tgap : 0;
  if (icon) l.circle = {0, l.foot.y + (fh - me.circle) / 2, me.circle, me.circle};
  l.battery = icon && in.battery >= 0;
  if (icon && ground && !in.pill.empty()) {
    const int pw = pill_w(me, m, in.pill);
    // The word leaves the name and a state with its numbers their room: twice the least a name takes.
    if (left - m.gap - pw - m.gap - tx >= 2 * name_least) { l.pill = {left - m.gap - pw, ky, pw, m.key}; left = l.pill.x; }
  }
  l.text = {tx, l.foot.y, left - m.gap - tx, fh};
  if (!ground) return l;
  if (in.face == "map") { if (in.map) l.map = l.inner; }
  else if (in.face == "rooms") rooms_in(l, me, m, in.rooms, l.inner);
  else if (in.face == "routines") {
    const Words ws = words_in(m, static_cast<int>(in.routines.size()), routine_word_w(me, in.routines), l.inner, 2, 99);
    l.routines = ws.shown; l.routines_more = ws.more;
  } else if (in.face == "map_rooms") map_rooms_in(l, me, m, in, l.inner);
  return l;
}

// What a tap at (x, y) of the content lands on: the two keys, the word that opens the rooms, a room, a routine, the
// "+N" places, else the tile's own tap (its card).
enum HitKind { HIT_NONE, HIT_FIRST, HIT_SECOND, HIT_PILL, HIT_ROOM, HIT_ROUTINE, HIT_MORE };
struct Hit { HitKind kind = HIT_NONE; int arg = 0; };
inline Hit hit(const Layout &l, int x, int y) {
  if (l.first.has(x, y)) return {HIT_FIRST, 0};
  if (!l.second.empty() && l.second.has(x, y)) return {HIT_SECOND, 0};
  if (!l.pill.empty() && l.pill.has(x, y)) return {HIT_PILL, 0};
  for (const auto &p : l.rooms) if (p.has(x, y)) return {HIT_ROOM, p.index};
  for (const auto &p : l.routines) if (p.has(x, y)) return {HIT_ROUTINE, p.index};
  if (!l.more.empty() && l.more.has(x, y)) return {HIT_MORE, 0};
  if (!l.routines_more.empty() && l.routines_more.has(x, y)) return {HIT_MORE, 1};
  return {};
}

}  // namespace vacuum_tile
