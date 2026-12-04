// clang++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_grey_parts.cpp -o /tmp/test_grey_parts && /tmp/test_grey_parts
// Greys in a partial refresh (components/paper_glass/grey_parts.h): which pixels the black-and-white refresh must be
// told of, which the pass of greys names, and the waveform the pass runs with.
#include "../components/paper_glass/grey_parts.h"
#include <cassert>
#include <cstdio>

using namespace grey_parts;

// Eight pixels of one level, and with pixel `i` another.
static uint16_t all(uint8_t lvl) {
  uint16_t out = 0;
  for (int i = 0; i < 8; i++) out = static_cast<uint16_t>(out << 2 | lvl);
  return out;
}
static uint16_t with(uint16_t eight, int i, uint8_t lvl) {
  return static_cast<uint16_t>((eight & ~(3 << (14 - 2 * i))) | (lvl << (14 - 2 * i)));
}

int main() {
  // A pixel is two bits, the first pixel highest.
  assert(level(0xC000, 0) == 3 && level(0xC000, 1) == 0 && level(0x0002, 7) == 2);

  // ---- every change of one pixel, at every place: who drives it
  for (int i = 0; i < 8; i++) {
    const uint8_t bit = static_cast<uint8_t>(0x80 >> i);
    for (uint8_t was = 0; was < 4; was++) {
      for (uint8_t now = 0; now < 4; now++) {
        const uint16_t before = all(was), after = with(before, i, now);
        const uint8_t other = other_half(before, after);
        const uint8_t low = codes(before, after, false), high = codes(before, after, true);
        if (was == now) {
          // Nothing changed: nobody drives it, so a grey that stands keeps standing.
          assert(other == 0 && low == 0 && high == 0);
          continue;
        }
        const bool half_changed = (was >> 1) != (now >> 1);
        // The black-and-white refresh drives a pixel whose half changed by itself. It is told of the other pixels
        // that are to be white or black: a light grey to white, a dark grey to black.
        assert(other == ((!half_changed && (now == 3 || now == 0)) ? bit : 0));
        // The pass names a pixel that is to be grey, and only that one: the light grey in the low plane (code 1),
        // the dark grey in the high plane (code 2). Never both: code 3 is not used.
        assert(low == (now == 2 ? bit : 0) && high == (now == 1 ? bit : 0));
        assert((low & high) == 0);
        // Every change is driven by someone: the refresh (its half changed, or it was told), the pass, or both.
        assert(half_changed || other != 0 || low != 0 || high != 0);
      }
    }
  }
  // Eight pixels at once: white to light grey everywhere is all of the low plane, and none of the rest.
  assert(codes(all(3), all(2), false) == 0xFF && codes(all(3), all(2), true) == 0 && other_half(all(3), all(2)) == 0);
  assert(other_half(all(2), all(3)) == 0xFF && other_half(all(1), all(0)) == 0xFF);

  // ---- the waveform
  uint8_t lut[WAVEFORM_BYTES];
  waveform(lut);
  // Code 0 and the common electrode are not driven, and code 3 is not used.
  for (int i = 0; i < 10; i++) assert(lut[i] == 0 && lut[30 + i] == 0 && lut[40 + i] == 0);
  // Count a row's frames of each voltage: two bits a frame, 01 towards black, 10 towards white.
  auto frames = [&](int row, uint8_t voltage) {
    int n = 0;
    for (int i = 0; i < 10; i++)
      for (int shift = 6; shift >= 0; shift -= 2) n += ((lut[row * 10 + i] >> shift) & 3) == voltage;
    return n;
  };
  assert(frames(1, 1) == LIGHT_FRAMES && frames(1, 2) == 0 && frames(1, 3) == 0);
  assert(frames(2, 2) == DARK_FRAMES && frames(2, 1) == 0 && frames(2, 3) == 0);
  // The timing runs at least as many frames as the longest pulse, one frame a phase.
  int timed = 0;
  for (int group = 0; group < 10; group++)
    for (int phase = 0; phase < 4; phase++) timed += lut[50 + group * 5 + phase];
  assert(timed >= LIGHT_FRAMES && timed >= DARK_FRAMES && timed <= 16);
  // The pulses stay short: a pass is a fraction of a second, and a long pulse would reach black or white.
  assert(LIGHT_FRAMES >= 1 && LIGHT_FRAMES <= 8 && DARK_FRAMES >= 1 && DARK_FRAMES <= 8);
  puts("grey parts: ok");
  return 0;
}
