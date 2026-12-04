// The capability record (hw.h): the build's defines and the boot's findings resolved once, and written into the hello.
// Its tests: tests/test_hw.cpp and tests/test_hw.py (resolve(), and the build's half with the hello the app reads).
#include "hw.h"
#include "esphome/core/defines.h"
#include "glass.h"
#include "hw_hello.h"
#include "live_view.h"
#include "glass_kind.h"
#ifdef SD_MOD_TEXT_CARD
#include "module_text_card.h"
#endif
#ifdef SD_MOD_TODO
#include "module_todo.h"
#endif
#ifdef USE_ESP32
#include <esp_heap_caps.h>
#endif

namespace hw {

namespace {

// The inks the glass prints with now, for the app: read here alone. A panel whose greys are a setting
// (glass_moment::greys) changes them while it runs, so the hello says them as they are when it leaves.
uint8_t inks_now() { return glass_kind::inks(); }

Facts facts() {
  Facts f;
#ifdef HW_SPEAKER
  f.speaker = true;
#endif
#ifdef HW_MICROPHONE
  f.microphone = true;
#endif
#ifdef HW_ECHO_CANCEL
  f.echo_cancel = true;
#endif
#ifdef HW_CAMERA
  f.camera = true;
#endif
  f.live_video = live_view::available();
  f.direct_glass = glass::direct();
#ifdef SD_TIER_FULL
  f.full_tier = true;
#endif
  f.live_tiles = picture_engine::limits().live_tiles;
  f.inks = inks_now();
  f.still = glass_kind::still();
#ifdef USE_ESP32
  f.psram_bytes = static_cast<uint32_t>(heap_caps_get_total_size(MALLOC_CAP_SPIRAM));
  f.internal_bytes = static_cast<uint32_t>(heap_caps_get_total_size(MALLOC_CAP_INTERNAL));
#endif
  return f;
}

}  // namespace

const Caps &caps() {
  static const Caps resolved = resolve(facts());
  return resolved;
}

bool speaker_now() { return caps().speaker && (!speaker_works() || speaker_works()()); }

void hello(JsonObject root) {
  const Caps &c = caps();
  auto caps = root["caps"].to<JsonObject>();
  caps["live"] = c.live_video;
  caps["speaker"] = speaker_now();
  caps["microphone"] = c.microphone;
  caps["echo_cancel"] = c.echo_cancel;
  caps["camera"] = c.camera;
  // A plugin hands this screen's own camera to a live tile of its own (plugin API 0.22): the app answers such a tile
  // "own:" (live_view.h is_own) instead of a link.
  caps["own_camera"] = live_view::own_offered();
  // On a turned glass the app may send its live pictures turned as it is (X-Turn): the screen copies them onto the glass
  // straight, and its PPA turns nothing per picture (live_view.cpp, show). LVGL's turn as the hello leaves.
  if (c.live_video && glass::turn() != 0) caps["picture_turn"] = glass::turn();
  caps["live_tiles"] = c.live_tiles;
  // A paper glass: the app sends its pictures in these inks and its values at a calm pace (docs/PAPER.md). The inks
  // of now, not of the start: a panel whose greys are a setting changes them while it runs.
  if (c.inks) caps["inks"] = inks_now();
  caps["psram_kb"] = c.psram_bytes / 1024;
  caps["internal_kb"] = c.internal_bytes / 1024;
#ifdef SD_MOD_TEXT_CARD
  // The template tiles this screen takes (module text_card): how many at once, and the bytes of rows each keeps.
  caps["text_tiles"] = text_card::MAX_TILES;
  caps["text_bytes"] = text_card::MAX_BYTES;
#endif
#ifdef SD_MOD_TODO
  // The items of a to-do list this screen keeps (module todo): the app sends no more.
  caps["todo_items"] = static_cast<unsigned>(todo::MAX_ITEMS);
#endif
}

}  // namespace hw
