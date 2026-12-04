#pragma once
// Every colour the screens choose themselves, in one table (firmware 0.2.54+).
//
// A role is what a colour is for: the page, a card, the text on it, a key under a finger. Each role has its light value,
// the look the screens have always had, and its dark value, for a screen beside a bed: a black page, graphite cards,
// soft white text, and the colours of Home Assistant's states where they matter. Nothing else in the firmware or in the
// board profiles writes a colour of its own; the profiles name a paint (a shared LVGL style filled from this table) and
// the firmware asks for a role. docs/THEME.md is the recipe for a new colour.
//
// Home Assistant's state colours (the amber of a light that is on, the orange of heating) are not roles: they are data
// and pass through state() on their way to the glass. The values below are free of LVGL, so tests/test_theme.cpp checks
// the table and the contrast of both looks on a PC; the LVGL half is behind THEME_TEST.
//
// This file is the tones: what a role is, on a glass that is lit and on a glass of ink (the ink table below,
// docs/PAPER.md). What a tone cannot say, because the two kinds of glass differ there by a form and not by a colour,
// is a part: theme_parts.h names each one, and theme_lit.h and theme_ink.h say what it is on each glass
// (docs/GLASS_KINDS.md). This header reads those three in its middle; nothing else includes them.
// Also held by tests/test_theme.py: no colour outside it, and the paints and the look applied in every profile.
#if __has_include("esphome/core/defines.h")
#include "esphome/core/defines.h"  // the modules this board has (SD_MOD_SECTIONS), and USE_HOST
#endif
#include <cstddef>
#include <cstdint>
#include <string>

#include "glass_kind.h"

