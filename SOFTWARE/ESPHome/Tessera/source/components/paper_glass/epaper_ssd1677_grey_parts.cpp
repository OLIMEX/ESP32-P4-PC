// An SSD1677 in four greys whose partial refresh keeps and makes greys (epaper_ssd1677_grey_parts.h).
#include "esphome/core/defines.h"
#ifdef USE_EPAPER_SSD1677_GREY_PARTS
#include "epaper_ssd1677_grey_parts.h"

#include <cstring>

#include "esphome/core/application.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"
#include "grey_parts.h"

namespace esphome::epaper_spi {

static const char *const TAG = "epaper_spi.grey_parts";
// A pass that never ends is a stuck busy pin: the frame is taken as shown and the driver goes on.
static constexpr uint32_t PASS_MOST_MS = 8000;

bool HOT EPaperSSD1677GreyParts::transfer_data() {
  this->part_ = this->is_partial_push_();
  if (this->part_ && !this->corrected_) {
    this->corrected_ = true;
    if (this->shown_valid_) this->drive_the_rest_();
  }
  return EPaperSSD1677Gray4::transfer_data();
}

void EPaperSSD1677GreyParts::drive_the_rest_() {
  const size_t row = this->plane_row_length_();
  size_t told = 0;
  for (size_t y = 0; y < this->height_; y++) {
    const size_t at = y * this->row_width_;
    for (size_t i = 0; i < row; i++) {
      const uint8_t n0 = this->buffer_[at + 2 * i], n1 = this->buffer_[at + 2 * i + 1];
      const uint8_t o0 = this->shown_[at + 2 * i], o1 = this->shown_[at + 2 * i + 1];
      if (n0 == o0 && n1 == o1) continue;
      const uint8_t other = grey_parts::other_half(static_cast<uint16_t>(o0 << 8 | o1), static_cast<uint16_t>(n0 << 8 | n1));
      if (other == 0) continue;
      // The compared frame holds 1 for a light pixel: the pixels named get the other half.
      size_t length;
      uint8_t *sent = this->sent_.get_span(y * row + i, length);
      *sent ^= other;
      told++;
    }
  }
  ESP_LOGV(TAG, "%u bytes of the compared frame told the other half", (unsigned) told);
}

bool EPaperSSD1677GreyParts::start_greys_() {
  const size_t row = this->plane_row_length_();
  // Whether any pixel is to be made grey: most parts are black and white, and need no pass.
  bool any = false;
  for (size_t y = 0; y < this->height_ && !any; y++) {
    const size_t at = y * this->row_width_;
    for (size_t i = 0; i < this->row_width_; i += 2) {
      const uint16_t now = static_cast<uint16_t>(this->buffer_[at + i] << 8 | this->buffer_[at + i + 1]);
      const uint16_t was = static_cast<uint16_t>(this->shown_[at + i] << 8 | this->shown_[at + i + 1]);
      if (now != was && (grey_parts::codes(was, now, false) | grey_parts::codes(was, now, true)) != 0) {
        any = true;
        break;
      }
    }
  }
  if (!any) return false;

  SmallBufferWithHeapFallback<128> bytes(row);
  uint8_t *out = bytes.get();
  this->set_full_bounds_();
  for (int plane = 0; plane < 2; plane++) {
    this->set_window();
    this->command(plane == 0 ? 0x24 : 0x26);
    this->start_data_();
    for (size_t y = 0; y < this->height_; y++) {
      const size_t at = y * this->row_width_;
      for (size_t i = 0; i < row; i++) {
        const uint16_t now = static_cast<uint16_t>(this->buffer_[at + 2 * i] << 8 | this->buffer_[at + 2 * i + 1]);
        const uint16_t was = static_cast<uint16_t>(this->shown_[at + 2 * i] << 8 | this->shown_[at + 2 * i + 1]);
        out[i] = now == was ? 0 : grey_parts::codes(was, now, plane == 1);
      }
      this->write_array(out, row);
      if ((y & 63) == 63) App.feed_wdt();
    }
    this->disable();
  }
  this->reset_bounds_();
  uint8_t lut[grey_parts::WAVEFORM_BYTES];
  grey_parts::waveform(lut);
  // The border is left alone: it follows a waveform too, and this one's codes are not meant for it.
  this->cmd_data(0x3C, {0xC0});
  this->cmd_data(0x32, lut, 105);
  this->cmd_data(0x03, {lut[105]});
  this->cmd_data(0x04, {lut[106], lut[107], lut[108]});
  this->cmd_data(0x2C, {lut[109]});
  this->cmd_data(0x22, {0xCF});  // clock and analog on, display with the waveform in the register, off again
  this->command(0x20);
  return true;
}

bool EPaperSSD1677GreyParts::after_refresh() {
  if (this->shown_ == nullptr) {
    RAMAllocator<uint8_t> allocator;
    this->shown_ = allocator.allocate(this->buffer_length_);
    if (this->shown_ == nullptr) return true;  // no memory: ESPHome's refreshes alone, as its own class
  }
  if (this->pass_ == 0) {
    if (this->part_ && this->shown_valid_ && this->start_greys_()) {
      this->pass_ = 1;
      this->pass_at_ = millis();
      return false;
    }
  } else {
    const uint32_t ran = millis() - this->pass_at_;
    // The busy pin rises a moment after the command.
    if (ran < 30) return false;
    if (!this->is_idle_() && ran < PASS_MOST_MS) return false;
    ESP_LOGI(TAG, "Greys laid over the part in %u ms", (unsigned) ran);
  }
  for (size_t at = 0; at < this->buffer_length_;) {
    size_t length;
    const uint8_t *span = this->buffer_.get_span(at, length);
    if (length == 0) break;
    if (length > this->buffer_length_ - at) length = this->buffer_length_ - at;
    memcpy(this->shown_ + at, span, length);
    at += length;
  }
  this->shown_valid_ = true;
  this->pass_ = 0;
  this->corrected_ = false;
  return true;
}

}  // namespace esphome::epaper_spi
#endif  // USE_EPAPER_SSD1677_GREY_PARTS
