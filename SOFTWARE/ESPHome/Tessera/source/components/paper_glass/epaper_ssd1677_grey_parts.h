#pragma once
// An SSD1677 panel in four greys whose partial refresh keeps and makes greys: the driver class of the epaper_spi
// model seeed-reterminal-sticky-grey-parts (grey_parts.py; docs/PAPER.md, "Four greys"). Built only where a board
// names that model, which sets USE_EPAPER_SSD1677_GREY_PARTS.
//
// ESPHome's own class for this panel (EPaperSSD1677Gray4) prints greys with the waveform in the panel's memory, which
// drives every pixel and flashes the whole panel, and its partial refresh is black and white: what changes in a part
// comes out black or white, never grey (a grey band with a square that came and went kept a white patch, on a unit,
// 2026-11-30). This class keeps both of ESPHome's refreshes and adds a second step to the partial one:
//
// 1. The black-and-white partial refresh, ESPHome's, with one correction. It drives a pixel only where its light or
//    dark half changed, so a light grey that becomes white, or a dark grey that becomes black, would stay as it is.
//    For those pixels the frame the panel compares against is told the other half, and the refresh drives them.
// 2. A pass of greys with a waveform of this driver's own. The panel's two planes of one bit say for each pixel one
//    of four codes, and the waveform drives each code its own way; code 0 is not driven at all. So only the pixels
//    that changed and are to be grey get a short pulse, from the white or black the first step left them at: towards
//    black for the light grey, towards white for the dark one. The rest of the panel is left alone, greys and all.
//
// The pulses' lengths were found on a unit, against the greys of the panel's own waveform (a ladder of patches,
// photographed, 2026-11-30): five frames from white meets the light grey, four from black the dark one. The
// waveform's timing and voltages are those of the open-x4-epaper community SDK's pass of greys for another panel on
// this controller (libs/display/EInkDisplay, MIT). Greys made this way are a little less even than a whole
// refresh's; the next whole refresh makes them the panel's own again.
//
// The class keeps the frame that is on the panel, two bits a pixel, to know what changed.
#include "esphome/core/defines.h"
#ifdef USE_EPAPER_SSD1677_GREY_PARTS
#include "esphome/components/epaper_spi/epaper_spi_ssd1677_gray4.h"

namespace esphome::epaper_spi {

class EPaperSSD1677GreyParts : public EPaperSSD1677Gray4 {
 public:
  EPaperSSD1677GreyParts(const char *name, uint16_t width, uint16_t height, const uint8_t *init_sequence,
                         size_t init_sequence_length)
      : EPaperSSD1677Gray4(name, width, height, init_sequence, init_sequence_length) {}

 protected:
  bool transfer_data() override;
  bool after_refresh() override;
  // Before a partial refresh: the pixels it would leave, told as the other half in the frame it compares against.
  void drive_the_rest_();
  // The pass of greys: both planes of codes, the waveform, and the refresh. False when no pixel asks for it.
  bool start_greys_();

  uint8_t *shown_{};     // the frame on the panel, as the buffer holds one
  bool shown_valid_{};   // it holds a whole frame
  bool corrected_{};     // this partial refresh has its correction
  bool part_{};          // the refresh that runs is a partial one
  uint8_t pass_{0};      // 0: not begun, 1: the panel is busy with the pass
  uint32_t pass_at_{};
};

}  // namespace esphome::epaper_spi
#endif  // USE_EPAPER_SSD1677_GREY_PARTS