namespace theme {

enum Role : uint8_t {
  // ---- surfaces
  PAGE,                 // the page behind the tiles, every card and the settings
  PAGE_SOFT,            // the page of the light's colour controls, a shade lighter
  PAGE_PRESSED,         // the Previous and Next bars under a finger
  CARD,                 // tiles, cards, rows, the alert
  CARD_PRESSED,         // a settings row under a finger
  LINE,                 // the hairline around a card
  RAISED,               // a card above everything else: the alert
  RAISED_LINE,
  KEY,                  // round keys (back, close), a white key under a finger
  KEY_PRESSED,          // a round key under a finger
  TRACK,                // segment tracks and grey keys inside a card, an unavailable tile's circle, empty history
  GRID,                 // the lines across a history graph
  TICK,                 // the small marks under a history graph
  BUTTON,               // the plain keys of a simple card (select options, media, timer)
  SETTING_KEY,          // -/+ keys and choice chips on the settings page
  SETTING_KEY_PRESSED,
  TOGGLE_OFF,           // a switch on the settings page while off
  SWITCH_OFF,           // the switch on a history card while off
  PANEL_TOGGLE_OFF,     // the toggle on a wide tile while off
  PANEL_TOGGLE_OFF_PRESSED,
  KNOB,                 // handles and knobs
  STEPPER_KEY,          // the - and + keys inside a thermostat's or a number's grey stepper (firmware 0.3.3)
  STEPPER_KEY_PRESSED,
  SLIDER_KNOB,          // the round knob of a card's number or volume slider
  SCRIM,                // behind an alert
  VEIL,                 // the sheet over a busy tile, the haze over the value card
  SPINNER_TRACK,        // the ring of the busy spinner
  // ---- text
  INK,                  // names, values, words on keys
  INK_SOFT,             // the alert's second line
  MUTED,                // secondary words: states, times beside a value
  SUBTLE,               // quiet words: axis labels, notes, "Target"
  SLATE,                // the top bar, units, a value on a coloured card, mode key icons
  BEDSIDE,              // the bedside clock's digits: ink by day, a soft grey beside a bed at night (firmware 0.8.0)
  ROW_ICON,             // icons at the start of a settings row
  CHEVRON,              // the arrow at the end of a settings row
  OFF,                  // something that is off: its icon, its circle and the fill of its slider
  ON_ACCENT,            // words and icons on a blue key and on the alert's key
  // ---- keys that stand out
  ACCENT,               // the screen's own blue: a chosen segment, the main key, a switch that is on
  ACCENT_PRESSED,
  ACCENT_BRIGHT,        // the value card's fill and a chosen climate chip
  ACCENT_TINT,          // pale blue: a choice under a finger, the value card's track, climate power on
  ACCENT_ICON,          // the climate power icon while on
  ICON_OFF,             // the climate power icon while off
  KEY_ON,               // a round key that is on: the power key of a light, a fan, a thermostat, a remote
  KEY_ON_ICON,          // the glyph on it
  BUTTON_DARK,          // the alert's key
  BUTTON_DARK_PRESSED,
  // ---- drawings
  ROBOT_BODY,           // the vacuum seen from above
  ROBOT_RIM,
  ROBOT_TOP,
  ROBOT_LENS,
  BATTERY,              // a battery's outline and cap
  SUN_PATH,             // the arc the sun travels
  MOON,                 // the sun below the horizon
  AMBER_TRACK,          // the track of a light's brightness slider
  HISTORY_OFF,          // an off or away stretch on a timeline (the add-on's CFCFCF)
  HISTORY_EMPTY,        // a stretch without data on a timeline (the add-on's E6E6E6)
  // ---- a camera image: dark in both looks, like a photo viewer (firmware 0.2.57+)
  CAMERA_PAGE,          // behind the image full screen and in the alert's image frame
  CAMERA_INK,           // the camera's name over the image
  CAMERA_NOTE,          // "No image from this camera"
  CAMERA_TRACK,         // the ring of the spinner while the first image loads (firmware 0.2.73+)
  // ---- the media card: a dark ground from its cover's colour in both looks (firmware 0.24.0+); this is its ground
  // while the app has read no colour, and a cover's own takes its place once it has
  MEDIA_GROUND,
  // ---- the CYD's touch calibration: dark in both looks, a yellow crosshair
  CALIBRATION_PAGE,
  CALIBRATION_INK,
  CALIBRATION_MARK,
  // ---- the hotspot's QR code on the Wi-Fi problem screen (firmware 0.38.0): black on white in both looks, as a phone's
  // camera reads a QR code most surely, with a white quiet zone around it
  QR_DARK,
  QR_LIGHT,
  // ---- the Tessera mark's four colours (docs/images/tessera-mark.svg), the same in both looks: the mosaic a screen shows
  // while it waits for its first tiles (firmware 0.45.0)
  MARK_AMBER,
  MARK_BLUE,
  MARK_PURPLE,
  MARK_GREEN,
  // ---- the energy card (firmware 0.47.0): Home Assistant's energy colours (--energy-*-color), the same in both looks
  // but the power going back to the grid, which Home Assistant lightens in its dark theme; and power-flow-card-plus's
  // four device colours, in the order of their places (above the house, below it, top right, bottom right)
  ENERGY_SOLAR,
  ENERGY_GRID,
  ENERGY_RETURN,
  ENERGY_BATTERY_OUT,
  ENERGY_BATTERY_IN,
  ENERGY_DEVICE_1,
  ENERGY_DEVICE_2,
  ENERGY_DEVICE_3,
  ENERGY_DEVICE_4,
  ENERGY_REST,           // Other and Untracked consumption: Home Assistant's --state-unavailable-color
  // ---- the weather card's two-tone icons (its week, weather_chart.h): a cloud in front, a second cloud behind it, as Home
  // Assistant's own weather pictures draw them; a sun, drops and flakes keep their condition colours
  WEATHER_CLOUD,
  WEATHER_CLOUD_BACK,
  // ---- the screensaver's clock faces (module clock_faces, docs/SCREENSAVER.md): white hands on either face, and the
  // Bauhaus face's five colours, a little deeper in its dark look. A face reads the light or the dark value by its own
  // look, which need not be the screen's.
  CLOCK_HAND,
  BAUHAUS_RED,
  BAUHAUS_YELLOW,
  BAUHAUS_BLUE,
  BAUHAUS_BLACK,
  BAUHAUS_CREAM,
  // ---- a light's presets (module light_presets): the brightness on a preset's disc, dark on a pale disc and white on a
  // deep one. The disc is the light's own colour, so these stay the same in both looks.
  PRESET_INK_DARK,
  PRESET_INK_LIGHT,
  // ---- an instrument (plugin API 0.27): a face that stays dark in both looks, as a radar scope, a night sky or a
  // gauge's dial does, so what is lit on it reads the same by day and by night. Its ground, the lines on it (rings,
  // a grid), its words, its quieter words and the one thing it lights (a sweep, the chosen mark).
  INSTRUMENT,
  INSTRUMENT_LINE,
  INSTRUMENT_INK,
  INSTRUMENT_MUTED,
  INSTRUMENT_GLOW,
  // The soft panel behind a section's tiles (module sections, docs/PAGES.md "Sections"): a shade between the page and a
  // card, light and dark, so the cards stand on it as on the page.
  SECTION,
  // A section that stands out (its option "contrast"): the page's opposite, near black by day and near white in Dark
  // mode, and its title, icon and summary in that panel's ink. The dark values land on one step of an RGB565 panel.
  SECTION_CONTRAST,
  SECTION_CONTRAST_INK,
  ROLE_COUNT
};

struct Pair { uint32_t light, dark; };

// light: the design as it always was. dark: RGB565-friendly values (a grey whose red, green and blue land on the same
// step of the panel), so dark greys stay neutral on both boards instead of turning green.
inline constexpr Pair ROLES[ROLE_COUNT] = {
  /* PAGE */                     {0xE7E7E7, 0x000000},
  /* PAGE_SOFT */                {0xF8F8F8, 0x101010},
  /* PAGE_PRESSED */             {0xE3E3E3, 0x1A1A1A},
  /* CARD */                     {0xFFFFFF, 0x1A1A1A},
  /* CARD_PRESSED */             {0xF1F1F1, 0x2A2A2A},
  /* LINE */                     {0xDDDDDD, 0x292929},
  /* RAISED */                   {0xFFFFFF, 0x282828},
  /* RAISED_LINE */              {0xDDDDDD, 0x393939},
  /* KEY */                      {0xEEEEEE, 0x2A2A2A},
  /* KEY_PRESSED */              {0xDDDDDD, 0x3A3A3A},
  /* TRACK */                    {0xF1F1F1, 0x2A2A2A},
  /* GRID */                     {0xEEEEEE, 0x292929},
  /* TICK */                     {0xCCCCCC, 0x4A4A4A},
  /* BUTTON */                   {0xD9E6F0, 0x222B32},
  /* SETTING_KEY */              {0xE9EFF4, 0x2A2F34},
  /* SETTING_KEY_PRESSED */      {0xC3D5E3, 0x3A4652},
  /* TOGGLE_OFF */               {0xC4C4C4, 0x484848},
  /* SWITCH_OFF */               {0xB0B0B0, 0x484848},
  /* PANEL_TOGGLE_OFF */         {0xD7DADF, 0x393C41},
  /* PANEL_TOGGLE_OFF_PRESSED */ {0xC5C9CF, 0x494D52},
  /* KNOB */                     {0xFFFFFF, 0xE8E8E8},
  /* STEPPER_KEY */              {0xFFFFFF, 0x3A3A3A},
  /* STEPPER_KEY_PRESSED */      {0xE4E4E4, 0x4A4A4A},
  /* SLIDER_KNOB */              {0x111111, 0xE8E8E8},
  /* SCRIM */                    {0x101820, 0x000000},
  /* VEIL */                     {0xFFFFFF, 0x1A1A1A},
  /* SPINNER_TRACK */            {0xD9DDE2, 0x393D42},
  /* INK */                      {0x1B1B1B, 0xDADADA},
  /* INK_SOFT */                 {0x3A3A3C, 0xBABABA},
  /* MUTED */                    {0x616161, 0x999999},
  /* SUBTLE */                   {0x6B6B6B, 0x8A8A8A},
  /* SLATE */                    {0x46525E, 0x9AA6B2},
  /* BEDSIDE */                  {0x303030, 0x888888},
  /* ROW_ICON */                 {0x4A4A4A, 0xB8B8B8},
  /* CHEVRON */                  {0xB0B0B0, 0x5A5A5A},
  /* OFF */                      {0x9E9E9E, 0x787878},
  /* ON_ACCENT */                {0xFFFFFF, 0xFFFFFF},
  /* ACCENT */                   {0x009FE3, 0x0A93D2},
  /* ACCENT_PRESSED */           {0x0075B0, 0x0A6FA3},
  /* ACCENT_BRIGHT */            {0x00A6ED, 0x0A9ADB},
  /* ACCENT_TINT */              {0xD5EEFC, 0x12384A},
  /* ACCENT_ICON */              {0x0B6E99, 0x6CCBF5},
  /* ICON_OFF */                 {0x8A8A8A, 0x7A7A7A},
  /* KEY_ON */                   {0xD5EEFC, 0x12384A},
  /* KEY_ON_ICON */              {0x0B6E99, 0x6CCBF5},
  /* BUTTON_DARK */              {0x1B1B1B, 0x484848},
  /* BUTTON_DARK_PRESSED */      {0x3A3A3C, 0x585858},
  /* ROBOT_BODY */               {0xFFFFFF, 0x383D42},
  /* ROBOT_RIM */                {0xCEDDE6, 0x5A6972},
  /* ROBOT_TOP */                {0xE3EBEF, 0x4A5358},
  /* ROBOT_LENS */               {0xA8BCC8, 0x7E93A1},
  /* BATTERY */                  {0x7D858D, 0x8C959D},
  /* SUN_PATH */                 {0xCFD8DC, 0x3E494E},
  /* MOON */                     {0xB0BEC5, 0x90A4AE},
  /* AMBER_TRACK */              {0xFDEFC3, 0x483B16},
  /* HISTORY_OFF */              {0xCFCFCF, 0x4A4A4A},
  /* HISTORY_EMPTY */            {0xE6E6E6, 0x2A2A2A},
  /* CAMERA_PAGE */              {0x000000, 0x000000},
  /* CAMERA_INK */               {0xF2F2F2, 0xDADADA},
  /* CAMERA_NOTE */              {0x9E9E9E, 0x8A8A8A},
  /* CAMERA_TRACK */             {0x393D42, 0x393D42},
  /* MEDIA_GROUND */             {0x000000, 0x000000},
  /* CALIBRATION_PAGE */         {0x101820, 0x101820},
  /* CALIBRATION_INK */          {0xFFFFFF, 0xFFFFFF},
  /* CALIBRATION_MARK */         {0xFFD34D, 0xFFD34D},
  /* QR_DARK */                  {0x000000, 0x000000},
  /* QR_LIGHT */                 {0xFFFFFF, 0xFFFFFF},
  /* MARK_AMBER */               {0xFFC107, 0xFFC107},
  /* MARK_BLUE */                {0x009FE3, 0x009FE3},
  /* MARK_PURPLE */              {0x926BC7, 0x926BC7},
  /* MARK_GREEN */               {0x4CAF50, 0x4CAF50},
  /* ENERGY_SOLAR */             {0xFF9800, 0xFF9800},
  /* ENERGY_GRID */              {0x488FC2, 0x488FC2},
  /* ENERGY_RETURN */            {0x8353D1, 0xA280DB},
  /* ENERGY_BATTERY_OUT */       {0x4DB6AC, 0x4DB6AC},
  /* ENERGY_BATTERY_IN */        {0xF06292, 0xF06292},
  /* ENERGY_DEVICE_1 */          {0xD0CC5B, 0xD0CC5B},
  /* ENERGY_DEVICE_2 */          {0x964CB5, 0x964CB5},
  /* ENERGY_DEVICE_3 */          {0xB54C9D, 0xB54C9D},
  /* ENERGY_DEVICE_4 */          {0x5BD0CC, 0x5BD0CC},
  /* ENERGY_REST */              {0xBDBDBD, 0x707070},  // dark: #6F6F6F on the panel's grey step
  /* WEATHER_CLOUD */            {0xB0BEC5, 0xCFD8DC},
  /* WEATHER_CLOUD_BACK */       {0x90A4AE, 0x78909C},
  /* CLOCK_HAND */               {0xFFFFFF, 0xFFFFFF},
  /* BAUHAUS_RED */              {0xD9442B, 0xB23A26},
  /* BAUHAUS_YELLOW */           {0xF2B33D, 0xC9932F},
  /* BAUHAUS_BLUE */             {0x2B4E9B, 0x284783},
  /* BAUHAUS_BLACK */            {0x1D1D1B, 0x0B0B0B},
  /* BAUHAUS_CREAM */            {0xF2EBDD, 0x1A1A19},
  /* PRESET_INK_DARK */          {0x1B1B1B, 0x1B1B1B},
  /* PRESET_INK_LIGHT */         {0xFFFFFF, 0xFFFFFF},
  /* INSTRUMENT */               {0x0E1621, 0x0B1119},
  /* INSTRUMENT_LINE */          {0x2A3A4C, 0x243243},
  /* INSTRUMENT_INK */           {0xEEF3F8, 0xDADFE5},
  /* INSTRUMENT_MUTED */         {0x8FA0B3, 0x7F8FA1},
  /* INSTRUMENT_GLOW */          {0x52E3A4, 0x45D196},
  /* SECTION */                  {0xF4F4F4, 0x101010},
  /* SECTION_CONTRAST */         {0x202020, 0xE0E0E0},
  /* SECTION_CONTRAST_INK */     {0xF0F0F0, 0x181818},
};

// ---- Ink: a glass that prints (docs/PAPER.md, "Ink")
// A panel of e-paper has a few inks, not colours. On it a role is no shade of grey or blue but one of four things: the
// paper, the ink, and two tones between them that a panel of two inks prints as a raster and one of four as a grey
// (components/paper_glass/paper_ink.h). Dark trades paper and ink, as it trades white and graphite on a lit glass.
// The names say what a tone is for, so a panel with coloured inks gets its own (an accent, a warning) as more of them,
// with nothing above this table changing.
// And the page's ground, a tone a little darker than a card of paper, as the page is on a lit glass. On a panel of
// four greys it is SOFT, the grey next to the paper, even: on a panel that grey is light, about four fifths of the
// paper's white (a reTerminal Sticky, 2026-11-30), so a card of paper stands off it and a word of ink reads on it. A
// raster of that grey in the paper, which the page was at first, cannot be told from the paper on a panel.
// On a panel of two inks it is SPECK: two dots of ink in sixteen, the sparsest raster that reads as an even tone
// (one dot in sixteen reads as dirt on the page, and a neutral grey cannot even ask for it: RGB565 has no grey whose
// luma falls in that narrow band). The ink audit lets a word of ink stand on it, and on nothing else that is a
// raster (tools/render/ink_audit.py).
enum class Ink : uint8_t { PAPER, INK, SOFT, FIRM, SPECK };
constexpr uint32_t ink_value(Ink ink, bool in_dark) {
  switch (ink) {
    case Ink::PAPER: return in_dark ? 0x000000 : 0xFFFFFF;
    case Ink::INK: return in_dark ? 0xFFFFFF : 0x000000;
    case Ink::SOFT: return in_dark ? 0x555555 : 0xAAAAAA;
    case Ink::SPECK: return in_dark ? 0x202020 : 0xE0E0E0;
    default: return in_dark ? 0xAAAAAA : 0x555555;
  }
}
// Relative lightness 0-255 (Rec. 601 weights), as the paper glass reads a colour; also enough to tell a colour that
// sinks into a dark card.
constexpr uint32_t lightness(uint32_t color) {
  return ((color >> 16 & 0xFF) * 299 + (color >> 8 & 0xFF) * 587 + (color & 0xFF) * 114) / 1000;
}
// The tone nearest a colour: what a role prints as when nothing below says otherwise. Near white is the paper and near
// black the ink, so a page of #E7E7E7 is clean paper and not paper with a dot in every sixteenth place.
constexpr uint32_t nearest_ink(uint32_t color) {
  const uint32_t l = lightness(color);
  return l >= 208 ? 0xFFFFFF : l >= 128 ? 0xAAAAAA : l >= 48 ? 0x555555 : 0x000000;
}
// The roles whose tone on paper is not the one nearest their colour, with the reason each has one.
struct InkOf { Role role; Ink ink; };
inline constexpr InkOf INKS[] = {
  // What sets a card or a key off from the page is a pale line on a lit glass; on paper only ink is a line.
  {LINE, Ink::INK}, {RAISED_LINE, Ink::INK},
  // Words and glyphs are ink, whatever grey ranks them on a lit glass: a raster through a letter breaks it.
  {INK_SOFT, Ink::INK}, {MUTED, Ink::INK}, {SUBTLE, Ink::INK}, {SLATE, Ink::INK}, {BEDSIDE, Ink::INK}, {ROW_ICON, Ink::INK},
  {CHEVRON, Ink::INK}, {ICON_OFF, Ink::INK},
  // A drawing in lines (the robot seen from above, a battery's outline): its body is paper and its lines ink.
  {ROBOT_BODY, Ink::PAPER}, {ROBOT_TOP, Ink::PAPER}, {ROBOT_RIM, Ink::INK}, {ROBOT_LENS, Ink::INK}, {BATTERY, Ink::INK},
  // The accent is ink, and what stands on it is paper: a chosen segment, a toggle that is on, a key that acts.
  {ACCENT, Ink::INK}, {ACCENT_PRESSED, Ink::INK}, {ACCENT_BRIGHT, Ink::INK}, {ACCENT_ICON, Ink::INK},
  {BUTTON_DARK, Ink::INK}, {BUTTON_DARK_PRESSED, Ink::INK}, {ON_ACCENT, Ink::PAPER}, {KNOB, Ink::PAPER},
  // A key that is on is a disc of ink with its glyph left open, as a tile that is on is.
  {KEY_ON, Ink::INK}, {KEY_ON_ICON, Ink::PAPER},
  // What carries a glyph, a word or a knob is paper, never a raster: a glyph on a raster falls away into it (seen on
  // the Sticky, 2026-11-27: the - and + of a thermostat). Its shape comes from a rim of ink (rimmed, below).
  {TRACK, Ink::PAPER}, {TOGGLE_OFF, Ink::PAPER}, {SWITCH_OFF, Ink::PAPER}, {PANEL_TOGGLE_OFF, Ink::PAPER},
  {PANEL_TOGGLE_OFF_PRESSED, Ink::PAPER}, {ACCENT_TINT, Ink::PAPER}, {AMBER_TRACK, Ink::PAPER},
  {KEY, Ink::PAPER}, {KEY_PRESSED, Ink::PAPER}, {STEPPER_KEY, Ink::PAPER}, {STEPPER_KEY_PRESSED, Ink::PAPER},
  {BUTTON, Ink::PAPER}, {SETTING_KEY, Ink::PAPER}, {SETTING_KEY_PRESSED, Ink::PAPER}, {RAISED, Ink::PAPER},
  {CARD, Ink::PAPER}, {CARD_PRESSED, Ink::PAPER}, {PAGE, Ink::PAPER}, {PAGE_SOFT, Ink::PAPER}, {PAGE_PRESSED, Ink::PAPER},
  // Lines and arcs with nothing on them: the lighter tone, which reads as a shade.
  {SUN_PATH, Ink::INK}, {CAMERA_NOTE, Ink::PAPER}, {GRID, Ink::SOFT}, {SPINNER_TRACK, Ink::SOFT}, {HISTORY_OFF, Ink::SOFT},
  // Not there: the darker tone, a glyph or a mark that still shows but does not read as ink.
  {OFF, Ink::FIRM}, {TICK, Ink::FIRM},
};

// The grounds that are paper on paper and would be no shape there without a line around them: a key, a track, an empty
// toggle, a knob, the mark of a chosen row. theme::ground() (the LVGL half) and the paints draw that rim.
constexpr int PAPER_RIM = 2;  // pixels of ink around such a ground
constexpr bool rimmed(Role role) {
  switch (role) {
    case KEY: case KEY_PRESSED: case TRACK: case TOGGLE_OFF: case SWITCH_OFF: case PANEL_TOGGLE_OFF:
    case PANEL_TOGGLE_OFF_PRESSED: case ACCENT_TINT: case AMBER_TRACK: case STEPPER_KEY: case STEPPER_KEY_PRESSED:
    case BUTTON: case SETTING_KEY: case SETTING_KEY_PRESSED: case KNOB:
      return true;
    default:
      return false;
  }
}

// The look on screen (screen_dark): the board sets it through set_dark() (below) from the Dark mode setting. And the look
// the table and the helpers read (dark): the screen's, except while a card is painted that carries the other look (a
// section whose tiles follow its contrast, docs/PAGES.md "Sections"): a LookScope (runtime_tiles' CardScope) or a LookOf
// sets it to the card's look for as long as the card is painted, and back.
//
// Everyone reads both; only those three write them, so a look can never be left behind by code that forgot to give it
// back. The two values are private to Looks, whose friends are the scopes and set_dark(); theme::dark and
// theme::screen_dark are read-only views of them. tests/test_card_look.py holds that no file of the component assigns
// either, and tests/test_theme.cpp sets a look through TestLook, which only a THEME_TEST build (no LVGL half, so never
// firmware) declares.
struct LookScope;
struct LookOf;
#ifdef THEME_TEST
struct TestLook;
#endif
class Looks {
  static inline bool screen_ = false, now_ = false;
  friend struct LookScope;
  friend struct LookOf;
  friend void set_dark(bool on);
#ifdef THEME_TEST
  friend struct TestLook;
#endif

