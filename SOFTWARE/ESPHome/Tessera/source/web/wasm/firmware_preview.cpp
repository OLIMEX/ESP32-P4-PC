// Browser platform adapter. Every widget is created by ESPHome-generated setup
// and drawn by runtime_tiles.h. This file owns only transport, time and input.
#include <algorithm>
#include <cstdint>
#include <dlfcn.h>
#include <map>
#include <string>
#include <vector>
#include "lvgl.h"
#include "../../components/smart_display/runtime_tiles.h"
#include "../../components/smart_display/renderer_host_api.h"
#include "../../components/smart_display/plugin_host.h"
#include "../../components/smart_display/still_glass_lvgl.h"
#include "../../components/paper_glass/paper.h"
#include "../../components/paper_glass/paper_ink.h"
#include "generated/firmware_renderer_manifest.h"
#include "generated/profiles.h"
#include "generated/text.h"
#include "image_transport.h"
#include "settings_transport.h"

static_assert(ESP_SCREEN_RENDERER_ABI == 3, "Update the host adapter for the renderer ABI change");

// What the hardware can do (hw.h), for the plugin host and a plugin that asks: a browser has no speaker, microphone or
// camera of a screen, streams nothing live and moves nothing past LVGL.
namespace hw {
const Caps &caps() {
  static const Caps none{};
  return none;
}
}  // namespace hw

