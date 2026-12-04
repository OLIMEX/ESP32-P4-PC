// clang++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_paper_print.cpp -o /tmp/test_paper_print && /tmp/test_paper_print
// When a paper glass prints (paper_print.h), run on a glass that writes down what it was told, with a clock the test
// moves: every rule in the file's head has its case here.
#include "../components/paper_glass/paper_print.h"
#include <cassert>
#include <cstdio>
#include <string>
#include <vector>

using namespace paper_print;

static uint32_t now_ms = 0;
static std::vector<std::string> trail;  // "part" or "whole", in order
static std::vector<uint32_t> at;        // the moment of each
static bool timer_set = false;
static uint32_t timer_at = 0;
static Printer p;
static uint32_t wholes_before = 0;  // whole refreshes before the case began

// The clock runs `ms` on: the timer fires when its moment comes, as the paper glass's does.
static void run(uint32_t ms) {
  const uint32_t end = now_ms + ms;
  while (timer_set && static_cast<int32_t>(timer_at - end) <= 0) {
    now_ms = timer_at;
    timer_set = false;
    p.tick(now_ms);
  }
  now_ms = end;
}
// The panel takes `ms` for the refresh it was told to make.
static void panel_done(uint32_t ms = 700) {
  run(ms);
  p.printed(now_ms);
}
// A finger lands and lifts 60 ms later; what the press itself drew (its shade) is drawn under it.
static void tap() {
  p.finger(true, now_ms);
  p.drawn(40, now_ms);
  run(60);
  p.finger(false, now_ms);
}

// A screen that has been running: its first print, the whole one every start begins with, is behind it.
static void fresh(Rules rules = Rules{}) {
  now_ms = 50000;
  trail.clear();
  at.clear();
  timer_set = false;
  p = Printer{};
  p.rules = rules;
  p.glass.print = [](bool whole) {
    trail.push_back(whole ? "whole" : "part");
    at.push_back(now_ms);
  };
  p.glass.later = [](uint32_t ms) {
    timer_set = true;
    timer_at = now_ms + ms;
  };
  p.drawn(1000, now_ms);
  run(rules.most_ms);
  assert(trail.size() == 1 && trail[0] == "whole");
  p.printed(now_ms);
  now_ms = 100000;
  trail.clear();
  at.clear();
  timer_set = false;
  wholes_before = p.wholes();
}

static void a_burst_is_one_print() {
  fresh();
  // Four values from Home Assistant within a second: each restarts the quiet, and one print shows all four.
  for (int i = 0; i < 4; ++i) {
    p.drawn(20, now_ms);
    run(200);
  }
  assert(trail.empty());
  run(200);  // 350 ms after the last
  assert(trail.size() == 1 && trail[0] == "part");
  assert(at[0] == 100000 + 600 + 350);
  panel_done();
  run(20000);
  assert(trail.size() == 1);
}

static void a_stream_still_prints() {
  fresh();
  // A value every 100 ms without end never leaves a quiet: the most from the first of them prints it.
  for (int i = 0; i < 40 && trail.empty(); ++i) {
    p.drawn(5, now_ms);
    run(100);
  }
  assert(trail.size() == 1);
  assert(at[0] == 100000 + 1500);
}

static void nothing_prints_under_a_finger() {
  fresh();
  // The press's own shade is drawn the moment the finger lands. It is never printed: the finger lifts, the shade goes
  // and the tile's new state comes, and one print shows that.
  p.finger(true, now_ms);
  p.drawn(40, now_ms);
  run(60);
  assert(trail.empty());
  p.finger(false, now_ms);
  p.drawn(40, now_ms);  // the shade is gone, the lamp is on
  run(79);
  assert(trail.empty());
  run(1);
  assert(trail.size() == 1 && trail[0] == "part" && at[0] == 100000 + 60 + 80);
}

static void a_fade_ends_before_its_print() {
  fresh();
  // A card fades back for 200 ms after the finger lifted, a frame every 16 ms: no frame of the fade is printed, the
  // print comes when the drawing stood still.
  tap();
  uint32_t last = now_ms;
  for (int frame = 0; frame < 13; ++frame) {
    p.drawn(40, now_ms);
    last = now_ms;
    run(16);
  }
  assert(trail.empty());
  run(80);
  assert(trail.size() == 1 && at[0] == last + 80);
  panel_done();
  // Something that never stands still after a finger (a spinner someone forgot) is printed all the same.
  fresh();
  tap();
  const uint32_t lifted = now_ms;
  for (int frame = 0; frame < 40 && trail.empty(); ++frame) {
    p.drawn(5, now_ms);
    run(16);
  }
  assert(trail.size() == 1 && at[0] == lifted + 400);
}

