#pragma once
// The reTerminal E1001's panel (a UC8179, the Waveshare 7.5-inch V2's) in four greys: the driver class of the epaper_spi
// model seeed-reterminal-e1001-gray4 (gray4.py; docs/PAPER.md, "Four greys"). Built only where a board names that
// model, which sets USE_EPAPER_UC8179_GRAY4.
//
// The buffer holds two bits a pixel, 0 for black to 3 for white, as ESPHome's own driver of four greys on the SSD1677
// does (color_to_gray4: the same four bands the paper glass's ink step writes the middles of). A refresh sends it as two
// planes of one bit, the grey's two bits inverted, as the E1001 driver of muse-gadget-sdk (Apache-2.0) found on a unit
// with the same tables ("plane code 00 shows white and 11 shows black"), where Seeed_GFX sends them as they are:
//
//   grey        DTM1 (0x10)  DTM2 (0x13)
//   0 black         1            1
//   1 dark          0            1
//   2 light         1            0
//   3 white         0            0
//
// with a waveform of greys the driver loads into the panel's registers (Seeed's tables, epaper_uc8179_gray4.cpp), not
// the panel's own: only some batches carry one in their memory, and told the temperature that picks it (0x5F) a panel
// without it printed the greys as a mess. That waveform has no partial form, so every refresh is a whole one: the
// model takes full_update_every 1 only.
#include "esphome/core/defines.h"
#ifdef USE_EPAPER_UC8179_GRAY4
#include "esphome/components/epaper_spi/epaper_spi_ultrachip.h"

namespace esphome::epaper_spi {

class EPaperUC8179Gray4 : public EPaperUltraChip {
 public:
  EPaperUC8179Gray4(const char *name, uint16_t width, uint16_t height, const uint8_t *init_sequence,
                    size_t init_sequence_length)
      : EPaperUltraChip(name, width, height, init_sequence, init_sequence_length, DISPLAY_TYPE_GRAYSCALE, 2) {}

  void fill(Color color) override;
  void draw_pixel_at(int x, int y, Color color) override;

 protected:
  bool initialise(bool partial) override;
  bool transfer_data() override;
  void refresh_screen(bool partial) override;
  void power_on() override {}  // sent at the end of initialise(): the waveform registers and the data must follow it
  void power_off() override;
  // One plane's byte for 8 pixels: from two bytes of the buffer, the high bit of each grey or its low one.
  static uint8_t plane_byte(uint8_t first, uint8_t second, bool high_plane);
};

}  // namespace esphome::epaper_spi
#endif  // USE_EPAPER_UC8179_GRAY4
