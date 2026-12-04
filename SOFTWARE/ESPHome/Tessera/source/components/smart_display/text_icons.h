#pragma once
// An icon that stands in a text (docs/ICONS.md, "An icon in a text"). The text fonts carry letters and no pictures, so
// an emoji in an event's title or a tile's name was a box. ESP Screens now sends the Material Design icon that stands
// for a known emoji as that icon's own character (U+F0000 and up, screen_manager/app/drawn_text.py), and LVGL finds
// its glyph through the text font's `fallback`: the icon font this file hangs behind each text font once, at boot.
//
// What it knows: which icon font fits a text font, by the height of a line alone. What it does not know: which emoji
// is which icon (the app's table), which icons a screen carries (the app's, per screen), and nothing of a board: every
// board gets the same rule from the boot lambda of packages/core.yaml.
//
// No font and no glyph is added for it: the icon fonts are the ones every card already draws its icons with.
// `bound` is the word `text_icons` in the screen's Screen features (settings_screen::features), which tells the app
// that this firmware draws such a character; an older firmware never says it and gets the text without.
//
// It is free of LVGL (a font is any record with a `line_height` and a `fallback`), so tests/test_text_icons.cpp
// covers it on a PC.
#include <cstddef>
#include <cstdint>
#include <initializer_list>

namespace text_icons {

// Whether the text fonts have their icon font behind them, which is what the screen says as `text_icons`.
inline bool bound = false;

// The icon font for a text font whose line is `line` high: the tallest that is not taller than the line, so an icon
// never reaches out of its line, and the smallest where every one is taller. `Font` has a `line_height`.
template <typename Font> const Font *pick(int32_t line, std::initializer_list<const Font *> icons) {
  const Font *best = nullptr, *least = nullptr;
  for (const Font *icon : icons) {
    if (!icon) continue;
    if (!least || icon->line_height < least->line_height) least = icon;
    if (icon->line_height <= line && (!best || icon->line_height > best->line_height)) best = icon;
  }
  return best ? best : least;
}

// Hang an icon font behind each text font. The fonts are ESPHome's own objects, made once and never const; LVGL reads
// `fallback` whenever a font lacks a character, and draws that glyph on the text's own baseline. `Font` is lv_font_t
// on a screen: its `line_height` and its `fallback`.
template <typename Font> void bind(std::initializer_list<const Font *> texts, std::initializer_list<const Font *> icons) {
  for (const Font *text : texts) {
    if (!text) continue;
    const Font *icon = pick<Font>(text->line_height, icons);
    if (!icon || icon == text) continue;
    const_cast<Font *>(text)->fallback = icon;
    bound = true;
  }
}

}  // namespace text_icons