static void a_finger_that_stays_is_shown() {
  fresh();
  // A hold: the line that grows under a held top bar, a slider under a finger that does not let go.
  p.finger(true, now_ms);
  for (int i = 0; i < 20 && trail.empty(); ++i) {
    p.drawn(10, now_ms);
    run(100);
  }
  assert(trail.size() == 1 && at[0] == 100000 + 1500);
}

static void an_answer_from_home_assistant_is_the_fingers() {
  fresh();
  tap();
  p.drawn(40, now_ms);
  run(80);
  assert(trail.size() == 1);
  panel_done();
  // Home Assistant's confirmation a moment after the tap is still the finger's: no 350 ms of quiet.
  run(100);
  p.drawn(40, now_ms);
  const uint32_t answered = now_ms;
  run(80);
  assert(trail.size() == 2 && at[1] == answered + 80);
  panel_done();
  // Long after it, a change waits its quiet again.
  run(5000);
  p.drawn(40, now_ms);
  run(349);
  assert(trail.size() == 2);
  run(1);
  assert(trail.size() == 3);
}

static void a_key_is_a_finger_that_lifted() {
  fresh();
  p.finger(false, now_ms);  // a page key
  p.drawn(900, now_ms);
  run(80);
  assert(trail.size() == 1 && at[0] == 100000 + 80);
  // It turned the page: what it put on the glass replaced the page before, so this print is the whole one.
  assert(trail[0] == "whole");
}

static void nothing_prints_under_a_refresh() {
  fresh();
  tap();
  p.drawn(40, now_ms);
  run(80);
  assert(trail.size() == 1 && p.printing());
  // The panel is busy for 700 ms. What is drawn meanwhile waits for it, and prints once it is free.
  run(300);
  p.drawn(40, now_ms);
  run(300);
  assert(trail.size() == 1 && p.waiting());
  panel_done(100);
  assert(trail.size() == 2 && at[1] == now_ms);
}

static void a_layout_prints_once() {
  fresh();
  p.hold(true, now_ms);
  // Eight tiles a quarter of a second apart, each drawn as it comes.
  for (int i = 0; i < 8; ++i) {
    p.drawn(120, now_ms);
    run(250);
  }
  assert(trail.empty());
  p.hold(false, now_ms);
  // The hold is over: what is left is the quiet after the last of them.
  run(350);
  assert(trail.size() == 1);
  panel_done();
  // A hold that never ends lets go by itself.
  fresh();
  p.hold(true, now_ms);
  p.drawn(500, now_ms);
  run(9999);
  assert(trail.empty());
  run(1);
  assert(trail.size() == 1 && at[0] == 100000 + 10000);
}

// A finger's answer that changes a share of the glass (a card's parts, a row of tiles): the panel prints it.
static void answer(uint16_t permille) {
  p.finger(false, now_ms);
  p.drawn(permille, now_ms);
  run(80);
  panel_done();
}

// The clock runs on with a panel that takes 700 ms for each refresh it is told to make.
static void live(uint32_t ms) {
  for (uint32_t t = 0; t < ms; t += 50) {
    run(50);
    if (p.printing() && now_ms - at.back() >= 700) p.printed(now_ms);
  }
}

static void traces_are_tidied_as_the_screen_comes_to_rest() {
  fresh();
  // Six answers, each half the glass: three glasses' worth of partial refreshes.
  for (int i = 0; i < 6; ++i) {
    answer(500);
    run(1000);
  }
  assert(trail.size() == 6 && p.worn() == 3000);
  for (const auto &kind : trail) assert(kind == "part");
  // Nothing whole by itself while the screen is awake, however long nobody touches it: a flash of the whole panel
  // draws the eye from across the room.
  run(300000);
  assert(trail.size() == 6);
  // The screen comes to rest (its standby): the glass is made clean, once.
  p.rest(true, now_ms);
  // It waits the short quiet for the page's calm look, which is drawn right after: the two are one print.
  run(100);
  p.drawn(600, now_ms);
  run(349);
  assert(trail.size() == 6);
  run(1);
  assert(trail.size() == 7 && trail[6] == "whole" && p.worn() == 0);
  panel_done(2000);
  p.rest(true, now_ms);  // said again every second: nothing more
  run(120000);
  assert(trail.size() == 7);
  // A glass without a trace is left as it is.
  p.rest(false, now_ms);
  run(1000);
  p.rest(true, now_ms);
  assert(trail.size() == 7);
}

