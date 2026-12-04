// The reTerminal E1001's panel in four greys (epaper_uc8179_gray4.h).
#include "esphome/core/defines.h"
#ifdef USE_EPAPER_UC8179_GRAY4
#include "epaper_uc8179_gray4.h"

#include <algorithm>

#include "esphome/components/epaper_spi/colorconv.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

namespace esphome::epaper_spi {

static const char *const TAG = "epaper_spi.uc8179_gray4";

static constexpr uint8_t CMD_PANEL_SETTING = 0x00;
static constexpr uint8_t CMD_LUT_OPTION = 0x52;
static constexpr uint8_t CMD_RESOLUTION = 0x61;
static constexpr uint8_t CMD_POWER_SAVING = 0xE3;

// The waveform of four greys the driver loads, five tables of 42 bytes (VCOM, white to white, black to white, white to
// black, black to black): Seeed_GFX's LUT_*_GRAY (TFT_Drivers/UC8179_Defines.h; the same in Seeed_GFX2's
// Driver_UC8179.cpp, MIT, Copyright (c) 2026 Seeed Studio), which Seeed's library loads into an
// E1001 whose panel has no waveform of greys in its memory. Not every batch has one, and a panel told the temperature
// that picks it (0x5F, Waveshare's EPD_7IN5_V2_Init_4Gray) without it printed the greys as a mess (a unit, 2026-11-28).
static constexpr uint8_t LUT_VCOM[42] = {
    0x00, 0x00, 0x06, 0x08, 0x07, 0x01, 0x00, 0x06, 0x0A, 0x0B, 0x0A, 0x01, 0x00, 0x03, 0x03, 0x00, 0x00, 0x03,
    0x00, 0x05, 0x09, 0x06, 0x06, 0x01, 0x00, 0x02, 0x02, 0x0A, 0x0A, 0x01, 0x00, 0x0A, 0x11, 0x06, 0x07, 0x01,
    0x00, 0x02, 0x01, 0x02, 0x01, 0x01};
static constexpr uint8_t LUT_WW[42] = {
    0x15, 0x00, 0x06, 0x08, 0x07, 0x01, 0x54, 0x06, 0x0A, 0x0B, 0x0A, 0x01, 0x90, 0x03, 0x03, 0x00, 0x00, 0x03,
    0x2A, 0x05, 0x09, 0x06, 0x06, 0x01, 0xAA, 0x02, 0x02, 0x0A, 0x0A, 0x01, 0x00, 0x0A, 0x11, 0x06, 0x07, 0x01,
    0x28, 0x02, 0x01, 0x02, 0x01, 0x01};
static constexpr uint8_t LUT_KW[42] = {
    0x2A, 0x00, 0x06, 0x08, 0x07, 0x01, 0x59, 0x06, 0x0A, 0x0B, 0x0A, 0x01, 0x90, 0x03, 0x03, 0x00, 0x00, 0x03,
    0x5A, 0x05, 0x09, 0x06, 0x06, 0x01, 0xA8, 0x02, 0x02, 0x0A, 0x0A, 0x01, 0x45, 0x0A, 0x11, 0x06, 0x07, 0x01,
    0xA8, 0x02, 0x01, 0x02, 0x01, 0x01};
static constexpr uint8_t LUT_WK[42] = {
    0x16, 0x00, 0x06, 0x08, 0x07, 0x01, 0xA0, 0x06, 0x0A, 0x0B, 0x0A, 0x01, 0x90, 0x03, 0x03, 0x00, 0x00, 0x03,
    0x99, 0x05, 0x09, 0x06, 0x06, 0x01, 0xA0, 0x02, 0x02, 0x0A, 0x0A, 0x01, 0x40, 0x0A, 0x11, 0x06, 0x07, 0x01,
    0x20, 0x02, 0x01, 0x02, 0x01, 0x01};
static constexpr uint8_t LUT_KK[42] = {
    0x26, 0x00, 0x06, 0x08, 0x07, 0x01, 0x6A, 0x06, 0x0A, 0x0B, 0x0A, 0x01, 0x90, 0x03, 0x03, 0x00, 0x00, 0x03,
    0x65, 0x05, 0x09, 0x06, 0x06, 0x01, 0x50, 0x02, 0x02, 0x0A, 0x0A, 0x01, 0x10, 0x0A, 0x11, 0x06, 0x07, 0x01,
    0x10, 0x02, 0x01, 0x02, 0x01, 0x01};

uint8_t EPaperUC8179Gray4::plane_byte(uint8_t first, uint8_t second, bool high_plane) {
  uint8_t out = 0;
  for (const uint8_t source : {first, second}) {
    for (int shift = 6; shift >= 0; shift -= 2) {
      const uint8_t grey = (source >> shift) & 0x03;
      // The grey's two bits inverted, 11 for black and 00 for white: DTM1 the low bit, DTM2 the high one. Seeed_GFX
      // sends them as they are; on an E1001 that printed white for 00 (muse-gadget-sdk's driver for the E1001 with
      // these tables, epaper_status.c, "E1001 hardware test: plane code 00 shows white and 11 shows black").
      const bool bit = high_plane ? (grey & 2) == 0 : (grey & 1) == 0;
      out = static_cast<uint8_t>((out << 1) | (bit ? 1 : 0));
    }
  }
  return out;
}

void EPaperUC8179Gray4::fill(Color color) {
  if (this->get_clipping().is_set()) {
    EPaperBase::fill(color);
    return;
  }
  const uint8_t grey = color_to_gray4(color);
  this->buffer_.fill(static_cast<uint8_t>(grey | (grey << 2) | (grey << 4) | (grey << 6)));
  this->mark_all_drawn_();
}

void HOT EPaperUC8179Gray4::draw_pixel_at(int x, int y, Color color) {
  if (!this->rotate_coordinates_(x, y))
    return;
  const uint8_t grey = color_to_gray4(color);
  const size_t at = static_cast<size_t>(y) * this->row_width_ + x / 4;
  const uint8_t shift = static_cast<uint8_t>(6 - 2 * (x % 4));  // the first pixel in the high bits
  const uint8_t before = this->buffer_[at];
  this->buffer_[at] = static_cast<uint8_t>((before & ~(0x03 << shift)) | (grey << shift));
}

bool EPaperUC8179Gray4::initialise(bool partial) {
  EPaperBase::initialise(partial);  // the model's init sequence
  this->command(CMD_POWER_ON);
  // The busy line asserts a moment after power-on; the state machine waits for it before TRANSFER_DATA.
  this->next_delay_ = 100;
  return true;
}

bool HOT EPaperUC8179Gray4::transfer_data() {
  const uint32_t start_time = millis();
  // A plane is one bit a pixel: half the buffer's two. The low bits go first (DTM1), then the high ones (DTM2).
  const size_t plane_length = this->buffer_length_ / 2;
  const size_t total = 2 * plane_length;
  if (this->current_data_index_ == 0) {
    ESP_LOGV(TAG, "Four greys");
    // After the power-on, as Seeed_GFX's EPD_INIT_GRAY does for a panel without the waveform in its memory: the
    // waveform from the registers, the data's polarity, the resolution, and the waveform itself.
    this->cmd_data(CMD_PANEL_SETTING, {0x3F});
    this->cmd_data(CMD_POWER_SAVING, {0x88});
    this->cmd_data(CMD_CDI, {0x10, 0x07});
    this->cmd_data(CMD_LUT_OPTION, {0x00});
    this->cmd_data(CMD_RESOLUTION, {static_cast<uint8_t>(this->width_ >> 8), static_cast<uint8_t>(this->width_ & 0xFF),
                                    static_cast<uint8_t>(this->height_ >> 8), static_cast<uint8_t>(this->height_ & 0xFF)});
    this->cmd_data(0x20, LUT_VCOM, sizeof LUT_VCOM);
    this->cmd_data(0x21, LUT_WW, sizeof LUT_WW);
    this->cmd_data(0x22, LUT_KW, sizeof LUT_KW);
    this->cmd_data(0x23, LUT_WK, sizeof LUT_WK);
    this->cmd_data(0x24, LUT_KK, sizeof LUT_KK);
  }
  uint8_t bytes[MAX_TRANSFER_SIZE];
  while (this->current_data_index_ < total) {
    const bool high_plane = this->current_data_index_ >= plane_length;
    const size_t in_plane = this->current_data_index_ - (high_plane ? plane_length : 0);
    if (in_plane == 0) {
      this->command(high_plane ? CMD_DTM2 : CMD_DTM1);
    }
    this->start_data_();
    const size_t count = std::min(MAX_TRANSFER_SIZE, plane_length - in_plane);
    for (size_t i = 0; i != count; i++) {
      const size_t source = 2 * (in_plane + i);
      bytes[i] = plane_byte(this->buffer_[source], this->buffer_[source + 1], high_plane);
    }
    this->write_array(bytes, count);
    this->disable();
    this->current_data_index_ += count;
    if (this->current_data_index_ < total && millis() - start_time > MAX_TRANSFER_TIME)
      return false;  // the main loop runs, and the transfer goes on where it stopped
  }
  this->current_data_index_ = 0;
  return true;
}

void EPaperUC8179Gray4::refresh_screen(bool /*partial*/) {
  ESP_LOGV(TAG, "Refresh in four greys");
  this->command(CMD_REFRESH);
  // The busy line asserts a moment after the refresh command; a poll before it would read the panel as idle.
  this->next_delay_ = 100;
}

void EPaperUC8179Gray4::power_off() { this->command(CMD_POWER_OFF); }

}  // namespace esphome::epaper_spi
#endif  // USE_EPAPER_UC8179_GRAY4
