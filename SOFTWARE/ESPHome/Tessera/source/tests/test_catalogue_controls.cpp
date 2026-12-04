#include "screen_text_en.h"
// The direct controls a tile draws come from the tile catalogue (docs/CATALOGUE.md): tile_controls::panel_available,
// the TOGGLE key and the small slider (inline_kind) ask tile_catalogue.h CONTROLS and INLINE, which
// tools/generate_catalogue.py writes from catalogue/<type>.yaml. Every type against every control any type has: a panel
// stands exactly where the type's own file names the control, so a list of types written by hand beside the catalogue
// fails here as soon as the two differ.
// c++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_catalogue_controls.cpp -o /tmp/t && /tmp/t
#define THEME_TEST
#include "../components/smart_display/tile_controls.h"
#include <cassert>
#include <cstdio>
#include <set>
#include <string>

using namespace tile_controls;
using runtime_tiles::Tile;

static bool listed(const std::string &domain, const std::string &key) {
  for (const auto &control : tile_catalogue::CONTROLS)
    if (domain == control.domain && key == control.key) return true;
  return false;
}

// A tile of the type that can do everything Home Assistant lets it: every feature bit, on, a card two cells wide.
static Tile capable(const std::string &domain, const std::string &controls) {
  Tile t;
  t.entity = domain + ".x"; t.state = "on"; t.received = true; t.supported = 0xFFFFFFFFu; t.controls = controls; t.wide = true;
  return t;
}

int main() {
  std::set<std::string> keys;
  for (const auto &control : tile_catalogue::CONTROLS) keys.insert(control.key);
  unsigned checked = 0;
  for (const char *domain : tile_catalogue::DOMAINS) {
    const std::string d = domain;
    if (d == "screen") continue;  // the screen's own cards have no Home Assistant entity and no controls
    // The kinds whose panel follows from the type alone, or from the type and a flag a capable tile has. A select's
    // stepper is its pair of chevrons (a key row), so it is held by the row below.
    for (const char *kind : {"toggle", "run", "slider", "stepper", "speed", "position", "volume", "setpoint", "brightness"}) {
      if (std::string(kind) == "stepper" && (d == "select" || d == "input_select")) continue;
      const Tile t = capable(d, kind);
      if (panel_available(t) != listed(d, kind)) {
        std::printf("%s %s: panel_available %d, catalogue %d\n", domain, kind, panel_available(t), listed(d, kind));
        return 1;
      }
      ++checked;
    }
    // A select's chevrons stand where its catalogue has the stepper.
    if (d == "select" || d == "input_select") assert(panel_available(capable(d, "stepper")) == listed(d, "stepper"));
    // The switch a toggle panel sends: the type's own turn_on, where its catalogue has the toggle.
    assert(key_action(capable(d, "toggle"), TOGGLE).valid() == listed(d, "toggle"));
    // A control the screen does not draw as a panel on a tile (a robot's map and rooms) is never one, whatever the type.
    for (const char *other : {"map", "rooms", "routines", "map_rooms"}) assert(!panel_available(capable(d, other)));
    // The small slider beside the name: the control the catalogue names for it (`inline: {control}`), always one of
    // the type's own, drawn as that control's panel.
    std::string slider;
    for (const auto &entry : tile_catalogue::INLINE) if (d == entry.domain) slider = entry.key;
    assert(inline_kind(d) == slider);
    Tile small = capable(d, ""); small.inline_control = "slider";
    assert(panel_kind(small) == slider);
    if (!slider.empty()) assert(listed(d, slider) && panel_available(small));
  }
  // Every key the catalogue lists is a key of some type; none is made up here.
  for (const char *kind : {"toggle", "run", "slider", "stepper", "speed", "position", "volume", "setpoint", "brightness"})
    assert(keys.count(kind));
  assert(checked > 200);
  std::printf("catalogue controls: %u checks\n", checked);
  return 0;
}