static void a_screen_at_rest_is_left_alone() {
  fresh();
  p.rest(true, now_ms);
  // A clock's minute for five hours on a screen at rest: partial prints, and never a whole one on a clock of the
  // glass's own. A flash at a moment nothing happens is what draws the eye.
  for (int i = 0; i < 300; ++i) {
    p.drawn(10, now_ms);
    run(350);
    panel_done();
    run(59000);
  }
  assert(p.wholes() == wholes_before && p.parts() == 300);
  // A meter's watts every six seconds for two hours, at rest and awake: the same.
  for (bool resting : {true, false}) {
    fresh();
    p.rest(resting, now_ms);
    for (int i = 0; i < 1200; ++i) {
      p.drawn(10, now_ms);
      live(6000);
    }
    assert(p.wholes() == wholes_before);
  }
}

static void a_stream_takes_its_turn() {
  fresh();
  // A meter's watts every second for a minute, on a glass nobody touches: the first prints after its quiet, and each
  // one after it no sooner than five seconds after the print before it ended.
  for (int i = 0; i < 60; ++i) {
    p.drawn(10, now_ms);
    live(1000);
  }
  assert(at[0] == 100000 + 350);
  for (size_t i = 1; i < at.size(); ++i) assert(at[i] - at[i - 1] >= 700 + 5000);
  assert(trail.size() >= 9 && trail.size() <= 11);
  // A finger's answer does not wait for that turn: a tap right after a print of the stream prints as fast as ever.
  live(12000);
  p.drawn(10, now_ms);
  live(1200);
  assert(!p.printing() && now_ms - at.back() < 2000);
  size_t before = trail.size();
  tap();
  p.drawn(40, now_ms);
  const uint32_t answered = now_ms;
  live(500);
  assert(trail.size() == before + 1 && at.back() - answered == 80);
  // Nor does news the screen was told to show (paper::news: a finger that lifted), nor a whole refresh asked for.
  live(1000);
  before = trail.size();
  p.drawn(10, now_ms);
  p.whole_next(now_ms);
  const uint32_t asked = now_ms;
  live(500);
  assert(trail.size() == before + 1 && trail.back() == "whole" && at.back() - asked == 350);
}

static void far_past_enough_the_print_is_whole() {
  fresh();
  // Someone works a card without a pause, half the glass with every tap, on a screen that never rests: the traces
  // would only grow. The thirtieth glass's worth is the whole one, on a print that changes the glass anyway.
  for (int i = 0; i < 60; ++i) answer(500);
  assert(trail.size() == 60 && trail[59] == "whole" && p.worn() == 0);
  for (int i = 0; i < 59; ++i) assert(trail[i] == "part");
}

static void what_replaces_the_glass_prints_whole() {
  // A tap opens a card over the whole glass: one round of drawing covers it, and the print is the whole one. Printed
  // as a part, the page under the card would still show through it on a large panel.
  fresh();
  tap();
  p.drawn(1000, now_ms);
  run(80);
  assert(trail.size() == 1 && trail[0] == "whole" && p.worn() == 0);
  // The card builds itself again when its data arrives half a second later, over the whole glass once more, while the
  // panel still refreshes. It prints when the panel is free, as a part: one finger has one whole print.
  run(500);
  p.drawn(1000, now_ms);
  panel_done(1500);
  assert(trail.size() == 2 && trail[1] == "part" && at[1] == now_ms);
  panel_done();
  // The next finger closes the card: the page takes the glass back, whole again.
  run(60000);
  tap();
  p.drawn(1000, now_ms);
  run(80);
  assert(trail.size() == 3 && trail[2] == "whole");
  panel_done(2000);
  // News is a finger that lifted (paper::news): an alert that takes the glass prints whole, and so does its going.
  run(60000);
  p.finger(false, now_ms);
  p.drawn(1000, now_ms);
  run(80);
  assert(trail.size() == 4 && trail[3] == "whole");
  panel_done(2000);

  // A share of the glass is a part, however often: three rounds of two fifths each never were one round over all of it.
  fresh();
  tap();
  for (int i = 0; i < 3; ++i) {
    p.drawn(400, now_ms);
    run(20);
  }
  run(80);
  assert(trail.size() == 1 && trail[0] == "part");
  panel_done();

  // By its size alone nothing is whole: a picture that fills the glass and comes again by itself is a stream, and a
  // flash of the whole panel every time it comes is what draws the eye from across the room.
  fresh();
  for (int i = 0; i < 20; ++i) {
    p.drawn(1000, now_ms);
    live(30000);
  }
  assert(trail.size() == 20 && p.wholes() == wholes_before);

  // Nor what is drawn under a finger that stays: it is shown where it is, as a part.
  fresh();
  p.finger(true, now_ms);
  p.drawn(1000, now_ms);
  run(1500);
  assert(trail.size() == 1 && trail[0] == "part");

  // Asked for, a print is whole whoever turned the page: Back to page 1 by itself, with no finger near.
  fresh();
  run(60000);
  p.whole_next(now_ms);
  p.drawn(700, now_ms);
  run(350);
  assert(trail.size() == 1 && trail[0] == "whole");
}