 public:
  static inline const bool &screen = screen_, &now = now_;
};
inline const bool &screen_dark = Looks::screen;
inline const bool &dark = Looks::now;
// Whether the glass prints with inks (glass_kind.h): the one question this layer asks of the glass, here and in
// theme_parts.h. Nothing outside the theme asks it; a card asks for a part. A constant false in a build that cannot
// stand on a glass of ink, which drops the ink table and the ink stylesheet from that build.
GLASS_KIND_ANSWER bool inked() { return glass_kind::ink(); }
// Whether the panel prints four greys and not two inks: there the two tones between paper and ink are inks of the
// panel, even and without a raster.
GLASS_KIND_ANSWER bool greys() { return glass_kind::greys(); }
// A role on paper: its own tone where the table names one, else the tone nearest its colour in that look.
inline uint32_t ink_of(Role role, bool in_dark) {
  // The page is a light ground everywhere, a little darker than a card, which is paper on it: as on a lit glass, the
  // page is one tone under the top bar, the tiles and the page bar. In four greys it is the grey next to the paper,
  // and the card's tone against it is what sets the card off; in two inks it is the speck, and a card keeps its
  // line of ink too.
  if (role == PAGE || role == PAGE_SOFT || role == PAGE_PRESSED) return ink_value(greys() ? Ink::SOFT : Ink::SPECK, in_dark);
  for (const auto &own : INKS) if (own.role == role) return ink_value(own.ink, in_dark);
  return nearest_ink(in_dark ? ROLES[role].dark : ROLES[role].light);
}
// A role in a given look, whatever look is painted now.
inline uint32_t hex_in(Role role, bool in_dark) {
  if (inked()) return ink_of(role, in_dark);
  return in_dark ? ROLES[role].dark : ROLES[role].light;
}
inline uint32_t hex(Role role) { return hex_in(role, dark); }
// The look of a card for as long as it lasts (runtime_tiles' CardScope, docs/THEME.md "A card's look"): the screen's,
// or the other one; then what was there before. A card's flag for draw callbacks (OTHER_LOOK_FLAG) is in the LVGL half.
// How many looks of a card are open now: set_dark() inside one would be undone when it closes (the host build says so).
#ifdef USE_HOST
inline int looks_open = 0;
#define THEME_LOOK_OPENS() ++looks_open
#define THEME_LOOK_CLOSES() --looks_open
#else
#define THEME_LOOK_OPENS() ((void) 0)
#define THEME_LOOK_CLOSES() ((void) 0)
#endif
struct LookScope {
  bool before, open = true;
  explicit LookScope(bool other) : before(Looks::now_) { Looks::now_ = Looks::screen_ != other; THEME_LOOK_OPENS(); }
  void end() { if (open) { Looks::now_ = before; open = false; THEME_LOOK_CLOSES(); } }
  ~LookScope() { end(); }
  LookScope(const LookScope &) = delete;
  LookScope &operator=(const LookScope &) = delete;
};
#ifdef THEME_TEST
// A test's own look (tests/test_theme.cpp): the screen's and the one painted now, as set_dark() and a scope leave them.
struct TestLook {
  static void set(bool screen, bool now) { Looks::screen_ = screen; Looks::now_ = now; }
};
#endif
// ---- mixing, exactly as LVGL 9 mixes two colours (lv_color_mix), so a value here is the value on the glass
inline uint32_t mix(uint32_t first, uint32_t second, uint8_t amount) {
  uint32_t out = 0;
  for (int shift = 16; shift >= 0; shift -= 8) {
    const uint32_t a = first >> shift & 0xFF, b = second >> shift & 0xFF;
    out |= (((a * amount + b * (255 - amount)) * 0x8081U) >> 23) << shift;
  }
  return out;
}

// ---- named card colours: what a tile's background or an alert's colour can be
// The add-on sends a name; a tile keeps the light value as the colour's identity (tile_palette.h), and surface() turns it
// into what this look draws. Light: the pastels chosen for dark text. Dark: the same hue deep enough for light text.
struct Swatch { const char *name; uint32_t light, dark; };
inline constexpr Swatch SWATCHES[] = {
  {"red", 0xFADADD, 0x4A2422},
  {"orange", 0xFFE1C6, 0x472F17},
  {"yellow", 0xFFF0C2, 0x3E3516},
  {"green", 0xD9EEDC, 0x243A26},
  {"mint", 0xD5F0EA, 0x163631},
  {"blue", 0xD9EAFB, 0x1C3448},
  {"purple", 0xE9DDF5, 0x342C40},
  {"pink", 0xF7DDEC, 0x46202E},
  {"gray", 0xE5E7EB, 0x2A2D32},
};
inline constexpr size_t SWATCH_COUNT = sizeof(SWATCHES) / sizeof(SWATCHES[0]);
inline uint32_t swatch(const std::string &name) {
  for (const auto &s : SWATCHES) if (name == s.name) return s.light;
  return 0;
}
// The same names on an alert's button (firmware 0.3.3+): a full key colour instead of a pastel, so a green Accept and a
// red Decline stand out on any card. Like Home Assistant's state colours they are the same in both looks; the words on
// them are white, or ink on the light ones (yellow), whichever reads.
struct KeySwatch { const char *name; uint32_t key, text; };
inline constexpr KeySwatch KEY_SWATCHES[] = {
  {"red", 0xD93A30, 0xFFFFFF},
  {"orange", 0xEF7D14, 0xFFFFFF},
  {"yellow", 0xF6C433, 0x1B1B1B},
  {"green", 0x3C9A4A, 0xFFFFFF},
  {"mint", 0x13897B, 0xFFFFFF},
  {"blue", 0x1F7FD6, 0xFFFFFF},
  {"purple", 0x7B55BE, 0xFFFFFF},
  {"pink", 0xD3437E, 0xFFFFFF},
  {"gray", 0x6B7078, 0xFFFFFF},
};
// The key colour of a name, 0 for none or an unknown one (the button keeps its own paint).
inline uint32_t key_text(uint32_t key) {
  for (const auto &s : KEY_SWATCHES) if (key == s.key) return s.text;
  return 0xFFFFFF;
}
// The key under a finger: a little darker, in both looks.
inline uint32_t key_pressed(uint32_t key) { return mix(key, 0x000000, 210); }
// A card's own colour as a value (docs/THEME.md "A card's look"): the card (CARD), one of the swatches (a tile's
// background, or a plugin's ui::set_card_color), or an instrument's face (plugin API 0.28, CardColor::INSTRUMENT: the
// INSTRUMENT role in both looks). A tile keeps a swatch as its light value (tile_palette.h); Face::of reads that.
struct Face {
  enum Kind : uint8_t { CARD, SWATCH, INSTRUMENT };
  Kind kind = CARD;
  uint8_t swatch = 0;  // an index into SWATCHES, with SWATCH
  static Face instrument() { return {INSTRUMENT, 0}; }
  static Face of(uint32_t light) {
    for (size_t i = 0; i < SWATCH_COUNT; ++i) if (light && SWATCHES[i].light == light) return {SWATCH, uint8_t(i)};
    return {};
  }
  // Which colour it is, for a signature: 0 for the card, as a tile's background 0 was.
  uint32_t key() const { return kind == SWATCH ? SWATCHES[swatch].light : kind == INSTRUMENT ? 1u << 24 : 0; }
  bool operator==(const Face &o) const { return kind == o.kind && swatch == o.swatch; }
  bool operator!=(const Face &o) const { return !(*this == o); }
};
// ---- Home Assistant's state colours
// What a state looks like in Home Assistant's frontend (its --state-*-color and --*-color variables), the same in both
// looks: an amber light is amber at night too. They are data, drawn through state(), foreground(), tint() and icon().
namespace ha {
constexpr uint32_t AMBER = 0xFFC107;         // on: a light, switch, running script or timer, streaming camera; the sun; lux
constexpr uint32_t ORANGE = 0xFF9800;        // a paused robot, drying, a battery half full, the sun path by day
constexpr uint32_t DEEP_ORANGE = 0xFF6F22;   // temperature, heating
constexpr uint32_t RED = 0xF44336;           // an alarm going off, a robot in trouble, an empty battery
constexpr uint32_t PURPLE = 0x926BC7;        // covers, scenes, energy
constexpr uint32_t DEEP_PURPLE = 0x6E41AB;   // a clear night
constexpr uint32_t INDIGO = 0x3F51B5;        // selects, the sun below the horizon, pouring rain
constexpr uint32_t BLUE = 0x2196F3;          // cooling, rain, a robot on its way back, someone in a zone, everything else
constexpr uint32_t LIGHT_BLUE = 0x03A9F4;    // media players, sleet
constexpr uint32_t CYAN = 0x00BCD4;          // fans, hail
constexpr uint32_t TEAL = 0x009688;          // numbers, percentages, a robot at work
constexpr uint32_t GREEN = 0x4CAF50;         // someone at home, auto mode, wind, a full battery
constexpr uint32_t GREY = 0x9E9E9E;          // anything off or away, fog
// The rest of the weather, as Home Assistant colours a condition (--state-weather-*-color): clouds, a partly
// cloudy sky, lightning, lightning with rain, and snow, which Home Assistant writes as a value of its own.
constexpr uint32_t LIGHT_GREY = 0xBDBDBD, BLUE_GREY = 0x607D8B, YELLOW = 0xFFEB3B, LIME = 0xCDDC39, ICE = 0xC0E0FF;
constexpr uint32_t SKY = 0x00A6ED;           // a robot that is docked or idle
constexpr uint32_t SWITCH_ON = 0xFFB900;     // the switch on a history card while on
constexpr uint32_t PURPLE_PRESSED = 0x7552A8;  // a chosen cover key under a finger
// The weather card's conditions and the sun card.
constexpr uint32_t SUNNY = 0xFFB300, RAIN = 0x1E88E5, SNOW = 0x4FC3F7, LIGHTNING = 0xFFA000;
constexpr uint32_t PARTLY_CLOUDY = 0x7E9BB5, CLOUDY = 0x78909C, NIGHT_SKY = 0x5C6BC0;
// Warnings and good news drawn on a card: a low battery, the analog clock's second hand; charging.
constexpr uint32_t ALARM = 0xE53935, CHARGING = 0x43A047;
}  // namespace ha

// ---- Home Assistant's colours on their way to the glass: state(), foreground(), tint() and icon() are parts
// (theme_parts.h), since a glass of ink has none of them as a colour.
// A temperature as a colour, from Home Assistant's own hues: indigo in a frost, blue and cyan in the cold, green in
// the mild, amber and orange in the warm, red in a heatwave. The weather tile draws a day's range from its low to its
// high in these (firmware 0.3.3), so a cold day reads as a cold day before the digits do. Degrees Celsius.
inline uint32_t temperature(float celsius) {
  struct Stop { float at; uint32_t color; };
  static constexpr Stop STOPS[] = {{-5, ha::INDIGO}, {5, ha::BLUE}, {11, ha::CYAN}, {16, ha::GREEN},
                                   {20, ha::AMBER}, {25, ha::ORANGE}, {32, ha::RED}};
  if (!(celsius > STOPS[0].at)) return STOPS[0].color;
  for (size_t i = 1; i < sizeof(STOPS) / sizeof(STOPS[0]); ++i) {
    if (celsius > STOPS[i].at) continue;
    const float share = (celsius - STOPS[i - 1].at) / (STOPS[i].at - STOPS[i - 1].at);
    return mix(STOPS[i].color, STOPS[i - 1].color, static_cast<uint8_t>(share * 255 + 0.5f));
  }
  return STOPS[sizeof(STOPS) / sizeof(STOPS[0]) - 1].color;
}

constexpr uint32_t STATE_OFF = ha::GREY;
// The soft area under a graph line: a fifth of the line's colour in light; less over graphite, where the same share
// turns a large brown or purple block. The same on every glass: where a glass has no shade it is a raster with
// nothing on it.
inline uint8_t fill_opacity() { return dark ? 38 : 51; }

}  // namespace theme

