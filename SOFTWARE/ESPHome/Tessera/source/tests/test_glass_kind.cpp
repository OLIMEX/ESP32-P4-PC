// clang++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_glass_kind.cpp -o /tmp/test_glass_kind && /tmp/test_glass_kind
// The kind of glass (components/smart_display/glass_kind.h): one fact, the panel's inks, and what follows from it under
// the name of each consequence. And the moments the screen tells its glass, which only a glass of ink hears.
#include "../components/smart_display/glass_kind.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

static int prints = 0, wholes = 0;

int main() {
  // A build that reads the paper glass's paper.h can stand on either glass (the tests, the editor's preview, the host
  // render, a paper board); a build without it answers in constants (static_asserts in the firmware's own headers
  // could not be written against these otherwise).
#ifndef GLASS_MAY_BE_INK
#error "the tests read components/paper_glass/paper.h: this build may be ink"
#endif

  // ---- a glass that is lit: no inks, it moves, it goes dark, it has a light
  paper::inks() = 0;
  assert(glass_kind::inks() == 0);
  assert(!glass_kind::ink() && !glass_kind::still() && !glass_kind::keeps() && glass_kind::lit());

  // ---- a glass of ink, of two inks and of four: each consequence under its own name
  for (uint8_t inks : {uint8_t(2), uint8_t(4)}) {
    paper::inks() = inks;
    assert(glass_kind::inks() == inks);
    assert(glass_kind::ink());     // a role is a tone, a state a shape
    assert(glass_kind::still());   // nothing moves by itself
    assert(glass_kind::keeps());   // its standby is rest
    assert(!glass_kind::lit());    // no brightness, no night level
    assert(glass_kind::greys() == (inks == 4));  // the two tones between are inks of the panel
  }
  paper::inks() = 0;
  assert(!glass_kind::greys());

  // ---- the moments: on a glass that is lit nobody hears them
  auto &printer = paper::printer();
  printer.glass.print = [](bool whole) { ++prints; if (whole) ++wholes; };
  paper::inks() = 0;
  glass_moment::finger(true, 0);
  glass_moment::finger(false, 10);
  glass_moment::key(20);
  glass_moment::news(30);
  glass_moment::rest(true, 40);
  glass_moment::hold(true, 50);
  glass_moment::whole(70);
  printer.tick(60000);
  assert(prints == 0 && !printer.waiting());  // nothing was held, asked for or printed

  // ---- on a glass of ink the printer does: what is drawn prints, the first time whole
  paper::inks() = 2;
  printer.drawn(1000, 100000);
  printer.tick(160000);
  assert(prints == 1 && wholes == 1);
  printer.printed(161000);
  // A finger on the glass holds back what is drawn under it; lifting it lets its answer print.
  glass_moment::finger(true, 200000);
  printer.drawn(100, 200010);
  printer.tick(200200);
  assert(prints == 1 && printer.waiting());
  glass_moment::finger(false, 200300);
  printer.tick(260000);
  assert(prints == 2 && wholes == 1);
  printer.printed(261000);
  // A change of the whole look asks for one whole print.
  glass_moment::whole(300000);
  printer.drawn(1000, 300000);
  printer.tick(360000);
  assert(prints == 3 && wholes == 2);

  // ---- Greys, the board's setting: a panel that can print four greys prints them when its owner asks (paper.h)
  // A glass that is lit hears nothing of it.
  paper::inks() = 0;
  paper::panel() = paper::Panel{};
  assert(!glass_moment::greys(true, 400000) && glass_kind::inks() == 0);
  // The owner's choice may come before the glass states its panel (a switch restores first): the glass starts in it.
  paper::panel() = paper::Panel{};
  paper::printer() = paper_print::Printer{};
  assert(!glass_moment::greys(true, 400000));
  paper::state(2, paper_print::Rules(), 4);
  assert(glass_kind::inks() == 4 && glass_kind::greys() && paper::printer().rules.minutely && !paper::printer().rules.partial);
  // Without the choice it starts in black and white, with a partial refresh and not on the minute.
  paper::panel() = paper::Panel{};
  paper::printer() = paper_print::Printer{};
  paper::state(2, paper_print::Rules(), 4);
  assert(glass_kind::inks() == 2 && !glass_kind::greys() && paper::printer().rules.partial && !paper::printer().rules.minutely);
  auto &chosen = paper::printer();
  static int greys_prints = 0, greys_wholes = 0;
  greys_prints = greys_wholes = 0;
  chosen.glass.print = [](bool whole) { ++greys_prints; if (whole) ++greys_wholes; };
  chosen.drawn(1000, 500000);
  chosen.tick(560000);
  chosen.printed(561000);
  chosen.drawn(10, 600000);
  chosen.tick(660000);
  chosen.printed(661000);
  assert(greys_prints == 2 && greys_wholes == 1);  // the first whole, then a part
  // On: the inks change at once, it says so, the rules are those of a glass that prints on the minute, and the next
  // print is a whole one. Said again, nothing changes.
  assert(glass_moment::greys(true, 700000));
  assert(glass_kind::inks() == 4 && chosen.rules.minutely && !chosen.rules.partial);
  assert(!glass_moment::greys(true, 700001));
  chosen.drawn(1000, 700010);
  chosen.tick(760000);
  chosen.printed(761000);
  assert(greys_prints == 3 && greys_wholes == 2);
  // Off again: black and white, the board's own rules, one whole print and then parts.
  assert(glass_moment::greys(false, 800000));
  assert(glass_kind::inks() == 2 && chosen.rules.partial && !chosen.rules.minutely);
  chosen.drawn(1000, 800010);
  chosen.tick(860000);
  chosen.printed(861000);
  chosen.drawn(10, 900000);
  chosen.tick(960000);
  assert(greys_prints == 5 && greys_wholes == 3);
  // A panel with nothing to offer stays as it is, whatever is asked.
  paper::panel() = paper::Panel{};
  paper::printer() = paper_print::Printer{};
  paper::state(2, paper_print::Rules());
  assert(!glass_moment::greys(true, 1000000) && glass_kind::inks() == 2 && paper::printer().rules.partial);
  // And a panel of four greys alone (no choice) prints them by the rules its board states.
  paper::panel() = paper::Panel{};
  paper::state(4, paper_print::on_the_minute());
  assert(glass_kind::inks() == 4 && !glass_moment::greys(false, 1000001) && glass_kind::inks() == 4);

  paper::panel() = paper::Panel{};
  paper::printer() = paper_print::Printer{};
  paper::inks() = 0;
  std::puts("PASS: one fact (the inks), its consequences under their own names, moments only a glass of ink hears, and greys on request");
  return 0;
}
