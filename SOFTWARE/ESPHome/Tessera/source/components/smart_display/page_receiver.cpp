// Protocol parsing: what ESP Screens sends a screen, read into the model (runtime_tiles.h declares receive()).
//
// Compiled on its own, not inline in main.cpp (firmware 0.3.3+). On Xtensa (the ESP32 and the ESP32-S3) ESP-IDF puts
// the literal pool of an object file in front of all of that file's code, and an l32r instruction reaches at most
// 256 KB back to its literal. Every header of this component lands in main.cpp, and with the 0.3.8 features its code
// grew past that range: the S3 boards failed to link with "dangerous relocation: l32r: literal target out of range",
// in this very function, and the CYD was 1.5 KB from the same error. Its own file gives it its own literal pool and
// takes some 30 KB out of main.cpp. docs/RELEASING.md tells how to recognise the limit.
#include "esphome/core/log.h"
#include "runtime_tiles.h"

#include <memory>

namespace runtime_tiles {
static bool parse_bar_item(JsonVariant value, header_bar::Item &item) {
    if (!value.is<JsonObject>()) return false;
    item.kind = header_bar::kind(string(value["k"], 8));
    if (item.kind == header_bar::Kind::none) return false;
    uint32_t icon = tile_icon::codepoint(string(value["i"], 8));
    item.icon = icon && has_icon_glyph(icon) ? icon : 0;
    item.text = string(value["t"], header_bar::TEXT_BYTES);
    item.epoch = value["e"].is<unsigned>() ? value["e"].as<uint32_t>() : 0;
    item.has_color = header_bar::color(string(value["c"], 8), item.color);
    // The Wi-Fi item that shows only while the signal is weak or gone (firmware 0.38.0), and the battery that shows only
    // while it runs low (firmware 0.41.0).
    item.only_weak = (item.kind == header_bar::Kind::wifi || item.kind == header_bar::Kind::battery) &&
                     value["a"].is<unsigned>() && value["a"].as<unsigned>() == 1;
    item.icon_only = item.kind == header_bar::Kind::plugin && value["o"].is<unsigned>() && value["o"].as<unsigned>() == 1;
    // An entity's item (firmware 0.56.0+): the index of the tile whose card a tap on it opens, one on a page or a tile of
    // the top bar (Tile::BAR_TILE).
    if (value["d"].is<unsigned>() && value["d"].as<unsigned>() < header_bar::DOORBELL_CARD) item.card = static_cast<uint16_t>(value["d"].as<unsigned>());
    // A missed ring (module doorbell): its item opens that ring again.
    if (item.kind == header_bar::Kind::ago && value["b"].is<unsigned>() && value["b"].as<unsigned>() == 1) item.card = header_bar::DOORBELL_CARD;
    // Until when it stands (`x`, unix time): a missed ring that its automation keeps for a while.
    item.until = value["x"].is<unsigned>() ? value["x"].as<uint32_t>() : 0;
    if (item.kind == header_bar::Kind::ago && item.epoch == 0) return false;
    // A plugin's item names itself: plugin:<plugin>.<item> (docs/PLUGINS.md).
    if (item.kind == header_bar::Kind::plugin && !plugin_key(item.text)) return false;
    return true;
}
static bool parse_bar(JsonVariant items, header_bar::Bar &out) {
  if (!items.is<JsonArray>() || items.as<JsonArray>().size() > header_bar::MAX_ITEMS) return false;
  for (JsonVariant value : items.as<JsonArray>()) {
    header_bar::Item item;
    if (!parse_bar_item(value, item)) return false;
    out.items[out.count++] = std::move(item);
  }
  out.received = true;
  return true;
}
// Reading what Home Assistant sent. Every loop here walks a JsonArray that ArduinoJson hands back from the
// document, and GCC 14 cannot tell that apart from a reference into the temporary the call was made on:
// `for (JsonVariant v : root["slots"].as<JsonArray>())` raises -Wdangling-reference, eighteen times in this
// one function. The array is a handle into the document, which outlives the loop by a long way, so the
// warning is wrong here - and turning it off for this function only keeps it working everywhere else, where
// the same warning would be worth reading. Naming each array instead would mean moving braces through the
// parser of the layout protocol, which is not a trade this is worth.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdangling-reference"
std::string receive(const std::string &payload) {
  reply_memory = false;
  if (!enabled) return "Use the Easy Setup profile";
  if (payload.size() > 4096) return "Error: message too large";
  std::string result = "Error: invalid message";
  Fingerprint packet_hash;
  packet_hash.add(payload);
  uint32_t packet_sequence = 0;
  bool sequenced = false;
  // Every op but commit and ping is a lambda of its own that is never inlined (`noinline`), called at once: a message
  // pays only its own op's stack, not the sum of all of them. As one function the parser took 9,456 bytes of the loop
  // task's 16 KB for any message (a tile's Extra alone is 1,284), and a layout's commit built its page on top of that:
  // 40 bytes were left on a Guition 10.1 with a large layout (2026-11-16). docs/ARCHITECTURE.md, "The loop's stack".
  const bool accepted = esphome::json::parse_json(payload, [&](JsonObject root) -> bool {
    if (root["v"].as<int>() != page_protocol::VERSION) {
      const auto problem = root["v"].is<unsigned>() && root["v"].as<unsigned>() == 1 ? ProtocolProblem::old_addon : ProtocolProblem::unsupported;
      if (protocol_problem != problem) { protocol_problem = problem; cancel_layout_input(false); refresh_all(redraw_log::Why::protocol_problem); }
      result = problem == ProtocolProblem::old_addon ? "Configuration problem. Update add-on." : "Error: protocol version";
      return false;
    }
    auto op = string(root["op"]);
    reply_memory = op == "hello" || op == "ping";
#ifdef SD_MOD_CALL
    // A call from a bench (docs/CALLS.md, "Measuring a call from a desk"), only with Debug mode on and outside the
    // add-on's session: the op `call` as it is, with links to a computer that plays the other screen, so what a screen
    // sends back of the far end's voice is measured instead of listened for.
    if (op == "call_bench" && settings_screen::debug_mode) return [&]() __attribute__((noinline)) -> bool {
      // `nl`: the canceller's level for this measurement (0 normal, 1 aggressive, 2 very aggressive), until a restart.
      if (root["nl"].is<unsigned>() && call::echo_level) call::echo_level(root["nl"].as<unsigned>());
      if (string(root["s"], 8).empty()) { result = "Call bench"; return true; }
      call::on_call(string(root["s"], 8), string(root["k"], 16), string(root["n"], 60), string(root["i"], 8),
                    root["vd"].is<unsigned>() && root["vd"].as<unsigned>() == 1, string(root["l"], 200), string(root["tk"], 200),
                    !(root["pc"].is<unsigned>() && root["pc"].as<unsigned>() == 0), string(root["w"], 16),
                    root["vs"].is<unsigned>() ? static_cast<int>(root["vs"].as<unsigned>() == 1) : -1,
                    root["ec"].is<unsigned>() ? static_cast<int>(root["ec"].as<unsigned>() == 1) : -1, string(root["ds"], 32));
      result = "Call bench";
      return true;
    }();
#endif
#ifdef SWIPE_PROFILE
    // Diagnostic builds only, and outside the add-on's session so a bench script can send them (docs/SWIPE_PROFILE.md).
    if (op == "swipe_test") return [&]() __attribute__((noinline)) -> bool {
      // Page switches without a finger, `n` of them `ms` apart; `back` (ms) swipes straight back after each one, like a
      // quick second swipe.
      swipe_test(root["n"] | 20u, root["ms"] | 1200u, root["back"] | 0u);
      result = "Swipe test started";
      return true;
    }();
    if (op == "heap_walk") return [&]() __attribute__((noinline)) -> bool {
      // How long one walk of each heap holds its lock, the time the panel's bounce-buffer interrupt waits on that core.
#ifdef USE_ESP32
      for (const uint32_t caps : {(uint32_t) MALLOC_CAP_INTERNAL, (uint32_t) MALLOC_CAP_SPIRAM}) {
        multi_heap_info_t info;
        const int64_t start = esp_timer_get_time();
        heap_caps_get_info(&info, caps);
        const int64_t took = esp_timer_get_time() - start;
        ESP_LOGI("swipe_prof", "heap walk %s: %lld us, %u blocks (%u free), largest %u", caps == MALLOC_CAP_SPIRAM ? "psram" : "internal",
                 (long long) took, (unsigned) (info.allocated_blocks + info.free_blocks), (unsigned) info.free_blocks,
                 (unsigned) info.largest_free_block);
      }
#endif
      result = "Heap walked";
      return true;
    }();
    if (op == "kept_pages") return [&]() __attribute__((noinline)) -> bool {
      // At most `n` pages kept beside the one on the glass (kept_pages.h), -1 for as many as fit: the A/B of that round.
      kept_limit = root["n"] | -1;
      forget_kept();
      ESP_LOGI("swipe_prof", "kept pages: %d", kept_limit);
      result = "Kept pages set";
      return true;
    }();

#endif
    if (op == "hello") return [&]() __attribute__((noinline)) -> bool {
      uint64_t request;
      if (!page_protocol::key(string(root["request"]), request)) return false;
      // Tessera says whether it has tiles for this screen yet (app 0.4.74+): without, the starting screen asks for them.
      awaiting_tiles = root["empty"].is<bool>() && root["empty"].as<bool>();
      // What the app reads besides (its `features`): "pictures", every picture asked as one question (picture_question.h).
      // An older app says nothing, and gets the fields it reads.
      app_reads_questions = false;
      if (root["features"].is<JsonArray>())
        for (JsonVariant feature : root["features"].as<JsonArray>())
          if (feature.is<const char *>() && std::string(feature.as<const char *>()) == "pictures") app_reads_questions = true;
      const uint64_t random = (uint64_t{esphome::random_uint32()} << 32) | esphome::random_uint32();
      result = "Session:" + protocol_key(transfer.grant(request, random));
      return true;
    }();
    uint64_t lease, revision;
    if (!page_protocol::key(string(root["session"]), lease) ||
        !page_protocol::key(string(root["rev"]), revision) || !root["seq"].is<unsigned>()) return false;
    packet_sequence = root["seq"].as<unsigned>();
    const auto packet = transfer.packet(lease, packet_sequence, packet_hash.value);
    if (packet == page_protocol::Packet::reject) { result = "Error: obsolete message"; return false; }
    if (packet == page_protocol::Packet::duplicate) {
      result = transfer.whole(model.ready()) ? "Synced" : "Loading tiles";
      return true;
    }
    sequenced = true;
    if (op == "begin") return [&]() __attribute__((noinline)) -> bool {
      // The way the glass is to hang and the grid the layout is counted on (firmware 0.53.0+, the hello's "grids"): an
      // app that sends neither means the way and the grid the screen has. Glass that is not square stands up or lies
      // down with the grid of that way; a square screen hangs as it is, its Rotation setting turns it without a new
      // grid. A grid that way of the glass cannot take is refused whole, before anything changes.
      bool upright = canvas_upright;
      if (!root["upright"].isNull()) {
        if (!root["upright"].is<bool>()) return false;
        if (!square_glass) upright = root["upright"].as<bool>();
      }
      Grid target = upright == canvas_upright ? grid : chosen_grids[upright ? 1 : 0];
      if (!root["grid"].isNull()) {
        auto cells = root["grid"].as<JsonArray>();
        if (cells.isNull() || cells.size() != 2 || !cells[0].is<unsigned>() || !cells[1].is<unsigned>() ||
            !GRID_RANGES[upright ? 1 : 0].takes(cells[0].as<unsigned>(), cells[1].as<unsigned>())) {
          result = "Error: grid"; return false;
        }
        target = Grid{cells[0].as<unsigned>(), cells[1].as<unsigned>()};
      }
      const bool regridded = upright != canvas_upright || target.columns != grid.columns || target.rows != grid.rows;
      if (!root["tiles"].is<unsigned>() || !root["pages"].is<unsigned>() || !root["home"].is<unsigned>() ||
          !root["title"].is<const char *>() || root["title"].as<std::string>().size() > 96 ||
          root["pages"].as<unsigned>() == 0 || root["pages"].as<unsigned>() > target.pages() ||
          root["tiles"].as<unsigned>() > target.max_tiles() || root["home"].as<unsigned>() >= root["pages"].as<unsigned>() ||
          !root["keepalive"].is<unsigned>() || root["keepalive"].as<unsigned>() < 5 || root["keepalive"].as<unsigned>() > 3600)
        return false;
      const bool was_active = transfer.whole(model.ready());
      auto candidate = transfer;
      const auto begin = candidate.begin(revision, root["pages"].as<unsigned>(), root["tiles"].as<unsigned>());
      if (begin == page_protocol::Begin::reject) return false;
      const bool was_problem = protocol_problem != ProtocolProblem::none;
      if (begin == page_protocol::Begin::unchanged && !regridded) {
        transfer = candidate;
        protocol_problem = ProtocolProblem::none;
        last_received = esphome::millis();
        keepalive_seconds = root["keepalive"].as<unsigned>();
        if (was_problem) refresh_all(redraw_log::Why::protocol_problem_over);
        result = "Synced"; return true;
      }
      if (upright != canvas_upright) {
        // The other way round: the grid it is given that way is kept with it, and the screen starts again (hang).
        chosen_grids[upright ? 1 : 0] = target;
        save_grids();
        hang(upright);
        result = "Restarting";
        return true;
      }
      if (was_active && shown_page && *shown_page >= 0 && static_cast<size_t>(*shown_page) < model.page_data.records.size()) {
        previous_page_id = model.page_data.records[*shown_page].id;
        had_previous_page = true;
      }
      // A new grid takes new cards: what was open closes first, as for any new layout, and the old layout goes with the
      // cards it was drawn on (model.begin below replaces it).
      if (regridded) {
        cancel_layout_input();
        regrid(target.columns, target.rows);
      }
      if (!model.begin(root["tiles"].as<unsigned>(), root["pages"].as<unsigned>(), string(root["title"], 96), [] { cancel_layout_input(); })) {
        // The layout of the old grid cannot stay on the new one: the screen says it has none (the refusal stays).
        if (regridded) { const std::string refusal = model.refusal; model.begin(0, 1, ""); model.refusal = refusal; transfer.begun = false; }
        refresh_all(redraw_log::Why::layout_refused); result = model.refusal.empty() ? "Error: layout" : model.refusal; return false;
      }
      transfer = candidate;
      protocol_problem = ProtocolProblem::none;
      last_received = esphome::millis();
      keepalive_seconds = root["keepalive"].as<unsigned>();
      model.page_data.home = root["home"].as<unsigned>();
      inbox = string(root["inbox"], 160);
      layout_rev = protocol_key(revision);
      if (root["clock_24h"].is<bool>()) settings_screen::set("clock_24h", root["clock_24h"].as<bool>() ? 1 : 0);
      uint32_t numbers = screen_text_numbers();
      const int style = root["numbers"].is<const char *>() ? screen_text::number_style_of(root["numbers"].as<std::string>()) : -1;
      if (style >= 0) numbers = (numbers & ~0xFu) | static_cast<unsigned>(style);
      if (root["group_min"].is<unsigned>() && root["group_min"].as<unsigned>() >= 1 && root["group_min"].as<unsigned>() <= 2)
        numbers = (numbers & ~0x30u) | (root["group_min"].as<unsigned>() << 4);
      if (root["percent_space"].is<bool>()) numbers = (numbers & ~0xC0u) | ((root["percent_space"].as<bool>() ? 2u : 1u) << 6);
      if (numbers != screen_text_numbers()) { screen_text_numbers(numbers); numbers_preference.save(&numbers); }
      refresh_all(redraw_log::Why::new_layout);
      result = "Loading tiles";
      return true;
    }();
    if (op == "appearance") return [&]() __attribute__((noinline)) -> bool {
      uint64_t base;
      if (!transfer.whole(model.ready()) || !page_protocol::key(string(root["base"]), base) ||
          !transfer.matches(base) || !root["title"].is<const char *>() ||
          root["title"].as<std::string>().size() > 96 || !root["pages"].is<JsonArray>() || !root["tiles"].is<JsonArray>()) return false;
      const auto pages = root["pages"].as<JsonArray>(), tiles = root["tiles"].as<JsonArray>();
      if (pages.size() > page_protocol::MAX_PAGES || tiles.size() > page_protocol::MAX_TILES) return false;
      TileSet seen_tiles;
      uint32_t seen_pages = 0;
      // Validate the complete bounded edit before touching the sole live model.
      // The JSON document is the staging area, not a second set of tile records.
      for (JsonVariant item : pages) {
        if (!item.is<JsonObject>() || !item["p"].is<unsigned>() || !item["title"].is<const char *>()) return false;
        const unsigned page = item["p"].as<unsigned>();
        if (page >= model.page_data.records.size() || (seen_pages & (uint32_t{1} << page)) ||
            item["title"].as<std::string>().size() > 96) return false;
        seen_pages |= uint32_t{1} << page;
      }
      for (JsonVariant item : tiles) {
        if (!item.is<JsonObject>() || !item["i"].is<unsigned>() || !item["name"].is<const char *>() ||
            !item["background"].is<const char *>()) return false;
        const unsigned index = item["i"].as<unsigned>();
        if (index >= model.count || seen_tiles.test(index) ||
            item["name"].as<std::string>().size() > 80 || item["background"].as<std::string>().size() > 16) return false;
        seen_tiles.set(index);
      }
      const std::string title = string(root["title"], 96);
      model.title = title;
      for (JsonVariant item : pages) model.page_data.records[item["p"].as<unsigned>()].title = string(item["title"], 96);
      transfer.revision = revision;
      layout_rev = protocol_key(revision);
      for (JsonVariant item : tiles) {
        const unsigned index = item["i"].as<unsigned>();
        auto &tile = model.tiles[index];
        const std::string name = string(item["name"], 80);
        // A key's name stands under it on its clock, which draws it (firmware 0.8.0+).
        if (tile.is_key() && name != tile.name) refresh_tile(tile.parent, redraw_log::TileWhy::appearance);
        tile.name = name;
        const std::string background = string(item["background"], 16);
        tile.background = tile_palette::color(background);
        tile.transparent = tile_palette::transparent(background);
        refresh_tile(index, redraw_log::TileWhy::appearance);
        if (active_index == static_cast<int>(index)) detail_update(tile);
        refresh_detail(index);
      }
      last_received = esphome::millis();
      refresh_header_only();
      result = "Synced";
      return true;
    }();
    if (!transfer.matches(revision)) { result = "Resend needed"; return false; }
    if (op == "ping") {
      last_received = esphome::millis();
      result = transfer.whole(model.ready()) ? "Synced" : "Resend needed";
      return true;
    }
    if (op == "bar_value") return [&]() __attribute__((noinline)) -> bool {
      if (!transfer.active || !root["targets"].is<JsonArray>()) return false;
      const auto targets = root["targets"].as<JsonArray>();
      if (targets.size() == 0 || targets.size() > page_protocol::MAX_PAGES * header_bar::MAX_ITEMS) return false;
      header_bar::Item item;
      if (!parse_bar_item(root["item"], item)) return false;
      // A target is page * stride + index: six, or what the app says it numbered by (`w`, app 0.4.57+, to a screen whose
      // hello said it takes more items), so an app and a screen of different ages still mean the same slot.
      const unsigned stride = root["w"].is<unsigned>() ? root["w"].as<unsigned>() : header_bar::WIRE_ITEMS;
      if (stride < 1 || stride > header_bar::MAX_ITEMS) return false;
      std::bitset<page_protocol::MAX_PAGES * header_bar::MAX_ITEMS> seen;
      // Validate every destination before changing any page. No staging copy
      // of the page bars or additional persistent firmware storage is needed.
      for (JsonVariant value : targets) {
        if (!value.is<unsigned>()) return false;
        const unsigned target = value.as<unsigned>();
        const unsigned page = target / stride, index = target % stride;
        if (page >= model.page_data.records.size() || index >= model.page_data.records[page].bar.count ||
            target >= seen.size() || seen.test(target)) return false;
        seen.set(target);
      }
      bool visible_changed = false;
      for (JsonVariant value : targets) {
        const unsigned target = value.as<unsigned>();
        const unsigned page = target / stride, index = target % stride;
        auto &current = model.page_data.records[page].bar.items[index];
        if (!(current == item)) {
          current = item;
          visible_changed |= shown_page && *shown_page == static_cast<int>(page);
        }
      }
      if (visible_changed) refresh_header_only();
      last_received = esphome::millis();
      result = "Synced";
      return true;
    }();
#ifdef SD_MOD_SECTIONS
    // A page's section summaries anew (`t`, one text per section, in its order), as their entities change.
    if (op == "sums") return [&]() __attribute__((noinline)) -> bool {
      if (!transfer.active || !root["p"].is<unsigned>() || root["p"].as<unsigned>() >= model.page_data.records.size() ||
          !root["t"].is<JsonArray>()) return false;
      const unsigned index = root["p"].as<unsigned>();
      auto &sections = model.page_data.records[index].sections;
      if (root["t"].as<JsonArray>().size() != sections.size()) return false;
      size_t i = 0;
      for (JsonVariant text : root["t"].as<JsonArray>()) sections[i++].summary = string(text, section_layout::SUMMARY_BYTES);
      ::sections::summaries(int(index));
      last_received = esphome::millis();
      result = "Synced";
      return true;
    }();
#endif
    if (op == "page" || op == "bar") return [&]() __attribute__((noinline)) -> bool {
      if (!root["p"].is<unsigned>() || root["p"].as<unsigned>() >= model.page_data.records.size()) return false;
      const unsigned index = root["p"].as<unsigned>();
      if ((op == "page" && (transfer.active || transfer.received_page(index))) ||
          (op == "bar" && !transfer.active)) return false;
      page_protocol::Page next;
      if (!parse_bar(root["items"], next.bar)) return false;
      if (op == "page") {
        if (!page_protocol::key(string(root["id"]), next.id) || !root["home_control"].is<bool>() ||
            !root["excluded"].is<bool>() || !root["title"].is<const char *>() ||
            root["title"].as<std::string>().size() > 96) return false;
        for (size_t i = 0; i < model.page_data.records.size(); ++i)
          if (transfer.received_page(i) && model.page_data.records[i].id == next.id) return false;
        next.title = string(root["title"], 96);
        next.home_control = root["home_control"].as<bool>();
        next.excluded = root["excluded"].as<bool>();
        if (root["dock"].is<bool>()) next.dock = root["dock"].as<bool>();
        if (root["icon"].is<const char *>()) next.icon = tile_icon::codepoint(root["icon"].as<std::string>());
#ifdef SD_MOD_SECTIONS
        // Its sections (docs/PAGES.md "Sections"): [column, row, columns, rows, icon, title, summary, options] each, checked whole
        // against the grid before the page is taken; a page whose blocks leave the grid or cover each other is refused.
        if (!root["sections"].isNull()) {
          if (!root["sections"].is<JsonArray>() || root["sections"].as<JsonArray>().size() > section_layout::MAX) {
            result = "Error: sections"; return false;
          }
          // Exactly its room: a page's sections stay inside the chip as long as the layout (tile_catalogue::SECTION_BYTES).
          next.sections.reserve(root["sections"].as<JsonArray>().size());
          for (JsonVariant item : root["sections"].as<JsonArray>()) {
            if (!item.is<JsonArray>() || item.as<JsonArray>().size() < 6) { result = "Error: sections"; return false; }
            JsonArray fields = item.as<JsonArray>();
            for (size_t i = 0; i < 4; ++i) if (!fields[i].is<unsigned>() || fields[i].as<unsigned>() > section_layout::DIM) { result = "Error: sections"; return false; }
            section_layout::Section section;
            section.column = uint8_t(fields[0].as<unsigned>()); section.row = uint8_t(fields[1].as<unsigned>());
            section.columns = uint8_t(fields[2].as<unsigned>()); section.rows = uint8_t(fields[3].as<unsigned>());
            section.icon = tile_icon::codepoint(string(fields[4], 8));
            section.title = string(fields[5], section_layout::TITLE_BYTES);
            if (fields.size() > 6) section.summary = string(fields[6], section_layout::SUMMARY_BYTES);
            // Its options as bits (8th field): 1 the panel in contrast.
            if (fields.size() > 7 && fields[7].is<unsigned>()) {
              section.contrast = (fields[7].as<unsigned>() & 1) != 0;
              // 2: its tiles follow the contrast, the whole section in the other look.
              section.follow = section.contrast && (fields[7].as<unsigned>() & 2) != 0;
            }
            next.sections.push_back(std::move(section));
          }
          if (!section_layout::valid(next.sections, grid.columns, grid.rows)) { result = "Error: sections"; return false; }
        }
#endif
        if (!transfer.page(index)) return false;
        model.page_data.records[index] = std::move(next);
      } else {
        auto &current = model.page_data.records[index].bar;
        bool same = current.count == next.bar.count;
        for (size_t i = 0; same && i < current.count; ++i) same = current.items[i] == next.bar.items[i];
        current = std::move(next.bar);
        if (!same && shown_page && *shown_page == static_cast<int>(index)) refresh_header_only();
      }
      last_received = esphome::millis();
      result = transfer.active ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "commit") {
      // A retried commit with a new sequence acknowledges the same document.
      // It must not navigate back to the page shown before the transfer.
      if (transfer.whole(model.ready())) {
        last_received = esphome::millis(); result = "Synced"; return true;
      }
      // Every key stands under a bedside clock of this layout (firmware 0.8.0+): a key of anything else has no place.
      for (size_t i = 0; i < model.count; ++i)
        if (model.tiles[i].is_key() && (static_cast<size_t>(model.tiles[i].parent) >= model.count ||
                                        !model.tiles[model.tiles[i].parent].is_bedside() || !model.tiles[model.tiles[i].parent].full)) {
          result = "Error: incomplete layout"; return false;
        }
      if (!transfer.commit()) { result = "Error: incomplete layout"; return false; }
      model.configured = true;
      if (shown_page) *shown_page = model.page_data.restore(previous_page_id, had_previous_page);
      if (layout_changed) layout_changed();
      // A new layout takes the whole glass: on a glass of ink one whole print, at once, also where no pages are built
      // ahead (one page, no room for kept pages) and on a glass that prints on the minute (paper_print.h).
      glass_moment::whole(esphome::millis());
      prepare_start();  // every other page built ahead (firmware 0.3.2+)
      last_received = esphome::millis();
      // The room is sampled once this layout has settled (tile_memory::SETTLE_MS, firmware 0.51.0).
      layout_landed_at = std::max<uint32_t>(1, last_received);
      refresh_all(redraw_log::Why::layout_complete);
#ifdef USE_ESP32
      // Building every tile inside the API's call is the deepest the loop task goes; this is the figure the
      // loop_task_stack_size in hardware/esp-idf.yaml is sized from (firmware 0.3.1+).
      loop_stack::report("layout applied, ", (unsigned) uxTaskGetStackHighWaterMark(nullptr));
#endif
      result = "Synced";
      return true;
    }
    if (op != "tile" && !transfer.active) { result = "Resend needed"; return false; }
    if (op == "call") return [&]() __attribute__((noinline)) -> bool {
#ifdef SD_MOD_CALL
      // A call between screens (module call, docs/CALLS.md): `s` out, ring, live, held or end; `k` its key, `n` the other
      // screen's name, `i` its icon, `vd` video, `l` the stream of the other, `tk` where this screen sends its voice,
      // `ds` the token this screen serves its own camera and voice under in a direct call (call_serve.h; `l` is then the
      // other screen's own address and `tk` is absent), `pc` the other's camera is on, `w` why it ended, `vs` and `ec` the call's voice switching and echo cancelling (docs/CALLS.md, "Echo"; the state `set` brings only these),
      // `rt` with a ring: the link of the ringtone chosen for this screen (docs/CALLS.md, "Ringtone").
      call::on_call(string(root["s"], 8), string(root["k"], 16), string(root["n"], 60), string(root["i"], 8),
                    root["vd"].is<unsigned>() && root["vd"].as<unsigned>() == 1, string(root["l"], 200), string(root["tk"], 200),
                    !(root["pc"].is<unsigned>() && root["pc"].as<unsigned>() == 0), string(root["w"], 16),
                    root["vs"].is<unsigned>() ? static_cast<int>(root["vs"].as<unsigned>() == 1) : -1,
                    root["ec"].is<unsigned>() ? static_cast<int>(root["ec"].as<unsigned>() == 1) : -1, string(root["ds"], 32),
                    string(root["rt"], 200));
#endif
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "contacts") return [&]() __attribute__((noinline)) -> bool {
#ifdef SD_MOD_CALL
      std::string rows;
      serializeJson(root["r"], rows);
      call::on_contacts(rows, root["p"].is<unsigned>() && root["p"].as<unsigned>() > 0, root["more"].is<unsigned>() && root["more"].as<unsigned>() == 1);
#endif
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "sound") return [&]() __attribute__((noinline)) -> bool {
      // A sound chosen in the app that belongs to no module (docs/SOUNDS.md): `u` the link of its file, played once as
      // soon as it is here (an alert's tone, sent beside the alert). Only a screen whose hello says `sounds` gets it.
#ifdef USE_SPEAKER
      kept_sound::play(string(root["u"], 200));
#endif
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "doorbell") return [&]() __attribute__((noinline)) -> bool {
      // A ring (module doorbell, docs/DOORBELL.md): an automation fired esp_screens_doorbell, and ESP Screens names its
      // camera (`e`), its name (`n`), the ring's key (`k`), when it rang (`r`, unix time) and how long it stays untouched
      // (`t`, seconds), whether its view opens quiet (`m`) and rings without the chime (`nc`), its door when it has one
      // (`d`: 1 a lock, with its state `ds`, 2 an action), the stream the app made for this screen (`l`, opened at
      // once), where it sends its voice (`tk`, its Talk key) and the chime chosen for it (`ch`, docs/SOUNDS.md); or, with `c`, that this ring was answered on another screen or dismissed and closes here too; or, with
      // `ds` alone, its lock's new state. Only a screen whose hello says `doorbell` gets it.
#ifdef SD_MOD_DOORBELL
      const std::string key = string(root["k"], 16);
      if (key.empty()) return false;
      if (root["c"].is<unsigned>() && root["c"].as<unsigned>() == 1) {
        doorbell::close_ring(key);
      } else if (root["e"].isNull() && root["ds"].is<const char *>()) {
        doorbell::door_state(key, string(root["ds"], 16));
      } else {
        const std::string entity = string(root["e"], 120), name = string(root["n"], 60);
        if (!valid_entity(entity)) return false;
        doorbell::ring(entity, name.empty() ? entity : name, key, root["r"].is<unsigned>() ? root["r"].as<uint32_t>() : 0,
                       root["t"].is<unsigned>() ? root["t"].as<uint32_t>() : 0, root["d"].is<unsigned>() ? root["d"].as<unsigned>() : 0,
                       string(root["ds"], 16), root["m"].is<unsigned>() && root["m"].as<unsigned>() == 1,
                       !(root["nc"].is<unsigned>() && root["nc"].as<unsigned>() == 1), string(root["l"], 200),
                       string(root["tk"], 200), string(root["ch"], 200));
      }
#endif
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "camera") return [&]() __attribute__((noinline)) -> bool {
      // A link to a camera's image (app 0.2.66+): the answer to camera_request ("full"), or an alert's image ("alert",
      // announced with an empty link before show_alert and sent again with the link), or the media card's cover
      // ("cover", app 0.2.77+). Only ESP Screens' own port.
      std::string view = string(root["t"], 8), entity = string(root["e"], view == "live" ? 400 : 120);
      const std::string url = string(root["u"], 240);
      uint32_t number = root["view"].is<unsigned>() ? root["view"].as<unsigned>() : 0;
      bool numbered = root["view"].is<unsigned>();
      // "q" (an app that reads questions, picture_question.h): the answer to a question by its number `n`, which says
      // how it was asked (the `t` and `e` an older app answers with) and the owner's own number of it, so it goes on
      // where that answer always went.
      if (view == "q") {
        const auto *asked = root["n"].is<unsigned>() ? picture_numbers.find(root["n"].as<unsigned>()) : nullptr;
        if (!asked) {
          ESP_LOGD("picture", "answer to a question no longer asked: dropped");
          result = "Synced";
          return true;
        }
        view = asked->kind;
        entity = asked->entity;
        number = asked->own;
        numbered = true;
      }
      // "live" (app 0.2.91+): a page's pictures, asked per tile (tile_picture.h); `e` names the tile's entity.
      // "lib" (app 0.4.42+, firmware 0.24.0+): the covers of a page of a player's library, one picture.
      // "saver" (app 0.4.48, firmware 0.29.0+): the screensaver's picture of the whole glass, as a full view's.
      // "vmap" (module vacuum): a vacuum card's map, cleaned up by the app (vacuum_map.py).
      // "pcard" (plugin API 0.13): the pictures of a plugin's card over the page; `e` names the card (plugin:<p>.<card>).
      // "psaver" (plugin API 0.14): the pictures of a plugin's screensaver; `e` names it (plugin:<p>.<saver>).
      // "plive" (plugin API 0.17, a question only): the stream of a plugin tile's live place; `e` names its camera.
      if (view == "live" ? !valid_entity_list(entity) : (!valid_entity(entity) && entity != SAVER_PHOTOS) || (view != "full" && view != "alert" && view != "cover" && view != "lib" && view != "saver" && view != "vmap" && view != "pcard" && view != "psaver" && view != "plive")) return false;
      // A link on the LAN, or "own:" for a live tile of this screen's own camera (plugin API 0.22, live_view::is_own).
      if (!url.empty() && url.rfind("http://", 0) != 0 && !(view == "live" && live_view::is_own(url))) return false;
      // Every answer but an alert's carries the number of its question; one to an older question is dropped. A tile's
      // picture is the answer to that tile's last question (tile_picture::Questions).
      const bool current = view == "live" ? tile_questions.answered(number) >= 0
                           : view == "pcard" ? plugin_host::card_question(number)
                           : view == "psaver" ? plugin_host::saver_question(number)
                           : view == "plive" ? live_place_question(number)
                           : number == (view == "cover" ? cover_view_id : view == "lib" ? library_art_view_id : view == "vmap" ? vacuum_map_view_id : camera_view_id);
      if (view != "alert" && (!numbered || !current)) {
        ESP_LOGD("picture", "answer %u (%s) to an older question: dropped", (unsigned) number, view.c_str());
        result = "Synced"; return true;
      }
      // A map's full view (app 0.4.36, firmware 0.21.0+): where its markers are on the picture, the one a finger
      // picked, and that one's card. Pixels and words, never a place; checked whole before it replaces the last.
      if (view == "full" && root["m"].is<JsonObject>()) {
        auto m = root["m"];
        MapSheet next;
        next.entity = entity;
        next.focus = string(m["f"], 120);
        if (m["h"].is<JsonArray>()) for (JsonVariant hit : m["h"].as<JsonArray>()) {
          if (!hit.is<JsonArray>() || hit.size() != 4 || next.hits.size() >= 16) continue;
          const std::string id = string(hit[0], 120);
          if (!valid_entity(id) || !hit[1].is<int>() || !hit[2].is<int>() || !hit[3].is<int>()) continue;
          next.hits.push_back({id, hit[1].as<int>(), hit[2].as<int>(), std::max(1, std::min(200, hit[3].as<int>()))});
        }
        if (m["c"].is<JsonObject>()) {
          auto c = m["c"];
          next.title = string(c["t"], 60);
          // Rows as the effects page draws them: Home Assistant's icon (a codepoint), a name and a value at the right.
          if (c["r"].is<JsonArray>()) for (JsonVariant row : c["r"].as<JsonArray>()) {
            if (!row.is<JsonArray>() || row.size() != 3 || next.rows.size() >= 8) continue;
            const std::string code = string(row[0], 6);
            next.rows.push_back({code.empty() ? 0u : (uint32_t) strtoul(code.c_str(), nullptr, 16), string(row[1], 40), string(row[2], 24)});
          }
        }
        camera_map_sheet(next);
      }
      camera_answer(view, entity, url, number);
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "saver") return [&]() __attribute__((noinline)) -> bool {
      // What the screensaver shows (app 0.4.48, firmware 0.29.0+, screen_saver.py): "media", "camera", "clock" or ""
      // for none. A player brings its words and the marks of its picture; the picture is asked for as camera "saver".
      // "photos" (app 0.4.89): a photo of a folder, its mark in `x.pic`; "plugin" (plugin API 0.14): a plugin's step of
      // its own, all of it in `pf`.
      SaverChoice next;
      next.kind = string(root["k"], 8);
      if (!next.kind.empty() && next.kind != "media" && next.kind != "photos" && next.kind != "camera" && next.kind != "clock" &&
          next.kind != "plugin") return false;
      if (next.kind == "media" || next.kind == "camera" || next.kind == "photos") {
        next.entity = string(root["e"], 120);
        if (next.kind == "photos" ? next.entity != SAVER_PHOTOS : !valid_entity(next.entity)) return false;
        next.name = string(root["n"], 80);
      }
      if (next.kind == "photos") {
        next.picture = string(root["x"]["pic"], 16);
        // It moves slowly (app 0.4.89): a photo larger than the glass moves a pixel at a time (picture_motion.h).
        next.motion = root["x"]["mv"].is<int>() && root["x"]["mv"].as<int>() == 1;
      }
      // A plugin's face of the step, or its step of its own (plugin API 0.14): which saver, and its options and what it
      // draws from, kept as the app sent them for the plugin. One that is not readable leaves the step's own face.
      if (root["pf"].is<JsonObject>()) {
        auto pf = root["pf"];
        const std::string key = string(pf["p"], 72);
        if (key.rfind("plugin:", 0) == 0 && valid_entity(key)) {
          next.plugin = key;
          JsonDocument data;
          data["o"] = pf["o"];
          data["x"] = pf["x"];
          serializeJson(data, next.plugin_data);
          serializeJson(pf["o"], next.plugin_options);
        }
      }
      if (next.kind == "plugin" && next.plugin.empty()) return false;
      if (next.kind == "media") {
        auto extra = root["x"];
        next.title = string(root["t"], 80);
        next.artist = string(extra["artist"], 80);
        next.album = string(extra["album"], 80);
        next.picture = string(extra["pic"], 16);
        next.ground = string(extra["g"], 13);
        // The keys (app 0.4.55, firmware 0.33.0+): "playing" or "paused", and Home Assistant's supported_features.
        next.state = string(root["s"], 8);
        next.features = root["f"].is<uint32_t>() ? root["f"].as<uint32_t>() : 0;
        next.muted = root["m"].is<int>() && root["m"].as<int>() == 1;
      }
      // The outside temperature under the clock (app 0.4.52, firmware 0.31.0+), ready to draw: "21°".
      if (next.kind == "clock") next.weather = string(root["w"], 8);
      // The row of entities (app 0.4.81, firmware 0.50.0+): the temperature first, as the top bar's text and moment
      // items; one that is not readable leaves the temperature alone on the glass, as before.
      if (next.kind == "clock" && root["wi"].is<JsonArray>() && root["wi"].as<JsonArray>().size() <= header_bar::MAX_ITEMS) {
        std::vector<header_bar::Item> row;
        for (JsonVariant value : root["wi"].as<JsonArray>()) {
          header_bar::Item item;
          if (!parse_bar_item(value, item) || (item.kind != header_bar::Kind::text && item.kind != header_bar::Kind::ago)) { row.clear(); break; }
          row.push_back(std::move(item));
        }
        next.row = std::move(row);
      }
#ifdef SD_MOD_CLOCK_FACES
      // The clock's face (module clock_faces, app `cf`): which one, its numerals, its seconds hand, its minute hand and
      // its look. A face this firmware does not know leaves the digital clock. A face without its minute hand stands
      // for ten minutes, so it has no seconds hand either.
      if (next.kind == "clock" && root["cf"].is<JsonObject>()) {
        auto cf = root["cf"];
        const std::string face = string(cf["f"], 12), look = string(cf["l"], 8);
        next.face.kind = face == "glass" ? SaverFace::GLASS : face == "classic" ? SaverFace::CLASSIC : face == "bauhaus" ? SaverFace::BAUHAUS : SaverFace::DIGITAL;
        const int numerals = cf["n"].is<int>() ? cf["n"].as<int>() : 4;
        next.face.numerals = numerals == 0 || numerals == 12 ? numerals : 4;
        next.face.minute_hand = cf["m"].is<int>() ? cf["m"].as<int>() != 0 : saver_minute_hand_default();
        next.face.seconds = next.face.minute_hand && (!cf["s"].is<int>() || cf["s"].as<int>() != 0);
        next.face.look = look == "light" ? SaverFace::LIGHT : look == "auto" ? SaverFace::FOLLOW : SaverFace::DARK;
      }
#endif
      saver_receive(next);
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "history") return [&]() __attribute__((noinline)) -> bool {
      if (!root["view"].is<unsigned>() || root["view"].as<unsigned>() != history_view_id) {
        result = "Synced"; return true;
      }
      // A detail card's history (app 0.2.59+), the answer to history_request. Checked whole before it replaces
      // the one the screen holds.
      History next;
      next.entity = string(root["entity"], 120);
      next.hours = root["hours"] | 0u;
      if (!valid_entity(next.entity) || (next.hours != 1 && next.hours != 24 && next.hours != 168)) return false;
      // An answer to an earlier question (another card, another range) would push out the one the card waits for.
      if (next.entity != history_asked_entity || next.hours != history_asked_hours) {
        result = model.ready() ? "Synced" : "Loading tiles";
        return true;
      }
      next.start = root["start"] | 0u;
      next.end = root["end"] | 0u;
      next.offset = std::clamp(root["off"] | 0, -14 * 3600, 14 * 3600);
      if (next.end <= next.start) return false;
      next.line = string(root["kind"], 12) != "timeline";
      if (root["xt"].is<JsonArray>()) for (JsonVariant moment : root["xt"].as<JsonArray>()) {
        if (next.times.size() == 8) break;
        if (moment.is<unsigned>()) next.times.push_back(moment.as<uint32_t>());
      }
      if (next.line) {
        unsigned i = 0;
        if (root["values"].is<JsonArray>()) for (JsonVariant value : root["values"].as<JsonArray>()) {
          if (i == history_view::PARTS) break;
          float v = number(value);
          next.has[i] = std::isfinite(v);
          next.values[i] = next.has[i] ? v : 0;
          ++i;
        }
        next.bottom = number(root["dom"][0], 0);
        next.top = number(root["dom"][1], 1);
        if (!(next.top > next.bottom)) next.top = next.bottom + 1;
        if (root["yt"].is<JsonArray>()) for (JsonVariant tick : root["yt"].as<JsonArray>()) {
          if (next.ticks.size() == 6) break;
          float v = number(tick[0]);
          if (std::isfinite(v)) next.ticks.emplace_back(v, string(tick[1], 16));
        }
        next.high = number(root["hi"][0]);
        next.has_high = std::isfinite(next.high);
        next.high_at = root["hi"][1] | 0u;
        next.low = number(root["lo"][0]);
        next.has_low = std::isfinite(next.low);
        next.low_at = root["lo"][1] | 0u;
        next.decimals = std::clamp(root["dec"] | 1, 0, 4);
        next.unit = string(root["unit"], 16);
      } else {
        next.slots = static_cast<uint16_t>(std::clamp(root["slots"] | 96u, 1u, 96u));
        if (root["states"].is<JsonArray>()) for (JsonVariant state : root["states"].as<JsonArray>()) {
          if (next.states.size() == 7) break;
          HistoryState s;
          s.label = string(state[0], 24);
          s.color = std::strtoul(string(state[1], 8).c_str(), nullptr, 16);
          s.seconds = state[2] | 0u;
          next.states.push_back(std::move(s));
        }
        if (root["seg"].is<JsonArray>()) for (JsonVariant item : root["seg"].as<JsonArray>()) {
          if (next.runs.size() == 96) break;
          const unsigned slot = item[0] | 0u;
          const int state = item[1] | -1;
          if (slot >= next.slots || state >= static_cast<int>(next.states.size()) || state < -1) return false;
          history_view::Run run;
          run.slot = static_cast<uint16_t>(slot);
          run.state = static_cast<int8_t>(state);
          run.begin = item[2] | 0u;
          run.end = std::max<uint32_t>(run.begin, item[3] | 0u);
          run.seconds = item[4] | 0u;
          next.runs.push_back(run);
        }
        if (root["words"].is<JsonArray>()) for (JsonVariant pair : root["words"].as<JsonArray>()) {
          if (next.words.size() == 12) break;
          next.words.emplace_back(string(pair[0], 32), string(pair[1], 24));
        }
        next.began = root["began"] | 0u;
        next.active = root["active"] | -1;
        if (next.active >= static_cast<int>(next.states.size())) next.active = -1;
      }
      history = std::move(next);
      history_received_at = esphome::millis();
      history_answered = true;
      history_received();
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    // An answer of the app to a plugin's request (docs/PLUGINS.md, tessera::send): to that plugin, as it came.
    if (op == "plugin") return [&]() __attribute__((noinline)) -> bool {
      const std::string plugin = string(root["p"], 32);
      if (plugin.empty() || !root["m"].is<JsonObject>()) return false;
      plugin_host::message(plugin, root["m"].as<JsonObjectConst>());
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "calendar_event") return [&]() __attribute__((noinline)) -> bool {
      // The rest of a tapped short event (app calendar_feed.detail), the answer to calendar_view's question.
      if (!root["view"].is<unsigned>() || root["view"].as<unsigned>() != calendar_view_id) { result = "Synced"; return true; }
      calendar_view::detail(root["view"].as<unsigned>(), root["c"] | -1, root["s"] | 0, root["e"] | 0, string(root["t"], 128),
                            string(root["p"], 100), string(root["n"], 500), (root["x"] | 0) == 1);
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "options") return [&]() __attribute__((noinline)) -> bool {
      if (!root["view"].is<unsigned>() || root["view"].as<unsigned>() != options_view_id) {
        result = "Synced"; return true;
      }
      // The names a picker on a light's effects page asked for (options_request), one page per message.
      std::string entity = string(root["e"], 120);
      if (!valid_entity(entity) || !root["o"].is<JsonArray>()) return false;
      // Only as many as this screen has memory for, and the room asked for in one go: a list that doubles its
      // way there leaves the heap in pieces, and the allocation that does not fit aborts the firmware instead
      // of failing (effects_page::names_room).
      JsonArray sent = root["o"].as<JsonArray>();
      const size_t room = effects_page::names_room(heap_room ? heap_room() : 0);
      std::vector<std::string> names;
      names.reserve(std::min(room, static_cast<size_t>(sent.size())));
      for (JsonVariant name : sent) {
        if (names.size() >= room) break;
        std::string text = string(name, 48);
        if (!text.empty()) names.push_back(std::move(text));
      }
      if (options_received) options_received(entity, root["i"] | 0u, root["n"] | 1u, std::move(names));
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    if (op == "browse") return [&]() __attribute__((noinline)) -> bool {
      // A folder of a player's library (app 0.4.42+, firmware 0.24.0+), the answer to library_request: one page of its
      // items, each [number, title, what it can do, icon]. Checked whole before the library takes it.
      if (!root["view"].is<unsigned>() || root["view"].as<unsigned>() != library_view_id) { result = "Synced"; return true; }
      media_library::Answer answer;
      answer.entity = string(root["e"], 120);
      if (!valid_entity(answer.entity) || !root["k"].is<JsonArray>()) return false;
      answer.folder = root["f"] | 0u;
      answer.title = string(root["t"], 48);
      answer.page = root["i"] | 0u;
      answer.pages = std::max(1u, root["n"] | 1u);
      answer.count = std::min<unsigned>(root["c"] | 0u, media_library::LIMIT);
      answer.failed = (root["x"] | 0) == 1;
      for (JsonVariant item : root["k"].as<JsonArray>()) {
        if (answer.items.size() >= media_library::LIMIT || !item.is<JsonArray>() || item.size() != 4 || !item[0].is<unsigned>()) continue;
        media_library::Item next;
        next.token = item[0].as<uint32_t>();
        next.title = string(item[1], 48);
        next.flags = static_cast<uint8_t>(item[2] | 0u);
        next.icon = tile_icon::codepoint(string(item[3], 8));
        if (!next.title.empty()) answer.items.push_back(std::move(next));
      }
      media_library::received(std::move(answer));
      result = model.ready() ? "Synced" : "Loading tiles";
      return true;
    }();
    return [&]() __attribute__((noinline)) -> bool {
    const bool initial = op == "tile";
    if ((!initial && op != "state") || !root["i"].is<unsigned>() || !root["a"].is<JsonObject>() ||
        !root["state"].is<const char *>() || !root["name"].is<const char *>()) return false;
    const unsigned index = root["i"].as<unsigned>();
    const std::string entity = string(root["entity"], 120);
    if (initial) {
      // A key of a bedside clock (firmware 0.8.0+) names its clock ("in") and its place under it ("k") instead of a
      // slot. It is a tile in every other way: its state, its tap, its hold and its card are a tile's.
      const bool key = root["in"].is<unsigned>();
      // A tile of the top bar (firmware 0.56.0+): no cell and no clock, only its card, which a tap on its item opens.
      const bool bar = !key && root["bar"].is<unsigned>() && root["bar"].as<unsigned>() == 1;
      // A layout past this screen's memory (firmware 0.34.0+): an app that does not ask the screen's budget can send more
      // than it holds, and a screen that runs out halfway loses its Wi-Fi link while it runs on, out of reach until
      // someone resets it (bench 2026-10-03). Below the floor the transfer stops here: the screen lets go of the tiles it
      // took, refuses the layout and stays reachable.
      if (!transfer.active && heap_room && heap_room() < tile_memory::LOW_WATER) {
        abandon_layout();
        result = "Error: insufficient layout memory";
        return false;
      }
      if (transfer.active || index >= model.count || model.tiles[index].received || !valid_entity(entity) ||
          !(key ? root["k"].is<unsigned>() : bar || root["slot"].is<unsigned>()) || !root["o"].is<JsonObject>()) return false;
      const std::string size = string(root["o"]["size"]);
      if (key) {
        const unsigned parent = root["in"].as<unsigned>(), place = root["k"].as<unsigned>();
        if (parent >= model.count || parent == index || place >= BEDSIDE_KEYS || !size.empty() || page_entity(entity) ||
            entity.rfind("screen.", 0) == 0) return false;
        for (size_t i = 0; i < model.count; ++i)
          if (i != index && model.tiles[i].received && model.tiles[i].parent == static_cast<int16_t>(parent) && model.tiles[i].key == place) return false;
        model.tiles[index].parent = static_cast<int16_t>(parent);
        model.tiles[index].key = static_cast<uint8_t>(place);
      } else if (bar) {
        if (!size.empty() || page_entity(entity) || entity.rfind("screen.", 0) == 0 || entity.rfind("plugin:", 0) == 0) return false;
        model.tiles[index].parent = Tile::BAR_TILE;
      } else {
        if (!page_protocol::accepts_size(size, grid.columns, grid.rows)) return false;
        unsigned span_columns = 0, span_rows = 0;
        const bool spanned = page_protocol::span_of(size, span_columns, span_rows);
        if (!model.valid_placement(index, root["slot"].as<unsigned>(), size == "full", spanned ? span_columns > 1 : size == "wide" || size == "square",
                                   spanned ? span_rows : (size == "tall" || size == "square") ? 2 : 1, spanned ? span_columns : 0)) return false;
        if (page_entity(entity) && page_number(entity) > model.pages) return false;
        model.slots[index] = root["slot"].as<unsigned>();
      }
      // Any entity may stand on several tiles (firmware 0.16.0+), each its own index; the bedside clock stays one, as
      // its keys name it.
      if (entity == "screen.nightstand") for (size_t i = 0; i < model.count; ++i)
        if (i != index && model.tiles[i].received && model.tiles[i].entity == entity) return false;
      model.tiles[index].entity = entity;
    } else if (!root["o"].isNull() || !root["slot"].isNull() || !model.accepts(index, entity)) {
      result = "Error: outdated tile or configuration in state"; return false;
    }
    Tile &tile = model.tiles[index];
    if (!initial) {
      uint32_t icon = tile_icon::codepoint(string(root["icon"], 8));
      tile.icon = icon && has_icon_glyph(icon) ? tile_icon::utf8(icon) : "";
    }
    auto a = root["a"].as<JsonObject>();
    // The fingerprint of state, attributes and extras (a vacuum's mode or water select changes only
    // there), hashed while serializing so no copy of the message stays behind.
    // A text's value is its state (text, input_text, docs/TEXT_ENTITY.md): kept whole where its field can send it back
    // (module text_edit), up to Home Assistant's 255 characters, so it never sends a value cut short. A board without
    // the field keeps what any tile keeps: its tile shows no more.
#ifdef SD_MOD_TEXT_EDIT
    const std::string word = string(root["state"], tile_controls::text_entity(tile.domain()) ? tile_controls::TEXT_BYTES : 160);
#else
    const std::string word = string(root["state"]);
#endif
    Fingerprint state_hash;
    state_hash.add(word);
    state_hash.write('\n');
    serializeJson(a, state_hash);
    if (!root["x"].isNull()) serializeJson(root["x"], state_hash);
    bool was_confirmed=tile.confirmed;
    tile.observe(state_hash.value);
    if(tile.pending && !tile.local_feedback && !was_confirmed && tile.confirmed)
      ESP_LOGI("runtime_action","HA state received entity=%s elapsed=%u ms",entity.c_str(),(unsigned)(esphome::millis()-tile.pending_since));
    if (initial) {
    auto options = root["o"];
    std::string background=string(options["background"],16);
    tile.background = tile_palette::color(background);
    tile.transparent = tile_palette::transparent(background);
    // An icon these fonts lack (a newer set than this firmware) keeps the domain icon.
    uint32_t icon = tile_icon::codepoint(string(options["icon"], 8));
    tile.icon = icon && has_icon_glyph(icon) ? tile_icon::utf8(icon) : "";
    tile.tap = string(options["tap"]); if (tile.tap.empty()) tile.tap="auto";
    tile.display = string(options["display"]); if (tile.display.empty()) tile.display="standard";
    // How far a lock's tile may go (firmware 0.5.0+): "confirm" unlocks after a second tap, "lock_only" never unlocks.
    tile.guard = string(options["guard"], 16); if (tile.guard.empty()) tile.guard="confirm";
    // Where a cover's slats stand open: "50" for a blind closed at 0 and at 100, else Home Assistant's 100.
    tile.tilt_middle = string(options["tilt_open"], 4) == "50";
    // An alarm's choices from the Events page (the app's alarm_screens): its code sends itself after this many digits (4
    // to 8; missing, "off" or anything else keeps OK), and "off" for alarm_wake keeps this screen quiet when it goes off.
    tile.send_after = (uint8_t) alarm_panel::send_after((unsigned) std::atoi(string(options["send_after"], 4).c_str()));
    tile.alarm_quiet = string(options["alarm_wake"], 4) == "off";
    // A live picture's pace (0.2.91+): 5, 10, 15 or 30 s (5 and 10 from app 0.3.13); a missing or odd value keeps the
    // default. 0 is Live (firmware dev, live_view.h): a camera that streams on its tile, which only a screen whose hello
    // says `live` is sent. Firmware before it read 0 as 15.
    const int refresh = options["refresh"].is<int>() ? options["refresh"].as<int>() : 15;
    tile.refresh = refresh == 0 || (refresh >= 5 && refresh <= 3600) ? refresh : 15;
    tile.overlay = string(options["overlay"], 8) != "none";
    tile.energy_lines = string(options["flow"], 8) == "lines";
    // The Call tile (module call): whom a tap calls, and whether it is sound alone (docs/CALLS.md).
    tile.call_to = string(options["call_to"], 40);
    tile.call_sound_only = string(options["call_kind"], 8) == "sound";
    // A calendar card's choices (firmware 0.56.0+): its look, when an event "starts soon", its full screen's first view.
    tile.calendar_busy_free = string(options["style"], 12) == "busy_free";
    tile.calendar_soon = options["soon"].is<int>() ? (uint8_t) std::clamp(options["soon"].as<int>(), 0, 120) : 0;
    tile.calendar_view = string(options["start_view"], 8);
    // ... and (dev) "Status and booking", a week from Monday, fixed hours in the week and the month's week numbers.
    tile.calendar_room = string(options["style"], 12) == "room";
    tile.calendar_monday = string(options["week_start"], 8) == "monday";
    tile.calendar_hours_from = tile.calendar_hours_to = 0;
    if (options["hours"].is<JsonArray>()) {
      const int a = options["hours"][0] | 0, b = options["hours"][1] | 0;
      if (a >= 0 && b <= 24 && b - a >= 4) { tile.calendar_hours_from = (uint8_t) a; tile.calendar_hours_to = (uint8_t) b; }
    }
    tile.calendar_week_numbers = options["week_numbers"].is<bool>() && options["week_numbers"].as<bool>();
#ifdef SD_MOD_LIGHT_PRESETS
    // A light's presets (module light_presets): at most four, as the app keeps them; one the screen cannot take is left out.
    tile.presets.reset();
    if (tile.domain() == "light" && options["presets"].is<JsonArray>()) {
      auto ps = std::make_shared<light_presets::Presets>();
      for (JsonVariant p : options["presets"].as<JsonArray>()) {
        if (ps->count == light_presets::MAX) break;
        auto preset = light_presets::make(p["b"] | 0, p["k"] | 0, p["h"] | -1, p["s"] | -1, !p["k"].isNull(), !p["h"].isNull());
        // Its effect and its device's settings (a select's option, a number's value), each as the app sends them.
        preset.effect = string(p["fx"], 64);
        if (p["rw"].is<JsonArray>()) for (JsonVariant pair : p["rw"].as<JsonArray>()) {
          if (preset.settings.size() == 4) break;
          light_presets::Setting s;
          s.entity = string(pair[0], 120);
          if (!valid_entity(s.entity) || (s.entity.rfind("select.", 0) != 0 && s.entity.rfind("number.", 0) != 0)) continue;
          if (s.entity[0] == 'n') {
            if (!pair[1].is<float>()) continue;
            s.number = pair[1].as<float>();
            s.text = effects_page::number_text(s.number);
          } else {
            s.text = string(pair[1], 64);
            if (s.text.empty()) continue;
          }
          preset.settings.push_back(std::move(s));
        }
        if (preset.valid()) ps->items[ps->count++] = preset;
      }
      ps->levels = options["preset_levels"].is<bool>() && options["preset_levels"].as<bool>();
      if (ps->count) tile.presets = ps;
    }
#endif
    // A sensor's meter (firmware 0.56.0, meter_card.h): a ring, a tape or a bar, its own range, one to three colours.
    tile.meter.reset();
    if (tile.display == "meter") {
      auto m = std::make_shared<Tile::Meter>();
      const std::string style = string(options["meter"], 8);
      m->style = style == "tape" ? 1 : style == "bar" ? 2 : 0;
      if (options["min"].is<float>() && options["max"].is<float>()) {
        const float low = options["min"].as<float>(), high = options["max"].as<float>();
        if (std::isfinite(low) && std::isfinite(high) && low < high) { m->low = low; m->high = high; }
      }
      m->segments = (uint8_t) std::clamp(options["segments"] | 1, 1, 3);
      if (options["colors"].is<JsonArray>()) {
        size_t i = 0;
        for (JsonVariant c : options["colors"].as<JsonArray>()) { if (i == 3) break; m->colors[i++] = (c | 0u) & 0xFFFFFF; }
      }
      if (options["thresholds"].is<JsonArray>()) {
        size_t i = 0;
        for (JsonVariant v : options["thresholds"].as<JsonArray>()) { if (i == 2) break; m->thresholds[i++] = v.is<float>() ? v.as<float>() : NAN; }
      }
      tile.meter = std::move(m);
    }
    tile.inline_control = string(options["inline"]); if (tile.inline_control.empty()) tile.inline_control="none";
    // What the second line says (firmware 0.2.90+); "auto" is the line the screen works out itself, as before.
    tile.subtitle = string(options["sub"], 96); if (tile.subtitle.empty()) tile.subtitle="auto";
    // Whether a name and a second line too wide for their room roll by (dev): anything but "off", a missing key too, rolls.
    tile.name_scroll = string(options["name_scroll"], 4) != "off";
    tile.sub_scroll = string(options["sub_scroll"], 4) != "off";
    // Direct controls (0.2.19+): the manager sends only the set a wide card really shows.
    tile.controls = string(options["controls"], 24);  // the longest, brightness_presets, is 18
    // Geometry belongs to initialization and never changes in a live value packet.
    std::string size = string(options["size"]);
    tile.full = size == "full";
    tile.wide = tile.full || size == "wide" || size == "square";
    tile.height = (size == "tall" || size == "square") ? 2 : 1;
    // A span (firmware 0.19.0) is as wide and as high as it says; more than one column draws the wide layouts.
    unsigned span_columns = 0, span_rows = 0;
    tile.span = 0;
    if (page_protocol::span_of(size, span_columns, span_rows)) {
      tile.span = static_cast<uint8_t>(span_columns);
      tile.wide = span_columns > 1;
      tile.height = static_cast<uint8_t>(span_rows);
    }

    }
    // Pre-computed extras: the manager converts time zones and fetches forecasts. What only some tiles
    // carry is collected in `next` and replaces the tile's Extra at the end (see Tile::set_extra).
    // Short of memory inside the chip (tile_memory.h, firmware 0.34.0+): the state and its attributes still arrive, but
    // what only some tiles carry waits, and a tile without a block of extras gets none, so a layout past what the screen
    // holds makes tiles plainer instead of restarting the screen.
    const bool lean = heap_room && heap_room() < tile_memory::LOW_WATER;
    if (lean) {
      memory_short_at = std::max<uint32_t>(1, esphome::millis());
      shed_extras();
    }
    JsonVariant extra = lean ? JsonVariant() : root["x"].as<JsonVariant>();
    // The tile's extras as this message has them live on the heap, not in this frame: 1,284 bytes on a P4 that would
    // otherwise stay on the loop task's stack under everything the tile then redraws (a group page's blinds, the open
    // card). docs/ARCHITECTURE.md, "The loop's stack".
    std::unique_ptr<Extra> next_held(new (std::nothrow) Extra());
    if (!next_held) { result = "Error: no memory for " + entity; return false; }
    Extra &next = *next_held;
    // A tap's own Home Assistant action (app 0.2.67+): {"s": action, "d": [[key, text]], "t": [[key, template]]}.
    auto act = root["o"]["act"];
    if (initial && act.is<JsonObject>()) {
      std::string service = string(act["s"], 64);
      auto pairs = [](JsonVariant list, std::vector<std::pair<std::string, std::string>> &out) {
        if (!list.is<JsonArray>()) return;
        for (JsonVariant pair : list.as<JsonArray>()) {
          if (out.size() == 8 || !pair.is<JsonArray>() || pair.as<JsonArray>().size() != 2) continue;
          std::string key = string(pair[0], 32);
          if (!key.empty()) out.emplace_back(std::move(key), string(pair[1], 400));
        }
      };
      if (valid_action(service)) {
        next.action = std::move(service);
        pairs(act["d"], next.action_data);
        pairs(act["t"], next.action_templates);
      }
    }
    if (!initial) if (auto *saved = tile.extra_ptr()) {
      next.action = std::move(saved->action);
      next.action_data = std::move(saved->action_data);
      next.action_templates = std::move(saved->action_templates);
      next.plugin_options = std::move(saved->plugin_options);
      next.plugin_entity = std::move(saved->plugin_entity);
    }
    // A plugin tile (docs/PLUGINS.md): its options come with the layout, its data with every state; both stay as the
    // JSON they came in, for the plugin to read (plugin_host::render). A plugin's data is what the add-on mapped from
    // the plugin's fetch, bounded there; the 4 KB message bounds it here.
#ifdef USE_TESSERA_PLUGINS
    if (tile.is_plugin()) {
      if (initial && root["o"]["plugin"].is<JsonObject>()) serializeJson(root["o"]["plugin"], next.plugin_options);
      if (initial) {
        // Of any domain the plugin's manifest names, also one Tessera draws no tile for (plant.*): the app checked it.
        const std::string bound = string(root["o"]["pe"], 120);
        if (entity_id(bound) && bound.rfind("screen.", 0) != 0) next.plugin_entity = bound;
      }
      if (extra.is<JsonObject>()) serializeJson(extra, next.plugin_state);
    }
#endif
    if (extra["days"].is<JsonArray>()) for (JsonVariant day : extra["days"].as<JsonArray>()) {
      if (next.forecast.size() == weather_week::DAYS) break;
      next.forecast.emplace_back(); auto &f = next.forecast.back();
      f.day = string(day["d"], 8); f.condition = string(day["c"], 20); f.high = number(day["h"]); f.low = number(day["l"]);
      f.rain = number(day["p"]); f.mm = number(day["r"]);
      if (day["w"].is<int>()) f.weekday = (int8_t) std::clamp(day["w"].as<int>(), 0, 6);
    }
    if (extra["hours"].is<JsonArray>()) for (JsonVariant hour : extra["hours"].as<JsonArray>()) {
      if (next.hours.size() == weather_week::HOURS) break;
      next.hours.emplace_back(); auto &h = next.hours.back();
      h.time = string(hour["t"], 5); h.condition = string(hour["c"], 20); h.temp = number(hour["h"]); h.rain = number(hour["p"]); h.mm = number(hour["r"]);
      if (hour["o"].is<int>()) h.at = (int16_t) std::clamp(hour["o"].as<int>(), 0, 24 * 8);
    }
    tile.last_run = extra["last"].is<unsigned>() ? extra["last"].as<uint32_t>() : 0;
    // An automation whose actions run right now (firmware 0.7.0+).
    tile.running = extra["run"].as<bool>();
    next.sunrise = string(extra["rise"], 5); next.sunset = string(extra["set"], 5);
    next.timer_end = extra["end"].is<unsigned>() ? extra["end"].as<uint32_t>() : 0;
    next.duration = string(extra["dur"], 16); next.remaining = string(extra["rem"], 16);
    tile.has_history=false;
    if (root["history"]["values"].is<JsonArray>()) {
      tile.history.assign(24,NAN);unsigned j=0;
      for (JsonVariant value:root["history"]["values"].as<JsonArray>()) {
        if(j==24) break; tile.history[j++]=number(value); }
      tile.has_history=j>0;tile.history_hours=std::clamp(root["history"]["hours"].as<unsigned>(),1u,24u);
    } else if (!tile.history.empty()) { tile.history.clear(); tile.history.shrink_to_fit(); }
    // Sixteen options at most (firmware 0.3.3, eight before): the select card pages through what it cannot show at once.
    if (a["options"].is<JsonArray>()) for(JsonVariant option:a["options"].as<JsonArray>()) {
      if(next.options.size()==16)break;next.options.push_back(string(option,48)); }
    // A remote's activities and the one it runs (firmware 0.22.0+): Home Assistant names them only where the remote
    // supports ACTIVITY, and the card lists them as a select's options.
    const uint32_t listed_features = a["supported_features"].as<uint32_t>();
    if (tile_controls::list_supported("activity_list", listed_features) && a["activity_list"].is<JsonArray>()) for(JsonVariant option:a["activity_list"].as<JsonArray>()) {
      if(next.options.size()==16)break;next.options.push_back(string(option,48)); }
    next.activity=string(a["current_activity"],48);
    // A remote's keypad (firmware 0.22.0+): eleven commands, an empty one for a key the remote lacks.
    if (extra["keys"].is<JsonArray>()) {
      for (JsonVariant key : extra["keys"].as<JsonArray>()) { if (next.keypad.size() == 11) break; next.keypad.push_back(string(key, 32)); }
      if (next.keypad.size() != 11) next.keypad.clear();
    }
    tile.battery=number(a["battery_level"]);tile.volume=number(a["volume_level"]);
    tile.muted=a["is_volume_muted"].is<bool>() && a["is_volume_muted"].as<bool>();
    tile.device_class=string(a["device_class"],24);next.hvac_action=string(a["hvac_action"],24);
    next.media_title=string(a["media_title"],80);tile.supported=a["supported_features"].as<uint32_t>();
    // The media card (firmware 0.2.64+, app 0.2.77+): the artist, the album, the track's length and position, and a
    // mark of the cover picture; an app from before sends none of them and the card shows what it has.
    next.media_artist=string(extra["artist"],80);next.media_album=string(extra["album"],80);next.media_picture=string(extra["pic"],16);
    next.media_duration=extra["dur"].is<unsigned>()?extra["dur"].as<uint32_t>():0;
    next.media_position=extra["pos"].is<unsigned>()?extra["pos"].as<uint32_t>():0;
    next.media_position_at=extra["at"].is<unsigned>()?extra["at"].as<uint32_t>():0;
    // More of a media player (firmware 0.24.0+, app 0.4.42+): its speaker and the ones it may play on, shuffle, repeat,
    // the features it had at its widest, its cover's two colours and whether its library opens.
    if (tile.domain() == "media_player") {
      next.media_source = string(extra["so"], 48);
      if (extra["sl"].is<JsonArray>()) for (JsonVariant source : extra["sl"].as<JsonArray>()) {
        if (next.media_sources.size() == 16) break;
        std::string name = string(source, 48);
        if (!name.empty()) next.media_sources.push_back(std::move(name));
      }
      // Where it plays (firmware 0.26.0+): each speaker's flags and volume, its inputs and the speaker it follows.
      if (extra["sf"].is<JsonArray>()) {
        for (JsonVariant flags : extra["sf"].as<JsonArray>()) {
          if (next.speaker_flags.size() == next.media_sources.size()) break;
          next.speaker_flags.push_back(static_cast<uint8_t>(flags.as<unsigned>() & 0xFF));
        }
        next.speaker_flags.resize(next.media_sources.size(), 0);
        if (extra["sv"].is<JsonArray>()) for (JsonVariant volume : extra["sv"].as<JsonArray>()) {
          if (next.speaker_volumes.size() == next.media_sources.size()) break;
          const int v = volume.is<int>() ? volume.as<int>() : -1;
          next.speaker_volumes.push_back(static_cast<int8_t>(v < 0 || v > 100 ? -1 : v));
        }
        next.speaker_volumes.resize(next.media_sources.size(), -1);
      }
      if (extra["in"].is<JsonArray>()) for (JsonVariant input : extra["in"].as<JsonArray>()) {
        if (next.media_inputs.size() == 16) break;
        std::string name = string(input, 48);
        if (!name.empty()) next.media_inputs.push_back(std::move(name));
      }
      next.media_input = string(extra["ic"], 48);
      next.media_target = string(extra["ct"], 64);
      next.media_shuffle = extra["sh"].is<int>() ? static_cast<int8_t>(extra["sh"].as<int>() ? 1 : 0) : -1;
      next.media_repeat = string(extra["rp"], 4);
      if (next.media_repeat != "off" && next.media_repeat != "all" && next.media_repeat != "one") next.media_repeat.clear();
      next.media_features = extra["mf"].is<uint32_t>() ? extra["mf"].as<uint32_t>() : 0;
      const std::string ground = string(extra["g"], 13);
      next.has_ground = media_card::ground(ground, next.ground);
      next.ground_known = !ground.empty();
      next.media_library = (extra["lb"] | 0) == 1;
      // A favourite (firmware 0.24.0+): what its tile says, and its picture's mark.
      next.fav_kind = string(extra["fk"], 24);
      next.fav_source = string(extra["fo"], 48);
      next.fav_mark = string(extra["fm"], 16);
      next.fav_playing = (extra["fp"] | 0) == 1;
      const uint32_t glyph = tile_icon::codepoint(string(extra["fi"], 8));
      if (glyph && has_icon_glyph(glyph)) next.fav_glyph = tile_icon::utf8(glyph);
    }
    const std::string name = string(root["name"], 80);
    if (!initial && tile.is_key() && name != tile.name) refresh_tile(tile.parent, redraw_log::TileWhy::appearance);
    tile.name = name;
    const std::string before = tile.state;
    tile.state = word;
    if (!initial && tile.received && before != tile.state) tile.changed_at = std::max<uint32_t>(1, esphome::millis());
    tile.unit = string(a["unit_of_measurement"], 20);
    tile.brightness = number(a["brightness"]);
    tile.percentage = number(a["percentage"]);
    tile.position = number(a["current_position"]);
    next.tilt = number(a["current_tilt_position"]);
    tile.current = number(a["current_temperature"]);
    tile.target = number(a["temperature"]);
    tile.humidity = number(a["current_humidity"]);
    tile.minimum = number(a["min_temp"], 7);
    tile.maximum = number(a["max_temp"], 35);
    tile.step = number(a["target_temp_step"], 0.5f);
    if(tile.domain()=="number" || tile.domain()=="input_number") {
      tile.minimum=number(a["min"],0);tile.maximum=number(a["max"],100);tile.step=number(a["step"],1); }
    // A text (firmware 0.61.0): the fewest and the most characters its field takes (Home Assistant's defaults 0 and 255)
    // and whether it is a password.
    tile.secret = false;
    if (tile_controls::text_entity(tile.domain())) {
      tile.minimum = number(a["min"], 0); tile.maximum = number(a["max"], 255);
      tile.secret = string(a["mode"], 10) == "password";
    }
    if(tile.domain()=="weather") {
      tile.current=number(a["temperature"]);tile.unit=string(a["temperature_unit"],12);
      tile.humidity=number(a["humidity"]);next.wind=number(a["wind_speed"]);next.wind_unit=string(a["wind_speed_unit"],8);next.feels=number(a["apparent_temperature"]);
      // What Home Assistant's more-info dialog shows beside them (the weather card's week): the wind's bearing, the air
      // pressure, the visibility, and the unit the rain comes in.
      next.bearing=number(a["wind_bearing"]);next.pressure=number(a["pressure"]);next.visibility=number(a["visibility"]);
      next.pressure_unit=string(a["pressure_unit"],8);next.visibility_unit=string(a["visibility_unit"],8);next.rain_unit=string(a["precipitation_unit"],8);
    }
    tile.modes = list(a["supported_color_modes"]);
    next.hvac_modes = list(a["hvac_modes"]);
    next.fan_modes = list(a["fan_modes"]); next.swing_modes = list(a["swing_modes"]);
    next.fan_mode = string(a["fan_mode"], 48); next.swing_mode = string(a["swing_mode"], 48);
    next.target_low = number(a["target_temp_low"]); next.target_high = number(a["target_temp_high"]);
    // A humidifier (firmware 0.42.0+) in a thermostat's fields: the humidity it measures and the one it is set to, its
    // range (Home Assistant's defaults 0 and 100) and step, its modes and what it is doing.
    if (tile.domain() == "humidifier") {
      tile.current = number(a["current_humidity"]); tile.target = number(a["humidity"]); tile.humidity = NAN;
      tile.minimum = number(a["min_humidity"], 0); tile.maximum = number(a["max_humidity"], 100);
      tile.step = std::max(1.0f, number(a["target_humidity_step"], 1));
      // Its modes only with the flag for them, as Home Assistant's card (tile_controls::list_supported).
      next.hvac_modes = tile_controls::list_supported("available_modes", listed_features) ? list(a["available_modes"]) : std::string();
      next.hvac_action = string(a["action"], 24);
      next.humidifier_mode = string(a["mode"], 48);
    }
    float hue = number(a["hs_color"][0]);
    float saturation = number(a["hs_color"][1]);
    tile.has_hs_color = std::isfinite(hue) && std::isfinite(saturation);
    tile.saturation = tile.has_hs_color ? std::lround(std::clamp(saturation, 0.0f, 100.0f)) : 0;
    if (std::isfinite(hue)) tile.hue = std::lround(std::clamp(hue, 0.0f, 360.0f));
    float kelvin = number(a["color_temp_kelvin"]);
    tile.white = std::isfinite(kelvin);
    if (std::isfinite(kelvin)) tile.kelvin = std::lround(std::clamp(kelvin, 1000.0f, 15000.0f));
    tile.min_kelvin = std::clamp(number(a["min_color_temp_kelvin"], 0), 0.0f, 15000.0f);
    tile.max_kelvin = std::clamp(number(a["max_color_temp_kelvin"], 0), 0.0f, 15000.0f);
    next.fan_speed = string(a["fan_speed"], 48);
    if (tile_controls::list_supported("fan_speed_list", listed_features) && a["fan_speed_list"].is<JsonArray>()) for (JsonVariant speed : a["fan_speed_list"].as<JsonArray>()) {
      if (next.fan_speeds.size() == 4) break;
      next.fan_speeds.push_back(string(speed, 48));
    }
    // Vacuum rows (app 0.2.46+): the cleaning mode and water selects of the robot's device and the
    // suction speeds to offer, each at most six; the battery sensor when the vacuum has no attribute.
    // A chip just tapped keeps its choice while Home Assistant is still busy with it, so another update
    // of the robot (its battery, say) does not flip the row back for a moment.
    auto choice = [&](const char *key, char kind) {
      auto c = extra[key];
      if (!c["o"].is<JsonArray>()) return;
      Choice row; row.kind = kind;
      row.entity = string(c["e"], 120); row.current = string(c["s"], 48); row.roles = string(c["r"], 6);
      if (kind != 's' && !valid_entity(row.entity)) return;
      for (JsonVariant value : c["o"].as<JsonArray>()) { if (row.values.size() == 6) break; row.values.push_back(string(value, 48)); }
      if (c["l"].is<JsonArray>()) for (JsonVariant label : c["l"].as<JsonArray>()) {
        if (row.labels.size() == row.values.size()) break; row.labels.push_back(string(label, 24)); }
      while (row.labels.size() < row.values.size()) row.labels.push_back(row.values[row.labels.size()]);
      if (!row.values.empty()) next.choices.push_back(std::move(row));
    };
    if (tile.domain() == "vacuum") { choice("mode", 'm'); choice("water", 'w'); choice("fan", 's'); tile_controls::settle_suction(next); }
    // A light's effects page (app 0.2.83+): the effect it runs, and the selects and numbers of its device.
    next.effect = string(a["effect"], 48);
    if (extra["rows"].is<JsonArray>()) for (JsonVariant r : extra["rows"].as<JsonArray>()) {
      if (next.option_rows.size() == 3) break;
      OptionRow row; row.entity = string(r["e"], 120);
      if (!valid_entity(row.entity)) continue;
      row.name = string(r["n"], 32); row.current = string(r["s"], 48); row.count = static_cast<uint16_t>(std::min(r["c"] | 0u, 65535u));
      row.icon = tile_icon::codepoint(string(r["i"], 8));
      next.option_rows.push_back(std::move(row));
    }
    if (extra["nums"].is<JsonArray>()) for (JsonVariant r : extra["nums"].as<JsonArray>()) {
      if (next.number_rows.size() == 2) break;
      NumberRow row; row.entity = string(r["e"], 120);
      if (!valid_entity(row.entity)) continue;
      row.name = string(r["n"], 32); row.value = number(r["v"]); row.low = number(r["lo"], 0); row.high = number(r["hi"], 100); row.step = number(r["st"], 1);
      if (!(row.high > row.low)) continue;
      row.icon = tile_icon::codepoint(string(r["i"], 8));
      next.number_rows.push_back(std::move(row));
    }
    // A light group's lamps (app 0.3.16+, firmware 0.3.9+): what its lamp page shows, in Home Assistant's order.
    if (tile.domain() == "light" && extra["lamps"].is<JsonArray>()) for (JsonVariant l : extra["lamps"].as<JsonArray>()) {
      if (next.lamps.size() == MAX_LAMPS) break;
      Lamp lamp; lamp.entity = string(l["e"], 120);
      if (!valid_entity(lamp.entity) || lamp.entity.rfind("light.", 0) != 0) continue;
      lamp.name = string(l["n"], 32);
      lamp.on = (l["s"] | 0) == 1;
      lamp.unavailable = (l["u"] | 0) == 1;
      lamp.dimmable = (l["d"] | 0) == 1;
      const unsigned caps = l["c"] | 0u;
      lamp.color = caps & 1; lamp.temperature = caps & 2;
      lamp.level = static_cast<uint8_t>(std::min(100u, l["b"] | 0u));
      lamp.hue = static_cast<uint16_t>(std::min(360u, l["h"] | 0u));
      lamp.saturation = static_cast<uint8_t>(std::min(100u, l["sa"] | 0u));
      auto kelvin = [](unsigned k) { return static_cast<uint16_t>(k >= 1000 && k <= 15000 ? k : 0); };
      lamp.kelvin = kelvin(l["k"] | 0u); lamp.low = kelvin(l["lo"] | 0u); lamp.high = kelvin(l["hi"] | 0u);
      if (!(lamp.high > lamp.low)) lamp.low = lamp.high = 0;
      next.lamps.push_back(std::move(lamp));
    }
    // A cover group's covers (firmware 0.57.0, app's cover_groups.py): what its page shows, in Home Assistant's order.
#ifdef SD_MOD_COVER_GROUPS
    if (tile.domain() == "cover" && extra["covers"].is<JsonArray>()) for (JsonVariant c : extra["covers"].as<JsonArray>()) {
      if (next.blinds.size() == MAX_LAMPS) break;
      Blind blind; blind.entity = string(c["e"], 120);
      if (!valid_entity(blind.entity) || blind.entity.rfind("cover.", 0) != 0) continue;
      blind.name = string(c["n"], 32);
      blind.state = string(c["s"], 16);
      blind.device_class = string(c["dc"], 16);
      blind.unavailable = (c["u"] | 0) == 1;
      blind.supported = c["f"] | 0u;
      blind.position = number(c["p"]);
      blind.tilt = number(c["t"]);
      next.blinds.push_back(std::move(blind));
    }
#endif
    if (!std::isfinite(tile.battery)) tile.battery = number(extra["bat"]);
    next.charging = extra["chg"].is<int>() && extra["chg"].as<int>() == 1;
    next.room = string(extra["room"], 32);
    next.state_word = string(extra["w"], 32);
    // A value of this entity the second line was set to: the finished line, or seconds for a moment in time.
    next.subtitle = string(extra["s"], 64);
    next.subtitle_at = extra["sm"].is<unsigned>() ? extra["sm"].as<unsigned>() : 0;
    // A map card's movement mark (app 0.4.33): a hash, never a place. A changed mark is a changed picture.
    next.map_mark = string(extra["mk"], 16);
    // The energy card (app 0.4.77, firmware 0.47.0): the house now, split as Home Assistant's own live view splits it
    // (screen_manager/app/energy_flow.py): which sources it has, their power, the flows between them, the batteries'
    // charge, the sensor behind each source and the devices drawing power, biggest first.
    if (tile.is_energy() && extra["p"].is<JsonArray>()) {
      auto e = std::make_shared<energy_card::Data>();
      const unsigned has = extra["h"].is<unsigned>() ? extra["h"].as<unsigned>() : 0;
      e->solar = has & 1; e->grid = has & 2; e->battery = has & 4;
      auto watts = [](JsonVariant list, unsigned i) { const float v = number(list[i], 0); return std::isfinite(v) ? std::max(0.f, v) : 0.f; };
      JsonVariant p = extra["p"], f = extra["f"];
      e->solar_w = watts(p, 0); e->from_grid = watts(p, 1); e->to_grid = watts(p, 2);
      e->from_battery = watts(p, 3); e->to_battery = watts(p, 4); e->home = watts(p, 5);
      if (f.is<JsonArray>()) {
        e->s2h = watts(f, 0); e->s2g = watts(f, 1); e->s2b = watts(f, 2); e->g2h = watts(f, 3);
        e->g2b = watts(f, 4); e->b2h = watts(f, 5); e->b2g = watts(f, 6);
      }
      e->soc = extra["c"].is<int>() ? std::clamp(extra["c"].as<int>(), 0, 100) : -1;
      if (extra["e"].is<JsonArray>()) {
        e->solar_entity = string(extra["e"][0], 64); e->grid_entity = string(extra["e"][1], 64); e->battery_entity = string(extra["e"][2], 64);
        for (auto *id : {&e->solar_entity, &e->grid_entity, &e->battery_entity}) if (!valid_entity(*id)) id->clear();
      }
      if (extra["u"].is<JsonArray>()) {
        const std::string *ids[3] = {&e->solar_entity, &e->grid_entity, &e->battery_entity};
        for (unsigned i = 0; i < 3; ++i)
          if (!ids[i]->empty()) e->readings.push_back({*ids[i], string(extra["u"][i][0], 32), string(extra["u"][i][1], 16)});
      }
      if (extra["d"].is<JsonArray>()) for (JsonVariant dev : extra["d"].as<JsonArray>()) {
        if (e->devices.size() == 8) break;
        energy_card::Device d;
        d.name = string(dev["n"], 48);
        d.entity = string(dev["e"], 64);
        if (!valid_entity(d.entity)) d.entity.clear();
        const uint32_t icon = tile_icon::codepoint(string(dev["i"], 8));
        d.icon = icon && has_icon_glyph(icon) ? icon : 0;
        d.w = std::max(0.f, number(dev["w"], 0));
        if (d.name.empty() || d.w <= 0) continue;
        if (!d.entity.empty()) e->readings.push_back({d.entity, string(dev["s"], 32), string(dev["u"], 16)});
        e->devices.push_back(std::move(d));
      }
      e->rest = std::max(0.f, number(extra["o"], 0));
      e->home_name = string(extra["n"], 32);
      next.energy = std::move(e);
    }
    // A calendar card (firmware 0.56.0+, calendar_card.h): today, the calendars' colours and names, the events the app
    // filtered for this card (minutes from today 00:00), how many it left out, the notes of the event of the moment, and
    // a mask a day for the month's glance. A board without PSRAM keeps 24 events (catalogue/calendar.yaml prices them).
    if (tile.domain() == "calendar" && extra["cal"].is<JsonObject>()) {
      JsonVariant c = extra["cal"];
      auto d = std::make_shared<calendar_card::Data>();
      if (c["d"].is<JsonArray>()) {
        d->year = c["d"][0] | 0; d->month = std::clamp(c["d"][1] | 1, 1, 12); d->day = std::clamp(c["d"][2] | 1, 1, 31);
        d->weekday = std::clamp(c["d"][3] | 0, 0, 6);
      }
      if (c["r"].is<JsonArray>()) { d->from = std::clamp(c["r"][0] | 0, -62, 0); d->to = std::clamp(c["r"][1] | 7, 0, 62); }
      if (c["c"].is<JsonArray>()) for (JsonVariant k : c["c"].as<JsonArray>()) {
        if (d->colors.size() == 8) break;
        d->colors.push_back(k[0].is<uint32_t>() ? (k[0].as<uint32_t>() & 0xFFFFFF) : 0);
        d->names.push_back(string(k[1], 32));
      }
      // As many as it keeps (80 with PSRAM, 48 without: the app's budget of the message bounds what they hold), the nearest
      // to now first, as the app orders them; the rest are counted with the ones the app left out, never dropped in
      // silence. The app (calendar_feed.keeps) sends no more than that, so this only cuts an older app's message.
      const size_t most = has_psram() ? 80 : 48;
      std::vector<bool> keep;
      size_t extra_left = 0;
      if (c["e"].is<JsonArray>()) {
        JsonArray sent = c["e"].as<JsonArray>();
        keep.assign(sent.size(), true);
        if (sent.size() > most) {
          // Now as minutes of the day the app calls today (its messages are fresh: the screen's clock is on that day).
          const auto clock = now_time ? now_time() : esphome::ESPTime{};
          const long now_ = clock.is_valid() ? clock.hour * 60 + clock.minute : 0;
          std::vector<std::pair<long, size_t>> order;
          order.reserve(sent.size());
          size_t i = 0;
          for (JsonVariant e : sent) {
            const int s = e[0] | 0, f = e[1] | 0;
            order.emplace_back(f > now_ ? std::abs((long) s - now_) : 1000000000L + now_ - f, i++);
          }
          std::stable_sort(order.begin(), order.end());
          for (size_t k = most; k < order.size(); ++k) keep[order[k].second] = false;
          extra_left = sent.size() - most;
        }
      }
      size_t at = 0;
      if (c["e"].is<JsonArray>()) for (JsonVariant e : c["e"].as<JsonArray>()) {
        if (!keep[at++]) continue;
        calendar_card::Event ev;
        ev.start = e[0] | 0; ev.end = e[1] | 0; ev.flags = (uint8_t) (e[2] | 0); ev.cal = (uint8_t) std::clamp(e[3] | 0, 0, 7);
        ev.title = string(e[4], 64); ev.place = string(e[5], 40);
        if (ev.end <= ev.start) ev.end = ev.start + 1;
        d->events.push_back(std::move(ev));
      }
      std::stable_sort(d->events.begin(), d->events.end(), [](const calendar_card::Event &a, const calendar_card::Event &b) { return a.start < b.start; });
      d->left_out = std::max(0, c["m"] | 0) + (int) extra_left;
      d->asks = (c["a"] | 0) == 1;
      d->notes = string(c["n"], 200);
      if (c["g"].is<JsonArray>()) {
        d->glance_from = std::clamp(c["g"][0] | 0, -62, 0);
        if (c["g"][1].is<JsonArray>()) for (JsonVariant mask : c["g"][1].as<JsonArray>()) { if (d->glance.size() == 62) break; d->glance.push_back((uint8_t) (mask | 0)); }
      }
      if (c["b"].is<JsonArray>()) {
        d->book_on = string(c["b"][0], 128);
        if (d->book_on.rfind("calendar.", 0) != 0) d->book_on.clear();
        d->book_place = string(c["b"][1], 48); d->book_title = string(c["b"][2], 48);
      }
      next.calendar = std::move(d);
    }
#ifdef SD_MOD_TEXT_CARD
    // A template tile (module text_card, firmware 0.58.0+, app text_tile.py): {"v":1,"r":[rows]} or {"v":1,"e":why}.
    // A row is [kind, runs], a table row [kind, [runs per cell]]; a run is [tone, text]. Whatever a message says, a tile
    // keeps text_card's caps: rows, cells, runs and bytes, in PSRAM.
    if (tile.is_text() && extra["md"].is<JsonObject>() && (extra["md"]["v"] | 0) == 1) {
      JsonVariant md = extra["md"];
      auto d = std::make_shared<text_card::Data>();
      unsigned bytes = 0;
      auto runs_of = [&](JsonVariant list, text_card::Runs &out) {
        if (!list.is<JsonArray>()) return;
        for (JsonVariant r : list.as<JsonArray>()) {
          if (out.size() == text_card::MAX_RUNS || bytes >= text_card::MAX_BYTES) break;
          const char *s = r[1].is<const char *>() ? r[1].as<const char *>() : "";
          const size_t n = std::min<size_t>(strlen(s), text_card::MAX_BYTES - bytes);
          bytes += n;
          out.push_back({static_cast<uint8_t>(std::min<unsigned>(r[0] | 0u, text_card::TONES - 1)), roomy::Text(s, n)});
        }
      };
      if (md["e"].is<const char *>()) {
        d->failed = true;
        d->error = roomy::text(string(md["e"], 160));
      } else if (md["r"].is<JsonArray>()) {
        for (JsonVariant r : md["r"].as<JsonArray>()) {
          if (d->rows.size() == text_card::MAX_ROWS || bytes >= text_card::MAX_BYTES) break;
          const std::string kind = string(r[0], 4);
          text_card::Row row;
          row.kind = kind == "h" ? text_card::HEAD : kind == "li" ? text_card::BULLET : kind == "t" ? text_card::ROW
                   : kind == "th" ? text_card::HEAD_ROW : text_card::TEXT;
          if (row.kind == text_card::ROW || row.kind == text_card::HEAD_ROW) {
            if (r[1].is<JsonArray>()) for (JsonVariant cell : r[1].as<JsonArray>()) {
              if (row.cells.size() == text_card::MAX_CELLS) break;
              row.cells.emplace_back();
              runs_of(cell, row.cells.back());
            }
          } else {
            row.cells.emplace_back();
            runs_of(r[1], row.cells.back());
          }
          if (!row.cells.empty()) d->rows.push_back(std::move(row));
        }
      }
      next.text = std::move(d);
    }
#endif
#ifdef SD_MOD_TODO
    // A to-do card (module todo, firmware 0.61.0+, app todo_feed.py): {"v":1,"f":may,"n":open,"d":done,"i":[items],
    // "s":[names to offer]}, or {"v":1,"w":1} while the app has no list yet. An item is [number, flags, name, days?].
    // Whatever a message says, a card keeps todo's caps, in PSRAM.
    if (tile.domain() == "todo" && extra["todo"].is<JsonObject>() && (extra["todo"]["v"] | 0) == 1) {
      JsonVariant list = extra["todo"];
      auto d = std::make_shared<todo::Data>();
      d->waiting = (list["w"] | 0) == 1;
      d->may = static_cast<uint8_t>(list["f"] | 0u);
      d->open = static_cast<uint16_t>(std::min<unsigned>(list["n"] | 0u, 65535));
      d->done = static_cast<uint16_t>(std::min<unsigned>(list["d"] | 0u, 65535));
      if (list["i"].is<JsonArray>()) for (JsonVariant row : list["i"].as<JsonArray>()) {
        if (d->items.size() == todo::MAX_ITEMS) break;
        if (!row.is<JsonArray>() || !row[2].is<const char *>()) continue;
        todo::Item item;
        item.id = row[0] | 0u;
        item.flags = static_cast<uint8_t>((row[1] | 0u) & (todo::DONE | todo::LATE));
        if (row[3].is<int>()) { item.days = static_cast<int16_t>(std::clamp<int>(row[3] | 0, -9999, 9999)); item.flags |= todo::HAS_DUE; }
        item.text = roomy::text(string(row[2], todo::SUMMARY_BYTES));
        d->items.push_back(std::move(item));
      }
      if (list["s"].is<JsonArray>()) for (JsonVariant name : list["s"].as<JsonArray>()) {
        if (d->offers.size() == todo::MAX_OFFERS) break;
        if (name.is<const char *>()) d->offers.push_back(roomy::text(string(name, 48)));
      }
      next.todo = std::move(d);
    }
#endif
#ifdef SD_MOD_VACUUM_CARD
    // A vacuum's card of the module (module_vacuum_card.h, vacuum_model.h, app vacuum_card.py): its map and its mark, the areas
    // linked to its segments with their icons and floors, its routines, and why it stopped or how far it is.
    if (tile.domain() == "vacuum" && extra["vc"].is<JsonObject>()) {
      JsonVariant c = extra["vc"];
      auto d = std::make_shared<vacuum_model::Data>();
      if (c["map"].is<JsonObject>()) {
        d->map_entity = string(c["map"]["e"], 120);
        if (!valid_entity(d->map_entity)) d->map_entity.clear();
        d->map_mark = string(c["map"]["m"], 40);
      }
      if (c["floors"].is<JsonArray>()) for (JsonVariant f : c["floors"].as<JsonArray>()) {
        if (d->floors.size() == vacuum_model::MAX_FLOORS) break;
        d->floors.push_back(string(f, 24));
      }
      if (c["rooms"].is<JsonArray>()) for (JsonVariant r : c["rooms"].as<JsonArray>()) {
        if (d->rooms.size() == vacuum_model::MAX_ROOMS) break;
        vacuum_model::Room room;
        room.area = string(r[0], 40);
        if (!vacuum_model::area_id(room.area)) continue;
        room.name = string(r[1], 24);
        room.icon = tile_icon::codepoint(string(r[2], 8));
        room.floor = (uint8_t) std::clamp(r[3] | 0, 0, (int) vacuum_model::MAX_FLOORS - 1);
        if (room.floor >= d->floors.size() && d->floors.size() > 1) room.floor = 0;
        d->rooms.push_back(std::move(room));
      }
      d->unmapped = c["unmapped"].is<int>() && c["unmapped"].as<int>() == 1;
      if (c["rt"].is<JsonArray>()) for (JsonVariant r : c["rt"].as<JsonArray>()) {
        if (d->routines.size() == vacuum_model::MAX_ROUTINES) break;
        vacuum_model::Routine routine{string(r[0], 120), string(r[1], 32)};
        if (routine.entity.rfind("button.", 0) == 0 && valid_entity(routine.entity)) d->routines.push_back(std::move(routine));
      }
      d->error = string(c["err"], 48);
      d->progress = c["pg"].is<int>() ? std::clamp(c["pg"].as<int>(), 0, 100) : -1;
      d->area = c["ar"].is<float>() ? c["ar"].as<float>() : NAN;
      next.vacuum = std::move(d);
    }
#endif
    // An alarm panel (app 0.3.8+, firmware 0.3.3+): how it takes codes, who changed it, and a delay's end.
    if (tile.domain() == "alarm_control_panel") {
      next.code_format = string(a["code_format"], 8);
      next.changed_by = string(a["changed_by"], 48);
      next.arm_code_free = a["code_arm_required"].is<bool>() && !a["code_arm_required"].as<bool>();
      next.code_saved = extra["dc"].is<int>() && extra["dc"].as<int>() == 1;
      next.alarm_end = extra["ae"].is<unsigned>() ? extra["ae"].as<uint32_t>() : 0;
      next.alarm_delay = extra["ad"].is<unsigned>() ? extra["ad"].as<uint32_t>() : 0;
    }
    // A lock (firmware 0.5.0+): its code_format (a regular expression), who changed it, whether Home Assistant keeps a
    // default code for it (never the code) and whether the integration only assumes its state.
    if (tile.domain() == "lock") {
      next.code_format = string(a["code_format"], 48);
      next.changed_by = string(a["changed_by"], 48);
      next.code_saved = extra["dc"].is<int>() && extra["dc"].as<int>() == 1;
      next.assumed = a["assumed_state"].is<bool>() && a["assumed_state"].as<bool>();
    }
    const bool wanted = !next.empty();
    tile.set_extra(std::move(next), !lean);
    if (wanted && !tile.extra_ptr()) memory_short_at = std::max<uint32_t>(1, esphome::millis());
    // What a finger changed stays in front of a message from before it, and ends with Home Assistant's own word
    // (docs/OPTIMISTIC.md).
    wish_reported(tile);
    // A held slider keeps its value in front of the fade (after the wish: an off light a slider turned on stays on).
    tile.slider_reported(esphome::millis());
    // A cover on its way keeps its target in front of the reports from the way (cover_travel.h).
    tile.travel_reported(esphome::millis());
    // Home Assistant reports the edited value: the -/+ pill follows its state again.
    if(tile_controls::climate_range(tile)){
      // A range: each end follows Home Assistant again once it reports what was sent.
      if(tile.edit_sent && std::fabs(tile.extra().target_low-tile.edit_value)<0.051f)tile.edit_value=NAN;
      if(tile.edit_sent && std::fabs(tile.extra().target_high-tile.edit_high)<0.051f)tile.edit_high=NAN;
    }else if(std::isfinite(tile.edit_value) && tile.edit_sent && std::fabs(tile_controls::edit_target(tile)-tile.edit_value)<0.051f)tile.edit_value=NAN;
    tile.received = true;
    for(auto &w:widgets)if(w.index==index)w.paint_again();
    last_received = esphome::millis();
    if (initial) {
      transfer.tile(index);
      result = "Loading tiles";
      return true;
    }
    refresh_tile(index, redraw_log::TileWhy::state);
    if (active_index == static_cast<int>(index)) detail_update(tile);
    if (tile.domain() == "alarm_control_panel") alarm_state_arrived(index, before);
    if (tile.domain() == "lock") lock_state_arrived(index, before);
    refresh_detail(index);
    result = model.ready() ? "Synced" : "Loading tiles";
    return true;
    }();
  });
  if (accepted && sequenced) transfer.accepted(packet_sequence, packet_hash.value);
  return result;
}
#pragma GCC diagnostic pop
}  // namespace runtime_tiles
