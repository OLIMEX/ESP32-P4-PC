// A robot vacuum's larger tile on the glass (docs/VACUUM.md, "A larger tile"), of the module vacuum_card (tier full):
// vacuum_tile.h places the parts, this file paints them and takes their taps.
//
// Three objects in the card's extra layer, each a card's padding larger than its content so the ground runs to the
// card's edges: a canvas under the map (the ground), the map's picture (the tile's own, the app paints it through the
// source vacuum:<entity> at the map's exact size, docs/PICTURES.md), and a canvas over it (the rooms, the routines, how
// far a run is, and the line with the robot's icon, name, state and keys). The canvas over it takes the finger: a part
// under it acts and is drawn pressed; anywhere else the tap is the card's own (its card opens).
//
// What a robot has decides what is drawn, as Home Assistant's own dialog does: its keys (vacuum_model::first_key,
// tile_second_key), its map, its rooms linked to areas, its routines. The rooms picked are the tile's own, for its
// robot, until they are cleaned or the robot is another. The cleaning mode is the card's.
//
// Compiled on its own, as module_vacuum_card.cpp is: on Xtensa the literal pool of one object file must stay within
// reach of all of its code.
#include "esphome/core/defines.h"
#ifdef SD_MOD_VACUUM_CARD
#include "esphome/core/log.h"
#include "runtime_tiles.h"
#include "draw_text.h"
#include "vacuum_tile.h"
#include "battery_status.h"