static void an_answer_keeps_its_place_while_the_panel_is_busy() {
  fresh();
  // A page is turned: a whole refresh, two seconds on this panel.
  p.finger(false, now_ms);
  p.whole_next(now_ms);
  p.drawn(1000, now_ms);
  run(80);
  assert(trail.size() == 1 && trail[0] == "whole");
  // Half a second into it a tile is tapped; its answer is drawn at once and waits for the panel.
  run(500);
  tap();
  p.drawn(40, now_ms);
  run(1360);
  assert(trail.size() == 1 && p.waiting());
  // The panel is free, a second and a half after the tap: the answer prints now, and does not wait five seconds for
  // a stream's turn.
  p.printed(now_ms);
  assert(trail.size() == 2 && trail[1] == "part" && at[1] == now_ms);
  panel_done();
  // The same for a card opened during a refresh: it is the next print, and a whole one.
  run(60000);
  p.finger(false, now_ms);
  p.whole_next(now_ms);
  p.drawn(1000, now_ms);
  run(80);
  assert(trail.size() == 3 && trail[2] == "whole");
  run(300);
  tap();
  p.drawn(1000, now_ms);
  run(1560);
  p.printed(now_ms);
  assert(trail.size() == 4 && trail[3] == "whole" && at[3] == now_ms);
}

static void a_whole_one_on_request() {
  fresh();
  // With nothing drawn: a key that asks for a clean glass.
  p.whole_next(now_ms);
  run(349);
  assert(trail.empty());
  run(1);
  assert(trail.size() == 1 && trail[0] == "whole");
  panel_done(2000);
  // With something drawn: that print is the whole one.
  p.drawn(100, now_ms);
  p.whole_next(now_ms);
  run(350);
  assert(trail.size() == 2 && trail[1] == "whole");
}

static void a_poster_prints_whole_and_seldom() {
  fresh(poster());
  for (int i = 0; i < 5; ++i) {
    p.drawn(10, now_ms);
    run(1000);
  }
  assert(trail.empty());
  run(2000);
  assert(trail.size() == 1 && trail[0] == "whole");
  panel_done(20000);
  // No tidying: every print was whole already.
  run(600000);
  assert(trail.size() == 1);
}

static void the_first_print_is_whole() {
  // What the panel shows at a start is what it showed before it: only a whole refresh takes that off cleanly.
  now_ms = 5000;
  trail.clear();
  timer_set = false;
  p = Printer{};
  p.glass.print = [](bool whole) { trail.push_back(whole ? "whole" : "part"); };
  p.drawn(20, now_ms);
  p.tick(now_ms + 350);
  assert(trail.size() == 1 && trail[0] == "whole");
  p.printed(now_ms + 2350);
  p.drawn(20, now_ms + 3000);
  p.tick(now_ms + 3350);
  assert(trail.size() == 1);   // by itself it waits for its turn, five seconds after the first ended
  p.tick(now_ms + 7350);
  assert(trail.size() == 2 && trail[1] == "part");
}

// A turn of the minute, and the clock it redraws a few ms later.
static void turn(uint32_t redraw_after = 30) {
  p.minute(now_ms);
  run(redraw_after);
  p.drawn(15, now_ms);
}