namespace {
lv_display_t *display{};
lv_indev_t *pointer{};
FirmwareUi firmware{};
std::vector<uint32_t> draw_buffer, framebuffer;
int width{}, height{}, page{};
lv_point_t position{};
bool pressed = false, dirty = true;
uint32_t epoch = 0, epoch_at = 1000;
int utc_offset = 0;
std::string last_result, diagnostics, outgoing_action;
// What each card on the glass last looked like, by its slot in the layout: a count that goes up each time the card's
// own pixels changed in a frame (preview_cards reports it). The editor copies a card it shows only when its count
// moved, so a frame in which nothing changed, or in which another card changed, costs it nothing. Told from the
// pixels, not from what LVGL was asked to redraw: the display redraws whole frames, and a card redrawn the same has
// not changed.
struct Seen { uint64_t pixels = 0; uint32_t count = 0; };
std::map<uint16_t, Seen> seen;
bool flushed = false;

// A glass of ink (docs/PAPER.md, "Seeing it without a screen"): what LVGL drew goes through the paper glass's own ink
// step before the editor sees it, as on the screen at every flush (components/paper_glass/paper_glass.cpp): cut to the
// RGB565 the glass is flushed in, then paper_ink::block(), edges, rasters and all. The canvas then shows the panel's
// inks, the pixels a screen prints and the host render takes.
std::vector<uint8_t> ink_in, ink_out;
void print_in_ink(const lv_area_t *area, const uint8_t *pixels) {
  const int columns = area->x2 - area->x1 + 1, rows = area->y2 - area->y1 + 1;
  ink_in.resize(size_t(columns) * rows * 2);
  ink_out.resize(ink_in.size());
  for (size_t i = 0, n = size_t(columns) * rows; i < n; ++i) {
    const uint8_t *s = pixels + i * 4;  // B, G, R, X
    const uint16_t p = uint16_t((s[2] >> 3) << 11 | (s[1] >> 2) << 5 | (s[0] >> 3));
    ink_in[i * 2] = uint8_t(p & 0xFF);
    ink_in[i * 2 + 1] = uint8_t(p >> 8);
  }
  paper_ink::block(ink_in.data(), ink_out.data(), columns, rows, columns, 0, rows, area->x1, area->y1, false, paper::inks());
  for (int y = 0; y < rows; ++y) {
    for (int x = 0; x < columns; ++x) {
      const size_t i = size_t(y) * columns + x;
      // An ink is a grey (paper_ink::grey565): its five bits of red are the grey. The canvas shows it as a panel
      // does (paper_ink::seen), as the host render's ink tool does (tools/render/paper_ink_tool.cpp), so it shows the
      // very greys a render of the board does: 0 and 255 for two inks, 0, 91, 204 and 255 for four.
      const uint32_t five = ink_out[i * 2 + 1] >> 3;
      const uint8_t inks = paper::inks();
      const uint32_t g = paper_ink::seen(paper_ink::level_of(uint8_t(five << 3 | five >> 2), inks), inks);
      framebuffer[size_t(area->y1 + y) * width + area->x1 + x] = g | g << 8 | g << 16 | 0xFF000000u;
    }
  }
}

void flush(lv_display_t *d, const lv_area_t *area, uint8_t *pixels) {
  if (paper::is()) {
    print_in_ink(area, pixels);
  } else {
    // LVGL's native 32-bit pixels are BGRA; ImageData is RGBA. Keep draw memory
    // separate, otherwise a partial refresh modifies its own input while copying.
    const int span = area->x2 - area->x1 + 1;
    for (int y = area->y1; y <= area->y2; ++y) {
      for (int x = area->x1; x <= area->x2; ++x) {
        auto *s = pixels + ((y - area->y1) * span + x - area->x1) * 4;
        framebuffer[y * width + x] = s[2] | uint32_t(s[1]) << 8 | uint32_t(s[0]) << 16 | 0xFF000000u;
      }
    }
  }
  flushed = true;
  lv_display_flush_ready(d);
}

// After a frame was drawn: which cards look different now.
void note_cards() {
  for (auto &w : runtime_tiles::widgets) {
    if (!w.tile || lv_obj_has_flag(w.tile, LV_OBJ_FLAG_HIDDEN) || w.index >= runtime_tiles::model.count) continue;
    lv_area_t box; lv_obj_get_coords(w.tile, &box);
    const int x1 = std::max<int>(box.x1, 0), y1 = std::max<int>(box.y1, 0);
    const int x2 = std::min<int>(box.x2, width - 1), y2 = std::min<int>(box.y2, height - 1);
    uint64_t pixels = 1469598103934665603ull;  // FNV-1a over the card's own pixels, and its box
    const auto mix = [&pixels](uint32_t value) { pixels = (pixels ^ value) * 1099511628211ull; };
    mix(uint32_t(x1)); mix(uint32_t(y1)); mix(uint32_t(x2)); mix(uint32_t(y2));
    for (int y = y1; y <= y2; ++y)
      for (int x = x1; x <= x2; ++x) mix(framebuffer[size_t(y) * width + x]);
    Seen &card = seen[runtime_tiles::model.slots[w.index]];
    if (!card.count || card.pixels != pixels) { card.pixels = pixels; ++card.count; }
  }
}

void read_pointer(lv_indev_t *, lv_indev_data_t *data) {
  data->point = position;
  data->state = pressed ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

void show_page() { runtime_tiles::show_page(page, firmware.prev, firmware.next, firmware.number); dirty = true; }
void nav(lv_event_t *event) {
  int step = static_cast<int>(reinterpret_cast<intptr_t>(lv_event_get_user_data(event)));
  if (screen_input::touch_guard.accept_repeat(esphome::millis(), step < 0 ? 11 : 12)) {
    page = step < 0 ? runtime_tiles::previous_button_page(page) : runtime_tiles::sequential_page(page, step);
    show_page();
  }
}
}

extern "C" {
// The inks of the previewed board's glass (docs/PAPER.md): 2 or 4 for a panel of e-paper, 0 for a glass that is lit.
// Before preview_init, as a paper screen knows its inks before anything is drawn (components/paper_glass): the theme
// then takes the ink stylesheet, every widget its still form, and the flush the ink step. 1 when taken.
int preview_inks(int inks) {
  if (display) return 0;
  paper::inks() = inks == 2 || inks == 4 ? uint8_t(inks) : 0;
  return 1;
}
// Whether the previewed board draws pictures (firmware 0.46.0): a board without PSRAM, such as the CYD, has no camera
// hooks, so its media card keeps no square for a cover; the preview drops them the same way after preview_init.
void preview_pictures(int on) {
  if (on) return;
  runtime_tiles::camera_full = {};
  runtime_tiles::camera_thumb = {};
  runtime_tiles::camera_live = {};
  dirty = true;
}
int preview_init(int w, int h, int display_dpi, int columns, int rows) {
  if (display || w < 160 || h < 160 || w > 2560 || h > 2560 || columns < 1 || rows < 1 ||
      columns > 8 || rows > 8 || columns * rows > 64) return 0;
  width = w; height = h;
  lv_init();
  lv_tick_set_cb(esphome::millis);
  draw_buffer.resize(size_t(width) * height);
  framebuffer.resize(draw_buffer.size());
  display = lv_display_create(width, height);
  lv_display_set_color_format(display, LV_COLOR_FORMAT_XRGB8888);
  lv_display_set_flush_cb(display, flush);
  lv_display_set_buffers(display, draw_buffer.data(), nullptr, draw_buffer.size() * sizeof(uint32_t), LV_DISPLAY_RENDER_MODE_FULL);
  // The kind of glass, as packages/core.yaml's boot tells the settings and the still glass before anything is drawn.
  settings_screen::lit = glass_kind::lit();
  still_glass::watch();
  firmware = setup_firmware_ui(lv_screen_active(), display_dpi);
  if (!firmware.room) return 0;
  runtime_tiles::grid = {size_t(columns), size_t(rows)};
  ui::configure(display_dpi, firmware.look);
  firmware.bind();
  preview_images::bind();
  firmware.cells();
  runtime_tiles::room_label = firmware.room;
  runtime_tiles::time_label = firmware.time;
  runtime_tiles::enabled = true;
  preview_settings_host::bind();
  // The virtual device enables the firmware's normal swipe setting. Since
  // protocol 2, this preference is no longer part of a layout packet.
  settings_screen::set("swipe_pages", 1);
  // The colour card's pages (a light's effects, a group's lamps) are bound in C++, as on the screen.
  runtime_tiles::bind_pages();
  // What a change of look draws again, as the shared core binds it (packages/core.yaml, theme::redraw).
  theme::redraw = [] {
    runtime_tiles::restyle();
    runtime_tiles::colour_restyle();
    effects_page::restyle();
    group_page::restyle();
    settings_screen::restyle();
    dirty = true;
  };
  runtime_tiles::screen_awake = [] { return true; };
  runtime_tiles::now_time = [] {
    auto now = esphome::ESPTime::from_epoch_local(epoch + (esphome::millis() - epoch_at) / 1000 + utc_offset);
    now.timestamp -= utc_offset;
    return now;
  };
  runtime_tiles::refresh = [] { dirty = true; };
  runtime_tiles::layout_changed = show_page;
  runtime_tiles::dismiss = [] { runtime_tiles::hide_detail(); dirty = true; };
  runtime_tiles::back_home = [] { runtime_tiles::hide_detail(); runtime_tiles::navigation_history.clear(); page = runtime_tiles::home_page(); show_page(); };
  runtime_tiles::touch_input::turn_page = [](int target) { page = target; show_page(); };
  lv_obj_add_event_cb(firmware.prev, nav, LV_EVENT_CLICKED, reinterpret_cast<void *>(-1));
  lv_obj_add_event_cb(firmware.next, nav, LV_EVENT_CLICKED, reinterpret_cast<void *>(1));
  pointer = lv_indev_create();
  lv_indev_set_type(pointer, LV_INDEV_TYPE_POINTER);
  lv_indev_set_display(pointer, display);
  lv_indev_set_read_cb(pointer, read_pointer);
  show_page();
  return 1;
}

const char *preview_receive(const char *message) {
  last_result = runtime_tiles::receive(message ? message : "");
  // A browser has no HA inbox entity, but firmware image events need an address.
  runtime_tiles::inbox = "preview";
  dirty = true;
  return last_result.c_str();
}
// The screen's Dark mode (app 0.4.86), through the same setting and theme::set_dark the screen's own switch takes.
void preview_dark(int on) {
  const bool receiving = preview_settings_host::receiving;
  preview_settings_host::receiving = true;
  settings_screen::set("dark_mode", on ? 1 : 0);
  preview_settings_host::receiving = receiving;
  theme::set_dark(settings_screen::dark_mode != 0);
  dirty = true;
}
void preview_settings(const char *message) { preview_settings_host::receive(message); dirty = true; }
void preview_extras(const char *message) { preview_settings_host::receive_extras(message); dirty = true; }
void preview_settings_controls(int on) {
  preview_settings_host::controls = on != 0;
  if (!on) preview_settings_host::outgoing.clear();
  settings_screen::refresh();
}
const char *preview_next_setting() {
  if (preview_settings_host::outgoing.empty()) return "";
  preview_settings_host::last_action = std::move(preview_settings_host::outgoing.front());
  preview_settings_host::outgoing.pop_front();
  return preview_settings_host::last_action.c_str();
}
// The language ESP Screens builds the screens in (app 0.4.86): its code ("nl", "pt-BR"), else its base language,
// else English, as a build of that code would carry. 1 when the code or its base has a table of its own.
int preview_language(const char *code) {
  const bool own = screen_text::choose(code);
  if (runtime_tiles::enabled) theme::redraw();
  return own ? 1 : 0;
}
// What a hold on tile `index` opens (runtime_tiles::hold_card): 2 for a light's colour card, else the runtime card
// built anew and 1 when it paints itself (docs/CARD_PARTS.md).
int preview_card(int index) {
  if (index < 0 || index >= (int) runtime_tiles::model.count) return -1;
  runtime_tiles::hold_card(index);
  dirty = true;
  if (runtime_tiles::colour_shown()) return 2;
  return runtime_tiles::card_shape_of ? 1 : 0;
}
// How many times a card was built: a state that a card paints in place leaves it as it was.
unsigned preview_card_builds() { return runtime_tiles::card_builds; }
const char *preview_next_action() {
  auto &queue = esphome::api::host_api_server.outgoing;
  if (queue.empty()) return "";
  outgoing_action = std::move(queue.front()); queue.pop_front();
  return outgoing_action.c_str();
}
void preview_action_response(unsigned call_id, int success, const char *error) {
  esphome::api::host_api_server.handle_action_response(call_id, success != 0, esphome::StringRef(error ? error : ""));
  dirty = true;
}
void preview_time(uint32_t milliseconds, uint32_t unix_seconds, int offset_seconds) {
  esphome::host_millis = milliseconds + 1000;
  epoch = unix_seconds; epoch_at = esphome::host_millis; utc_offset = offset_seconds;
}
void preview_touch(int x, int y, int down) {
  const bool was_pressed = pressed;
  position = {std::clamp(x, 0, width - 1), std::clamp(y, 0, height - 1)};
  pressed = down != 0;
  if (pressed && !was_pressed) runtime_tiles::touch_input::pressed(position.x, position.y, 0, false);
  else if (was_pressed) runtime_tiles::touch_input::moved(position.x, position.y, 0, 1);
  lv_indev_read(pointer);
  if (!pressed && was_pressed) runtime_tiles::touch_input::released();
}
void preview_cancel() {
  screen_input::touch_guard.consume();
  lv_indev_wait_release(pointer);
  pressed = false;
  lv_indev_read(pointer);
  runtime_tiles::touch_input::released();
}
// A plugin's own code (docs/EMULATOR_ARCHITECTURE.md, "Plugins"): the browser loaded its module into this one
// (loadDynamicLibrary, under `path`); this starts it, as the screen's boot makes a plugin's component and runs its
// setup(). `language` picks the plugin's own texts. 1 when the module has a plugin of that id. Before the first frame:
// the plugins hear on_ready together, once the interface is up.
int preview_plugin(const char *path, const char *id, const char *language) {
  void *module = dlopen(path, RTLD_NOW | RTLD_GLOBAL);
  if (!module) return 0;
  const std::string name = std::string("tessera_boot_") + (id ? id : "");
  auto *boot = reinterpret_cast<void (*)(const char *)>(dlsym(module, name.c_str()));
  if (!boot) return 0;
  boot(language ? language : "en");
  dirty = true;
  return 1;
}
// The number a plugin's module must carry to be loaded into this preview (toolchain.plugin_abi).
const char *preview_plugin_abi() { return ESP_SCREEN_PLUGIN_ABI; }
// Another page on the glass, as a swipe would bring it: the editor reads a page's cards from the frame (0 the first).
int preview_show(int target) {
  if (target < 0 || target >= (int) runtime_tiles::model.pages) return 0;
  page = target;
  show_page();
  return 1;
}
void preview_render() {
  // The plugins' moments, as packages/core.yaml gives them: ready once the interface is up, then every 250 ms.
  static bool plugins_ready = false;
  if (!plugins_ready) { plugins_ready = true; plugin_host::ready(); }
  static uint32_t plugin_tick = 0;
  if (esphome::millis() - plugin_tick >= 250) {
    plugin_tick = esphome::millis(); plugin_host::tick(esphome::millis(), false);
  }
  runtime_tiles::tick();
  static uint32_t image_tick = 0;
  if (esphome::millis() - image_tick >= 250) {
    image_tick = esphome::millis(); runtime_tiles::camera_tick();
  }
  if (dirty) { dirty = false; runtime_tiles::render(firmware.room); }
  lv_timer_handler();
  lv_refr_now(display);
  if (flushed) { flushed = false; note_cards(); }
}
const uint32_t *preview_frame() { return framebuffer.data(); }
// The cards on the glass now, for the editor's own drawing of the same page: where each stands in the frame, which
// cell of the layout it is (its slot, page * cells + cell), whether a plugin's own code drew it, and how many times
// its pixels changed (`n`, above). The editor shows such a card as the firmware drew it, cut from the frame, since it
// cannot draw what a plugin draws, and cuts it again only when that count moved.
const char *preview_cards() {
  JsonDocument doc;
  auto cards = doc.to<JsonArray>();
  for (auto &w : runtime_tiles::widgets) {
    if (!w.tile || lv_obj_has_flag(w.tile, LV_OBJ_FLAG_HIDDEN) || w.index >= runtime_tiles::model.count) continue;
    const auto &t = runtime_tiles::model.tiles[w.index];
    lv_area_t box; lv_obj_get_coords(w.tile, &box);
    auto card = cards.add<JsonObject>();
    card["i"] = w.index; card["slot"] = runtime_tiles::model.slots[w.index];
    card["x"] = box.x1; card["y"] = box.y1; card["w"] = box.x2 - box.x1 + 1; card["h"] = box.y2 - box.y1 + 1;
    card["r"] = lv_obj_get_style_radius(w.tile, LV_PART_MAIN);
    card["plugin"] = t.is_plugin() && plugin_host::known(t);
    const auto drawn = seen.find(runtime_tiles::model.slots[w.index]);
    card["n"] = drawn == seen.end() ? 0 : drawn->second.count;
  }
  diagnostics.clear(); serializeJson(doc, diagnostics);
  return diagnostics.c_str();
}
int preview_page() { return page; }
// Pages kept beside the one on the glass, as a board with PSRAM keeps them (docs/KEPT_PAGES.md): the preview keeps none
// by itself, a test asks for them to read what a kept page shows when it comes back (web/wasm/test_kept_colour.mjs).
void preview_keep_pages(int pages) { runtime_tiles::kept_limit = pages; }
// The layout as the firmware laid it out (app 0.4.32), for the geometry tests (tests/test_layout_audit.py): every
// visible object with its box, its parent and, for a label, how its text fits. Nothing here draws; the tests read
// whether anything leaves its card, overlaps what it may not, or runs past its line without dots or a marquee.
const char *preview_layout() {
  JsonDocument doc;
  doc["width"] = lv_display_get_horizontal_resolution(nullptr);
  doc["height"] = lv_display_get_vertical_resolution(nullptr);
  doc["columns"] = runtime_tiles::grid.columns;
  doc["rows"] = runtime_tiles::grid.rows;
  auto cards = doc["cards"].to<JsonArray>();
  auto objects = doc["objects"].to<JsonArray>();
  int next = 0;
  std::function<void(lv_obj_t *, int, int)> walk = [&](lv_obj_t *object, int parent, int card) {
    if (!lv_obj_is_visible(object) || lv_obj_has_flag(object, LV_OBJ_FLAG_HIDDEN)) return;
    const int id = next++;
    for (size_t i = 0; i < runtime_tiles::widgets.size(); ++i) {
      const auto &w = runtime_tiles::widgets[i];
      if (w.tile == object && w.index < runtime_tiles::model.count) {
        card = static_cast<int>(cards.size());
        const auto &t = runtime_tiles::model.tiles[w.index];
        auto c = cards.add<JsonObject>();
        c["object"] = id; c["entity"] = t.entity; c["display"] = t.display;
        c["columns"] = t.column_span(); c["rows"] = t.row_span(); c["full"] = t.full; c["mode"] = w.extra_mode;
      }
    }
    lv_area_t box; lv_obj_get_coords(object, &box);
    auto o = objects.add<JsonObject>();
    o["id"] = id; o["parent"] = parent; o["card"] = card;
    o["x1"] = box.x1; o["y1"] = box.y1; o["x2"] = box.x2; o["y2"] = box.y2;
    o["clickable"] = lv_obj_has_flag(object, LV_OBJ_FLAG_CLICKABLE);
    o["clips"] = !lv_obj_has_flag(object, LV_OBJ_FLAG_OVERFLOW_VISIBLE);
    o["radius"] = lv_obj_get_style_radius(object, LV_PART_MAIN);
    o["opa"] = lv_obj_get_style_opa(object, LV_PART_MAIN);
    // Its ground where it has one (0xRRGGBB), as the firmware set it: a card's, a circle's, a key's.
    if (lv_obj_get_style_bg_opa(object, LV_PART_MAIN) > LV_OPA_TRANSP)
      o["bg"] = lv_color_to_u32(lv_obj_get_style_bg_color(object, LV_PART_MAIN)) & 0xFFFFFF;
    if (lv_obj_check_type(object, &lv_label_class)) {
      const char *text = lv_label_get_text(object);
      const lv_font_t *font = lv_obj_get_style_text_font(object, LV_PART_MAIN);
      const int32_t letters = lv_obj_get_style_text_letter_space(object, LV_PART_MAIN), lines = lv_obj_get_style_text_line_space(object, LV_PART_MAIN);
      const auto mode = lv_label_get_long_mode(object);
      const int32_t width = lv_obj_get_content_width(object);
      lv_point_t one, wrapped;
      lv_text_get_size(&one, text, font, letters, lines, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
      lv_text_get_size(&wrapped, text, font, letters, lines, width, LV_TEXT_FLAG_NONE);
      o["type"] = "label"; o["text"] = text;
      // Its ink as the firmware set it (0xRRGGBB), so a test reads a card's colours from the firmware, not from its lines.
      o["color"] = lv_color_to_u32(lv_obj_get_style_text_color(object, LV_PART_MAIN)) & 0xFFFFFF;
      o["mode"] = mode == LV_LABEL_LONG_DOT ? "dots" : mode == LV_LABEL_LONG_SCROLL_CIRCULAR || mode == LV_LABEL_LONG_SCROLL ? "marquee"
                : mode == LV_LABEL_LONG_CLIP ? "clip" : "wrap";
      o["text_width"] = one.x; o["text_height"] = one.y; o["wrapped_height"] = wrapped.y;
      o["line_height"] = font ? lv_font_get_line_height(font) : 0;
      o["content_width"] = width; o["content_height"] = lv_obj_get_content_height(object);
      const size_t n = std::strlen(text);
      o["dots"] = mode == LV_LABEL_LONG_DOT && n >= 3 && std::strcmp(text + n - 3, "...") == 0;
      o["icon"] = n >= 4 && static_cast<unsigned char>(text[0]) == 0xF3;
    } else {
      // A slider's fill (its indicator's ground), as the firmware set it.
      if (lv_obj_check_type(object, &lv_slider_class))
        o["fill"] = lv_color_to_u32(lv_obj_get_style_bg_color(object, LV_PART_INDICATOR)) & 0xFFFFFF;
      o["type"] = lv_obj_check_type(object, &lv_image_class) ? "image" : lv_obj_check_type(object, &lv_slider_class) ? "slider"
                : lv_obj_check_type(object, &lv_arc_class) ? "arc" : lv_obj_check_type(object, &lv_button_class) ? "button" : "object";
    }
    for (uint32_t i = 0; i < lv_obj_get_child_count(object); ++i) walk(lv_obj_get_child(object, i), id, card);
  };
  walk(lv_screen_active(), -1, -1);
  diagnostics.clear(); serializeJson(doc, diagnostics);
  return diagnostics.c_str();
}
const char *preview_diagnostics() {
  JsonDocument doc;
  doc["page"] = page;
  doc["count"] = runtime_tiles::model.count;
  doc["columns"] = runtime_tiles::grid.columns;
  doc["rows"] = runtime_tiles::grid.rows;
  doc["source"] = ESP_SCREEN_FIRMWARE_RENDERER_SOURCE_SHA256;
  auto tiles = doc["tiles"].to<JsonArray>();
  for (auto &w : runtime_tiles::widgets) {
    if (!w.tile || lv_obj_has_flag(w.tile, LV_OBJ_FLAG_HIDDEN)) continue;
    auto tile = tiles.add<JsonObject>();
    lv_area_t bounds; lv_obj_get_coords(w.tile, &bounds);
    tile["x"] = bounds.x1; tile["y"] = bounds.y1;
    tile["width"] = lv_obj_get_width(w.tile); tile["height"] = lv_obj_get_height(w.tile);
    tile["title"] = lv_label_get_text(w.title);
    tile["mode"] = w.extra_mode;
    tile["state"] = runtime_tiles::model.tiles[w.index].state;
    // Under way: a command the tile waits for, or a wish Home Assistant has not squared yet (docs/OPTIMISTIC.md).
    tile["pending"] = runtime_tiles::model.tiles[w.index].pending || runtime_tiles::wish_live(runtime_tiles::model.tiles[w.index].entity);
  }
  auto icons = doc["icons"].to<JsonArray>();
  std::function<void(lv_obj_t *)> inspect = [&](lv_obj_t *object) {
    if (!lv_obj_is_visible(object)) return;
    if (lv_obj_check_type(object, &lv_label_class)) {
      const char *text = lv_label_get_text(object);
      // Material Design Icons occupy Unicode's supplementary private-use plane.
      if (std::strlen(text) >= 4 && static_cast<unsigned char>(text[0]) == 0xF3) {
        lv_area_t bounds; lv_obj_get_coords(object, &bounds);
        auto icon = icons.add<JsonObject>();
        icon["x"] = bounds.x1; icon["y"] = bounds.y1;
        icon["width"] = lv_obj_get_width(object); icon["height"] = lv_obj_get_height(object);
      }
    }
    for (uint32_t i = 0; i < lv_obj_get_child_count(object); ++i) inspect(lv_obj_get_child(object, i));
  };
  inspect(lv_screen_active());
  auto images = doc["images"].to<JsonArray>();
  std::function<void(lv_obj_t *)> inspect_images = [&](lv_obj_t *object) {
    if (!lv_obj_is_visible(object)) return;
    if (lv_obj_check_type(object, &lv_image_class)) {
      auto item = images.add<JsonObject>();
      lv_area_t bounds; lv_obj_get_coords(object, &bounds);
      item["x"] = bounds.x1; item["y"] = bounds.y1;
      item["width"] = lv_obj_get_width(object); item["height"] = lv_obj_get_height(object);
    }
    for (uint32_t i = 0; i < lv_obj_get_child_count(object); ++i) inspect_images(lv_obj_get_child(object, i));
  };
  inspect_images(lv_screen_active());
  diagnostics.clear(); serializeJson(doc, diagnostics);
  return diagnostics.c_str();
}
}
