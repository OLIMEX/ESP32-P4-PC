// The dock (module dock, tier full; docs/MODULES.md). Up from the bottom edge opens a drawer along
// the bottom of the glass with every page as a small picture and its name under it, two rows of them, or one where two
// would leave no room of the page above the drawer (a small glass stood up); a tap on one goes there, a tap above the
// drawer or a drag down closes it. A lite screen goes home on that swipe, as it always did, and compiles none of this.
//
// Each direction has one meaning: up and down open and close the drawer, sideways leafs through the pages when they
// do not all fit, one drawer's width at a time with a dot for each. The pictures are as large as the glass allows:
// all pages at once where they fit at a readable size (a ten-inch glass holds eight), fewer and leafing on a small
// one. How many stand side by side, in how many rows and how high the drawer comes out is dock_layout.h's, which
// tests/test_dock_layout.cpp runs on every glass that has a Dock; this file draws it and moves it. The drawer rides on the finger as an iOS sheet does, and only the drawer moves: no scale, no fade, so the
// software renderer draws the drawer's own area for each frame of the way and not the whole glass. Let go, it goes on
// at the finger's speed (screen_motion::settle). The dim behind it changes in one step, on the pixels that are on the glass
// where a board has a frame buffer (dim_on_glass), and otherwise through LVGL once the drawer stands open (dim).
//
// The pictures are drawn from the model, not from the cards: a kept page is drawn only while it is on the glass
// (docs/KEPT_PAGES.md), so a page's picture is its grid, each tile a rounded block in the colour its tile has now.
// Included by runtime_tiles.h where the touch code needs it. ESPHome also puts every header of the component into
// main.cpp on its own: there the site is not defined and this file is empty.
#if defined(SD_MOD_DOCK) && defined(SMART_DISPLAY_MODULE_SITE) && !defined(SMART_DISPLAY_MODULE_DOCK)
#define SMART_DISPLAY_MODULE_DOCK
#include "dock_layout.h"
#include "screen_motion.h"
namespace dock {
using namespace runtime_tiles;

inline lv_obj_t *root = nullptr;
// The drawer on its way out: it slides down, then goes. A new swipe up meanwhile deletes it at once.
inline lv_obj_t *leaving = nullptr;
inline lv_obj_t *drawer = nullptr, *strip = nullptr, *dots = nullptr;
inline int drawer_h = 0, views = 1, glass_w = 0, below = 0, corner = 0;

constexpr uint32_t RISE_MS = 260, LEAVE_MS = 200, BACK_MS = 200;
// After a finger let go of a drawer it carried up: the rest of the way, at most this long for the whole drawer.
constexpr uint32_t SETTLE_MS = 260;
// However little of the way is left.
constexpr uint32_t SHORTEST_MS = 120;
constexpr lv_opa_t DIM = LV_OPA_50;
// How strong the dim stands over the page: DIM where the glass shows a shade, and solid on a glass of ink, where half
// a black is a raster through every word under it (theme::solid).
inline lv_opa_t dim_of(bool on) { return on ? theme::solid(DIM) : LV_OPA_TRANSP; }

inline bool open() { return root != nullptr; }

// The dim on the pixels that are on the glass, past LVGL (screen_motion::dim): LVGL keeps no picture of what it drew, so to dim
// the page it would draw every tile again, tens of milliseconds in which the drawer stands still and no finger is read.
// LVGL then learns the new dim with its invalidation off, so it goes on drawing what changes under the dim as it should
// and draws nothing now. The drawer's own rectangle is left alone; only its rounded corners, where the page shows, are
// drawn again, and so is whatever lies over the dim. False when the glass cannot (no frame buffer, a stream writing it).
inline bool dim_on_glass(bool on) {
  if (!root || !drawer) return false;
  const lv_opa_t opa = dim_of(on);
  if (lv_obj_get_style_bg_opa(root, LV_PART_MAIN) == opa) return true;
  lv_obj_update_layout(lv_layer_top());
  lv_area_t a;
  lv_obj_get_coords(drawer, &a);  // where it stands now, its translation included
  const glass::Rect keep{a.x1, a.y1, lv_area_get_width(&a), std::min<int>(overlay_card::screen_height(), a.y2 + 1) - a.y1};
  if (!screen_motion::dim(root, DIM, keep, on)) return false;
  screen_motion::quietly(root, [&] { lv_obj_set_style_bg_opa(root, opa, 0); });
  const int r = corner;
  for (lv_area_t c : {lv_area_t{a.x1, a.y1, a.x1 + r - 1, a.y1 + r - 1}, lv_area_t{a.x2 - r + 1, a.y1, a.x2, a.y1 + r - 1},
                      lv_area_t{a.x1, a.y2 - r + 1, a.x1 + r - 1, a.y2}, lv_area_t{a.x2 - r + 1, a.y2 - r + 1, a.x2, a.y2}})
    lv_obj_invalidate_area(root, &c);
  return true;
}
// While the drawer moves only the drawer is drawn: the dim behind it is a full-glass layer, and a dim that changed on
// every frame had the software renderer draw the whole glass, every tile under it, for every frame of the way. So the
// glass dims in one step, and clears in one step before the drawer leaves: on the glass itself where it can, else
// through LVGL, a whole redraw that waits until the drawer stands open.
inline void dim(bool on) {
  if (!root) return;
  const lv_opa_t opa = dim_of(on);
  if (lv_obj_get_style_bg_opa(root, LV_PART_MAIN) == opa || dim_on_glass(on)) return;
  lv_obj_set_style_bg_opa(root, opa, 0);
}
inline void settled(lv_anim_t *) { dim(true); }
inline void set_rise(void *o, int32_t v) { lv_obj_set_style_translate_y(static_cast<lv_obj_t *>(o), v, 0); }
inline void animate(lv_obj_t *o, lv_anim_exec_xcb_t exec, int32_t from, int32_t to, uint32_t ms, uint32_t delay,
                    lv_anim_path_cb_t path, lv_anim_completed_cb_t done = nullptr) {
  lv_anim_t a;
  lv_anim_init(&a);
  lv_anim_set_var(&a, o);
  lv_anim_set_exec_cb(&a, exec);
  lv_anim_set_values(&a, from, to);
  lv_anim_set_duration(&a, ms);
  lv_anim_set_delay(&a, delay);
  lv_anim_set_path_cb(&a, path);
  if (done) lv_anim_set_completed_cb(&a, done);
  exec(o, from);
  screen_motion::start(&a);
}
// The rest of the way after a finger let go, starting at its speed: `speed` in px a second, down positive.
inline void carry(int32_t from, int32_t to, int speed, uint32_t longest, lv_anim_completed_cb_t done = nullptr) {
  screen_motion::settle(drawer, set_rise, from, to, to < from ? -speed : speed, drawer_h, SHORTEST_MS, longest, done);
}
// The drawer is off the glass: its Dock goes.
inline void gone(lv_anim_t *a) {
  auto *o = lv_obj_get_parent(static_cast<lv_obj_t *>(a->var));
  if (o == leaving) leaving = nullptr;
  lv_obj_delete_async(o);
}
inline void drop_leaving() {
  if (!leaving) return;
  lv_anim_delete(leaving, nullptr);
  if (auto *d = lv_obj_get_child(leaving, 0)) lv_anim_delete(d, nullptr);
  lv_obj_delete(leaving);
  leaving = nullptr;
}
// The finger that opened the Dock from the bottom edge carries the drawer for the rest of its touch: the drawer's top
// stays under it, as a phone's sheet does, instead of rising by itself once the swipe was recognised. Fed from the
// touchscreen's own reports (touch_input::edge_move), not from LVGL, which waits for the release after an edge swipe.
struct Lift {
  bool on = false;
  int start_y = 0, last_y = 0, speed = 0;  // speed in px a second, down positive
  uint32_t last_ms = 0;
};
inline Lift lift;
inline bool lifting() { return lift.on && drawer; }

// Down and off the glass from wherever the drawer is now (a drag may have taken it part of the way), at the speed the
// finger let it go (px a second, down positive): the dim goes at once, then only the drawer moves.
inline void close_at(int speed) {
  lift.on = false;
  if (!root) return;
  drop_leaving();
  dim(false);
  leaving = root;
  root = nullptr;
  lv_obj_remove_flag(leaving, LV_OBJ_FLAG_CLICKABLE);
  if (drawer) {
    lv_anim_delete(drawer, nullptr);
    lv_obj_remove_flag(drawer, LV_OBJ_FLAG_CLICKABLE);
    carry(lv_obj_get_style_translate_y(drawer, LV_PART_MAIN), drawer_h, speed, LEAVE_MS, gone);
  } else {
    lv_obj_delete_async(leaving);
    leaving = nullptr;
  }
  drawer = strip = dots = nullptr;
}
inline void close() { close_at(0); }

// A finger that moves down over the drawer takes it along; let go past a quarter of its height, or with a flick, it
// closes, else it settles back. Sideways is the strip's, which LVGL scrolls; a drag never picks a page.
struct Drag {
  bool down = false, dragging = false, decided = false;
  int start_x = 0, start_y = 0, last_y = 0, offset = 0, speed = 0;
  uint32_t last_ms = 0;
};
inline Drag drag;
inline lv_point_t point() {
  lv_point_t p{0, 0};
  if (auto *indev = lv_indev_active()) lv_indev_get_point(indev, &p);
  return p;
}
inline void follow(int offset) {
  drag.offset = std::max(0, offset);
  // The dim stays as it is while the finger has the drawer: only the drawer is drawn again (dim).
  lv_obj_set_style_translate_y(drawer, drag.offset, 0);
}
inline void on_drag(lv_event_t *e) {
  if (!root || !drawer) return;
  const auto code = lv_event_get_code(e);
  const lv_point_t p = point();
  if (code == LV_EVENT_PRESSED) {
    drag = Drag{};
    drag.down = true;
    drag.start_x = p.x; drag.start_y = drag.last_y = p.y;
    drag.last_ms = lv_tick_get();
    return;
  }
  if (!drag.down) return;
  if (code == LV_EVENT_PRESSING) {
    const int dx = p.x - drag.start_x, dy = p.y - drag.start_y;
    if (!drag.decided && (std::abs(dx) > ui::mm(2) || std::abs(dy) > ui::mm(2))) {
      drag.decided = true;
      // Down, more than sideways, and the strip not already scrolling: the drawer's.
      auto *indev = lv_indev_active();
      drag.dragging = dy > 0 && dy > std::abs(dx) && !(indev && lv_indev_get_scroll_obj(indev));
      if (drag.dragging) {
        lv_anim_delete(drawer, nullptr);
        if (strip) lv_obj_remove_flag(strip, LV_OBJ_FLAG_SCROLLABLE);
      }
    }
    if (drag.dragging) {
      const uint32_t now = lv_tick_get();
      if (now != drag.last_ms) drag.speed = (p.y - drag.last_y) * 1000 / static_cast<int>(now - drag.last_ms);
      drag.last_y = p.y; drag.last_ms = now;
      follow(dy);
    }
    return;
  }
  if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
    drag.down = false;
    if (!drag.dragging) return;
    // Where the finger let go counts too: a panel read seldom may have reported only the start of the drag.
    if (p.y - drag.start_y > drag.offset) follow(p.y - drag.start_y);
    if (strip) lv_obj_add_flag(strip, LV_OBJ_FLAG_SCROLLABLE);
    // A flick is some 15 cm a second, whatever the glass.
    if (drag.offset > drawer_h / 4 || drag.speed > ui::mm(150)) {
      ESP_LOGI("touch", "dock: dragged away");
      close_at(drag.speed);
      return;
    }
    ESP_LOGI("touch", "dock: drag of %d px back (%d px/s)", drag.offset, drag.speed);
    carry(drag.offset, 0, drag.speed, BACK_MS);
  }
}

