#pragma once
// What the tiles of a layout cost in the memory inside the chip, and how much of it this screen has for them
// (firmware 0.34.0+). The screen says both in its hello reply, so the app and the editor can tell before saving whether a
// layout fits, and show how full the screen is, instead of finding out from a screen that restarts (docs/TILE_MEMORY.md).
//
// Why the memory inside the chip: everything else has room. A board with PSRAM keeps the tile list, the cards and the
// pictures there (megabytes free on every bench board); what grows with every tile and stays inside is the text of its
// state and what only some tiles carry (a forecast, a player's sources, a thermostat's modes). A board without PSRAM
// keeps all of it inside.
//
// Pure arithmetic, free of LVGL and ESPHome, so tests/test_tile_memory.cpp checks it on a PC.
// Also held by tests/test_tile_memory.py: every type states a price, and the add-on prices a tile as the screen does.
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <string>
#include "tile_catalogue.h"

namespace tile_memory {
// What a tile costs here comes from the tile catalogue (catalogue/<type>.yaml `memory`, generated into tile_catalogue.h),
// the one place every type states it, so a new type cannot leave the budget guessing: what one tile of the type keeps in
// the memory inside the chip, measured on a board with PSRAM, where the tile itself and its block of extras live in PSRAM.
// A board without PSRAM keeps those inside the chip too, so it pays their size on top, which only the firmware knows
// (sizeof(Tile), sizeof(Extra)): the screen says it in its hello, and the add-on and the editor count with the same rule
// (core.tile_cost, web/src/model/memory.ts; tests/fixtures/memory-conformance.json holds the cases all three answer).
struct Board {
  bool psram = true;
  uint32_t tile_bytes = 0, extra_bytes = 0, page_bytes = 0;
};
inline std::string domain_of(const std::string &entity) { return entity.substr(0, entity.find('.')); }
// The catalogue's entry for a tile's entity or type: a screen card with a price of its own (the energy card), else its
// type's; a type it does not know (none should reach a screen) costs as the dearest.
inline const tile_catalogue::Memory &entry(const std::string &what) {
  for (const auto &m : tile_catalogue::CARDS)
    if (what == m.domain) return m;
  const std::string domain = domain_of(what);
  const tile_catalogue::Memory *dearest = &tile_catalogue::MEMORY[0];
  for (const auto &m : tile_catalogue::MEMORY) {
    if (domain == m.domain) return m;
    if (m.bytes > dearest->bytes) dearest = &m;
  }
  return *dearest;
}
// What one tile costs inside the chip: its type's bytes, what its own choices add (a tap that runs its own action, a
// second line set to one of its values), and on a board without PSRAM the tile itself and, where it keeps one, its block
// of extras.
inline uint32_t cost(const std::string &what, bool action, bool line, const Board &board) {
  const auto &m = entry(what);
  uint32_t bytes = m.bytes + (action ? tile_catalogue::ACTION_BYTES : 0) + (line ? tile_catalogue::LINE_BYTES : 0);
  if (!board.psram) bytes += board.tile_bytes + ((m.extras || action || line) ? board.extra_bytes : 0);
  return bytes;
}
// What one page costs: what it keeps (its title), what each item of its top bar that shows an entity keeps (its text),
// what each of its sections keeps (on a screen that draws them: any other gets none), and on a board without PSRAM the
// page's own record (sizeof(page_protocol::Page)), which holds its bar.
inline uint32_t page_cost(unsigned entity_items, unsigned sections, const Board &board) {
  return tile_catalogue::PAGE_BYTES + entity_items * tile_catalogue::BAR_TEXT_BYTES + sections * tile_catalogue::SECTION_BYTES +
         (board.psram ? 0 : board.page_bytes);
}
// A tile's own choices as the cost counts them: the tap option "action", and a second line "attr:<name>".
inline bool own_action(const std::string &tap) { return tap == "action"; }
inline bool own_line(const std::string &subtitle) { return subtitle.compare(0, 5, "attr:") == 0; }

// Memory the tiles may never take: what a screen keeps free at rest, with its tiles in place, for its busy moments.
// 10 KB since 2026-11-29. It was 40 KB, for the dips a screen was expected to have (a layout that lands, a picture that
// loads, a link that reconnects), and no board has those alike: a 4-inch board with a 480 x 480 glass rests at 35 to
// 55 KB free whatever is on it, so that reserve alone was more than it had, and a layout that ran well for weeks read as
// 200 % of its room (docs/open-issues/little-memory-inside-on-480-glass.md).
//
// What the dips are was measured on that board, second by second from its start (2026-11-29). The deep one, 27 KB, comes
// as the layout arrives, before a tile stands: it does not grow with the tiles, so it is none of their business. With
// its tiles in place a new layout took the board at most 10 KB under its rest. An API client that reads its log beside
// Home Assistant took it 17 KB under, which this reserve does not cover: the share measures the layout, and says a
// screen is full a little late rather than long before it is. A choice on those numbers, not a line that was found by
// running a screen into the ground.
//
// The lowest the heap has been since the start was tried as the measure for a day and taken out again: on the same
// board, with the same tiles, it said 37 % after one start and 79 % after the next. The low falls while the layout
// arrives, in one start before its tiles count and in another after, and it creeps down for as long as a screen is on
// (a P4 board's fell another 10 KB in the four minutes after its tiles stood, at rest). It says how a start went, not
// what a layout takes.
inline constexpr size_t RESERVE = 10 * 1024;
// Below this much free inside the chip a state still sets a tile's state, but no tile gets a new block of extras
// (Tile::set_extra): tiles turn plainer instead of the screen restarting, and the app is told (`short`). A screen may
// dip under it for a moment and nobody sees it: only a state that arrives in that moment goes without its extras.
inline constexpr size_t LOW_WATER = 16 * 1024;

// The room for tiles: what is free now plus what the tiles on the screen already take, less the reserve. Measured with
// the layout in place, so whatever else the screen holds (its fonts, the draw buffer, the panel, the pictures) is out of
// it already, on every board alike.
inline size_t room(size_t free_now, size_t layout_cost) {
  const size_t total = free_now + layout_cost;
  return total > RESERVE ? total - RESERVE : 0;
}

// One sample a minute.
inline constexpr uint32_t SAMPLE_MS = 60000;
// How long a layout settles before the room is sampled (firmware 0.51.0). The first minute after a start or a new layout
// sits below where the screen settles: Home Assistant sends every state at once, the cards are built and the pages
// prepared (in their first ten seconds a 4-inch board with a 480 x 480 glass went 13 KB under where it settled and a
// CYD 8 KB, 2026-11-29). A sample from that minute is not what the screen has, so until it is over the screen says
// nothing about its room and the editor shows that it is measuring.
inline constexpr uint32_t SETTLE_MS = 60000;

// Whether the room is sampled now: with a whole layout in place (`landed`, the moment it landed, 0 for none yet) that has
// been there for SETTLE_MS, and a minute after the last sample. The clock may wrap.
inline bool sample_due(uint32_t now, uint32_t landed, bool have_samples, uint32_t sampled_at) {
  if (!landed || now - landed < SETTLE_MS) return false;
  return !have_samples || now - sampled_at >= SAMPLE_MS;
}

// The room reported is the smallest of the last few samples, one a minute: the free heap moves with every picture and
// state, and the editor should show one steady number that errs on the safe side. Before the first sample the room is not
// known (`known()`), and the screen says nothing about it rather than a room of nothing.
struct Window {
  static constexpr unsigned SIZE = 5;
  size_t samples[SIZE]{};
  unsigned count = 0, next = 0;
  void add(size_t value) {
    samples[next] = value;
    next = (next + 1) % SIZE;
    if (count < SIZE) ++count;
  }
  bool known() const { return count > 0; }
  size_t least() const {
    if (!count) return 0;
    size_t least = samples[0];
    for (unsigned i = 1; i < count; ++i) least = std::min(least, samples[i]);
    return least;
  }
  void clear() { count = next = 0; }
};
}  // namespace tile_memory
