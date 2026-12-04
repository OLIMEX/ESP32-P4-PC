#pragma once
// This screen's paper, for the firmware around the paper glass (docs/PAPER.md): how many inks its panel prints with,
// and the one printer that decides when it prints (paper_print.h). The paper glass (paper_glass.h) fills both in at
// its setup; a screen without one has zero inks, and every call here does nothing there, so the shared code asks
// nothing before it calls.
//
// The inks are a fact of the moment, not of the build: a panel that can print greys prints black and white or four
// greys as its setting Greys says, on or off at first as its board states (greys(); docs/PAPER.md, "Four greys"). Every
// layer above reads inks() when it draws, so the one call changes the theme's tones, the ink step, the printer's
// rules and what the app is told.
//
// Free of LVGL and ESPHome, so a PC test and the editor's preview include it as it is.
#include <cstdint>

#include "paper_print.h"

namespace paper {

// The inks of this screen's panel: 0 on a glass that is lit and shows colours, 2 for black and white, 4 for four greys.
inline uint8_t &inks() {
  static uint8_t n = 0;
  return n;
}
inline bool is() { return inks() != 0; }

inline paper_print::Printer &printer() {
  static paper_print::Printer p;
  return p;
}

// What this screen's panel can print, as the paper glass states it once: the inks and the printer's rules without
// greys, and the inks and rules with them (0 for a panel that has none to offer). Where the waveform of greys has no
// partial form every print in greys is a whole one of seconds, and the rules are those of a glass that prints on the
// minute; a panel whose driver keeps greys in a part (epaper_ssd1677_grey_parts.h) states its own. `on` is the
// owner's choice, which may be said before the glass has stated anything (a switch restores before a display is set
// up).
struct Panel {
  uint8_t plain = 0, grey = 0;
  paper_print::Rules rules;
  paper_print::Rules grey_rules = paper_print::on_the_minute();
  bool on = false;
};
inline Panel &panel() {
  static Panel p;
  return p;
}
inline bool greys_on() { return panel().on && panel().grey != 0; }
// The paper glass (or a program on paper without a panel) says what its panel prints. The first print after a start
// is a whole one whatever the rules.
inline void state(uint8_t plain, const paper_print::Rules &rules, uint8_t grey = 0,
                  const paper_print::Rules &grey_rules = paper_print::on_the_minute()) {
  auto &p = panel();
  p.plain = plain;
  p.rules = rules;
  p.grey = grey;
  p.grey_rules = grey_rules;
  inks() = greys_on() ? p.grey : p.plain;
  printer().rules = greys_on() ? p.grey_rules : p.rules;
}
// Greys on or off, the board's setting. True when the glass prints in other inks from now on: whoever painted it
// paints it again (theme::reink), and the next print is a whole one.
inline bool greys(bool on, uint32_t now) {
  auto &p = panel();
  p.on = on;
  if (!is()) return false;  // nothing stated yet: state() reads the choice
  const uint8_t next = greys_on() ? p.grey : p.plain;
  if (next == inks()) return false;
  inks() = next;
  printer().take(greys_on() ? p.grey_rules : p.rules, now);
  return true;
}

// A finger lies on the glass or lifted from it: nothing prints under it, and what is drawn after it is its answer.
inline void finger(bool down, uint32_t now) {
  if (is()) printer().finger(down, now);
}
// A key was pressed: a finger that came and went at once.
inline void key(uint32_t now) { finger(false, now); }
// News the screen was told to show now (an alert, a ring at the door, a page Home Assistant asked for): what is drawn
// next prints as a finger's answer does, without waiting for a stream's turn.
inline void news(uint32_t now) { finger(false, now); }
// The screen is at rest (its standby) or not: said again and again, the printer hears the change.
inline void rest(bool on, uint32_t now) {
  if (is()) printer().rest(on, now);
}
// Something that is only whole at its end begins or ends: a layout on its way, a page being built.
inline void hold(bool on, uint32_t now) {
  if (is()) printer().hold(on, now);
}
// The clock's minute turned: a glass that prints on the minute prints what waited (paper_print.h, Rules::minutely).
inline void minute(uint32_t now) {
  if (is()) printer().minute(now);
}
// The next print refreshes the whole panel: the look of the whole glass changed, or someone asked for a clean glass.
inline void whole_next(uint32_t now) {
  if (is()) printer().whole_next(now);
}

}  // namespace paper
