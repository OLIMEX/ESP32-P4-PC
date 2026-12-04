#pragma once

#include <cstddef>
#include <cstdint>
#include <esp_heap_caps.h>
#include <esp_lcd_panel_ops.h>

extern "C" esp_err_t __real_esp_lcd_panel_draw_bitmap(esp_lcd_panel_handle_t panel, int x_start, int y_start,
                                                      int x_end, int y_end, const void *color_data);

extern "C" esp_err_t __wrap_esp_lcd_panel_draw_bitmap(esp_lcd_panel_handle_t panel, int x_start, int y_start,
                                                      int x_end, int y_end, const void *color_data) {
  if (color_data == nullptr || x_end <= x_start || y_end <= y_start) return ESP_ERR_INVALID_ARG;
  const size_t bytes = static_cast<size_t>(x_end - x_start) * (y_end - y_start) * 3;
  // This bench profile has one RGB888 panel. ESPHome waits for the transfer
  // callback before drawing the next rectangle, so the staging buffer is reusable.
  static uint8_t *staging = nullptr;
  static size_t capacity = 0;
  if (bytes > capacity) {
    auto *next = static_cast<uint8_t *>(heap_caps_aligned_alloc(64, (bytes + 63) & ~size_t{63},
                                                              MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    // Let ESPHome finish its draw transaction even if staging allocation fails.
    if (next == nullptr) return __real_esp_lcd_panel_draw_bitmap(panel, x_start, y_start, x_end, y_end, color_data);
    heap_caps_free(staging);
    staging = next;
    capacity = (bytes + 63) & ~size_t{63};
  }
  const auto *source = static_cast<const uint8_t *>(color_data);
  // The LCD photo maps (R,G,B) to (B,R,G). Compensate at the RGB888 transfer
  // boundary so Tessera and the editor continue using the same palette.
  for (size_t i = 0; i < bytes; i += 3) {
    staging[i] = source[i + 2];
    staging[i + 1] = source[i];
    staging[i + 2] = source[i + 1];
  }
  return __real_esp_lcd_panel_draw_bitmap(panel, x_start, y_start, x_end, y_end, staging);
}