namespace runtime_tiles {
namespace vacuum_face {
namespace vt = vacuum_tile;
using vacuum_model::Key;

const char *const PLAY = "\U000F040A", *const PAUSE = "\U000F03E4", *const STOP = "\U000F04DB", *const DOCK = "\U000F05F8",
                  *const MORE = "\U000F01D8", *const AREA = "\U000F0FE6", *const ROBOT = "\U000F070D",
                  *const CHARGING = "\U000F0084";

struct View {
  std::string entity;          // the robot the picks are for
  std::vector<uint8_t> picks;  // rooms in the order of the taps
  vt::Input input;
  vt::Layout plan;
  vt::Hit pressed;             // the part under the finger, drawn pressed
  std::shared_ptr<const vacuum_model::Data> data;
};

// ---- What the robot has ----
inline const vacuum_model::Data *data_of(const Tile &t) { return t.extra().vacuum.get(); }
bool shows(const Tile &t) {
  return t.domain() == "vacuum" && (t.controls == "map" || t.controls == "rooms" || t.controls == "routines" || t.controls == "map_rooms");
}
static bool has_map(const Tile &t) {
  const auto *d = data_of(t);
  return d && d->has_map() && camera_supported() && (t.controls == "map" || t.controls == "map_rooms");
}
static vacuum_model::Can can_of(const Tile &t) { return vacuum_model::can(t.supported); }

// ---- Words and the board's faces ----
static const lv_font_t *face(vt::Face f) {
  switch (f) {
    case vt::LABEL: return label_font ? label_font : detail_font;
    case vt::SMALL: return small_font ? small_font : detail_font;
    case vt::MINI: return mini_icon_font ? mini_icon_font : detail_font;
    case vt::ICON: return tile_icon_font();
    default: return watch_icon_font ? watch_icon_font : (mini_icon_font ? mini_icon_font : detail_font);
  }
}
static vt::Measure measure() {
  vt::Measure m;
  for (int i = 0; i < vt::FACES; ++i) m.line[i] = lv_font_get_line_height(face(static_cast<vt::Face>(i)));
  m.circle = widgets[0].base_circle > 0 ? widgets[0].base_circle : ui::px(ui::large() ? 54 : 36);
  m.width = [](vt::Face f, const std::string &s) { return text_width(s, face(f)); };
  return m;
}
// A line that never leaves its box: too long ends in three dots, as a label of LVGL's does.
static std::string fit(vt::Face f, const std::string &s, int w) {
  const lv_font_t *font = face(f);
  if (w <= 0) return "";
  if (text_width(s, font) <= w) return s;
  std::string out = s;
  while (!out.empty()) {
    do out.pop_back(); while (!out.empty() && (static_cast<uint8_t>(out.back()) & 0xC0) == 0x80);
    if (!out.empty() && (static_cast<uint8_t>(out.back()) & 0x80)) { out.pop_back(); continue; }
    while (!out.empty() && out.back() == ' ') out.pop_back();
    if (text_width(out + "...", font) <= w) return out + "...";
  }
  return "";
}
static std::string room_glyph(uint32_t icon) {
  lv_font_glyph_dsc_t g;
  const lv_font_t *f = face(vt::MINI);
  return icon && f && lv_font_get_glyph_dsc(f, &g, icon, 0) ? tile_icon::utf8(icon) : AREA;
}
// Home Assistant's battery icon for the level, in tens (battery_status::LEVEL_GLYPHS, tile icons all of them).
static std::string battery_glyph(float level) {
  const int round = battery_status::tens(level);
  return tile_icon::utf8(battery_status::LEVEL_GLYPHS[round < 1 ? 1 : round > 10 ? 10 : round]);
}
static const char *key_icon(Key k) {
  switch (k) {
    case Key::PAUSE: return PAUSE;
    case Key::STOP: return STOP;
    case Key::DOCK: return DOCK;
    default: return PLAY;
  }
}
static std::string state_words(const Tile &t, const View &v) {
  const auto *d = v.data.get();
  // Why it stopped where the robot says, else Home Assistant's word.
  if (t.state == "error" && d && !d->error.empty()) return d->error;
  std::string words = vacuum_badge_text(t);
  // How far it is, and the room it is in.
  if ((t.state == "cleaning" || t.state == "paused") && v.input.progress >= 0) words += "  ·  " + screen_text::percent(v.input.progress);
  if (t.state == "cleaning" && !t.extra().room.empty()) words += "  ·  " + t.extra().room;
  return words;
}

// ---- Painting: the plan's boxes in the canvas's coordinates (the card's content) ----
struct Pen {
  lv_layer_t *layer;
  int ox, oy;
  void box(const vt::Box &b, uint32_t colour, int radius, int border = 0, uint32_t line = 0) const {
    if (b.empty()) return;
    lv_draw_rect_dsc_t d;
    lv_draw_rect_dsc_init(&d);
    d.bg_color = lv_color_hex(colour);
    d.bg_opa = LV_OPA_COVER;
    d.radius = radius;
    if (border) { d.border_width = border; d.border_color = lv_color_hex(line); d.border_opa = LV_OPA_COVER; }
    lv_area_t a{ox + b.x, oy + b.y, ox + b.x + b.w - 1, oy + b.y + b.h - 1};
    lv_draw_rect(layer, &d, &a);
  }
  // A key's ground, or the rail a row of keys stands on. Where its colour is the card's own it is a shape only by a
  // line around it: none on a glass that is lit, whose key is a shade away from its frame, and a rim on a glass of ink
  // (theme::shape_rim), where a room or a mode stood as a loose glyph without it.
  void key(const vt::Box &b, uint32_t colour, int radius) const {
    const bool paper = colour == theme::hex(theme::CARD) || colour == theme::hex(theme::TRACK);
    box(b, colour, radius, paper ? theme::shape_rim() : 0, theme::hex(theme::INK));
  }
  void text(vt::Face f, const std::string &s, int x, int y, int w, uint32_t colour, lv_text_align_t align = LV_TEXT_ALIGN_LEFT) const {
    const lv_font_t *font = face(f);
    if (s.empty() || w <= 0 || !font) return;
    lv_draw_label_dsc_t d;
    lv_draw_label_dsc_init(&d);
    d.font = font;
    d.color = lv_color_hex(colour);
    d.text = s.c_str();
    // The string here is often a temporary (fit(), std::to_string): draw_text::label has LVGL copy it.
    d.align = align;
    if (align == LV_TEXT_ALIGN_LEFT) d.flag = LV_TEXT_FLAG_EXPAND;
    const int h = lv_font_get_line_height(font);
    lv_area_t a{ox + x, oy + y, ox + x + w - 1, oy + y + h - 1};
    draw_text::label(layer, d, a);
  }
  // A glyph in the middle of a box.
  void glyph(vt::Face f, const std::string &g, const vt::Box &b, uint32_t colour) const {
    const lv_font_t *font = face(f);
    if (!font) return;
    text(f, g, b.x, b.y + (b.h - lv_font_get_line_height(font)) / 2, b.w, colour, LV_TEXT_ALIGN_CENTER);
  }
};
static View *view_of(lv_obj_t *canvas) {
  auto *extra = canvas ? lv_obj_get_parent(canvas) : nullptr;
  auto *owner = extra ? extra_owner(extra) : nullptr;
  return owner ? owner->vacuum_face : nullptr;
}
static const Tile *tile_of(lv_obj_t *canvas) {
  auto *extra = canvas ? lv_obj_get_parent(canvas) : nullptr;
  auto *owner = extra ? extra_owner(extra) : nullptr;
  return owner && owner->index < model.count ? &model.tiles[owner->index] : nullptr;
}
static uint32_t pressed(uint32_t colour, bool on) { return on ? theme::pressed(colour) : colour; }

// The canvases are a card's padding larger than its content on every side: the plan's boxes are the content's.
static Pen pen_of(lv_event_t *e, lv_obj_t *canvas, const View &v) {
  lv_area_t a;
  lv_obj_get_coords(canvas, &a);
  return Pen{lv_event_get_layer(e), a.x1 + v.input.pad, a.y1 + v.input.pad_top};
}

// Under the map: the ground, out to the card's edges, round where the card is.
static void draw_under(lv_event_t *e) {
  auto *canvas = static_cast<lv_obj_t *>(lv_event_get_current_target(e));
  runtime_tiles::CardScope look(canvas);  // drawn by LVGL, in its card's look (docs/THEME.md "A card's look")
  View *v = view_of(canvas);
  if (!v || v->plan.hero.empty()) return;
  const Pen pen = pen_of(e, canvas, *v);
  const vt::Box &h = v->plan.hero;
  const uint32_t track = theme::hex(theme::TRACK);
  const int r = std::min(v->input.radius, h.h / 2);
  pen.box(h, track, r);
  pen.box({h.x, h.y + r, h.w, h.h - r}, track, 0);
}

// Over the map: everything else.
static void draw_over(lv_event_t *e) {
  auto *canvas = static_cast<lv_obj_t *>(lv_event_get_current_target(e));
  runtime_tiles::CardScope look(canvas);  // drawn by LVGL, in its card's look (docs/THEME.md "A card's look")
  View *v = view_of(canvas);
  const Tile *tp = tile_of(canvas);
  if (!v || !tp) return;
  const Tile &t = *tp;
  const vt::Layout &l = v->plan;
  const Pen pen = pen_of(e, canvas, *v);
  const uint32_t ink = theme::hex(theme::INK), muted = theme::hex(theme::MUTED), card = theme::hex(theme::CARD),
                 track = theme::hex(theme::TRACK), slate = theme::hex(theme::SLATE), accent = theme::hex(theme::ACCENT),
                 on_accent = theme::hex(theme::ON_ACCENT), off = theme::hex(theme::OFF);
  const bool live = fresh() && t.available();
  const int lh = lv_font_get_line_height(face(vt::LABEL)), sh = lv_font_get_line_height(face(vt::SMALL));
  const auto *d = v->data.get();

  // ---- The ground: one thing ----
  // The map is the picture's own; a robot without its map shows itself. Nothing is written over the map: the room the
  // robot is in stands in the state.
  if ((v->input.face == "map" || v->input.face == "map_rooms") && l.map.empty() && l.rooms.empty() && l.more.empty())
    pen.glyph(vt::ICON, ROBOT, l.inner, slate);
  // The rooms: a disc with its icon over its name, or its name alone beside a map; picked in blue with its place in
  // the order.
  const vt::Face room_icon = l.big_icons ? vt::ICON : vt::MINI;
  const int n = sh + ui::px(2);
  for (const auto &p : l.rooms) {
    if (!d || p.index >= static_cast<int>(d->rooms.size())) continue;
    const int at = vacuum_model::place(v->picks, static_cast<uint8_t>(p.index));
    const bool down = v->pressed.kind == vt::HIT_ROOM && v->pressed.arg == p.index;
    const std::string order = std::to_string(at);
    if (l.words) {
      if (down) pen.box(p, theme::pressed(track), p.h / 2);
      int x = p.x + ui::px(6);
      if (at) {
        const vt::Box disc{x, p.y + (p.h - n) / 2, n, n};
        pen.box(disc, accent, n / 2);
        pen.text(vt::SMALL, order, disc.x, disc.y + (n - sh) / 2, n, on_accent, LV_TEXT_ALIGN_CENTER);
        x += n + ui::px(5);
      }
      const int room = p.x + p.w - ui::px(6) - x;
      pen.text(vt::SMALL, fit(vt::SMALL, d->rooms[p.index].name, room), x, p.y + (p.h - sh) / 2, room, ink);
      continue;
    }
    const int c = l.room_circle, top = p.y + (p.h - c - ui::px(3) - sh) / 2;
    const vt::Box disc{p.x + (p.w - c) / 2, top, c, c};
    pen.key(disc, pressed(at ? accent : card, down), c / 2);
    pen.glyph(room_icon, room_glyph(d->rooms[p.index].icon), disc, at ? on_accent : slate);
    pen.text(vt::SMALL, fit(vt::SMALL, d->rooms[p.index].name, p.w - ui::px(4)), p.x + ui::px(2), top + c + ui::px(3), p.w - ui::px(4), ink, LV_TEXT_ALIGN_CENTER);
    if (at) {
      const vt::Box badge{disc.x + c - n * 3 / 4, disc.y - n / 4, n, n};
      pen.box(badge, card, n / 2, 2, accent);
      pen.text(vt::SMALL, order, badge.x, badge.y + (n - sh) / 2, n, accent, LV_TEXT_ALIGN_CENTER);
    }
  }
  if (!l.more.empty()) {
    // The rest are on the card: a pick among them says so in blue.
    bool hides = false;
    for (uint8_t k : v->picks) hides = hides || k >= l.rooms.size();
    const bool down = v->pressed.kind == vt::HIT_MORE && v->pressed.arg == 0;
    const std::string words = "+" + std::to_string(l.more.count);
    if (l.words) {
      if (down) pen.box(l.more, theme::pressed(track), l.more.h / 2);
      pen.text(vt::SMALL, words, l.more.x + ui::px(6), l.more.y + (l.more.h - sh) / 2, l.more.w - ui::px(12), hides ? accent : muted);
    } else {
      const int c = l.room_circle, top = l.more.y + (l.more.h - c - ui::px(3) - sh) / 2;
      const vt::Box disc{l.more.x + (l.more.w - c) / 2, top, c, c};
      pen.box(disc, pressed(card, down), c / 2, hides ? 2 : theme::shape_rim(), hides ? accent : ink);
      pen.glyph(room_icon, MORE, disc, hides ? accent : slate);
      pen.text(vt::SMALL, words, l.more.x, top + c + ui::px(3), l.more.w, hides ? accent : muted, LV_TEXT_ALIGN_CENTER);
    }
  }
  // A robot that cleans by area with no room linked yet: Home Assistant's own words, which the card explains.
  if (v->input.face == "rooms" && d && d->rooms.empty() && !l.inner.empty())
    pen.text(vt::SMALL, fit(vt::SMALL, tr(txt::vacuum_no_rooms), l.inner.w), l.inner.x, l.inner.y + (l.inner.h - sh) / 2, l.inner.w, muted, LV_TEXT_ALIGN_CENTER);
  // The routines: a play mark and the name; a tap runs one.
  const int mark = text_width(PLAY, face(vt::MINI));
  for (const auto &p : l.routines) {
    if (!d || p.index >= static_cast<int>(d->routines.size())) continue;
    if (v->pressed.kind == vt::HIT_ROUTINE && v->pressed.arg == p.index) pen.box(p, theme::pressed(track), p.h / 2);
    const int tx = p.x + ui::px(4) + mark + ui::px(8), room = p.x + p.w - ui::px(6) - tx;
    pen.glyph(vt::MINI, PLAY, {p.x + ui::px(4), p.y, mark, p.h}, slate);
    pen.text(vt::SMALL, fit(vt::SMALL, d->routines[p.index].name, room), tx, p.y + (p.h - sh) / 2, room, ink);
  }
  if (!l.routines_more.empty()) {
    const auto &p = l.routines_more;
    if (v->pressed.kind == vt::HIT_MORE && v->pressed.arg == 1) pen.box(p, theme::pressed(track), p.h / 2);
    pen.text(vt::SMALL, "+" + std::to_string(p.count), p.x + ui::px(6), p.y + (p.h - sh) / 2, p.w - ui::px(12), muted);
  }
  // How far the run is, on the seam: the way still to go a hairline, the way done the thick part, so a glass of ink,
  // where both are ink, says it too. Blue while it cleans and grey while it waits.
  if (!l.seam.empty()) {
    const int hair = std::min(theme::hairline(), l.seam.h - 2);
    pen.box({l.seam.x, l.seam.y + l.seam.h - hair, l.seam.w, hair}, theme::hex(theme::LINE), 0);
    pen.box({l.seam.x, l.seam.y, l.seam_fill, l.seam.h}, t.state == "cleaning" ? accent : off, 0);
  }

  // ---- The line: the circle as every tile has it, the name with the battery, the state, the keys ----
  const bool error = t.state == "error";
  const uint32_t state_colour = error ? theme::ha::RED : t.active() ? tile_controls::accent(t) : theme::STATE_OFF;
  if (!l.circle.empty()) {
    pen.box(l.circle, t.available() ? theme::field(state_colour, 38) : track, l.circle.w / 2);
    pen.glyph(vt::ICON, icon_for(t), l.circle, t.available() ? theme::icon(state_colour) : off);
  }
  const int ty = l.text.y + (l.text.h - lh - ui::px(2) - sh) / 2;
  int name_w = l.text.w;
  std::string level;
  if (l.battery && std::isfinite(t.battery)) {
    level = screen_text::percent(static_cast<int>(std::lround(t.battery)));
    name_w -= ui::px(8) + text_width("M", face(vt::WATCH_ICON)) + ui::px(3) + text_width(level, face(vt::SMALL));
  }
  const std::string name = fit(vt::LABEL, t.name.empty() ? t.entity : t.name, std::max(name_w, 0));
  pen.text(vt::LABEL, name, l.text.x, ty, l.text.w, ink);
  if (!level.empty() && name_w > 0) {
    const std::string icon = t.extra().charging ? CHARGING : battery_glyph(t.battery);
    const uint32_t colour = t.extra().charging ? theme::foreground(theme::ha::CHARGING) : t.battery <= 20 ? theme::foreground(theme::ha::RED) : slate;
    const int x = l.text.x + text_width(name, face(vt::LABEL)) + ui::px(8), iw = text_width(icon, face(vt::WATCH_ICON));
    pen.glyph(vt::WATCH_ICON, icon, {x, ty, iw, lh}, colour);
    pen.text(vt::SMALL, level, x + iw + ui::px(3), ty + (lh - sh) / 2, l.text.x + l.text.w - x - iw, muted);
  }
  std::string words = state_words(t, *v);
  if (error && text_width(words, face(vt::SMALL)) > l.text.w) words = tr(txt::ha_vacuum_error);
  pen.text(vt::SMALL, fit(vt::SMALL, words, l.text.w), l.text.x, ty + lh + ui::px(2), l.text.w, error ? theme::foreground(theme::ha::RED) : muted);
  // The keys: a robot that is not there has none. The word that opens the rooms and the second key stand quiet on
  // grey, the first in blue, with the rooms picked on it.
  if (!t.available()) return;
  const auto can = can_of(t);
  const Key first = vacuum_model::first_key(t.state, can), second = vacuum_model::tile_second_key(t.state, can);
  const bool wait = t.loading(esphome::millis()) || !live;
  if (!l.pill.empty()) {
    pen.key(l.pill, pressed(track, v->pressed.kind == vt::HIT_PILL), l.pill.h / 2);
    pen.text(vt::LABEL, v->input.pill, l.pill.x, l.pill.y + (l.pill.h - lh) / 2, l.pill.w, ink, LV_TEXT_ALIGN_CENTER);
  }
  if (!l.second.empty() && second != Key::NONE) {
    pen.key(l.second, pressed(track, v->pressed.kind == vt::HIT_SECOND), l.second.h / 2);
    pen.glyph(vt::MINI, key_icon(second), l.second, wait ? muted : ink);
  }
  if (first != Key::NONE) {
    pen.box(l.first, wait ? off : pressed(accent, v->pressed.kind == vt::HIT_FIRST), l.first.h / 2);
    pen.glyph(vt::MINI, key_icon(first), l.first, on_accent);
    if (first == Key::START && !v->picks.empty() && (v->input.face == "rooms" || v->input.face == "map_rooms")) {
      const int b = std::max(sh, l.first.h * 2 / 5);
      const vt::Box badge{l.first.x + l.first.w - b, l.first.y, b, b};
      pen.box(badge, card, b / 2, 2, accent);
      pen.text(vt::SMALL, std::to_string(v->picks.size()), badge.x, badge.y + (b - sh) / 2, b, accent, LV_TEXT_ALIGN_CENTER);
    }
  }
}

// ---- The finger ----
static Widgets *owner_of(lv_obj_t *canvas) {
  auto *extra = canvas ? lv_obj_get_parent(canvas) : nullptr;
  return extra ? extra_owner(extra) : nullptr;
}
static vt::Hit hit_at(Widgets &w, lv_obj_t *canvas) {
  View *v = w.vacuum_face;
  auto *input = lv_indev_active();
  if (!v || !input) return {};
  lv_point_t p;
  lv_indev_get_point(input, &p);
  lv_area_t a;
  lv_obj_get_coords(canvas, &a);
  return vt::hit(v->plan, p.x - a.x1 - v->input.pad, p.y - a.y1 - v->input.pad_top);
}
static void finger(lv_event_t *e) {
  auto *canvas = static_cast<lv_obj_t *>(lv_event_get_current_target(e));
  Widgets *w = owner_of(canvas);
  if (!w || !w->vacuum_face || !w->tile) return;
  View &v = *w->vacuum_face;
  const lv_event_code_t code = lv_event_get_code(e);
  if (code == LV_EVENT_PRESSED) {
    // A part shows its own press; anywhere else the card does, as every card.
    v.pressed = hit_at(*w, canvas);
    if (v.pressed.kind == vt::HIT_NONE) lv_obj_add_state(w->tile, LV_STATE_PRESSED);
    lv_obj_invalidate(canvas);
    return;
  }
  if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
    if (v.pressed.kind == vt::HIT_NONE) lv_obj_remove_state(w->tile, LV_STATE_PRESSED);
    v.pressed = {};
    lv_obj_invalidate(canvas);
    return;
  }
  // A tap beside the parts and every hold are the card's own: its card opens.
  if (code == LV_EVENT_LONG_PRESSED || hit_at(*w, canvas).kind == vt::HIT_NONE) {
    lv_obj_send_event(w->tile, code, nullptr);
    return;
  }
  if (code == LV_EVENT_SHORT_CLICKED && w->index < model.count) card_tap(*w, model.tiles[w->index]);
}

// ---- Drawing the face ----
static lv_obj_t *canvas(lv_obj_t *parent, lv_event_cb_t draw, bool takes_finger) {
  auto *o = lv_obj_create(parent);
  lv_obj_remove_style_all(o);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  if (takes_finger) {
    lv_obj_add_flag(o, LV_OBJ_FLAG_CLICKABLE);
    for (auto code : {LV_EVENT_PRESSED, LV_EVENT_RELEASED, LV_EVENT_PRESS_LOST, LV_EVENT_SHORT_CLICKED, LV_EVENT_LONG_PRESSED})
      lv_obj_add_event_cb(o, finger, code, nullptr);
  } else {
    lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE);
  }
  lv_obj_add_event_cb(o, draw, LV_EVENT_DRAW_MAIN, nullptr);
  return o;
}
void release(Widgets &w) {
  delete w.vacuum_face;
  w.vacuum_face = nullptr;
}
static void replan(Widgets &w, const Tile &t, int width, int height) {
  View &v = *w.vacuum_face;
  const auto *d = data_of(t);
  v.data = t.extra().vacuum;
  vt::Input &in = v.input;
  in = vt::Input();
  in.face = t.controls;
  in.width = width;
  in.height = height;
  if (d) {
    for (const auto &r : d->rooms) in.rooms.push_back(r.name);
    for (const auto &r : d->routines) in.routines.push_back(r.name);
  }
  // Cleaning per room only where the robot can (Home Assistant's CLEAN_AREA).
  if (!can_of(t).by_area) in.rooms.clear();
  in.map = has_map(t);
  in.second = t.available() && vacuum_model::tile_second_key(t.state, can_of(t)) != Key::NONE;
  // Beside a map alone, a word opens the rooms on the card, where the robot cleans by area.
  if (in.face == "map" && d && can_of(t).by_area && d->by_room()) in.pill = tr(txt::vacuum_by_room);
  in.state = t.state;
  in.battery = std::isfinite(t.battery) ? static_cast<int>(std::lround(t.battery)) : -1;
  in.progress = d && (t.state == "cleaning" || t.state == "paused") ? d->progress : -1;
  in.radius = lv_obj_get_style_radius(w.tile, LV_PART_MAIN);
  in.pad = lv_obj_get_style_pad_left(w.tile, LV_PART_MAIN);
  // A low card keeps less padding over and under its content (pad_vertical): the ground reaches the card's edge there.
  in.pad_top = lv_obj_get_style_pad_top(w.tile, LV_PART_MAIN);
  v.plan = vt::plan(measure(), in);
}
void render(Widgets &w, const Tile &t, int width, int height) {
  begin_extra(w, "vacuum_tile", width, height);
  if (!w.vacuum_face) w.vacuum_face = new View();
  View &v = *w.vacuum_face;
  // The picks are the robot's: another robot in this slot starts without any, rooms gone are dropped.
  if (v.entity != t.entity) { v.entity = t.entity; v.picks.clear(); v.pressed = {}; }
  if (const auto *d = data_of(t)) vacuum_model::keep_valid(v.picks, d->rooms.size());
  auto *&under = w.parts[0];
  auto *&map = w.parts[1];
  auto *&over = w.parts[2];
  if (!under) under = canvas(w.extra, draw_under, false);
#if LV_USE_IMAGE
  if (!map) {
    map = lv_image_create(w.extra);
    lv_obj_remove_flag(map, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_flag(map, LV_OBJ_FLAG_HIDDEN);
  }
#endif
  if (!over) over = canvas(w.extra, draw_over, true);
  replan(w, t, width, height);
  // The ground runs to the card's edges: the canvases take the card's padding too, and the layer shows them there.
  const int pad = v.input.pad, top = v.input.pad_top;
  for (auto *o : {under, over}) { lv_obj_set_pos(o, -pad, -top); lv_obj_set_size(o, width + 2 * pad, height + 2 * top); }
  lv_obj_add_flag(w.extra, LV_OBJ_FLAG_OVERFLOW_VISIBLE);
  lv_obj_refresh_ext_draw_size(w.extra);
  picture_place(w, t);
  lv_obj_invalidate(under);
  lv_obj_invalidate(over);
}

// ---- The map's picture ----
bool map_place(const Widgets &w, int &x, int &y, int &width, int &height) {
  if (!w.vacuum_face || w.vacuum_face->plan.map.empty()) return false;
  const auto &m = w.vacuum_face->plan.map;
  x = m.x; y = m.y; width = m.w; height = m.h;
  return true;
}
lv_obj_t *picture(const Widgets &w) { return w.vacuum_face && w.extra_mode == "vacuum_tile" ? w.parts[1] : nullptr; }
void picture_place(Widgets &w, const Tile &t) {
#if LV_USE_IMAGE
  lv_obj_t *image = picture(w);
  if (!image) return;
  const auto &m = w.vacuum_face->plan.map;
  const bool mine = !m.empty() && tile_picture::belongs(w.art_key, w.index, t.entity);
  lv_image_dsc_t *src = mine ? picture_of(w.art_key) : nullptr;
  // Until the robot's next map is here the tile keeps the one it shows of the same place.
  if (!src && mine && pictures_kept()) {
    auto *held = pictures.holder(static_cast<const lv_image_dsc_t *>(lv_image_get_src(image)));
    if (held && tile_picture::place_of(held->key) == tile_picture::place_of(w.art_key)) src = &held->image;
  }
  if (!src) {
    lv_image_set_src(image, nullptr);
    lv_obj_add_flag(image, LV_OBJ_FLAG_HIDDEN);
    return;
  }
  if (lv_image_get_src(image) != src) lv_image_set_src(image, src);
  const int pw = src->header.w, ph = src->header.h;
  lv_obj_set_pos(image, m.x + (m.w - pw) / 2, m.y + (m.h - ph) / 2);
  lv_obj_set_size(image, pw, ph);
  lv_obj_remove_flag(image, LV_OBJ_FLAG_HIDDEN);
  lv_obj_invalidate(image);
#else
  (void) w; (void) t;
#endif
}

std::string describe(const Widgets &w) {
  const View *v = w.vacuum_face;
  auto *over = w.extra_mode == "vacuum_tile" ? w.parts[2] : nullptr;
  if (!v || !over) return "";
  lv_area_t a;
  lv_obj_get_coords(over, &a);
  std::string out = v->input.face + "|";
  auto add = [&](int kind, int arg, const vt::Box &b) {
    if (b.empty()) return;
    out += std::to_string(kind) + ":" + std::to_string(arg) + "@" + std::to_string(a.x1 + v->input.pad + b.x + b.w / 2) + "," +
           std::to_string(a.y1 + v->input.pad_top + b.y + b.h / 2) + ";";
  };
  const auto &l = v->plan;
  add(vt::HIT_FIRST, 0, l.first);
  add(vt::HIT_SECOND, 0, l.second);
  for (const auto &r : l.rooms) add(vt::HIT_ROOM, r.index, r);
  for (const auto &r : l.routines) add(vt::HIT_ROUTINE, r.index, r);
  add(vt::HIT_MORE, 0, l.more);
  add(vt::HIT_MORE, 1, l.routines_more);
  add(vt::HIT_PILL, 0, l.pill);
  out += "|picks=";
  for (uint8_t k : v->picks) out += std::to_string(k) + ",";
  out += "|map=" + std::to_string(l.map.x) + "," + std::to_string(l.map.y) + "," + std::to_string(l.map.w) + "," + std::to_string(l.map.h);
  return out;
}

// ---- A tap on a part ----
bool card_tap(Widgets &w, const Tile &tile) {
  View *v = w.vacuum_face;
  auto *over = w.parts[2];
  if (!v || !over || w.index >= model.count) return false;
  const vt::Hit h = hit_at(w, over);
  if (h.kind == vt::HIT_NONE) return false;
  const uint32_t now = esphome::millis();
  Tile &t = model.tiles[w.index];
  (void) tile;
  // The guard every key has: a second tap of one contact, drift and bounce go (touch_guard).
  if (!allowed(now, 3200 + static_cast<int>(w.index) * 8 + static_cast<int>(h.kind), t.entity)) return true;
  if (h.kind == vt::HIT_MORE) { hold_card(w.index); return true; }
  // The word beside the map: the card, on its rooms.
  if (h.kind == vt::HIT_PILL) { hold_card(w.index); vacuum_card::open_rooms(); return true; }
  if (!fresh() || !t.available() || t.waiting(now)) return true;
  const auto *d = v->data.get();
  const auto can = can_of(t);
  switch (h.kind) {
    case vt::HIT_ROOM:
      vacuum_model::toggle(v->picks, static_cast<uint8_t>(h.arg));
      break;
    case vt::HIT_ROUTINE:
      if (d && h.arg < static_cast<int>(d->routines.size())) action("button.press", d->routines[h.arg].entity);
      break;
    case vt::HIT_FIRST: {
      const Key k = vacuum_model::first_key(t.state, can);
      // Start with rooms picked cleans those, in the order of the taps (vacuum.clean_area, Home Assistant 2026.3+).
      if (k == Key::START && !v->picks.empty() && can.by_area && d) {
        const std::string areas = vacuum_model::areas_template(*d, v->picks);
        if (!areas.empty()) action_template("vacuum.clean_area", t.entity, "cleaning_area_id", areas);
        v->picks.clear();
      } else if (k != Key::NONE) {
        action(vacuum_model::service(k), t.entity);
      }
      break;
    }
    case vt::HIT_SECOND: {
      const Key k = vacuum_model::tile_second_key(t.state, can);
      if (k != Key::NONE) action(vacuum_model::service(k), t.entity);
      break;
    }
    default: break;
  }
  ESP_LOGI("vacuum", "tile %u: part %d (%d)", (unsigned) w.index, static_cast<int>(h.kind), h.arg);
  replan(w, t, v->input.width, v->input.height);
  lv_obj_invalidate(over);
  return true;
}

}  // namespace vacuum_face
}  // namespace runtime_tiles
#endif
