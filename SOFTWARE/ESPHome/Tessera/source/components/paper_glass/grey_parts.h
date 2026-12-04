#pragma once
// Greys in a partial refresh, the rules (docs/PAPER.md, "Four greys"; the driver is epaper_ssd1677_grey_parts.h).
// A panel whose partial refresh is black and white gets its greys in a second step, a pass with a waveform that
// drives only the pixels named. This file says, for eight pixels at a time, which pixels each step must be told of,
// and holds the waveform. It knows no driver and no panel's pins; tests/test_grey_parts.cpp proves it.
//
// A pixel is two bits, 0 for black to 3 for white, eight pixels in sixteen bits with the first pixel highest, as
// ESPHome's driver of four greys keeps its buffer. A plane is one bit a pixel, the first pixel highest.
#include <cstdint>

namespace grey_parts {

// How long the pass drives a pixel, in frames of the waveform (found on a reTerminal Sticky, 2026-11-30, against the
// greys of the panel's own waveform: 81 % of the paper's white where that light grey is 79 %, and the dark one within
// a frame of it).
constexpr int LIGHT_FRAMES = 5;  // from white towards black: the light grey
constexpr int DARK_FRAMES = 4;   // from black towards white: the dark grey

// The level of pixel `i` (0 first) of eight.
constexpr uint8_t level(uint16_t eight, int i) { return static_cast<uint8_t>((eight >> (14 - 2 * i)) & 3); }

// Step one, the black-and-white refresh: it drives a pixel whose light or dark half changed. A pixel that changed
// within its half and is to be white or black (a light grey that becomes white, a dark grey that becomes black)
// would be left as it is: the bits of those pixels, to turn round in the frame the refresh compares against.
constexpr uint8_t other_half(uint16_t was, uint16_t now) {
  uint8_t out = 0;
  for (int i = 0; i < 8; i++) {
    const uint8_t o = level(was, i), n = level(now, i);
    const bool rest = n != o && (n >> 1) == (o >> 1) && (n == 3 || n == 0);
    out = static_cast<uint8_t>(out << 1 | (rest ? 1 : 0));
  }
  return out;
}

// Step two, the pass of greys: a pixel that changed and is to be grey gets a code, every other pixel code 0, which
// is not driven. Code 1 (the low plane) is the light grey, made from the white step one left; code 2 (the high
// plane) the dark grey, made from its black. One plane's bits for eight pixels.
constexpr uint8_t codes(uint16_t was, uint16_t now, bool high_plane) {
  uint8_t out = 0;
  for (int i = 0; i < 8; i++) {
    const uint8_t o = level(was, i), n = level(now, i);
    const bool named = n != o && n == (high_plane ? 1 : 2);
    out = static_cast<uint8_t>(out << 1 | (named ? 1 : 0));
  }
  return out;
}

// The waveform of the pass, as the SSD1677 takes it: five rows of ten bytes that say, two bits a frame, which
// voltage a code gets (code 0 to 3, then the common electrode), ten groups of five bytes of timing, five frame
// rates (105 bytes for register 0x32), then the gate voltage, three source voltages and VCOM for their own registers.
// On this panel 01 drives towards black and 10 towards white (seen on a unit). Timing and voltages are those of the
// open-x4-epaper community SDK's pass of greys (MIT): three groups of four frames, one frame each.
constexpr int WAVEFORM_BYTES = 110;
constexpr void waveform(uint8_t *lut) {
  for (int i = 0; i < WAVEFORM_BYTES; i++) lut[i] = 0;
  for (int f = 0; f < LIGHT_FRAMES; f++) lut[10 + f / 4] |= static_cast<uint8_t>(1 << (6 - 2 * (f % 4)));
  for (int f = 0; f < DARK_FRAMES; f++) lut[20 + f / 4] |= static_cast<uint8_t>(2 << (6 - 2 * (f % 4)));
  for (int group = 0; group < 3; group++)
    for (int phase = 0; phase < 4; phase++) lut[50 + group * 5 + phase] = 1;
  for (int i = 100; i < 105; i++) lut[i] = 0x8F;
  lut[105] = 0x17;  // VGH
  lut[106] = 0x41;  // VSH1
  lut[107] = 0xA8;  // VSH2
  lut[108] = 0x32;  // VSL
  lut[109] = 0x30;  // VCOM
}

}  // namespace grey_parts