// The drawer's top at the finger: as much of it shows as the finger has come up from where it touched. Past fully open
// it gives a third of the way, no further than the part below the glass reaches.
inline void lift_to(int y) {
  const int rest = drawer_h - (lift.start_y - y);
  const int rise = rest >= 0 ? std::min(rest, drawer_h) : -std::min(below, -rest / 3);
  lv_obj_set_style_translate_y(drawer, rise, 0);
}
inline void lift_move(int y) {
  if (!lifting()) return;
  const uint32_t now = lv_tick_get();
  // Two reports in the same millisecond say nothing about speed; half of the last keeps one quick report from
  // deciding alone.
  if (now != lift.last_ms) lift.speed = (lift.speed + (y - lift.last_y) * 1000 / static_cast<int>(now - lift.last_ms)) / 2;
  lift.last_y = y; lift.last_ms = now;
  lift_to(y);
}
// Let go: a flick up opens it, a flick down closes it, and otherwise more than a quarter in view opens it. The rest of
// the way goes on at the finger's speed (carry), and the page dims the moment the finger lifts where the glass can.
inline void lift_release() {
  if (!lifting()) { lift.on = false; return; }
  lift.on = false;
  const int rise = lv_obj_get_style_translate_y(drawer, LV_PART_MAIN), flick = ui::mm(50);
  if (lift.speed > flick || (lift.speed > -flick && rise > drawer_h * 3 / 4)) {
    ESP_LOGI("touch", "dock: let go at %d of %d px (%d px/s), closes", drawer_h - rise, drawer_h, lift.speed);
    close_at(lift.speed);
    return;
  }
  ESP_LOGI("touch", "dock: let go at %d of %d px (%d px/s), opens", drawer_h - rise, drawer_h, lift.speed);
  dim_on_glass(true);
  carry(rise, 0, lift.speed, SETTLE_MS, settled);
}

