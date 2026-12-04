// Generated from the firmware YAML by ESPHome. No host tile renderer.
#include "fonts.h"
static lv_style_t storage__lv_theme_style_obj_main_default; static lv_style_t *_lv_theme_style_obj_main_default = &storage__lv_theme_style_obj_main_default;
static lv_style_t storage__lv_theme_style_obj_main_pressed; static lv_style_t *_lv_theme_style_obj_main_pressed = &storage__lv_theme_style_obj_main_pressed;
static lv_style_t storage__lv_theme_style_arc_main_default; static lv_style_t *_lv_theme_style_arc_main_default = &storage__lv_theme_style_arc_main_default;
static lv_style_t storage__lv_theme_style_arc_knob_default; static lv_style_t *_lv_theme_style_arc_knob_default = &storage__lv_theme_style_arc_knob_default;
static lv_style_t storage__lv_theme_style_arc_knob_pressed; static lv_style_t *_lv_theme_style_arc_knob_pressed = &storage__lv_theme_style_arc_knob_pressed;
static lv_style_t storage__lv_theme_style_slider_main_default; static lv_style_t *_lv_theme_style_slider_main_default = &storage__lv_theme_style_slider_main_default;
static lv_style_t storage__lv_theme_style_slider_knob_default; static lv_style_t *_lv_theme_style_slider_knob_default = &storage__lv_theme_style_slider_knob_default;
static lv_style_t storage__lv_theme_style_slider_knob_pressed; static lv_style_t *_lv_theme_style_slider_knob_pressed = &storage__lv_theme_style_slider_knob_pressed;
static lv_style_t storage_style_page; static lv_style_t *style_page = &storage_style_page;
static lv_style_t storage_style_tile; static lv_style_t *style_tile = &storage_style_tile;
static lv_style_t storage_style_icon_circle; static lv_style_t *style_icon_circle = &storage_style_icon_circle;
static lv_style_t storage_style_room; static lv_style_t *style_room = &storage_style_room;
static lv_style_t storage_style_time; static lv_style_t *style_time = &storage_style_time;
static lv_style_t storage_style_title; static lv_style_t *style_title = &storage_style_title;
static lv_style_t storage_style_value; static lv_style_t *style_value = &storage_style_value;
static lv_style_t storage_style_value_big; static lv_style_t *style_value_big = &storage_style_value_big;
static lv_style_t storage_paint_page_soft; static lv_style_t *paint_page_soft = &storage_paint_page_soft;
static lv_style_t storage_paint_raised; static lv_style_t *paint_raised = &storage_paint_raised;
static lv_style_t storage_paint_key; static lv_style_t *paint_key = &storage_paint_key;
static lv_style_t storage_paint_key_pressed; static lv_style_t *paint_key_pressed = &storage_paint_key_pressed;
static lv_style_t storage_paint_ink; static lv_style_t *paint_ink = &storage_paint_ink;
static lv_style_t storage_paint_ink_soft; static lv_style_t *paint_ink_soft = &storage_paint_ink_soft;
static lv_style_t storage_paint_scrim; static lv_style_t *paint_scrim = &storage_paint_scrim;
static lv_style_t storage_paint_button_dark; static lv_style_t *paint_button_dark = &storage_paint_button_dark;
static lv_style_t storage_paint_button_dark_pressed; static lv_style_t *paint_button_dark_pressed = &storage_paint_button_dark_pressed;
static lv_obj_t *lbl_room;
static lv_obj_t *lbl_time;
static lv_obj_t *tile_scroll;
static lv_obj_t *page_prev;
static lv_obj_t *lv_label_t_id;
static lv_obj_t *page_number;
static lv_obj_t *page_next;
static lv_obj_t *lv_label_t_id_2;
static void setup_firmware_ui(lv_obj_t *root) {

  lv_style_init(_lv_theme_style_obj_main_default);

  lv_style_init(_lv_theme_style_obj_main_pressed);
  lv_style_set_bg_opa(_lv_theme_style_obj_main_pressed, static_cast<uint8_t>(114.75f));

  lv_style_init(_lv_theme_style_arc_main_default);

  lv_style_init(_lv_theme_style_arc_knob_default);

  lv_style_init(_lv_theme_style_arc_knob_pressed);
  lv_style_set_bg_opa(_lv_theme_style_arc_knob_pressed, static_cast<uint8_t>(165.75f));

  lv_style_init(_lv_theme_style_slider_main_default);

  lv_style_init(_lv_theme_style_slider_knob_default);

  lv_style_init(_lv_theme_style_slider_knob_pressed);
  lv_style_set_bg_opa(_lv_theme_style_slider_knob_pressed, static_cast<uint8_t>(165.75f));

  lv_style_init(style_page);
  lv_style_set_bg_opa(style_page, static_cast<uint8_t>(255.0f));
  lv_style_set_border_width(style_page, 0);
  lv_style_set_radius(style_page, 0);

  lv_style_init(style_tile);
  lv_style_set_bg_opa(style_tile, static_cast<uint8_t>(255.0f));
  lv_style_set_border_opa(style_tile, static_cast<uint8_t>(255.0f));
  lv_style_set_border_width(style_tile, 1);
  lv_style_set_pad_bottom(style_tile, 18);
  lv_style_set_pad_left(style_tile, 18);
  lv_style_set_pad_right(style_tile, 18);
  lv_style_set_pad_top(style_tile, 18);
  lv_style_set_radius(style_tile, 33);
  lv_style_set_shadow_opa(style_tile, static_cast<uint8_t>(102.0f));
  lv_style_set_shadow_width(style_tile, 0);

  lv_style_init(style_icon_circle);
  lv_style_set_bg_opa(style_icon_circle, static_cast<uint8_t>(255.0f));
  lv_style_set_border_width(style_icon_circle, 0);
  lv_style_set_radius(style_icon_circle, 999);

  lv_style_init(style_room);
  lv_style_set_text_font(style_room, headline);
  lv_style_set_text_opa(style_room, static_cast<uint8_t>(255.0f));

  lv_style_init(style_time);
  lv_style_set_text_font(style_time, headline);
  lv_style_set_text_opa(style_time, static_cast<uint8_t>(255.0f));

  lv_style_init(style_title);
  lv_style_set_text_font(style_title, label);
  lv_style_set_text_opa(style_title, static_cast<uint8_t>(255.0f));

  lv_style_init(style_value);
  lv_style_set_text_font(style_value, sublabel);
  lv_style_set_text_opa(style_value, static_cast<uint8_t>(255.0f));

  lv_style_init(style_value_big);
  lv_style_set_text_font(style_value_big, sublabel_big);
  lv_style_set_text_opa(style_value_big, static_cast<uint8_t>(204.0f));

  lv_style_init(paint_page_soft);

  lv_style_init(paint_raised);

  lv_style_init(paint_key);

  lv_style_init(paint_key_pressed);

  lv_style_init(paint_ink);

  lv_style_init(paint_ink_soft);

  lv_style_init(paint_scrim);

  lv_style_init(paint_button_dark);

  lv_style_init(paint_button_dark_pressed);

lv_obj_add_style(root, style_page, LV_PART_MAIN);
  lv_obj_set_style_pad_all(root, 0, LV_PART_MAIN);
  lv_obj_set_scrollable(root, false);
  lv_obj_set_scrollbar_mode(root, LV_SCROLLBAR_MODE_OFF);

   lbl_room = lv_label_create(root);
  lv_obj_add_style(lbl_room, style_room, LV_PART_MAIN);
  lv_obj_set_style_x(lbl_room, 16, LV_PART_MAIN);
  lv_obj_set_style_y(lbl_room, 0, LV_PART_MAIN);
  lv_label_set_text(lbl_room, "");

   lbl_time = lv_label_create(root);
  lv_obj_add_style(lbl_time, style_time, LV_PART_MAIN);
  lv_obj_set_style_align(lbl_time, LV_ALIGN_TOP_RIGHT, LV_PART_MAIN);
  lv_obj_set_style_x(lbl_time, -16, LV_PART_MAIN);
  lv_obj_set_style_y(lbl_time, 0, LV_PART_MAIN);
  lv_label_set_text(lbl_time, "");

   tile_scroll = lv_obj_create(root);
  lv_obj_add_style(tile_scroll, _lv_theme_style_obj_main_pressed, LV_STATE_PRESSED);
  lv_obj_add_style(tile_scroll, _lv_theme_style_obj_main_default, LV_PART_MAIN);
  lv_obj_set_layout(tile_scroll, LV_LAYOUT_GRID);
  lv_obj_set_style_pad_row(tile_scroll, 12, LV_STATE_DEFAULT);
  lv_obj_set_style_pad_column(tile_scroll, 12, LV_STATE_DEFAULT);
  static const lv_coord_t tile_scroll_row_dsc[] = {LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST};
  lv_obj_set_style_grid_row_dsc_array(tile_scroll, tile_scroll_row_dsc, LV_STATE_DEFAULT);
  static const lv_coord_t tile_scroll_column_dsc[] = {LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST};
  lv_obj_set_style_grid_column_dsc_array(tile_scroll, tile_scroll_column_dsc, LV_STATE_DEFAULT);
  lv_obj_set_style_bg_opa(tile_scroll, static_cast<uint8_t>(0.0f), LV_PART_MAIN);
  lv_obj_set_style_border_width(tile_scroll, 0, LV_PART_MAIN);
  lv_obj_set_style_height(tile_scroll, 1, LV_PART_MAIN);
  lv_obj_set_style_pad_bottom(tile_scroll, 0, LV_PART_MAIN);
  lv_obj_set_style_pad_left(tile_scroll, 16, LV_PART_MAIN);
  lv_obj_set_style_pad_right(tile_scroll, 16, LV_PART_MAIN);
  lv_obj_set_style_pad_top(tile_scroll, 0, LV_PART_MAIN);
  lv_obj_set_style_width(tile_scroll, 1, LV_PART_MAIN);
  lv_obj_set_style_x(tile_scroll, 0, LV_PART_MAIN);
  lv_obj_set_style_y(tile_scroll, 72, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(tile_scroll, static_cast<uint8_t>(0.0f), LV_STATE_PRESSED);
  lv_obj_set_scrollable(tile_scroll, false);
  lv_obj_set_scrollbar_mode(tile_scroll, LV_SCROLLBAR_MODE_OFF);

   page_prev = lv_obj_create(root);
  lv_obj_add_style(page_prev, _lv_theme_style_obj_main_pressed, LV_STATE_PRESSED);
  lv_obj_add_style(page_prev, _lv_theme_style_obj_main_default, LV_PART_MAIN);
  lv_obj_set_style_align(page_prev, LV_ALIGN_BOTTOM_LEFT, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(page_prev, static_cast<uint8_t>(0.0f), LV_PART_MAIN);
  lv_obj_set_style_border_width(page_prev, 0, LV_PART_MAIN);
  lv_obj_set_style_height(page_prev, 70, LV_PART_MAIN);
  lv_obj_set_style_pad_all(page_prev, 0, LV_PART_MAIN);
  lv_obj_set_style_radius(page_prev, 0, LV_PART_MAIN);
  lv_obj_set_style_width(page_prev, lv_pct(50), LV_PART_MAIN);
  lv_obj_set_style_x(page_prev, 0, LV_PART_MAIN);
  lv_obj_set_style_y(page_prev, 0, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(page_prev, static_cast<uint8_t>(0.0f), LV_STATE_PRESSED);
  lv_obj_set_scrollable(page_prev, false);

   lv_label_t_id = lv_label_create(page_prev);
  lv_obj_add_style(lv_label_t_id, paint_ink, LV_PART_MAIN);
  lv_obj_set_style_align(lv_label_t_id, LV_ALIGN_LEFT_MID, LV_PART_MAIN);
  lv_obj_set_style_text_font(lv_label_t_id, materialdesign_icons_mini, LV_PART_MAIN);
  lv_obj_set_style_x(lv_label_t_id, 16, LV_PART_MAIN);
  lv_obj_set_clickable(lv_label_t_id, false);
  lv_label_set_text(lv_label_t_id, "\363\260\205\201");

   page_number = lv_obj_create(root);
  lv_obj_add_style(page_number, _lv_theme_style_obj_main_pressed, LV_STATE_PRESSED);
  lv_obj_add_style(page_number, _lv_theme_style_obj_main_default, LV_PART_MAIN);
  lv_obj_set_style_align(page_number, LV_ALIGN_BOTTOM_MID, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(page_number, static_cast<uint8_t>(0.0f), LV_PART_MAIN);
  lv_obj_set_style_border_width(page_number, 0, LV_PART_MAIN);
  lv_obj_set_style_height(page_number, 70, LV_PART_MAIN);
  lv_obj_set_style_pad_all(page_number, 0, LV_PART_MAIN);
  lv_obj_set_style_width(page_number, 240, LV_PART_MAIN);
  lv_obj_set_style_y(page_number, 0, LV_PART_MAIN);
  lv_obj_set_clickable(page_number, false);
  lv_obj_set_scrollable(page_number, false);

   page_next = lv_obj_create(root);
  lv_obj_add_style(page_next, _lv_theme_style_obj_main_pressed, LV_STATE_PRESSED);
  lv_obj_add_style(page_next, _lv_theme_style_obj_main_default, LV_PART_MAIN);
  lv_obj_set_style_align(page_next, LV_ALIGN_BOTTOM_RIGHT, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(page_next, static_cast<uint8_t>(0.0f), LV_PART_MAIN);
  lv_obj_set_style_border_width(page_next, 0, LV_PART_MAIN);
  lv_obj_set_style_height(page_next, 70, LV_PART_MAIN);
  lv_obj_set_style_pad_all(page_next, 0, LV_PART_MAIN);
  lv_obj_set_style_radius(page_next, 0, LV_PART_MAIN);
  lv_obj_set_style_width(page_next, lv_pct(50), LV_PART_MAIN);
  lv_obj_set_style_x(page_next, 0, LV_PART_MAIN);
  lv_obj_set_style_y(page_next, 0, LV_PART_MAIN);
  lv_obj_set_style_bg_opa(page_next, static_cast<uint8_t>(0.0f), LV_STATE_PRESSED);
  lv_obj_set_scrollable(page_next, false);

   lv_label_t_id_2 = lv_label_create(page_next);
  lv_obj_add_style(lv_label_t_id_2, paint_ink, LV_PART_MAIN);
  lv_obj_set_style_align(lv_label_t_id_2, LV_ALIGN_RIGHT_MID, LV_PART_MAIN);
  lv_obj_set_style_text_font(lv_label_t_id_2, materialdesign_icons_mini, LV_PART_MAIN);
  lv_obj_set_style_x(lv_label_t_id_2, -16, LV_PART_MAIN);
  lv_obj_set_clickable(lv_label_t_id_2, false);
  lv_label_set_text(lv_label_t_id_2, "\363\260\205\202");
}
static void setup_firmware_cells() {
runtime_tiles::card_look = {style_tile, style_icon_circle, style_title, style_value};
runtime_tiles::make_cells(materialdesign_icons, 81);
}
static void bind_firmware_ui() {
theme::paints = []() {
            using theme::Paint;
            for (auto *style : {style_room, style_time, style_title, style_value_big, paint_ink}) theme::fill(style, Paint::ink);
            theme::fill(style_page, Paint::page);
            theme::fill(style_tile, Paint::card);
            theme::fill(style_icon_circle, Paint::accent_tint);
            theme::fill(style_value, Paint::muted);
            theme::fill(paint_page_soft, Paint::page_soft);
            theme::fill(paint_raised, Paint::raised);
            theme::fill(paint_key, Paint::key);
            theme::fill(paint_key_pressed, Paint::key_pressed);
            theme::fill(paint_ink_soft, Paint::ink_soft);
            theme::fill(paint_scrim, Paint::scrim);
            theme::fill(paint_button_dark, Paint::button_dark);
            theme::fill(paint_button_dark_pressed, Paint::button_dark_pressed);};
theme::paints();
runtime_tiles::watch_font = headline;
runtime_tiles::watch_value_font = watch_value;
runtime_tiles::watch_icon_font = watch_icon;
runtime_tiles::clock_font = clock_digits;
runtime_tiles::bedside_font = bedside_digits;
runtime_tiles::display_font = display_digits;
runtime_tiles::brand_font = brand_wordmark;
runtime_tiles::brand_mark = tessera_mark;
runtime_tiles::mini_icon_font = materialdesign_icons_mini;
detail_bar::icon_font = materialdesign_icons_mini;
detail_bar::title_font = headline;
runtime_tiles::big_icon_font = materialdesign_icons_big;
runtime_tiles::control_font = sublabel_big;
runtime_tiles::small_font = sublabel;
runtime_tiles::label_font = label;
runtime_tiles::wide_name_font = label;
runtime_tiles::header_text_font = sublabel_big;
runtime_tiles::header_icon_font = materialdesign_icons_mini;
runtime_tiles::header_home_mark = tessera_mark_bar;
runtime_tiles::header_back_font = materialdesign_icons_back;
runtime_tiles::header_status_font = materialdesign_icons_status;
runtime_tiles::setpoint_font = setpoint_digits;
effects_page::title_font = headline;
effects_page::row_font = sublabel;
effects_page::roller_font = sublabel_big;
effects_page::icon_font = materialdesign_icons_mini;
settings_screen::title_font = headline;
settings_screen::row_font = sublabel_big;
settings_screen::icon_font = materialdesign_icons_mini;
screen_input::touch_guard.configure(0, 20);
screen_input::edge_swipe.configure(48, 60);
screen_input::edge_snap_band = 100;
settings_screen::hold_limit = 48;
settings_screen::tap_limit = 0;
settings_screen::attach_hold(lv_screen_active(), 48, 0,
            overlay_card::screen_width() - 48 * 2, 72);
lv_obj_remove_flag(lv_screen_active(), LV_OBJ_FLAG_CLICKABLE);
lv_obj_remove_flag(tile_scroll, LV_OBJ_FLAG_CLICKABLE);
runtime_tiles::grid_bind(tile_scroll, 16, 70);
}