static void on_the_minute_it_prints_with_the_clock() {
  fresh(on_the_minute());
  // The first turn is heard: the clock is redrawn and printed whole once it stood still.
  turn();
  assert(trail.empty());
  run(80);
  assert(trail.size() == 1 && trail[0] == "whole");
  assert(at[0] == 100000 + 30 + 80);
  panel_done(2100);
  // Values from Home Assistant during the minute wait for the next turn, however long the quiet.
  const uint32_t turned = 100000;
  for (int i = 0; i < 20; ++i) {
    p.drawn(10, now_ms);
    run(2000);
  }
  assert(trail.size() == 1);
  now_ms = turned + 60000 - 1;
  run(1);
  assert(trail.size() == 1);
  turn();
  run(80);
  assert(trail.size() == 2 && trail[1] == "whole");
  assert(at[1] == turned + 60000 + 30 + 80);
  panel_done(2100);
  // A turn that draws nothing new (no clock on this page) prints what waited, at the latest a settle after it.
  p.drawn(10, now_ms);
  now_ms = turned + 120000;
  p.minute(now_ms);
  run(1499);
  assert(trail.size() == 2);
  run(1);
  assert(trail.size() == 3);
  panel_done(2100);
  // A turn with nothing waiting and nothing drawn prints nothing, and a value after it waits for the next turn.
  now_ms = turned + 180000;
  p.minute(now_ms);
  run(5000);
  p.drawn(10, now_ms);
  run(50000);
  assert(trail.size() == 3);
}

static void on_the_minute_a_key_does_not_wait() {
  fresh(on_the_minute());
  turn();
  run(80);
  panel_done(2100);
  // A key turns the page: its answer prints at once, whole.
  run(20000);
  p.finger(false, now_ms);
  run(10);
  p.drawn(1000, now_ms);
  run(80);
  assert(trail.size() == 2 && trail[1] == "whole");
  assert(at[1] == 100000 + 110 + 2100 + 20000 + 10 + 80);
}

static void on_the_minute_a_page_and_a_layout_do_not_wait() {
  fresh(on_the_minute());
  turn();
  run(80);
  panel_done(2100);
  const uint32_t turned = 100000;
  // Another page by itself (Back to page 1, Home Assistant's page): whole, after the poster's quiet, not the minute.
  run(10000);
  p.whole_next(now_ms);
  p.drawn(1000, now_ms);
  run(3000);
  assert(trail.size() == 2 && trail[1] == "whole");
  assert(at[1] < turned + 60000);
  panel_done(2100);
  // A new layout: nothing while its pages are built, then one whole print when they stand, not at the minute.
  p.hold(true, now_ms);
  for (int i = 0; i < 5; ++i) {
    p.drawn(200, now_ms);
    run(300);
  }
  assert(trail.size() == 2);
  p.whole_next(now_ms);
  p.hold(false, now_ms);
  run(3000);
  assert(trail.size() == 3 && trail[2] == "whole");
  assert(at[2] < turned + 60000);
}

static void on_the_minute_a_turn_while_busy_keeps_its_print() {
  fresh(on_the_minute());
  turn();
  run(80);
  assert(trail.size() == 1);
  // The panel takes 2.1 s; the next turn comes while it still refreshes (a key just before the minute, say).
  p.drawn(10, now_ms);
  run(1000);
  p.minute(now_ms);
  run(30);
  p.drawn(15, now_ms);
  run(2000);
  assert(trail.size() == 1);
  p.printed(now_ms);
  run(80);
  assert(trail.size() == 2 && trail[1] == "whole");
}

static void on_the_minute_without_a_clock_it_is_a_poster() {
  fresh(on_the_minute());
  // No turn heard yet: the poster's quiet.
  p.drawn(10, now_ms);
  run(2999);
  assert(trail.empty());
  run(1);
  assert(trail.size() == 1 && trail[0] == "whole");
  panel_done(2100);
  // A turn heard, then the clock lost: a minute and its grace later it prints as a poster again.
  turn();
  run(80);
  panel_done(2100);
  const uint32_t turned = now_ms - 2100 - 80 - 30;
  p.drawn(10, now_ms);
  now_ms = turned + 62000 - 2;
  run(1);
  assert(trail.size() == 2);
  run(1);
  assert(trail.size() == 3);
}

