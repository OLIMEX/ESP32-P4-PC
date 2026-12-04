#pragma once

// Stable boundary between the shared LVGL renderer and its hardware host.
// Keep rendering and navigation outside this header; this is only the data and
// operations needed by a display/input adapter.
#define ESP_SCREEN_RENDERER_ABI 3

#ifdef __cplusplus
extern "C" {
#endif

// Browser adapter exports. These wrap the existing firmware renderer; the board
// target continues to use ESPHome's generated display/input setup.
// The inks of a glass of e-paper (2 or 4; 0 for a glass that is lit), before preview_init: the preview then prints
// every frame in them (docs/PAPER.md, "In the editor's Preview").
int preview_inks(int inks);
int preview_init(int width, int height, int dpi, int columns, int rows);
const char *preview_receive(const char *protocol_json);
// Outgoing ESPHome requests and their normal action responses; neither renders UI.
const char *preview_next_action(void);
void preview_action_response(unsigned call_id, int success, const char *error);
void preview_time(unsigned milliseconds, unsigned unix_seconds, int offset_seconds);
void preview_touch(int x, int y, int pressed);
void preview_cancel(void);
void preview_render(void);
const unsigned *preview_frame(void);
int preview_page(void);
const char *preview_diagnostics(void);
// Optional browser settings transport: the firmware's own Settings page, with values from HA.
void preview_settings(const char *json);
void preview_extras(const char *json);
void preview_settings_controls(int on);
const char *preview_next_setting(void);

#ifdef __cplusplus
}
#endif
