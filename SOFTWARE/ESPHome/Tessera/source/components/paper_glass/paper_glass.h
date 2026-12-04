#pragma once
// The paper glass (docs/PAPER.md): a panel of e-paper as the display LVGL draws on. It stands between LVGL and
// ESPHome's own e-paper driver (epaper_spi) and does two things, each a plain file with a test of its own:
//
// - Every pixel LVGL flushes becomes an ink of the panel before the driver sees it (paper_ink.h), so what is between
//   two inks prints as a raster instead of being cut to one of them.
// - LVGL's drawing does not start a refresh by itself. The printer (paper_print.h) is told what was drawn and when a
//   finger was there, and says when the panel refreshes and whether it refreshes a part or all of itself.
//
// To LVGL this is an ordinary display that is busy while its panel refreshes: ESPHome's `update_when_display_idle`
// holds LVGL's drawing for exactly that long and calls update() after every round of drawing. To the driver this is
// the only one that draws on it and the only one that updates it. The driver stays ESPHome's own, untouched: its
// models, its partial refresh, its busy pin.
//
// A panel that can print greys prints black and white or four greys as its setting Greys says (paper.h, greys): the
// inks of the moment are paper::inks(), read at every flush and every print. Such a panel is one driver that does both
// (the reTerminal Sticky's: a whole update in four greys, a partial one in black and white with the greys laid over
// what changed), or two drivers on the same
// pins, one for each (the reTerminal E1001's: ESPHome's own in black and white with its partial refresh, and the
// model of four greys, `grey_panel`). With two, the glass draws on the one whose inks it prints and updates only
// that one, and the first print on the other is a whole one, so each driver starts from a panel it reset itself.
//
// Nothing here knows a board, a card or Home Assistant. The firmware reaches the printer through paper.h.
//
// The display is built where the platform is used (USE_PAPER_GLASS, display.py). A program that is on paper without a
// panel (the key paper_glass, __init__.py: the host render) has paper.h and its rules, and nothing of this file.
#include "esphome/core/defines.h"
#ifdef USE_PAPER_GLASS
#include "esphome/components/display/display.h"
#include "esphome/components/epaper_spi/epaper_spi.h"
#include "esphome/core/component.h"
#include "paper.h"

namespace esphome::paper_glass {

class PaperGlass : public display::Display {
 public:
  void set_panel(epaper_spi::EPaperBase *panel) { this->panel_ = panel; }
  void set_inks(uint8_t inks) { this->inks_ = inks; }
  // The inks with Greys on (0: the panel has none to offer), and the driver that prints them where it is another.
  void set_greys(uint8_t greys) { this->greys_ = greys; }
  void set_grey_panel(epaper_spi::EPaperBase *panel) { this->grey_panel_ = panel; }
  // The driver keeps and makes greys in a partial refresh: with Greys on the glass prints by the rules of a panel
  // with a partial refresh, not on the minute.
  void set_grey_parts(bool grey_parts) { this->grey_parts_ = grey_parts; }
  void set_partial(bool partial) { this->partial_ = partial; }
  void set_minutely(bool minutely) { this->minutely_ = minutely; }

  void setup() override;
  void loop() override;
  void dump_config() override;
  // After the panel, which is set up with the processor's own parts.
  float get_setup_priority() const override { return setup_priority::PROCESSOR - 1.0f; }
  // LVGL finished a round of drawing: the printer hears how much of the glass it changed.
  void update() override;

  // ---- the display LVGL draws on ----
  void draw_pixel_at(int x, int y, Color color) override;
  void fill(Color color) override;
  display::DisplayType get_display_type() override { return this->panel_->get_display_type(); }
  // The panel is never turned: LVGL turns what it draws and what a finger touches (display.py).
  int get_width() override { return this->panel_->get_native_width(); }
  int get_height() override { return this->panel_->get_native_height(); }

 protected:
  void draw_pixels_internal(int x_start, int y_start, int w, int h, const uint8_t *ptr, display::ColorBitness bitness,
                            bool big_endian, int x_offset, int y_offset, int x_pad) override;
  int get_width_internal() override { return this->panel_->get_native_width(); }
  int get_height_internal() override { return this->panel_->get_native_height(); }
  void print_(bool whole);
  // The driver of the inks the glass prints now.
  epaper_spi::EPaperBase *now_() const {
    return this->grey_panel_ != nullptr && paper::greys_on() ? this->grey_panel_ : this->panel_;
  }

  epaper_spi::EPaperBase *panel_{};
  epaper_spi::EPaperBase *grey_panel_{};  // the driver of the greys, where it is not panel_ itself
  epaper_spi::EPaperBase *printed_on_{};  // the driver of the last print
  uint8_t *band_{};          // a few rows of ink, between LVGL's pixels and the driver
  size_t band_pixels_{};     // how many pixels the band holds
  uint32_t drawn_pixels_{};  // pixels flushed since the last update()
  int32_t drawn_x0_{INT32_MAX}, drawn_y0_{INT32_MAX}, drawn_x1_{-1}, drawn_y1_{-1};  // and the box they lie in
  uint32_t ink_us_{}, driver_us_{};  // what they took: as ink, and into the driver's buffer
  uint8_t inks_{2};
  uint8_t greys_{0};
  bool partial_{true};
  bool grey_parts_{};
  bool minutely_{};  // what comes by itself prints at the turn of the minute (paper_print.h)
  bool printing_{};
};

}  // namespace esphome::paper_glass
#endif  // USE_PAPER_GLASS