// A glass may take other rules while it runs (paper.h, greys): black and white with a partial refresh, or four greys
// with every print whole and on the minute.
static void other_rules_while_it_runs() {
  // From black and white to greys: what waited was drawn in the other inks and is forgotten, the glass is drawn
  // again, and that print is a whole one, which waits for no minute.
  fresh();
  p.printed(now_ms);
  run(10000);
  trail.clear();
  p.drawn(100, now_ms);  // a value, in black and white, not printed yet
  run(100);
  p.take(on_the_minute(), now_ms);
  assert(!p.waiting() && p.rules.minutely && !p.rules.partial);
  p.drawn(1000, now_ms);  // the theme paints everything again in four greys
  run(2999);
  assert(trail.empty());  // the longer quiet of a glass whose every print is whole
  run(1);
  assert(trail == std::vector<std::string>{"whole"});
  panel_done(2000);
  // By the new rules from there: what comes by itself waits for the minute, and prints whole.
  p.minute(now_ms);  // the clock is heard: a turn with nothing to show prints nothing
  run(2000);
  assert(trail.size() == 1);
  p.drawn(50, now_ms);
  run(20000);
  assert(trail.size() == 1);
  p.minute(now_ms);
  p.drawn(20, now_ms);  // the clock
  run(1500);
  assert(trail == (std::vector<std::string>{"whole", "whole"}));
  panel_done(2000);
  // A key's answer does not wait for the minute, and is whole as every print in greys.
  p.finger(false, now_ms);
  p.drawn(300, now_ms);
  run(400);
  assert(trail.size() == 3 && trail.back() == "whole");
  panel_done(2000);

  // Back to black and white: one whole print takes the greys off, and then a part at a time again, not on the minute.
  run(10000);
  trail.clear();
  p.drawn(100, now_ms);
  p.take(Rules{}, now_ms);
  assert(!p.waiting() && !p.rules.minutely && p.rules.partial);
  p.drawn(1000, now_ms);  // everything again, in two inks
  run(1500);
  assert(trail == std::vector<std::string>{"whole"});
  panel_done(2000);
  run(10000);
  p.drawn(50, now_ms);  // a value by itself: after the quiet, as a part, with no minute heard
  run(350);
  assert(trail == (std::vector<std::string>{"whole", "part"}));
  panel_done();
  assert(p.worn() == 50);

  // Changed from Home Assistant, with no finger near: the whole print comes after the short quiet of what was drawn.
  fresh(on_the_minute());
  p.printed(now_ms);
  run(30000);
  trail.clear();
  p.take(Rules{}, now_ms);
  run(100);
  assert(trail.empty());
  p.drawn(1000, now_ms);
  run(350);
  assert(trail == std::vector<std::string>{"whole"});
  panel_done(2000);
  // Nothing drawn again (nothing was bound to draw): the whole print that was asked for still comes.
  fresh();
  p.printed(now_ms);
  run(10000);
  trail.clear();
  p.take(on_the_minute(), now_ms);
  run(3000);
  assert(trail == std::vector<std::string>{"whole"});
}

static void the_clock_may_wrap() {
  fresh();
  now_ms = 0xFFFFFF00u;
  p.drawn(10, now_ms);
  run(349);
  assert(trail.empty());
  run(1);
  assert(trail.size() == 1);
}

int main() {
  a_burst_is_one_print();
  a_stream_still_prints();
  nothing_prints_under_a_finger();
  a_fade_ends_before_its_print();
  a_finger_that_stays_is_shown();
  an_answer_from_home_assistant_is_the_fingers();
  a_key_is_a_finger_that_lifted();
  nothing_prints_under_a_refresh();
  a_layout_prints_once();
  traces_are_tidied_as_the_screen_comes_to_rest();
  a_screen_at_rest_is_left_alone();
  a_stream_takes_its_turn();
  far_past_enough_the_print_is_whole();
  what_replaces_the_glass_prints_whole();
  an_answer_keeps_its_place_while_the_panel_is_busy();
  a_whole_one_on_request();
  a_poster_prints_whole_and_seldom();
  the_first_print_is_whole();
  on_the_minute_it_prints_with_the_clock();
  on_the_minute_a_key_does_not_wait();
  on_the_minute_a_page_and_a_layout_do_not_wait();
  on_the_minute_a_turn_while_busy_keeps_its_print();
  on_the_minute_without_a_clock_it_is_a_poster();
  other_rules_while_it_runs();
  the_clock_may_wrap();
  std::puts("paper_print: ok");
  return 0;
}