inline void pick(lv_event_t *e) {
  if (drag.dragging) return;
  const int page = static_cast<int>(reinterpret_cast<intptr_t>(lv_event_get_user_data(e)));
  ESP_LOGI("touch", "dock: page %d", page + 1);
  // The page goes on the glass above the drawer, and the drawer slides off it.
  go_to_page(page, false);
  close();
}
inline void backdrop(lv_event_t *e) {
  if (lv_event_get_target(e) == lv_event_get_current_target(e)) close();
}
// A dot per view, the one in view a short bar, centred under the pages (by hand: this LVGL has no flex layout). The
// bar is the Dock's own on every glass, so it does not ask theme::pager_span: a glass of ink tells it by its width.
inline void paint_dots(int view) {
  if (!dots) return;
  const int n = static_cast<int>(lv_obj_get_child_count(dots)), dot = ui::mm(1) + ui::mm(1) / 2, bar = ui::mm(4);
  int x = (glass_w - (n - 1) * (dot + dot) - bar) / 2;
  for (int i = 0; i < n; ++i) {
    auto *d = lv_obj_get_child(dots, i);
    const bool on = i == view;
    lv_obj_set_pos(d, x, 0);
    lv_obj_set_width(d, on ? bar : dot);
    theme::wear(d, theme::pager_dot(on, theme::TRACK));
    x += (on ? bar : dot) + dot;
  }
}
inline void strip_scrolled(lv_event_t *e) {
  auto *s = static_cast<lv_obj_t *>(lv_event_get_target(e));
  const int w = lv_obj_get_width(s);
  if (w > 0) paint_dots((lv_obj_get_scroll_x(s) + w / 2) / w);
}