// The parts a card is made of, on this glass: a state's colour on its way to the glass, a card's own colour, a disc,
// a key, a mark, each from the stylesheet of the glass (theme_lit.h, theme_ink.h). The three files are this header's
// own: read by themselves (ESPHome includes every header of a component, in its own order) each is empty.
#define THEME_READS_ITS_PARTS
#include "theme_parts.h"
#undef THEME_READS_ITS_PARTS

#ifndef THEME_TEST
#include "lvgl.h"
#include <array>
#ifdef USE_HOST
#include "esphome/core/log.h"  // the card look's checks (restyle_checked, set_dark, runtime_tiles::set_color)
#endif
#ifdef SD_MOD_SECTIONS
#include "look_trade.h"  // the trade of a card's shared styles, the one place that reads LVGL's styles of an object
#include <vector>
#endif

namespace theme {

// A card painted in the other look carries this flag on its root object (set and cleared where the sections module places a card), so what
// LVGL draws later, in a draw callback, finds the card's look from its own object. Cards do not nest.
constexpr lv_obj_flag_t OTHER_LOOK_FLAG = LV_OBJ_FLAG_USER_2;
inline bool other_look(const lv_obj_t *obj) {
  for (; obj; obj = lv_obj_get_parent(obj)) if (lv_obj_has_flag(obj, OTHER_LOOK_FLAG)) return true;
  return false;
}
// The look of the card an object stands in, for a part painted outside the card's own calls (a plugin's own moment,
// plugin_host's ui:: setters): the other look in a card that carries it; anywhere else the look painted now stays (a
// screensaver's dark look, a card's own scope).
#ifdef SD_MOD_SECTIONS
struct LookOf {
  bool on, before;
  explicit LookOf(const lv_obj_t *obj) : on(obj && other_look(obj)), before(Looks::now_) {
    if (on) { Looks::now_ = !Looks::screen_; THEME_LOOK_OPENS(); }
  }
  ~LookOf() { if (on) { Looks::now_ = before; THEME_LOOK_CLOSES(); } }
  LookOf(const LookOf &) = delete;
  LookOf &operator=(const LookOf &) = delete;
};
#else
struct LookOf { explicit LookOf(const lv_obj_t *) {} };  // no card carries another look without sections
#endif

inline lv_color_t color(Role role) { return lv_color_hex(hex(role)); }
// A style property of an object, set only where it differs: a set refreshes the style and draws the object again,
// which on a glass of ink is a print. The parts below are put on at every paint of a card, so they go through these.
inline void put(lv_obj_t *o, lv_style_prop_t prop, lv_color_t value, lv_style_selector_t selector) {
  lv_style_value_t have;
  if (lv_obj_get_local_style_prop(o, prop, &have, selector) == LV_STYLE_RES_FOUND && lv_color_eq(have.color, value)) return;
  lv_style_value_t v{};
  v.color = value;
  lv_obj_set_local_style_prop(o, prop, v, selector);
}
inline void put(lv_obj_t *o, lv_style_prop_t prop, int32_t value, lv_style_selector_t selector) {
  lv_style_value_t have;
  if (lv_obj_get_local_style_prop(o, prop, &have, selector) == LV_STYLE_RES_FOUND && have.num == value) return;
  lv_style_value_t v{};
  v.num = value;
  lv_obj_set_local_style_prop(o, prop, v, selector);
}
// A line of ink around an object, on a glass of ink alone: what makes a ground of paper a shape (rimmed). `on` false
// takes it off again, for a ground that became ink. On a glass that is lit an object's border is its maker's.
inline void rim(lv_obj_t *o, bool on, lv_style_selector_t selector = 0, uint32_t line = 0) {
  if (!inked() || !o) return;
  put(o, LV_STYLE_BORDER_WIDTH, on ? PAPER_RIM : 0, selector);
  put(o, LV_STYLE_BORDER_COLOR, lv_color_hex(line ? line : hex(INK)), selector);
  put(o, LV_STYLE_BORDER_OPA, LV_OPA_COVER, selector);
}
// An object's ground in a role: its colour, and on a glass of ink the rim such a ground needs. For a key, a disc, a
// track; a ground that is a paint of the board profile gets the same through fill().
inline void ground(lv_obj_t *o, Role role, lv_style_selector_t selector = 0) {
  put(o, LV_STYLE_BG_COLOR, lv_color_hex(hex(role)), selector);
  rim(o, rimmed(role), selector);
}
// A switch drawn as a pill and its knob (the settings page, a lamp of a group): `on_colour` while it is on, the tone
// of an empty toggle while it is off. On paper an empty toggle is paper, so it gets its rim and a knob of ink: a
// pill of paper with a knob of paper was no switch at all (the settings of a reTerminal Sticky, 2026-11-27).
inline void toggle(lv_obj_t *track, lv_obj_t *knob, bool on, uint32_t on_colour) {
  put(track, LV_STYLE_BG_COLOR, lv_color_hex(on ? on_colour : hex(TOGGLE_OFF)), 0);
  rim(track, !on);
  if (knob) put(knob, LV_STYLE_BG_COLOR, lv_color_hex(toggle_knob(on)), 0);
}
// The knob of a switch whose pill is painted by its own states (a wide tile's): on a glass that is lit it keeps its
// paint.
inline void knob(lv_obj_t *o, bool on) {
  if (inked() && o) put(o, LV_STYLE_BG_COLOR, lv_color_hex(toggle_knob(on)), 0);
}
// One stretch of the area under a line, from (ax, ay) to (bx, by) down to `base`, in the tone theme::area() gave. A
// share of a colour is two triangles, as it always was. An even tone is a rectangle with one triangle on it: two
// triangles of a solid tone meet along a slanted seam whose soft pixels are lighter than the tone, and on a glass of
// ink those print as specks.
inline void area_under(lv_layer_t *layer, lv_color_t tone, lv_opa_t opa, lv_value_precise_t ax, lv_value_precise_t ay,
                       lv_value_precise_t bx, lv_value_precise_t by, lv_value_precise_t base) {
  lv_draw_triangle_dsc_t dsc;
  lv_draw_triangle_dsc_init(&dsc);
  dsc.color = tone;
  dsc.opa = opa;
  if (opa < LV_OPA_COVER) {
    dsc.p[0] = {ax, ay}; dsc.p[1] = {bx, by}; dsc.p[2] = {bx, base};
    lv_draw_triangle(layer, &dsc);
    dsc.p[1] = dsc.p[2]; dsc.p[2] = {ax, base};
    lv_draw_triangle(layer, &dsc);
    return;
  }
  const lv_value_precise_t low = ay > by ? ay : by;
  if (low < base) {
    lv_draw_rect_dsc_t box;
    lv_draw_rect_dsc_init(&box);
    box.bg_color = dsc.color;
    box.bg_opa = LV_OPA_COVER;
    const lv_area_t at = {static_cast<int32_t>(ax), static_cast<int32_t>(low), static_cast<int32_t>(bx), static_cast<int32_t>(base) - 1};
    lv_draw_rect(layer, &box, &at);
  }
  if (ay != by) {
    dsc.p[0] = {ax, ay}; dsc.p[1] = {bx, by};
    dsc.p[2] = ay < by ? lv_point_precise_t{ax, by} : lv_point_precise_t{bx, ay};
    lv_draw_triangle(layer, &dsc);
  }
}

// A part on an object: its ground, how much of it shows, and on a glass of ink the line around it, or none. On a
// glass that is lit an object's border is its maker's and is left alone. What stands on the part (dress.ink) is the
// maker's to give to its glyph or its word.
inline void wear(lv_obj_t *o, const Dress &dress, lv_style_selector_t selector = 0) {
  if (!o) return;
  put(o, LV_STYLE_BG_COLOR, lv_color_hex(dress.ground), selector);
  put(o, LV_STYLE_BG_OPA, dress.opa, selector);
  rim(o, dress.rim > 0, selector, dress.line);
}
// A picture in colours of its own that is a sign and no photo (the brand's mark): itself on a glass that is lit, its
// shape in ink on a glass of ink, where its colours would be as many rasters. Said at every draw: the ink follows the
// look.
inline void as_sign(lv_obj_t *image) {
  if (!inked() || !image) return;
  put(image, LV_STYLE_IMAGE_RECOLOR, lv_color_hex(hex(INK)), 0);
  put(image, LV_STYLE_IMAGE_RECOLOR_OPA, LV_OPA_COVER, 0);
}
inline lv_color_t rgb(uint32_t value) { return lv_color_hex(value); }
// The colour an object draws with, as the 24-bit value the table speaks in (what the media card names as the colour
// behind its cover's corners).
inline uint32_t of(lv_color_t value) { return lv_color_to_u32(value) & 0xFFFFFF; }

// ---- paints: shared styles filled from the table
// A board profile gives a widget a paint instead of a colour (`styles: paint_card`). Its style definitions carry no
// colour: the profile's `theme::paints` fills each one with fill(), at boot and after every change of look. The list
// is code, not a table in RAM, and a shared style costs a widget one style reference, about what the local colour it
// replaces cost. The firmware's own long-lived widgets take the same paints through style().
constexpr uint8_t NONE = 0xFF;
enum class Paint : uint8_t {
  page, page_soft, page_pressed, card, raised, key, key_pressed, track, ink, ink_soft, muted, subtle, slate,
  scrim, veil, accent_tint, accent_bright, button_dark, button_dark_pressed, knob, spinner, calibration, camera, COUNT
};
struct PaintRoles { uint8_t bg, border, text, line, arc; };
inline constexpr PaintRoles PAINTS[static_cast<size_t>(Paint::COUNT)] = {
  /* page */                {PAGE, NONE, INK, NONE, NONE},
  /* page_soft */           {PAGE_SOFT, NONE, INK, NONE, NONE},
  /* page_pressed */        {PAGE_PRESSED, NONE, NONE, NONE, NONE},
  /* card */                {CARD, LINE, INK, NONE, NONE},
  /* raised */              {RAISED, RAISED_LINE, INK, NONE, NONE},
  /* key */                 {KEY, NONE, INK, NONE, NONE},
  /* key_pressed */         {KEY_PRESSED, NONE, NONE, NONE, NONE},
  /* track */               {TRACK, NONE, INK, NONE, NONE},
  /* ink */                 {NONE, NONE, INK, NONE, NONE},
  /* ink_soft */            {NONE, NONE, INK_SOFT, NONE, NONE},
  /* muted */               {NONE, NONE, MUTED, NONE, NONE},
  /* subtle */              {NONE, NONE, SUBTLE, NONE, NONE},
  /* slate */               {NONE, SLATE, SLATE, SLATE, NONE},
  /* scrim */               {SCRIM, NONE, NONE, NONE, NONE},
  /* veil */                {VEIL, NONE, NONE, NONE, NONE},
  /* accent_tint */         {ACCENT_TINT, NONE, NONE, NONE, NONE},
  /* accent_bright */       {ACCENT_BRIGHT, NONE, NONE, NONE, NONE},
  /* button_dark */         {BUTTON_DARK, NONE, ON_ACCENT, NONE, NONE},
  /* button_dark_pressed */ {BUTTON_DARK_PRESSED, NONE, NONE, NONE, NONE},
  /* knob */                {KNOB, NONE, NONE, NONE, NONE},
  /* spinner */             {NONE, NONE, NONE, NONE, SPINNER_TRACK},
  /* calibration */         {CALIBRATION_PAGE, NONE, CALIBRATION_INK, NONE, NONE},
  /* camera */              {CAMERA_PAGE, NONE, CAMERA_NOTE, NONE, NONE},
};
#ifdef SD_MOD_SECTIONS
// Fill a style with a paint in a given look. Setting a property the style already has allocates nothing.
inline void fill_in(lv_style_t *style, Paint paint, bool in_dark) {
  const PaintRoles &p = PAINTS[static_cast<size_t>(paint)];
  const auto in = [in_dark](uint8_t role) { return lv_color_hex(hex_in(static_cast<Role>(role), in_dark)); };
  if (p.bg != NONE) lv_style_set_bg_color(style, in(p.bg));
  if (p.border != NONE) lv_style_set_border_color(style, in(p.border));
  if (p.text != NONE) lv_style_set_text_color(style, in(p.text));
  if (p.line != NONE) lv_style_set_line_color(style, in(p.line));
  if (p.arc != NONE) lv_style_set_arc_color(style, in(p.arc));
  // On paper a ground that is paper takes its rim with it (rimmed), unless the paint names a line of its own.
  if (inked() && p.bg != NONE && p.border == NONE && rimmed(static_cast<Role>(p.bg))) {
    lv_style_set_border_color(style, lv_color_hex(hex_in(INK, in_dark)));
    lv_style_set_border_width(style, PAPER_RIM);
    lv_style_set_border_opa(style, LV_OPA_COVER);
  }
}
// A shared style and its copy in the other look (docs/THEME.md "A card's look"): every style a paint fills is
// remembered with its paint; the copy is made the first time a card in the other look needs it, so a board without
// sections never makes one. A card changes look by trading one for the other on its objects (restyle_card).
struct PaintPair { lv_style_t *screen; lv_style_t *other; Paint paint; };
inline std::vector<PaintPair> pairs;
inline PaintPair *pair_of(const lv_style_t *style) {
  for (auto &p : pairs) if (p.screen == style || p.other == style) return &p;
  return nullptr;
}
// Fill a style with a paint in the screen's look, and its copy in the other look where one was made. The board profile's
// paints (`styles: paint_card`, theme::paints) and the firmware's own (style()) all come through here.
inline void fill(lv_style_t *style, Paint paint) {
  if (!style) return;
  fill_in(style, paint, screen_dark);
  PaintPair *p = pair_of(style);
  if (!p) { pairs.push_back({style, nullptr, paint}); return; }
  p->paint = paint;
  if (p->other) fill_in(p->other, paint, !screen_dark);
}
inline lv_style_t *other_copy(PaintPair &p) {
  if (!p.other) {
    p.other = new lv_style_t;
    lv_style_init(p.other);
    lv_style_copy(p.other, p.screen);
    fill_in(p.other, p.paint, !screen_dark);
  }
  return p.other;
}
// The board profile's styles and the paint of each, as fill() calls. Set and run once in on_boot.
inline void (*paints)() = nullptr;
// The firmware's own shared style for a paint, made on first use, in the look painted now: a card in the other look
// (CardScope) gets the copy in its look.
inline std::array<lv_style_t *, static_cast<size_t>(Paint::COUNT)> own{};
inline lv_style_t *style(Paint paint) {
  auto *&s = own[static_cast<size_t>(paint)];
  if (!s) {
    s = new lv_style_t;
    lv_style_init(s);
    fill(s, paint);
  }
  return dark == screen_dark ? s : other_copy(*pair_of(s));
}
// The style of a card's look a shared style is: its pair's copy in the other look, or the screen's; any other style is
// itself.
inline const lv_style_t *style_in(const lv_style_t *style, bool other) {
  PaintPair *p = pair_of(style);
  if (!p) return style;
  return other ? other_copy(*p) : p->screen;
}
// A card's objects to the shared styles of its look: each style of the screen's look traded for its copy (other), or
// back, in its place with its own selector (look_trade.h says why LVGL's lv_obj_replace_style cannot do it). Run where a
// card's look changes (sections::place), never on a pass.
inline void restyle_card(lv_obj_t *obj, bool other) {
  look_trade::trade(obj, [other](const lv_style_t *s) { return style_in(s, other); });
}
#ifdef USE_HOST
// The same trade, proven (look_trade::checked); the host build runs this one.
inline void restyle_checked(lv_obj_t *card, bool other) { look_trade::checked(card, other, style_in); }
#endif
#else
// A board without sections (docs/MODULES.md): every card is in the screen's look, so a paint has one style.
// Fill a style with a paint in the current look. Setting a property the style already has allocates nothing.
inline void fill(lv_style_t *style, Paint paint) {
  if (!style) return;
  const PaintRoles &p = PAINTS[static_cast<size_t>(paint)];
  if (p.bg != NONE) lv_style_set_bg_color(style, color(static_cast<Role>(p.bg)));
  if (p.border != NONE) lv_style_set_border_color(style, color(static_cast<Role>(p.border)));
  if (p.text != NONE) lv_style_set_text_color(style, color(static_cast<Role>(p.text)));
  if (p.line != NONE) lv_style_set_line_color(style, color(static_cast<Role>(p.line)));
  if (p.arc != NONE) lv_style_set_arc_color(style, color(static_cast<Role>(p.arc)));
  if (inked() && p.bg != NONE && p.border == NONE && rimmed(static_cast<Role>(p.bg))) {
    lv_style_set_border_color(style, color(INK));
    lv_style_set_border_width(style, PAPER_RIM);
    lv_style_set_border_opa(style, LV_OPA_COVER);
  }
}
// The board profile's styles and the paint of each, as fill() calls. Set and run once in on_boot.
inline void (*paints)() = nullptr;
// The firmware's own shared style for a paint, made on first use.
inline std::array<lv_style_t *, static_cast<size_t>(Paint::COUNT)> own{};
inline lv_style_t *style(Paint paint) {
  auto *&s = own[static_cast<size_t>(paint)];
  if (!s) {
    s = new lv_style_t;
    lv_style_init(s);
    fill(s, paint);
  }
  return s;
}
#endif
// What the board draws again after a change of look: the tiles, an open card, the settings page. Set by the profile.
inline void (*redraw)() = nullptr;
// The one way the look changes. Every paint is filled again, what code painted itself follows through redraw(), and the
// glass is drawn again once, whole. A look the screen already has costs nothing, so the setting may be applied on every
// change.
inline void repaint();
inline void set_dark(bool on) {
#ifdef USE_HOST
  if (looks_open) ESP_LOGE("card_look", "set_dark FAIL: the screen's look changed inside %d open card look(s)", looks_open);
#endif
  if (on == screen_dark && on == dark) return;
  Looks::screen_ = Looks::now_ = on;
  repaint();
}
// The glass prints in other inks from now on (glass_moment::greys, the board's setting Greys): every tone is read
// again, as after a change of look, and everything on the glass is drawn again, the layers over the page too. Before
// the profile bound what it draws again nothing is painted yet, and the first paint reads the inks as they are.
inline void reink() {
  if (!redraw) return;
  repaint();
  if (auto *display = lv_display_get_default()) {
    lv_obj_invalidate(lv_display_get_layer_top(display));
    lv_obj_invalidate(lv_display_get_layer_sys(display));
  }
}
// Every paint filled again and everything drawn again, in the look and the inks of now.
inline void repaint() {
  if (paints) paints();
  for (size_t i = 0; i < own.size(); ++i) if (own[i]) fill(own[i], static_cast<Paint>(i));
  // fill() only changes colours, and LVGL reads a colour when it draws: all a new colour asks of a widget is to be drawn
  // again, which is all lv_obj_refresh_style does for one. So no restyle of every widget (lv_obj_report_style_change),
  // which took seconds on a 4 x 6 grid with its pages kept and set off the task watchdog (GitHub #227). And LVGL's
  // invalidation is off while redraw() repaints, as in warm_page: LVGL 9.5 walks the whole tree for blurred widgets at
  // every invalidation, the hidden cards of the kept pages included.
  auto *display = lv_display_get_default();
  if (display) lv_display_enable_invalidation(display, false);
  if (redraw) redraw();
  if (display) {
    lv_display_enable_invalidation(display, true);
    lv_obj_invalidate(lv_display_get_screen_active(display));
  }
}

}  // namespace theme
#endif
