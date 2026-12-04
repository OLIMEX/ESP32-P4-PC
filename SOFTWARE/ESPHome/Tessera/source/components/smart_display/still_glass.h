#pragma once
// A still glass, the rules (docs/PAPER.md, "A still glass"): what a screen does differently when a change of its
// picture is a print that takes a part of a second (glass_kind::still(), a glass of ink). Nothing on such a glass runs by
// itself: no hand that steps each second, no bar that creeps, no ring that turns, no dot that travels. What counts
// time counts it in steps a print can keep up with, and says a time that is true at the moment it is printed.
//
// This file is the sums, free of LVGL and of the screen. screen_motion.h asks the kind of glass and stops what moves
// (still(), start()); still_glass_lvgl.h gives LVGL's own widgets their still form. tests/test_still_glass.cpp.
#include <cstdint>

namespace still_glass {

// A time that counts down, as a still glass shows it: whole minutes while more than one is left, and steps of ten
// seconds inside the last. Rounded up, so the glass never says less than there is, and is exact at the moment it
// changes: "5:00" stands from 5:00 down to 4:01, "0:50" from fifty seconds to forty-one.
constexpr uint32_t LAST_MINUTE_STEP = 10;
constexpr uint32_t counted(uint32_t seconds) {
  const uint32_t step = seconds > 60 ? 60 : LAST_MINUTE_STEP;
  return (seconds + step - 1) / step * step;
}

// A picture that is fetched again and again (a camera's still): one every ten seconds at most, where a lit glass
// takes one every few. Each is a print of a part of the glass. A tile set to a slower pace in the editor keeps its own.
constexpr uint32_t PICTURE_MS = 10000;
constexpr uint32_t picture_every(uint32_t lit_ms) { return lit_ms > PICTURE_MS ? lit_ms : PICTURE_MS; }

// A clock with hands without its minute hand: its hour hand alone, moved every ten minutes. It is an option of the
// face (SaverFace::minute_hand, the editor's Minute hand), and what a still glass starts with: a minute hand asks
// for a print every minute, each a round of drawing and a refresh, and on a screen that rests on a battery that was
// close to half of what it spent (a reTerminal Sticky under its clock, 2026-11-30). The hour hand alone tells the
// time by where it stands between two hours, and in ten minutes it moves five degrees, so the time it shows is as
// true ten minutes later as a glance can read. A clock in numbers keeps its minutes: it has no other way to be true.
// The minute of the day such a face is drawn for, and the one a face is drawn for with or without its minute hand:
constexpr int CLOCK_STEP_MINUTES = 10;
constexpr int clock_minute(int minute_of_day) { return minute_of_day - minute_of_day % CLOCK_STEP_MINUTES; }
constexpr int clock_drawn_for(int minute_of_day, bool minute_hand) { return minute_hand ? minute_of_day : clock_minute(minute_of_day); }

}  // namespace still_glass