// The keys at the ends of the dots: a drawer's width back or on, for a finger that does not swipe. On a still glass
// a swipe is no way to leaf (nothing follows the finger there), so the keys are the way; on a lit one they are a
// second one. The strip goes at once where nothing moves.
inline void leaf(int direction) {
  if (!strip || views <= 1) return;
  const int w = lv_obj_get_width(strip);
  if (w <= 0) return;
  const int view = std::clamp(static_cast<int>((lv_obj_get_scroll_x(strip) + w / 2) / w) + direction, 0, views - 1);
  lv_obj_scroll_to_x(strip, view * w, screen_motion::still() ? LV_ANIM_OFF : LV_ANIM_ON);
  paint_dots(view);
  ESP_LOGI("dock", "view %d of %d", view + 1, views);
}

inline lv_obj_t *block(lv_obj_t *parent, int x, int y, int w, int h, int radius, uint32_t colour) {
  auto *o = lv_obj_create(parent);
  lv_obj_remove_style_all(o);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_pos(o, x, y);
  lv_obj_set_size(o, std::max(1, w), std::max(1, h));
  lv_obj_set_style_radius(o, radius, 0);
  lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
  lv_obj_set_style_bg_color(o, theme::rgb(colour), 0);
  return o;
}

// One page in small, quiet: the top bar as one thin stroke, then its tiles on the grid with room between them, a tile
// that is off a plain card as on the glass and one that is on a pale wash of its colour. `here` rings the page on the
// glass in the accent.
inline void picture(lv_obj_t *parent, int page, int w, int h, const std::array<Placement, TILES_MAX> &placement, bool here) {
  auto *glass = block(parent, 0, 0, w, h, std::max(3, w / 14), theme::hex(theme::PAGE));
  theme::rim(glass, true);  // on a glass of ink the page's picture is paper on the drawer's paper
  const int margin = std::max(3, w * 6 / 100), gap = std::max(2, w * 4 / 100), bar = std::max(4, h * 10 / 100);
  theme::ground(block(glass, margin, margin + bar / 3, w / 4, std::max(1, bar / 4), bar, theme::hex(theme::TRACK)), theme::TRACK);
  const int top = margin + bar, cols = static_cast<int>(grid.columns), rows = static_cast<int>(grid.rows);
  const int cell_w = (w - 2 * margin - (cols - 1) * gap) / cols, cell_h = (h - top - margin - (rows - 1) * gap) / rows;
  const int radius = std::max(2, std::min(cell_w, cell_h) / 4);
  for (size_t i = 0; i < model.count && i < grid.max_tiles(); ++i) {
    if (placement[i].page != page) continue;
    const auto &t = model.tiles[i];
    const int col = placement[i].slot % cols, row = placement[i].slot / cols;
    const int cs = static_cast<int>(t.column_span()), rs = static_cast<int>(t.row_span());
    const uint32_t colour = t.active() ? theme::mix(tile_controls::accent(t), theme::hex(theme::CARD), 70) : theme::hex(theme::CARD);
    // On a glass of ink a tile that is off is paper on the picture's paper: its line makes it a shape.
    theme::rim(block(glass, margin + col * (cell_w + gap), top + row * (cell_h + gap), cs * cell_w + (cs - 1) * gap,
                     rs * cell_h + (rs - 1) * gap, radius, colour),
               true);
  }
  // The ring lies over the picture as a layer of its own: a border on the picture itself would move its tiles in by
  // the border's width (LVGL places children inside it).
  if (here) {
    auto *ring = block(glass, 0, 0, w, h, std::max(3, w / 14), theme::hex(theme::ACCENT));
    lv_obj_add_flag(ring, LV_OBJ_FLAG_IGNORE_LAYOUT);
    lv_obj_set_style_bg_opa(ring, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(ring, std::max(2, ui::px(2)), 0);
    lv_obj_set_style_border_color(ring, theme::color(theme::ACCENT), 0);
  }
}

// A page with an icon of its own shows that instead of its picture: the icon in the middle of the same quiet card, the
// tile icon font where the card has room for it, the top bar's smaller one where it has not.
inline void icon_picture(lv_obj_t *parent, uint32_t icon, int w, int h, bool here) {
  auto *glass = block(parent, 0, 0, w, h, std::max(3, w / 14), theme::hex(theme::PAGE));
  theme::rim(glass, true);  // on a glass of ink the page's picture is paper on the drawer's paper
  const lv_font_t *font = tile_icon_font();
  if (!font || lv_font_get_line_height(font) > h * 7 / 10) font = mini_icon_font;
  auto *glyph = lv_label_create(glass);
  lv_label_set_text(glyph, tile_icon::utf8(icon).c_str());
  lv_obj_set_style_text_font(glyph, font, 0);
  lv_obj_set_style_text_color(glyph, theme::color(here ? theme::ACCENT : theme::SLATE), 0);
  lv_obj_center(glyph);
  if (here) {
    auto *ring = block(glass, 0, 0, w, h, std::max(3, w / 14), theme::hex(theme::ACCENT));
    lv_obj_add_flag(ring, LV_OBJ_FLAG_IGNORE_LAYOUT);
    lv_obj_set_style_bg_opa(ring, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(ring, std::max(2, ui::px(2)), 0);
    lv_obj_set_style_border_color(ring, theme::color(theme::ACCENT), 0);
  }
}

inline bool build(bool finger) {
  drop_leaving();
  root = lv_obj_create(lv_layer_top());
  lv_obj_remove_style_all(root);
  lv_obj_remove_flag(root, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_size(root, lv_pct(100), lv_pct(100));
  lv_obj_set_style_bg_color(root, theme::rgb(theme::scrim()), 0);
  lv_obj_add_event_cb(root, backdrop, LV_EVENT_CLICKED, nullptr);

  const int glass = overlay_card::screen_width(), H = overlay_card::screen_height();
  // A small drawer, not a sheet, in the middle of the bottom edge: its width is dock_layout.h's.
  const int W = dock_layout::width(glass);
  glass_w = W;
  // The pages it shows: every page of the swipe (a detail page, left out of it, is reached by its tile) that its
  // page settings leave in the Dock. An app from before the page settings sends no records: then every page.
  std::vector<int> shown;
  const auto &records = model.page_data.records;
  for (int i = 0; i < static_cast<int>(page_count()); ++i)
    if (static_cast<size_t>(i) >= records.size() || (!records[i].excluded && records[i].dock)) shown.push_back(i);
  const int pages = static_cast<int>(shown.size());
  ESP_LOGI("dock", "shows %d of %u pages", pages, page_count());
  // Every page left out: nothing to show, and the swipe goes home as it does on a lite screen.
  if (pages == 0) {
    lv_obj_delete(root);
    root = nullptr;
    return false;
  }
  // The drawer in numbers (dock_layout.h): the columns and rows of its pictures, their sizes and its own height.
  const int line = lv_font_get_line_height(small_font);
  const auto layout = dock_layout::drawer(glass, H, pages, line);
  const int pad = layout.pad, gap = layout.gap, inset = layout.inset, grab = layout.grab, dots_h = layout.dots_h;
  const int cols = layout.cols, per_view = layout.per_view(), band = layout.band;
  const int item_w = layout.item_w, item_h = layout.item_h, pic_w = layout.pic_w, pic_h = layout.pic_h;
  views = layout.views;
  drawer_h = layout.height;
  // The drawer reaches below the glass by its corner and the overshoot's way, so the bottom never shows a gap.
  below = std::max(ui::mm(5), drawer_h / 8);
  corner = ui::mm(6);

  drawer = lv_obj_create(root);
  lv_obj_remove_style_all(drawer);
  lv_obj_remove_flag(drawer, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_pos(drawer, (glass - W) / 2, H - drawer_h);
  lv_obj_set_size(drawer, W, drawer_h + below);
  lv_obj_set_style_radius(drawer, corner, 0);
  lv_obj_set_style_bg_opa(drawer, LV_OPA_COVER, 0);
  // On a glass of ink the drawer is paper on a page of paper until the dim stands: a line around it makes it a shape.
  theme::ground(drawer, theme::RAISED);
  theme::rim(drawer, true);
  for (auto code : {LV_EVENT_PRESSED, LV_EVENT_PRESSING, LV_EVENT_RELEASED, LV_EVENT_PRESS_LOST})
    lv_obj_add_event_cb(drawer, on_drag, code, nullptr);
  theme::ground(block(drawer, (W - ui::mm(10)) / 2, (grab - ui::mm(1)) / 2, ui::mm(10), ui::mm(1), LV_RADIUS_CIRCLE,
                      theme::hex(theme::TRACK)),
                theme::TRACK);

  strip = lv_obj_create(drawer);
  lv_obj_remove_style_all(strip);
  lv_obj_add_flag(strip, LV_OBJ_FLAG_EVENT_BUBBLE);
  lv_obj_set_pos(strip, 0, grab);
  lv_obj_set_size(strip, W, band);
  lv_obj_set_scroll_dir(strip, LV_DIR_HOR);
  lv_obj_set_scroll_snap_x(strip, LV_SCROLL_SNAP_START);
  lv_obj_add_flag(strip, LV_OBJ_FLAG_SCROLL_ONE);
  lv_obj_set_scrollbar_mode(strip, LV_SCROLLBAR_MODE_OFF);
  if (views <= 1) lv_obj_remove_flag(strip, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_add_event_cb(strip, strip_scrolled, LV_EVENT_SCROLL_END, nullptr);

  std::array<Placement, TILES_MAX> placement;
  place(model, placement);
  const int current = shown_page ? *shown_page : 0;
  // Where the page on the glass stands among them; a page the Dock leaves out opens it at the start.
  const int at = static_cast<int>(std::find(shown.begin(), shown.end(), current) - shown.begin()) % std::max(1, pages);
  // Each view is a drawer's width, so a sideways swipe stops at the next one; its pages fill it row by row.
  for (int v = 0; v < views; ++v) {
    auto *view = lv_obj_create(strip);
    lv_obj_remove_style_all(view);
    lv_obj_remove_flag(view, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(view, LV_OBJ_FLAG_EVENT_BUBBLE);
    lv_obj_add_flag(view, LV_OBJ_FLAG_SNAPPABLE);
    lv_obj_set_pos(view, v * W, 0);
    lv_obj_set_size(view, W, band);
    for (int k = 0; k < per_view && v * per_view + k < pages; ++k) {
      const int page = shown[v * per_view + k], col = k % cols, row = k / cols;
      auto *item = lv_obj_create(view);
      lv_obj_remove_style_all(item);
      lv_obj_remove_flag(item, LV_OBJ_FLAG_SCROLLABLE);
      lv_obj_add_flag(item, LV_OBJ_FLAG_EVENT_BUBBLE);
      lv_obj_set_pos(item, pad + col * (item_w + gap), row * (item_h + gap));
      lv_obj_set_size(item, item_w, item_h);
      lv_obj_set_style_radius(item, ui::mm(3), 0);
      // Under a finger the page dims a little; the page on the glass has its ring and its name in the accent.
      lv_obj_set_style_opa(item, LV_OPA_60, LV_STATE_PRESSED);
      lv_obj_add_event_cb(item, pick, LV_EVENT_CLICKED, reinterpret_cast<void *>(static_cast<intptr_t>(page)));
      auto *pic = lv_obj_create(item);
      lv_obj_remove_style_all(pic);
      lv_obj_remove_flag(pic, LV_OBJ_FLAG_CLICKABLE);
      lv_obj_remove_flag(pic, LV_OBJ_FLAG_SCROLLABLE);
      lv_obj_set_pos(pic, inset, inset);
      lv_obj_set_size(pic, pic_w, pic_h);
      const uint32_t icon = static_cast<size_t>(page) < records.size() ? records[page].icon : 0;
      if (icon) icon_picture(pic, icon, pic_w, pic_h, page == current);
      else picture(pic, page, pic_w, pic_h, placement, page == current);
      auto *name = lv_label_create(item);
      lv_label_set_text(name, model.title_of(page).c_str());
      lv_label_set_long_mode(name, LV_LABEL_LONG_MODE_DOTS);
      // One line, its end dotted: LVGL dots a label only when its height is fixed.
      lv_obj_set_size(name, item_w - 2 * inset, line);
      lv_obj_set_style_text_align(name, LV_TEXT_ALIGN_CENTER, 0);
      lv_obj_set_style_text_font(name, small_font, 0);
      lv_obj_set_style_text_color(name, theme::color(page == current ? theme::ACCENT : theme::INK), 0);
      lv_obj_set_pos(name, inset, inset + pic_h + ui::mm(1));
    }
  }
  const int first_view = std::min(at / per_view, std::max(0, views - 1));
  if (views > 1) {
    dots = lv_obj_create(drawer);
    lv_obj_remove_style_all(dots);
    lv_obj_remove_flag(dots, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_flag(dots, LV_OBJ_FLAG_EVENT_BUBBLE);
    lv_obj_set_size(dots, W, dots_h);
    lv_obj_set_pos(dots, 0, grab + band + (dots_h - ui::mm(1) - ui::mm(1) / 2) / 2);
    for (int v = 0; v < views; ++v) {
      auto *d = block(dots, 0, 0, ui::mm(1) + ui::mm(1) / 2, ui::mm(1) + ui::mm(1) / 2, LV_RADIUS_CIRCLE, theme::hex(theme::TRACK));
      lv_obj_add_flag(d, LV_OBJ_FLAG_EVENT_BUBBLE);
    }
    paint_dots(first_view);
    lv_obj_scroll_to_x(strip, first_view * W, LV_ANIM_OFF);
    // A key at each end of the dots' row, a third of the drawer wide. Its chevron stands on the line of the dots:
    // the key reaches as far above that line as the drawer's foot lies below it.
    const int dots_mid = grab + band + dots_h / 2, keys_h = 2 * (drawer_h - dots_mid), keys_y = dots_mid - keys_h / 2;
    page_bar::half(drawer, 0, keys_y, W / 3, keys_h, true, pad, leaf);
    page_bar::half(drawer, W - W / 3, keys_y, W / 3, keys_h, false, pad, leaf);
  }

  // In: only the drawer moves, its pages in place, and the glass dims once it stands open (dim). Under a finger the
  // drawer is where the finger is; without one (a tap on the page dots, ui_dock) it rises from the bottom edge.
  if (finger) {
    lift_to(lift.last_y);
    return true;
  }
  animate(drawer, set_rise, drawer_h, 0, RISE_MS, 0, lv_anim_path_ease_out, settled);
  return true;
}

inline bool show(bool finger, int start_y, int y, uint32_t pressed_ms);
// The page dots in the middle of the tile pages' bar are a third key: a tap there opens the Dock. It lies over the
// inner ends of the two halves (the last child is hit first), so the chevrons keep the outer part of the bar and the
// middle is the Dock's, as wide as the dots' room (PAGE_NUMBER_W), whichever way the glass hangs.
inline void dots_open(lv_obj_t *number) {
  if (!number) return;
  lv_obj_add_flag(number, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_move_foreground(number);
  lv_obj_add_style(number, theme::style(theme::Paint::page_pressed), LV_STATE_PRESSED);
  lv_obj_set_style_bg_opa(number, LV_OPA_COVER, LV_STATE_PRESSED);
  lv_obj_set_style_radius(number, LV_RADIUS_CIRCLE, 0);
  lv_obj_add_event_cb(number, [](lv_event_t *) {
    if (!screen_input::touch_guard.accept_repeat(esphome::millis(), 13) || !navigation_ready()) return;
    ESP_LOGI("touch", "page dots: dock");
    show(false, 0, 0, 0);
  }, LV_EVENT_CLICKED, nullptr);
}

// Whether the Dock opened: with every page left out of it, the caller goes home instead. `finger` when a swipe up
// from the bottom edge opens it: the finger touched at `start_y` at `pressed_ms` and is at `y` now, and carries the
// drawer from there (lift_move, lift_release).
inline bool show(bool finger = false, int start_y = 0, int y = 0, uint32_t pressed_ms = 0) {
  static bool hooked = false;
  if (!hooked) {
    hooked = true;
    // Every card closing (go_home, the settings swipe, standby) takes the drawer with it, and while it is open the
    // screen counts as away, so "Back to page 1" closes it in time.
    screen_hooks::cards_closed().push_back(close);
    screen_hooks::away().push_back(open);
  }
  settings_screen::close();
  if (dismiss) dismiss();
  lift = Lift{};
  if (finger) {
    lift.on = true;
    lift.start_y = start_y;
    lift.last_y = y;
    lift.last_ms = lv_tick_get();
    // The way so far as the first speed: a quick swipe may be let go before the panel reports again.
    lift.speed = (y - start_y) * 1000 / std::max(1, static_cast<int>(lift.last_ms - pressed_ms));
  }
  if (build(finger)) return true;
  lift.on = false;
  return false;
}
}  // namespace dock
#endif
