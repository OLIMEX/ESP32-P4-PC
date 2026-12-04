#pragma once
// Direct controls on the right half of a double-width card, like Home Assistant's
// own entity rows. Pure logic only: which keys a card shows, what they send, how
// a -/+ step lands on the entity's grid, and the status line beside them. The
// LVGL drawing lives in runtime_tiles.h; tests/test_tile_controls.cpp covers this.
// Also held by tests/test_tile_controls.py: the editor's choices, their checks and what goes on the wire.
#include "tile_catalogue.h"
#include "alarm_panel.h"
#include "lock_panel.h"
#include "screen_input.h"
#include "runtime_model.h"
#include "screen_text.h"
#include "theme.h"
#include "media_card.h"
#include "optimistic.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace tile_controls {
// Home Assistant's feature bits by the names this code knew them by, their values from Home Assistant's source through the
// tile catalogue (tile_catalogue.h, catalogue/_ha.json): none is counted by hand here.
namespace feature {
namespace ha = tile_catalogue;
constexpr uint32_t COVER_OPEN = ha::cover::OPEN, COVER_CLOSE = ha::cover::CLOSE, COVER_POSITION = ha::cover::SET_POSITION, COVER_STOP = ha::cover::STOP;
constexpr uint32_t COVER_OPEN_TILT = ha::cover::OPEN_TILT, COVER_CLOSE_TILT = ha::cover::CLOSE_TILT, COVER_STOP_TILT = ha::cover::STOP_TILT,
                   COVER_TILT_POSITION = ha::cover::SET_TILT_POSITION;
constexpr uint32_t MEDIA_PAUSE = ha::media_player::PAUSE, MEDIA_VOLUME_SET = ha::media_player::VOLUME_SET, MEDIA_VOLUME_MUTE = ha::media_player::VOLUME_MUTE,
                   MEDIA_PREVIOUS = ha::media_player::PREVIOUS_TRACK, MEDIA_NEXT = ha::media_player::NEXT_TRACK, MEDIA_TURN_ON = ha::media_player::TURN_ON,
                   MEDIA_PLAY = ha::media_player::PLAY;
// The card's power key at the top right and its volume keys (firmware 0.39.0): Home Assistant offers volume_up and
// volume_down to a player with either VOLUME_STEP or VOLUME_SET.
constexpr uint32_t MEDIA_TURN_OFF = ha::media_player::TURN_OFF, MEDIA_VOLUME_STEP = ha::media_player::VOLUME_STEP;
// The media card's seek, shuffle and repeat, and what a library start takes (firmware 0.24.0+).
constexpr uint32_t MEDIA_SEEK = ha::media_player::SEEK, MEDIA_SHUFFLE = ha::media_player::SHUFFLE_SET, MEDIA_REPEAT = ha::media_player::REPEAT_SET,
                   MEDIA_PLAY_MEDIA = ha::media_player::PLAY_MEDIA, MEDIA_SELECT_SOURCE = ha::media_player::SELECT_SOURCE;
constexpr uint32_t VACUUM_TURN_ON = ha::vacuum::TURN_ON, VACUUM_TURN_OFF = ha::vacuum::TURN_OFF, VACUUM_PAUSE = ha::vacuum::PAUSE, VACUUM_STOP = ha::vacuum::STOP,
                   VACUUM_RETURN = ha::vacuum::RETURN_HOME, VACUUM_START = ha::vacuum::START, VACUUM_LOCATE = ha::vacuum::LOCATE;
constexpr uint32_t CLIMATE_TEMPERATURE = ha::climate::TARGET_TEMPERATURE, CLIMATE_RANGE = ha::climate::TARGET_TEMPERATURE_RANGE;
// What climate.turn_off and climate.turn_on ask for: Home Assistant registers each with its flag as a required
// feature (homeassistant/components/climate/services.py), so a call without it is refused.
constexpr uint32_t CLIMATE_OFF = ha::climate::TURN_OFF, CLIMATE_ON = ha::climate::TURN_ON;
// The climate card's fan and swing rows: Home Assistant shows each only with its flag (more-info-climate).
constexpr uint32_t CLIMATE_FAN = ha::climate::FAN_MODE, CLIMATE_SWING = ha::climate::SWING_MODE;
// The lists of the other types that go with a flag: a humidifier's modes, a vacuum's suction speeds, a remote's activities.
constexpr uint32_t HUMIDIFIER_MODES = ha::humidifier::MODES, VACUUM_FAN_SPEED = ha::vacuum::FAN_SPEED, REMOTE_ACTIVITY = ha::remote::ACTIVITY;
constexpr uint32_t FAN_SPEED = ha::fan::SET_SPEED;
}
// Material Design Icons glyphs the icon fonts carry (tile_icons.py FIXED).
namespace glyph {
constexpr const char *PLAY = "\U000F040A", *PAUSE = "\U000F03E4", *STOP = "\U000F04DB", *NEXT = "\U000F04AD", *PREVIOUS = "\U000F04AE";
constexpr const char *VOLUME = "\U000F057E", *MUTED = "\U000F0581", *UP = "\U000F005D", *DOWN = "\U000F0045";
constexpr const char *EXPAND = "\U000F084E", *COLLAPSE = "\U000F084C", *DOCK = "\U000F05F8", *PLUS = "\U000F0415", *MINUS = "\U000F0374";
constexpr const char *LEFT = "\U000F0141", *RIGHT = "\U000F0142", *CLOSE = "\U000F0156", *POWER = "\U000F0425", *STANDBY = "\U000F0906", *FIRE = "\U000F0238";
constexpr const char *SNOWFLAKE = "\U000F0717", *HEAT_COOL = "\U000F1A79", *AUTO = "\U000F1B17", *DRY = "\U000F058E", *FAN = "\U000F0210";
constexpr const char *BLINDS_OPEN = "\U000F1011", *BLINDS = "\U000F00AC", *MORE = "\U000F01D8";
// A cover card's swap key and a cover group's key (firmware 0.57.0): the slats (blinds-horizontal), the blind (roller-shade).
constexpr const char *SLATS = "\U000F1A2B", *SHADE = "\U000F1A6B";
// A light group's key (lightbulb-group), on the colour card and, for a group that only dims or switches, the light card.
constexpr const char *LAMPS = "\U000F1253";
}
enum Command {
  NONE = 0, COVER_OPEN, COVER_STOP, COVER_CLOSE, VACUUM_START, VACUUM_PAUSE, VACUUM_STOP, VACUUM_DOCK,
  MEDIA_PREVIOUS, MEDIA_PLAY_PAUSE, MEDIA_NEXT, MEDIA_MUTE, TIMER_START, TIMER_PAUSE, TIMER_CANCEL,
  HVAC_MODE, SELECT_PREVIOUS, SELECT_NEXT, RUN, TOGGLE, STEP_DOWN, STEP_UP,
  COVER_OPEN_TILT, COVER_STOP_TILT, COVER_CLOSE_TILT,
  OPEN_CARD,  // "…": the modes that did not fit are on the card (firmware 0.3.1+)
  RANGE_SWITCH  // the chip between a range thermostat's - and +: heat or cool is the end they move (firmware 0.19.0)
};
struct Key { const char *icon = ""; int command = NONE; std::string arg; bool checked = false, disabled = false; };
struct Action { std::string service, key, value; std::string key2 = {}, value2 = {}; bool valid() const { return !service.empty(); } };
using runtime_tiles::Tile;
// A humidifier (firmware 0.42.0+) is drawn with a thermostat's parts: the humidity it is set to between - and +, its
// modes as the mode bar and the card's mode keys, and its circle or power key switches it. `thermostat` names both.
inline bool humidifier(const Tile &t) { return t.domain() == "humidifier"; }
inline bool thermostat(const Tile &t) { return t.domain() == "climate" || humidifier(t); }
// Whether a list of choices Home Assistant sends is one its own cards show: the flag that goes with the list must be in
// supported_features (more-info-humidifier, more-info-vacuum, more-info-remote). An integration may keep sending a
// list for a feature the device lacks or that is switched off; the screen then keeps none of it (page_receiver.cpp),
// so no tile, row or card offers it. `list` is Home Assistant's name of the attribute.
inline bool list_supported(const std::string &list, uint32_t supported) {
  if (list == "available_modes") return supported & feature::HUMIDIFIER_MODES;
  if (list == "fan_speed_list") return supported & feature::VACUUM_FAN_SPEED;
  if (list == "activity_list") return supported & feature::REMOTE_ACTIVITY;
  return true;
}
// A text of Home Assistant (text, input_text; docs/TEXT_ENTITY.md): its state is its value, any text up to 255
// characters, an empty one included. The tile shows it as it is, never as a state word, and a password as a dot per
// character, as Home Assistant's own field does. "unknown" (no value yet) and "unavailable" are state words as anywhere.
inline bool text_entity(const std::string &domain) { return domain == "text" || domain == "input_text"; }
// The most bytes of a text's value the screen keeps: Home Assistant's 255 characters, each at most four bytes.
constexpr size_t TEXT_BYTES = 1020;
inline bool text_value(const Tile &t) { return text_entity(t.domain()) && t.state != "unknown" && t.available(); }
inline std::string text_shown(const Tile &t) {
  if (!t.secret) return t.state;
  std::string dots;
  for (unsigned char c : t.state) if ((c & 0xC0) != 0x80) dots += "\xE2\x80\xA2";  // a dot (U+2022) per character
  return dots;
}

// Panel kinds: keys (a row of pill buttons), stepper (-/+ pill), slider, toggle, run.
inline bool is_key_row(const std::string &c) { return c == "buttons" || c == "playback" || c == "chevrons"; }
inline bool is_slider(const std::string &c) { return c == "volume" || c == "brightness" || c == "speed" || c == "position" || c == "slider"; }
// Whether a type has this direct control (catalogue/<type>.yaml `controls`, tile_catalogue.h CONTROLS): a panel is
// drawn only for a control of the tile's own type.
inline bool has_control(const std::string &domain, const std::string &key) {
  for (const auto &control : tile_catalogue::CONTROLS)
    if (domain == control.domain && key == control.key) return true;
  return false;
}
// The slider "a small slider on the tile" asks for, per domain: what a light, a fan, a blind, a player or a
// number has to slide, the control the catalogue names (`inline: {control}`, tile_catalogue.h INLINE). A double-width
// card draws it as the panel's slider beside the name; a domain without one (a switch) has no small slider either.
inline std::string inline_kind(const std::string &domain) {
  for (const auto &slider : tile_catalogue::INLINE)
    if (domain == slider.domain) return slider.key;
  return {};
}
// The extra slat choice lives in the existing controls field. The primary group
// stays independent, including when capabilities or the tile size change.
inline bool cover_tilt_selected(const Tile &t) {
  return t.domain()=="cover" && (t.controls=="tilt"||t.controls=="buttons_tilt"||t.controls=="position_tilt");
}
// A climate's second group (firmware 0.3.1+): the mode keys under the setpoint, where a taller card has the room.
inline bool climate_modes_selected(const Tile &t) {
  return thermostat(t) && t.controls=="setpoint_mode";
}
// A player's volume over its playback keys (Home Assistant's two media tile features stacked), where a taller card has
// the room: the keys are its first group, the volume slider the second.
inline bool media_volume_selected(const Tile &t) {
  return t.domain()=="media_player" && t.controls=="volume_playback";
}
// A select's "stepper" is a pair of chevron keys; numbers and climate get the -/+ pill.
inline std::string panel_kind(const Tile &t) {
  auto c = t.controls, d = t.domain();
  if(d=="cover"){if(c=="tilt")return {};if(c=="buttons_tilt")return "buttons";if(c=="position_tilt")return "position";}
  if((d=="climate"||d=="humidifier")&&c=="setpoint_mode")return "setpoint";
  if(d=="media_player"&&c=="volume_playback")return "playback";
  // A light's presets (module light_presets): with the slider over them on a card with a second row, else the keys alone.
  if(d=="light"&&c=="brightness_presets")return t.row_span()>1?c:"presets";
  // The small slider of a wide card is that domain's slider: the manager sends no control set beside it
  // (resolve_controls), so the kind comes from the domain.
  if (c.empty() && t.inline_control == "slider") return inline_kind(d);
  if (c == "stepper" && (d == "select" || d == "input_select")) return "chevrons";
  return c;
}
// Home Assistant's colour for a climate mode (the card and its mode keys use it).
inline uint32_t mode_color(const std::string &mode) {
  using namespace theme::ha;
  if (mode == "heat") return DEEP_ORANGE;
  if (mode == "cool") return BLUE;
  if (mode == "heat_cool") return AMBER;
  if (mode == "auto") return GREEN;
  if (mode == "fan_only") return CYAN;
  if (mode == "dry") return ORANGE;
  return GREY;
}
// Binary sensor classes Home Assistant draws red while they are on (its --state-binary_sensor-<class>-on-color): an
// alarm, a problem, a low battery, an unlocked lock. header_bar.ALARM_CLASSES gives the top bar the same list.
inline bool alarm_class(const std::string &device_class) {
  for (const char *alarm : {"battery", "carbon_monoxide", "gas", "heat", "lock", "moisture", "problem", "safety", "smoke",
                            "sound", "tamper"})
    if (device_class == alarm) return true;
  return false;
}
// Home Assistant's weather conditions (weather/const.py ATTR_CONDITION_*), named once: every colour of a condition in the
// firmware, the tile's and the card's, asks this table, so no two of them can disagree on what "snowy-rainy" is.
enum class Weather : uint8_t { SUNNY, CLEAR_NIGHT, PARTLY_CLOUDY, CLOUDY, FOG, RAINY, POURING, SNOWY, SNOWY_RAINY, HAIL,
                               LIGHTNING, LIGHTNING_RAINY, WINDY, EXCEPTIONAL, UNKNOWN };
inline Weather weather_kind(const std::string &condition) {
  if (condition == "sunny") return Weather::SUNNY;
  if (condition == "clear-night") return Weather::CLEAR_NIGHT;
  if (condition == "partlycloudy") return Weather::PARTLY_CLOUDY;
  if (condition == "cloudy") return Weather::CLOUDY;
  if (condition == "fog") return Weather::FOG;
  if (condition == "rainy") return Weather::RAINY;
  if (condition == "pouring") return Weather::POURING;
  if (condition == "snowy") return Weather::SNOWY;
  if (condition == "snowy-rainy") return Weather::SNOWY_RAINY;
  if (condition == "hail") return Weather::HAIL;
  if (condition == "lightning") return Weather::LIGHTNING;
  if (condition == "lightning-rainy") return Weather::LIGHTNING_RAINY;
  if (condition == "windy" || condition == "windy-variant") return Weather::WINDY;
  if (condition == "exceptional") return Weather::EXCEPTIONAL;
  return Weather::UNKNOWN;
}
// Home Assistant's colour for a weather condition (--state-weather-<condition>-color), the tile's state colour; a
// condition it has none for takes its --state-active-color.
inline uint32_t weather_color(const std::string &condition) {
  using namespace theme::ha;
  switch (weather_kind(condition)) {
    case Weather::SUNNY: return AMBER;
    case Weather::CLEAR_NIGHT: return DEEP_PURPLE;
    case Weather::PARTLY_CLOUDY: return BLUE_GREY;
    case Weather::CLOUDY: return LIGHT_GREY;
    case Weather::FOG: return GREY;
    case Weather::RAINY: return BLUE;
    case Weather::POURING: return INDIGO;
    case Weather::SNOWY: return ICE;
    case Weather::SNOWY_RAINY: return LIGHT_BLUE;
    case Weather::HAIL: return CYAN;
    case Weather::LIGHTNING: return YELLOW;
    case Weather::LIGHTNING_RAINY: return LIME;
    case Weather::WINDY: return GREEN;
    case Weather::EXCEPTIONAL: return RED;
    case Weather::UNKNOWN: return AMBER;
  }
  return AMBER;
}
// The sky of a condition on the weather card and in its chart (theme::ha SUNNY, RAIN, ...): softer than the tile's
// state colour, a few conditions to a colour, and the same on the card's icon as on the chart's marks beside it. What
// falls (rain, snow, hail, a bolt) is drawn in this colour too.
inline uint32_t weather_sky(const std::string &condition) {
  namespace h = theme::ha;
  switch (weather_kind(condition)) {
    case Weather::SUNNY: return h::SUNNY;
    case Weather::CLEAR_NIGHT: return h::NIGHT_SKY;
    case Weather::PARTLY_CLOUDY: return h::PARTLY_CLOUDY;
    case Weather::RAINY: case Weather::POURING: return h::RAIN;
    case Weather::SNOWY: case Weather::SNOWY_RAINY: case Weather::HAIL: return h::SNOW;
    case Weather::LIGHTNING: case Weather::LIGHTNING_RAINY: return h::LIGHTNING;
    default: return h::CLOUDY;
  }
}
inline bool weather_falls(const std::string &condition) {
  switch (weather_kind(condition)) {
    case Weather::RAINY: case Weather::POURING: case Weather::SNOWY: case Weather::SNOWY_RAINY: case Weather::HAIL:
    case Weather::LIGHTNING: case Weather::LIGHTNING_RAINY: return true;
    default: return false;
  }
}
// LVGL's lv_color_hsv_to_rgb (lv_color.c, LVGL 9) step for step, free of LVGL so the tests can reach it: a lamp's
// colour comes out the same on its tile and on its group's lamp page, to the last bit.
inline uint32_t hsv_rgb(unsigned h, unsigned s, unsigned v) {
  h = h * 255 / 360; s = s * 255 / 100; v = v * 255 / 100;
  if (s == 0) return (v << 16) | (v << 8) | v;
  const unsigned region = h / 43, remainder = (h - region * 43) * 6;
  const unsigned p = (v * (255 - s)) >> 8, q = (v * (255 - ((s * remainder) >> 8))) >> 8,
                 t = (v * (255 - ((s * (255 - remainder)) >> 8))) >> 8;
  unsigned r, g, b;
  switch (region) {
    case 0: r = v; g = t; b = p; break;
    case 1: r = q; g = v; b = p; break;
    case 2: r = p; g = v; b = t; break;
    case 3: r = p; g = q; b = v; break;
    case 4: r = t; g = p; b = v; break;
    default: r = v; g = p; b = q; break;
  }
  return ((r & 255) << 16) | ((g & 255) << 8) | (b & 255);
}
// A lamp's own colour while it is on, through Home Assistant's contrast rule (hui-tile-card._computeStateColor,
// firmware 0.2.98+): anything under 40 % saturation is lifted to 40 %, or a pale bulb paints in a colour that is no
// colour. Under 10 % there is nothing left to lift, and a white bulb keeps the amber of a lamp that is on. The tile
// and the lamp page of a group (firmware 0.4.0+) both ask here.
inline uint32_t lamp_color(int hue, int saturation) {
  if (saturation < 10) return theme::ha::AMBER;
  return hsv_rgb(static_cast<unsigned>(((hue % 360) + 360) % 360), static_cast<unsigned>(std::min(100, std::max(40, saturation))), 100);
}
// The colour a lamp's own controls take: its colour where Home Assistant names one (lamp_color), else the amber of a
// lamp that is on. The tile's face and the colour card's brightness row both ask here, so a lamp is one colour on
// its tile and on its card (Home Assistant's ha-state-control-light-brightness takes the light's rgb_color the same way).
inline uint32_t lamp_accent(const Tile &t) { return t.has_hs_color ? lamp_color(t.hue, t.saturation) : theme::ha::AMBER; }
// The pale track under a lamp's brightness fill on a card: amber's own for an amber lamp, else the tile's tint of the
// lamp's colour. The lamp page of a group and the colour card's brightness row both ask here.
inline uint32_t lamp_track(uint32_t color) { return color == theme::ha::AMBER ? theme::hex(theme::AMBER_TRACK) : theme::tint(color, 51); }
// The colour of a tile while Home Assistant calls it active (Tile::active; anything inactive is grey): its
// stateColorCss() (frontend src/common/entity/state_color.ts) for the domains it colours by state, and a colour of
// our own per kind for those it draws in one neutral blue, such as scenes, selects, numbers and sensors (0.2.3).
// A state Home Assistant has no colour of its own for takes its --state-active-color, amber (firmware 0.2.71+).
// Colours set in a Lovelace card or theme are no entity attributes and never reach the screen.
inline uint32_t accent(const Tile &t) {
  using namespace theme::ha;
  const auto d = t.domain();
  if (d == "binary_sensor") return alarm_class(t.device_class) ? RED : AMBER;
  // An automation and a remote have no colour of their own in Home Assistant: on (or running, when a tap runs an
  // automation) is --state-active-color.
  if (d == "light" || d == "switch" || d == "input_boolean" || d == "script" || d == "automation" || d == "remote" || d == "timer" || d == "camera") return AMBER;
  if (d == "climate") { const uint32_t c = mode_color(t.state); return c == GREY ? AMBER : c; }
  if (d == "vacuum") return t.state == "error" ? RED : TEAL;
  if (d == "fan") return CYAN;
  // A humidifier is Home Assistant's blue while it is on (--state-humidifier-on-color), drying or humidifying alike.
  if (d == "humidifier") return BLUE;
  if (d == "cover" || d == "scene") return PURPLE;
  if (d == "media_player") return LIGHT_BLUE;
  if (d == "select" || d == "input_select") return INDIGO;
  if (d == "number" || d == "input_number") return TEAL;
  if (d == "weather") return weather_color(t.state);
  // A calendar is Home Assistant's active amber while an event runs (inactive is grey, as every tile).
  if (d == "calendar") return AMBER;
  if (d == "sun") return t.state == "above_horizon" ? AMBER : INDIGO;
  // At home green; in another zone blue (--state-person-active-color).
  if (d == "person") return t.state == "home" ? GREEN : BLUE;
  // An alarm panel: armed green, the delays orange, going off red (--state-alarm_control_panel-*-color).
  if (d == "alarm_control_panel") return alarm_panel::color(t.state);
  // A lock: locked green, moving orange, unlocked, open or jammed red (--state-lock-*-color).
  if (d == "lock") return lock_panel::color(t.state);
  if (d == "sensor") {
    // A battery by its charge, as Home Assistant's battery_color.ts: green from 70 %, orange from 30 %, red below.
    if (t.device_class == "battery") {
      char *end = nullptr;
      const float charge = std::strtof(t.state.c_str(), &end);
      if (end != t.state.c_str() && *end == '\0' && std::isfinite(charge)) return charge >= 70 ? GREEN : charge >= 30 ? ORANGE : RED;
    }
    if (t.unit == "lx") return AMBER;
    if (t.unit == "°C" || t.unit == "°F") return DEEP_ORANGE;
    if (t.unit == "kWh" || t.unit == "Wh") return PURPLE;
    if (t.unit == "%") return TEAL;
  }
  return BLUE;
}
inline const char *mode_icon(const std::string &mode) {
  if (mode == "off") return glyph::POWER;
  if (mode == "heat") return glyph::FIRE;
  if (mode == "cool") return glyph::SNOWFLAKE;
  if (mode == "heat_cool") return glyph::HEAT_COOL;
  if (mode == "auto") return glyph::AUTO;
  if (mode == "dry") return glyph::DRY;
  return glyph::FAN;
}
// Covers that move sideways get the horizontal arrows, like Home Assistant.
inline bool sideways_cover(const std::string &device_class) {
  return device_class == "curtain" || device_class == "awning" || device_class == "door" || device_class == "gate";
}
inline float numeric_state(const Tile &t) {
  char *end; float value = std::strtof(t.state.c_str(), &end);
  return end != t.state.c_str() && std::isfinite(value) ? value : NAN;
}
// Value the -/+ pill edits: the climate setpoint or the number itself.
inline float edit_target(const Tile &t) { return thermostat(t) ? t.target : numeric_state(t); }
// A thermostat that keeps the room between two temperatures (firmware 0.19.0), decided as Home Assistant's thermostat
// card decides it (ha-state-control-climate-temperature): a single target it supports and reports comes first; else a
// range it supports (feature 2) with both ends reported.
inline bool climate_range(const Tile &t) {
  if (t.domain() != "climate" || ((t.supported & feature::CLIMATE_TEMPERATURE) && std::isfinite(t.target))) return false;
  return (t.supported & feature::CLIMATE_RANGE) && std::isfinite(t.extra().target_low) && std::isfinite(t.extra().target_high);
}
// Which end of the range the climate card's -/+ moves.
constexpr uint8_t RANGE_LOW = 1, RANGE_HIGH = 2;
// An end of the range as the screen shows it: what the finger set while it is on its way, else what Home Assistant says.
inline float range_end(const Tile &t, uint8_t end) {
  if (end == RANGE_HIGH) return std::isfinite(t.edit_high) ? t.edit_high : t.extra().target_high;
  return std::isfinite(t.edit_value) ? t.edit_value : t.extra().target_low;
}
inline float edit_step(const Tile &t) {
  float step = t.step;
  if (!std::isfinite(step) || step <= 0) step = t.domain() == "climate" ? 0.5f : 1.0f;
  return step;
}
// One step up or down, snapped to the entity's grid and kept inside its range.
inline float step_value(float current, float step, float minimum, float maximum, int direction) {
  if (!std::isfinite(step) || step <= 0) step = 1;
  bool has_min = std::isfinite(minimum), has_max = std::isfinite(maximum) && (!has_min || maximum >= minimum);
  float origin = has_min ? minimum : 0;
  if (!std::isfinite(current)) current = has_min ? minimum : 0;
  float next = origin + std::round((current + direction * step - origin) / step) * step;
  if (has_min) next = std::fmax(next, minimum);
  if (has_max) next = std::fmin(next, maximum);
  return next;
}
// Whole degrees when the entity steps by whole units, one decimal otherwise, with the language's decimal mark.
inline std::string format_value(float value, float step, const char *suffix) {
  if (!std::isfinite(value)) return "--";
  return screen_text::decimal(value, step >= 1 ? 0 : 1) + suffix;
}
// A temperature a thermostat reports, written as Home Assistant writes the number it sends: 73°, 21.5°, 21.25°
// (firmware 0.19.0; before, always one decimal, "73.0°").
inline std::string temperature_text(float value) {
  int digits = 0;
  for (float scaled = value; digits < 2 && std::fabs(scaled - std::round(scaled)) > 0.01f; scaled *= 10) ++digits;
  return screen_text::decimal(value, digits) + "°";
}
// A humidity, as Home Assistant writes it beside a humidifier: whole, or with the one decimal a sensor sends (45.5%).
inline std::string humidity_text(float value) {
  if (std::fabs(value - std::round(value)) < 0.05f) return screen_text::percent(static_cast<int>(std::lround(value)));
  return screen_text::decimal(value, 1) + screen_text::percent_sign();
}
// Whether a tile's second line was chosen by hand (firmware 0.2.90+): Nothing, its own text or a value of the
// entity. Empty and "auto" are the line the screen works out itself, and so is a choice this screen cannot read.
inline bool subtitle_by_hand(const std::string &choice) {
  return choice == "none" || choice.compare(0, 5, "text:") == 0 || choice.compare(0, 5, "attr:") == 0;
}
// The battery a vacuum's own status line ends on ("Docked / 100 %"), the end that stays readable in a narrow tile.
// Only that line carries it: a line chosen by hand is that line alone, and Nothing is nothing (#293).
inline std::string vacuum_tail(const Tile &t) {
  if (t.domain() != "vacuum" || !std::isfinite(t.battery) || subtitle_by_hand(t.subtitle)) return {};
  return " / " + screen_text::percent(static_cast<int>(t.battery));
}
// What a thermostat measures, in its own unit: degrees, or a humidifier's humidity.
inline std::string reading_text(const Tile &t, float value) { return humidifier(t) ? humidity_text(value) : temperature_text(value); }
// The suffix of the number a thermostat is set to.
inline const char *setpoint_suffix(const Tile &t) { return humidifier(t) ? screen_text::percent_sign() : "°"; }
// Home Assistant's word for a climate fan ('f') or swing ('s') setting that Home Assistant names itself ("low" is
// "Laag" in Dutch); an integration's own mode reads as its name ("fan_only" -> "Fan only").
inline std::string climate_setting_text(char kind, std::string raw) {
  using namespace screen_text;
  struct Word { const char *value; uint16_t id; };
  static const Word fan[] = {{"auto", txt::ha_climate_fan_auto}, {"low", txt::ha_climate_fan_low},
                             {"medium", txt::ha_climate_fan_medium}, {"high", txt::ha_climate_fan_high},
                             {"middle", txt::ha_climate_fan_middle}, {"focus", txt::ha_climate_fan_focus},
                             {"diffuse", txt::ha_climate_fan_diffuse}, {"top", txt::ha_climate_fan_top},
                             {"on", txt::ha_climate_fan_on}, {"off", txt::ha_climate_fan_off}};
  static const Word swing[] = {{"on", txt::ha_climate_swing_on}, {"off", txt::ha_climate_swing_off},
                               {"both", txt::ha_climate_swing_both}, {"vertical", txt::ha_climate_swing_vertical},
                               {"horizontal", txt::ha_climate_swing_horizontal}};
  if (kind == 'f') { for (const auto &w : fan) if (raw == w.value) return tr(w.id); }
  if (kind == 's') { for (const auto &w : swing) if (raw == w.value) return tr(w.id); }
  for (char &c : raw) if (c == '_') c = ' ';
  if (!raw.empty() && raw[0] >= 'a' && raw[0] <= 'z') raw[0] = static_cast<char>(raw[0] - 'a' + 'A');
  return raw;
}
inline const char *climate_mode_text(const std::string &mode) {
  if (mode == "off") return screen_text::tr(screen_text::txt::ha_climate_off);
  if (mode == "heat") return screen_text::tr(screen_text::txt::ha_climate_heat);
  if (mode == "cool") return screen_text::tr(screen_text::txt::ha_climate_cool);
  if (mode == "heat_cool") return screen_text::tr(screen_text::txt::ha_climate_heat_cool);
  if (mode == "auto") return screen_text::tr(screen_text::txt::ha_climate_auto);
  if (mode == "dry") return screen_text::tr(screen_text::txt::ha_climate_dry);
  if (mode == "fan_only") return screen_text::tr(screen_text::txt::ha_climate_fan_only);
  return mode.c_str();
}
inline const char *climate_action_text(const std::string &action) {
  if (action == "heating") return screen_text::tr(screen_text::txt::ha_hvac_action_heating);
  if (action == "cooling") return screen_text::tr(screen_text::txt::ha_hvac_action_cooling);
  if (action == "idle") return screen_text::tr(screen_text::txt::ha_hvac_action_idle);
  if (action == "off") return screen_text::tr(screen_text::txt::ha_hvac_action_off);
  if (action == "drying") return screen_text::tr(screen_text::txt::ha_hvac_action_drying);
  if (action == "fan") return screen_text::tr(screen_text::txt::ha_hvac_action_fan);
  if (action == "preheating") return screen_text::tr(screen_text::txt::ha_hvac_action_preheating);
  if (action == "defrosting") return screen_text::tr(screen_text::txt::ha_hvac_action_defrosting);
  return "";
}
// ---- The climate card (firmware 0.2.80) ----
// One computed card for every board: what a thermostat can be set to, taken from Home Assistant's own
// attributes. The drawing is climate_card.h (where the parts go) and runtime_tiles.h (the widgets).
inline std::string lower_case(std::string value) {
  for (char &c : value) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
  return value;
}
// The items of a JSON list Home Assistant sent, at most `limit`.
inline std::vector<std::string> list_values(const std::string &json, unsigned limit) {
  std::vector<std::string> values;
  for (unsigned i = 0; i < limit; ++i) {
    std::string item = screen_input::list_item(json, i);
    if (item.empty()) break;
    values.push_back(item);
  }
  return values;
}
// A thermostat is off when Home Assistant says its mode is off (or says nothing at all).
inline bool climate_off(const Tile &t) {
  if (humidifier(t)) return t.state != "on";
  const std::string mode = lower_case(t.state);
  return mode == "off" || mode.empty() || mode == "unknown" || mode == "unavailable";
}
// What the power key of a thermostat does now (the card's key in the top bar and the circle of its tile), and whether
// there is one: a key exists only while it can do something. While the device runs it turns it off, with
// climate.turn_off where the entity has TURN_OFF, else by the mode "off" where hvac_modes lists it (what Home
// Assistant's own turn_off falls back to); while it is off it turns it on with climate.turn_on, which needs TURN_ON,
// since which mode to start is Home Assistant's to know (the mode keys switch it on otherwise). A humidifier's on and
// off have no flag.
enum class ClimatePower : uint8_t { NONE, TURN_OFF, MODE_OFF, TURN_ON };
inline ClimatePower climate_power(const Tile &t) {
  if (humidifier(t)) return climate_off(t) ? ClimatePower::TURN_ON : ClimatePower::TURN_OFF;
  if (climate_off(t)) return (t.supported & feature::CLIMATE_ON) ? ClimatePower::TURN_ON : ClimatePower::NONE;
  if (t.supported & feature::CLIMATE_OFF) return ClimatePower::TURN_OFF;
  for (unsigned i = 0; i < 8; ++i) {
    const std::string mode = lower_case(screen_input::list_item(t.extra().hvac_modes, i));
    if (mode.empty()) break;
    if (mode == "off") return ClimatePower::MODE_OFF;
  }
  return ClimatePower::NONE;
}
// Whether the card has its box with the temperature between - and +: only where there is a temperature to set, one
// (TARGET_TEMPERATURE) or a range (TARGET_TEMPERATURE_RANGE), as Home Assistant's card draws its keys
// (ha-state-control-climate-temperature). Without either, the line under the name says what the device does and the
// temperature it measures, which is what Home Assistant shows in that case, and the modes and rows close up.
inline bool climate_setpoint(const Tile &t) {
  return humidifier(t) || (t.supported & (feature::CLIMATE_TEMPERATURE | feature::CLIMATE_RANGE));
}
// The icon of a mode, as Home Assistant's own thermostat card draws it.
inline const char *climate_mode_icon(const std::string &mode) {
  if (mode == "heat") return glyph::FIRE;
  if (mode == "cool") return glyph::SNOWFLAKE;
  if (mode == "heat_cool") return glyph::HEAT_COOL;
  if (mode == "auto") return glyph::AUTO;
  if (mode == "dry") return glyph::DRY;
  if (mode == "fan_only") return glyph::FAN;
  return glyph::POWER;
}
// A humidifier's modes are its own (normal, eco, away, ... or an integration's words), apart from on and off: the mode it
// is in is an attribute, not its state. Home Assistant's icon and word for the ones it names; another keeps its name
// and Home Assistant's default icon.
inline const char *humidifier_mode_icon(const std::string &mode) {
  if (mode == "normal") return "\U000F058E";        // water-percent
  if (mode == "eco") return "\U000F032A";           // leaf
  if (mode == "away") return "\U000F0B53";          // account-arrow-right
  if (mode == "boost") return "\U000F14DE";         // rocket-launch
  if (mode == "comfort") return "\U000F04B9";       // sofa
  if (mode == "home") return "\U000F02DC";          // home
  if (mode == "sleep") return "\U000F0904";         // power-sleep
  if (mode == "auto") return "\U000F18F2";          // refresh-auto
  if (mode == "baby") return "\U000F068F";          // baby-carriage
  return "\U000F09DE";                              // circle-medium
}
inline std::string humidifier_mode_text(const std::string &mode) {
  using namespace screen_text;
  if (mode == "normal") return tr(txt::ha_humidifier_mode_normal);
  if (mode == "eco") return tr(txt::ha_humidifier_mode_eco);
  if (mode == "away") return tr(txt::ha_humidifier_mode_away);
  if (mode == "boost") return tr(txt::ha_humidifier_mode_boost);
  if (mode == "comfort") return tr(txt::ha_humidifier_mode_comfort);
  if (mode == "home") return tr(txt::ha_humidifier_mode_home);
  if (mode == "sleep") return tr(txt::ha_humidifier_mode_sleep);
  if (mode == "auto") return tr(txt::ha_humidifier_mode_auto);
  if (mode == "baby") return tr(txt::ha_humidifier_mode_baby);
  return mode;
}
// Whether Home Assistant names every mode the humidifier lists, so each has an icon of its own: the card shows them as
// round keys with those icons. A mode of the integration's own has only Home Assistant's default dot, so a humidifier
// with one shows its modes as a row of their words instead (climate_rows), as Home Assistant's mode list writes them.
inline bool humidifier_named_modes(const Tile &t) {
  for (const auto &mode : list_values(t.extra().hvac_modes, 8))
    if (std::string(humidifier_mode_icon(mode)) == "\U000F09DE") return false;
  return true;
}
inline const char *humidifier_action_text(const std::string &action) {
  using namespace screen_text;
  if (action == "humidifying") return tr(txt::ha_humidifier_action_humidifying);
  if (action == "drying") return tr(txt::ha_humidifier_action_drying);
  if (action == "idle") return tr(txt::ha_humidifier_action_idle);
  if (action == "off") return tr(txt::ha_humidifier_action_off);
  return "";
}
// The mode a thermostat is in: a climate's state, a humidifier's `mode`.
inline std::string current_mode(const Tile &t) { return humidifier(t) ? t.extra().humidifier_mode : lower_case(t.state); }
// The icon and the words of a mode, for either.
inline const char *thermostat_mode_icon(const Tile &t, const std::string &mode) { return humidifier(t) ? humidifier_mode_icon(mode) : climate_mode_icon(mode); }
inline std::string thermostat_mode_text(const Tile &t, const std::string &mode) { return humidifier(t) ? humidifier_mode_text(mode) : std::string(climate_mode_text(mode)); }
// The modes the card offers, in Home Assistant's order, without "off": the power key already does that one.
// A device that reports no modes at all still shows the one it is in, so the card is never empty.
inline std::vector<std::string> climate_modes(const Tile &t) {
  std::vector<std::string> modes;
  if (humidifier(t) && !humidifier_named_modes(t)) return modes;   // the row of words has them (climate_rows)
  if (humidifier(t)) {
    // As the integration lists them (available_modes), and the one it is in when it lists none.
    for (const auto &mode : list_values(t.extra().hvac_modes, 8)) modes.push_back(mode);
    if (modes.empty() && !t.extra().humidifier_mode.empty()) modes.push_back(t.extra().humidifier_mode);
    return modes;
  }
  for (const auto &raw : list_values(t.extra().hvac_modes, 8)) {
    const std::string mode = lower_case(raw);
    if (mode != "off") modes.push_back(mode);
  }
  if (modes.empty() && !climate_off(t)) modes.push_back(lower_case(t.state));
  return modes;
}
// One row of settings under the modes: the fan and the swing, each with the entity's own choices, in its own
// order and in Home Assistant's words. 'f' and 's' are what a tap reports back. A row needs its flag in
// supported_features and a list with something in it, as Home Assistant's own card asks: an integration may keep
// listing swing_modes for a device without louvres, or have the feature switched off.
struct ClimateRow {
  char kind = 0;
  const char *icon = "";
  std::vector<std::string> values, labels;
  std::string current;
};
inline std::vector<ClimateRow> climate_rows(const Tile &t) {
  std::vector<ClimateRow> rows;
  const auto &x = t.extra();
  if (humidifier(t)) {
    if (humidifier_named_modes(t)) return rows;
    auto values = list_values(x.hvac_modes, 6);
    if (values.size() < 2) return rows;
    ClimateRow out;
    out.kind = 'm';
    out.icon = "\U000F058E";   // water-percent: the row is the humidifier's, whichever mode it is in
    out.current = x.humidifier_mode;
    for (const auto &value : values) out.labels.push_back(humidifier_mode_text(value));
    out.values = std::move(values);
    rows.push_back(std::move(out));
    return rows;
  }
  const struct { char kind; uint32_t flag; const char *icon; const std::string &modes; const std::string &current; } wanted[] = {
      {'f', feature::CLIMATE_FAN, glyph::FAN, x.fan_modes, x.fan_mode},
      {'s', feature::CLIMATE_SWING, "\U000F1C91", x.swing_modes, x.swing_mode},
  };
  for (const auto &row : wanted) {
    if (!(t.supported & row.flag)) continue;
    auto values = list_values(row.modes, 6);
    if (values.empty()) continue;
    ClimateRow out;
    out.kind = row.kind;
    out.icon = row.icon;
    out.current = row.current;
    for (const auto &value : values) out.labels.push_back(climate_setting_text(row.kind, value));
    out.values = std::move(values);
    rows.push_back(std::move(out));
  }
  return rows;
}
// What a tap on a row sends.
inline Action climate_row_action(char kind, const std::string &value) {
  if (kind == 'm') return {"humidifier.set_mode", "mode", value};
  if (kind == 'f') return {"climate.set_fan_mode", "fan_mode", value};
  return {"climate.set_swing_mode", "swing_mode", value};
}
// The line under the name: what the device is doing (or its mode), the temperature it measures and the
// humidity it reports. `brief` is the form for glass with no room for a line of its own, where the line moves
// under the setpoint: the temperature without the word before it, and no humidity.
inline std::string climate_card_status(const Tile &t, bool brief = false) {
  if (!t.available()) return screen_text::tr(screen_text::txt::ha_unavailable);
  if (humidifier(t)) {
    // What it is doing (Home Assistant's action, off while it is off), else On or Off, and the humidity it measures.
    std::string status = humidifier_action_text(climate_off(t) ? std::string("off") : t.extra().hvac_action);
    if (status.empty()) status = screen_text::tr(climate_off(t) ? screen_text::txt::ha_off : screen_text::txt::ha_on);
    if (std::isfinite(t.current)) {
      const std::string value = humidity_text(t.current);
      status += " · " + (brief ? value : screen_text::fill(screen_text::txt::climate_now, "value", value));
    }
    return status;
  }
  std::string status = climate_off(t) ? std::string(screen_text::tr(screen_text::txt::ha_off))
                                      : std::string(climate_action_text(lower_case(t.extra().hvac_action)));
  if (status.empty()) status = climate_mode_text(lower_case(t.state));
  if (std::isfinite(t.current)) {
    const std::string value = temperature_text(t.current);
    status += " · " + (brief ? value : screen_text::fill(screen_text::txt::climate_now, "value", value));
  }
  if (!brief && std::isfinite(t.humidity)) status += " · " + screen_text::percent(static_cast<int>(std::lround(t.humidity)));
  return status;
}
// ---- A thermostat tile's own line (firmware 0.68.0) ----
// What a thermostat tile says under its name while its second line is Automatic: the parts the tile names
// ("show:mode,target,now" in its second line, the inspector's switches), in this order, joined by " · ": its mode
// (Cool), what it is doing (Home Assistant's hvac_action: Cooling), the temperature it is set to (19°, or a range) and
// the room's ("Now 22.5°"). Without a choice it says the mode, the target and the room's temperature. An airco that is
// off says Off and, when chosen, the room's temperature: a temperature to reach means nothing then. Where the tile's own
// -/+ shows the target, the line leaves it out. A screen before 0.68.0 reads "show:" as Automatic: its own line.
constexpr unsigned CLIMATE_PART_MODE = 1, CLIMATE_PART_ACTION = 2, CLIMATE_PART_TARGET = 4, CLIMATE_PART_NOW = 8;
constexpr unsigned CLIMATE_PARTS_DEFAULT = CLIMATE_PART_MODE | CLIMATE_PART_TARGET | CLIMATE_PART_NOW;
inline unsigned climate_parts(const std::string &choice) {
  if (choice.compare(0, 5, "show:") != 0) return CLIMATE_PARTS_DEFAULT;
  unsigned parts = 0;
  size_t at = 5;
  while (at <= choice.size()) {
    size_t end = choice.find(',', at);
    if (end == std::string::npos) end = choice.size();
    const std::string part = choice.substr(at, end - at);
    if (part == "mode") parts |= CLIMATE_PART_MODE;
    else if (part == "action") parts |= CLIMATE_PART_ACTION;
    else if (part == "target") parts |= CLIMATE_PART_TARGET;
    else if (part == "now") parts |= CLIMATE_PART_NOW;
    at = end + 1;
  }
  return parts;
}
// The temperature a thermostat is set to, as its tile line writes it: one number (19°), or a range (18 - 22°).
inline std::string climate_target_text(const Tile &t) {
  if (climate_range(t)) {
    std::string low = temperature_text(range_end(t, RANGE_LOW));
    low.resize(low.size() - std::strlen("°"));
    return low + " - " + temperature_text(range_end(t, RANGE_HIGH));
  }
  return std::isfinite(t.target) ? temperature_text(t.target) : std::string();
}
// The line itself. `stepper`: the tile's -/+ shows the target. `drop`: parts to leave out where the whole line has no
// room (a narrow tile: the room's temperature first, then the mode).
inline std::string climate_tile_line(const Tile &t, unsigned parts, bool stepper, unsigned drop = 0) {
  parts &= ~drop;
  std::string line;
  auto add = [&line](const std::string &part) { if (!part.empty()) line += (line.empty() ? "" : " · ") + part; };
  if (climate_off(t)) {
    add(climate_mode_text("off"));
  } else {
    if (parts & CLIMATE_PART_MODE) add(climate_mode_text(lower_case(t.state)));
    if (parts & CLIMATE_PART_ACTION) add(climate_action_text(lower_case(t.extra().hvac_action)));
    if ((parts & CLIMATE_PART_TARGET) && !stepper) add(climate_target_text(t));
  }
  if ((parts & CLIMATE_PART_NOW) && std::isfinite(t.current))
    add(screen_text::fill(screen_text::txt::climate_now, "value", temperature_text(t.current)));
  return line;
}
// What the line gives up where the whole of it has no room, each on a line of its own for the tile to try in turn
// (fit_value): first without the room's temperature, then without the mode as well, so the temperature it is set to
// stays readable beside a long word for the mode ("Verwarmen/koelen · 20°" on a narrow tile reads "20°"). Empty when
// there is nothing shorter to say.
inline std::string climate_tile_shorter(const Tile &t, unsigned parts, bool stepper) {
  const std::string whole = climate_tile_line(t, parts, stepper);
  std::string shorter, last = whole;
  for (unsigned drop : {CLIMATE_PART_NOW, CLIMATE_PART_NOW | CLIMATE_PART_MODE}) {
    const std::string line = climate_tile_line(t, parts, stepper, drop);
    if (line.empty() || line == last) continue;
    shorter += (shorter.empty() ? "" : "\n") + line;
    last = line;
  }
  return shorter;
}
inline const char *cover_state_text(const std::string &state) {
  if (state == "open") return screen_text::tr(screen_text::txt::ha_cover_open);
  if (state == "closed") return screen_text::tr(screen_text::txt::ha_cover_closed);
  if (state == "opening") return screen_text::tr(screen_text::txt::ha_cover_opening);
  if (state == "closing") return screen_text::tr(screen_text::txt::ha_cover_closing);
  return state.c_str();
}
inline const char *media_state_text(const std::string &state) {
  if (state == "playing") return screen_text::tr(screen_text::txt::ha_media_playing);
  if (state == "paused") return screen_text::tr(screen_text::txt::ha_media_paused);
  if (state == "idle") return screen_text::tr(screen_text::txt::ha_media_idle);
  if (state == "standby") return screen_text::tr(screen_text::txt::ha_media_standby);
  if (state == "buffering") return screen_text::tr(screen_text::txt::media_loading);
  if (state == "on") return screen_text::tr(screen_text::txt::ha_on);
  if (state == "off") return screen_text::tr(screen_text::txt::ha_off);
  return state.c_str();
}
// A binary sensor's state in Home Assistant's words for its device class: a door is Open or Closed, a leak sensor
// Wet or Dry, in the screen's language (screen.ha.binary, taken from Home Assistant's own translations). The add-on's
// header_bar.BINARY_STATES reads the same words from the same file for the top bar and the history card. Without a
// class, or with one this table lacks: On and Off.
struct BinaryWords { const char *device_class; uint16_t on, off; };
constexpr BinaryWords BINARY_WORDS[] = {
    {"battery", screen_text::txt::ha_binary_battery_on, screen_text::txt::ha_binary_battery_off},
    {"battery_charging", screen_text::txt::ha_binary_battery_charging_on, screen_text::txt::ha_binary_battery_charging_off},
    {"carbon_monoxide", screen_text::txt::ha_binary_carbon_monoxide_on, screen_text::txt::ha_binary_carbon_monoxide_off},
    {"cold", screen_text::txt::ha_binary_cold_on, screen_text::txt::ha_binary_cold_off},
    {"connectivity", screen_text::txt::ha_binary_connectivity_on, screen_text::txt::ha_binary_connectivity_off},
    {"door", screen_text::txt::ha_binary_door_on, screen_text::txt::ha_binary_door_off},
    {"garage_door", screen_text::txt::ha_binary_garage_door_on, screen_text::txt::ha_binary_garage_door_off},
    {"gas", screen_text::txt::ha_binary_gas_on, screen_text::txt::ha_binary_gas_off},
    {"heat", screen_text::txt::ha_binary_heat_on, screen_text::txt::ha_binary_heat_off},
    {"light", screen_text::txt::ha_binary_light_on, screen_text::txt::ha_binary_light_off},
    {"lock", screen_text::txt::ha_binary_lock_on, screen_text::txt::ha_binary_lock_off},
    {"moisture", screen_text::txt::ha_binary_moisture_on, screen_text::txt::ha_binary_moisture_off},
    {"motion", screen_text::txt::ha_binary_motion_on, screen_text::txt::ha_binary_motion_off},
    {"moving", screen_text::txt::ha_binary_moving_on, screen_text::txt::ha_binary_moving_off},
    {"occupancy", screen_text::txt::ha_binary_occupancy_on, screen_text::txt::ha_binary_occupancy_off},
    {"opening", screen_text::txt::ha_binary_opening_on, screen_text::txt::ha_binary_opening_off},
    {"plug", screen_text::txt::ha_binary_plug_on, screen_text::txt::ha_binary_plug_off},
    {"power", screen_text::txt::ha_binary_power_on, screen_text::txt::ha_binary_power_off},
    {"presence", screen_text::txt::ha_binary_presence_on, screen_text::txt::ha_binary_presence_off},
    {"problem", screen_text::txt::ha_binary_problem_on, screen_text::txt::ha_binary_problem_off},
    {"running", screen_text::txt::ha_binary_running_on, screen_text::txt::ha_binary_running_off},
    {"safety", screen_text::txt::ha_binary_safety_on, screen_text::txt::ha_binary_safety_off},
    {"smoke", screen_text::txt::ha_binary_smoke_on, screen_text::txt::ha_binary_smoke_off},
    {"sound", screen_text::txt::ha_binary_sound_on, screen_text::txt::ha_binary_sound_off},
    {"tamper", screen_text::txt::ha_binary_tamper_on, screen_text::txt::ha_binary_tamper_off},
    {"update", screen_text::txt::ha_binary_update_on, screen_text::txt::ha_binary_update_off},
    {"vibration", screen_text::txt::ha_binary_vibration_on, screen_text::txt::ha_binary_vibration_off},
    {"window", screen_text::txt::ha_binary_window_on, screen_text::txt::ha_binary_window_off},
};
inline const char *binary_state_text(const std::string &device_class, bool on) {
  for (const auto &words : BINARY_WORDS)
    if (device_class == words.device_class) return screen_text::tr(on ? words.on : words.off);
  return screen_text::tr(on ? screen_text::txt::ha_on : screen_text::txt::ha_off);
}
// Status line beside a control panel: what Home Assistant shows under the name.
inline std::string status_text(const Tile &t) {
  auto d = t.domain();
  if (d == "humidifier") return climate_card_status(t, true);
  if (d == "climate") {
    std::string text = climate_action_text(t.extra().hvac_action);
    if (text.empty()) text = climate_mode_text(t.state);
    if (std::isfinite(t.current)) text += " · " + temperature_text(t.current);
    return text;
  }
  if (d == "cover") {
    std::string text = cover_state_text(t.state);
    if (std::isfinite(t.position)) text += " · " + screen_text::percent((int) std::lround(t.position));
    return text;
  }
  if (d == "media_player") {
    const std::string &title = t.extra().media_title;
    std::string text = (t.state == "playing" || t.state == "paused") && !title.empty() ? title : media_state_text(t.state);
    if (std::isfinite(t.volume) && (t.supported & feature::MEDIA_VOLUME_SET)) text += " · " + screen_text::percent((int) std::lround(t.volume * 100));
    return text;
  }
  return {};
}
// The cover card (firmware 0.2.50+) offers what Home Assistant's own dialog does: a position slider when the
// cover reports positions, a tilt slider for slats, open, stop and close, and the tilt keys of slats that
// tilt without a position. A cover whose features are not known yet gets the three keys.
struct CoverCard { bool position = false, tilt = false, keys = false, tilt_keys = false; };
inline CoverCard cover_card(const Tile &t) {
  CoverCard card;
  const uint32_t f = t.supported;
  if (!f) { card.keys = true; return card; }
  card.position = f & feature::COVER_POSITION;
  card.tilt = f & feature::COVER_TILT_POSITION;
  card.keys = f & (feature::COVER_OPEN | feature::COVER_CLOSE | feature::COVER_STOP);
  card.tilt_keys = !card.tilt && (f & (feature::COVER_OPEN_TILT | feature::COVER_CLOSE_TILT | feature::COVER_STOP_TILT));
  return card;
}
// The card's status line: the state, the position, and the tilt where the cover has one.
inline std::string cover_card_status(const Tile &t) {
  std::string text = status_text(t);
  if ((t.supported & feature::COVER_TILT_POSITION) && std::isfinite(t.extra().tilt)) {
    text += " · " + screen_text::fill(screen_text::txt::cover_tilt_value, "n", (int) std::lround(t.extra().tilt));
  }
  return text;
}
// Open, stop and close as the cover supports them (all three while its features are unknown). A key that
// cannot move the cover further is disabled, unless the cover is on its way the other way.
inline unsigned cover_keys(const Tile &t, std::array<Key, 3> &out) {
  unsigned n = 0;
  const uint32_t f = t.supported ? t.supported : feature::COVER_OPEN | feature::COVER_STOP | feature::COVER_CLOSE;
  bool sideways = sideways_cover(t.device_class);
  // A cover that only assumes its state (assumed_state, firmware 0.57.0) keeps open and close, as Home Assistant does.
  const bool assumed = t.extra().assumed;
  bool fully_open = !assumed && (std::isfinite(t.position) ? t.position >= 99.5f : t.state == "open");
  bool fully_closed = !assumed && (std::isfinite(t.position) ? t.position <= 0.5f : t.state == "closed");
  if (f & feature::COVER_OPEN) out[n++] = Key{sideways ? glyph::EXPAND : glyph::UP, COVER_OPEN, "", t.state == "opening", fully_open && t.state != "closing"};
  if (f & feature::COVER_STOP) out[n++] = Key{glyph::STOP, COVER_STOP, "", false, false};
  if (f & feature::COVER_CLOSE) out[n++] = Key{sideways ? glyph::COLLAPSE : glyph::DOWN, COVER_CLOSE, "", t.state == "closing", fully_closed && t.state != "opening"};
  return n;
}
inline unsigned cover_tilt_keys(const Tile &t, std::array<Key, 3> &out) {
  unsigned n = 0;
  const float tilt = t.extra().assumed ? NAN : t.extra().tilt;
  // Open at 100 (Home Assistant's rule) or, for a blind open at 50 (tilt_open), at 50 and closed at both ends.
  const bool middle = t.tilt_middle, known = std::isfinite(tilt);
  const bool open = known && (middle ? std::fabs(tilt - 50.0f) <= 0.5f : tilt >= 99.5f);
  const bool closed = known && (tilt <= 0.5f || (middle && tilt >= 99.5f));
  if (t.supported & feature::COVER_OPEN_TILT) out[n++] = Key{glyph::BLINDS_OPEN, COVER_OPEN_TILT, "", false, open};
  if (t.supported & feature::COVER_STOP_TILT) out[n++] = Key{glyph::STOP, COVER_STOP_TILT, "", false, false};
  if (t.supported & feature::COVER_CLOSE_TILT) out[n++] = Key{glyph::BLINDS, COVER_CLOSE_TILT, "", false, closed};
  return n;
}
// The same percentage direction and capability guard for overlay and tile. A cover whose features Home Assistant did
// not report (0) still takes its position, as the slider did before firmware 0.3.1; the slats only when it says so.
inline Action cover_position_action(const Tile &t,int raw,bool tilt) {
  const bool can=tilt?(t.supported&feature::COVER_TILT_POSITION):(!t.supported||(t.supported&feature::COVER_POSITION));
  if(t.domain()!="cover"||!t.available()||!can)return {};
  const int percent=(int)std::lround(std::clamp(raw,0,1000)/10.0f);
  return tilt?Action{"cover.set_cover_tilt_position","tilt_position",std::to_string(percent)}
             :Action{"cover.set_cover_position","position",std::to_string(100-percent)};
}
// A thermostat tile's mode bar (firmware 0.3.3): heat and cool before the rest, so an airco shows both ways it can go
// and not only the first Home Assistant lists; never off, which the tile's circle switches; and the mode it is in
// always among them. When the modes do not all fit, the last place is "…" and opens the card with every mode; a bar
// with room for two shows two modes rather than one and a "…". A device with one mode has no bar: its circle is
// all it needs.
template <size_t N> inline unsigned climate_bar_keys(const Tile &t, std::array<Key, N> &out, unsigned room = N) {
  static const char *const ORDER[] = {"heat", "cool", "heat_cool", "auto", "dry", "fan_only"};
  room = std::min<unsigned>(room, N);
  std::vector<std::string> modes;
  const auto listed = list_values(t.extra().hvac_modes, 8);
  // A humidifier's modes stand in the order its integration lists them.
  if (humidifier(t)) modes = listed;
  else
  for (const char *mode : ORDER)
    for (const auto &raw : listed)
      if (lower_case(raw) == mode) { modes.push_back(mode); break; }
  if (modes.size() < 2 || room < 2) return 0;
  const bool more = modes.size() > room;
  const unsigned shown = !more ? (unsigned) modes.size() : room == 2 ? 2 : room - 1;
  std::vector<std::string> pick(modes.begin(), modes.begin() + shown);
  const std::string current = current_mode(t);
  if (std::find(modes.begin(), modes.end(), current) != modes.end() && std::find(pick.begin(), pick.end(), current) == pick.end())
    pick.back() = current;
  unsigned n = 0;
  for (const auto &mode : pick) out[n++] = Key{humidifier(t) ? humidifier_mode_icon(mode) : mode_icon(mode), HVAC_MODE, mode, mode == current, false};
  if (more && shown < room) out[n++] = Key{glyph::MORE, OPEN_CARD, "", false, false};
  return n;
}
// The row of up to three pill keys for a key-row panel; returns how many.
//
// A key is greyed for one reason only (firmware 0.2.90+): a command of this tile is on its way to Home Assistant
// and has not been answered yet (Tile::loading, the same wait the busy sheet and the cards follow). It is never
// greyed because of what the device is doing. A robot that says "docked" while it is already cleaning left its
// Stop and its Dock unreachable exactly when they were wanted: the state word is Home Assistant's news, and news
// can be late. The cover's keys are the one place a state still closes a key, and it is not a state word there
// but the position: a blind at its end stop cannot open further, which is what Home Assistant's own card shows.
// `now` is millis(); 0 greys nothing, for the tests and for callers without a clock.
inline unsigned keys_for(const Tile &t, std::array<Key, 3> &out, uint32_t now = 0) {
  auto d = t.domain(); auto c = panel_kind(t); unsigned n = 0;
  auto add = [&](const char *icon, int command, bool disabled = false, bool checked = false, const std::string &arg = "") {
    if (n < out.size()) out[n++] = Key{icon, command, arg, checked, disabled};
  };
  if (c == "buttons" && d == "cover") {
    // The tile keys are the card's keys, without the direction a moving cover shows there.
    if (t.supported) for (unsigned i = 0, count = cover_keys(t, out); i < count; ++i) { out[i].checked = false; ++n; }
  } else if (c == "buttons" && d == "vacuum") {
    // The state decides which key the first one is, never whether a key can be pressed: send it home while it
    // still says "docked".
    bool cleaning = t.state == "cleaning";
    if (cleaning && (t.supported & feature::VACUUM_PAUSE)) add(glyph::PAUSE, VACUUM_PAUSE);
    else if (cleaning && (t.supported & feature::VACUUM_TURN_OFF) && !(t.supported & feature::VACUUM_START)) add(glyph::PAUSE, VACUUM_STOP);
    else if (t.supported & (feature::VACUUM_START | feature::VACUUM_TURN_ON)) add(glyph::PLAY, VACUUM_START);
    if (t.supported & feature::VACUUM_STOP) add(glyph::STOP, VACUUM_STOP);
    if (t.supported & feature::VACUUM_RETURN) add(glyph::DOCK, VACUUM_DOCK);
  } else if (c == "buttons" && d == "timer") {
    bool active = t.state == "active";
    add(active ? glyph::PAUSE : glyph::PLAY, active ? TIMER_PAUSE : TIMER_START);
    add(glyph::CLOSE, TIMER_CANCEL);
  } else if (c == "playback") {
    // A player at rest keeps the keys it had while it played (firmware 0.24.0+, GitHub #88): Spotify reports none of
    // them while it plays nowhere. They stand where they were, faded until the player reports them again.
    const uint32_t had = t.supported | t.extra().media_features;
    if (had & feature::MEDIA_PREVIOUS) add(glyph::PREVIOUS, MEDIA_PREVIOUS, !(t.supported & feature::MEDIA_PREVIOUS));
    if (had & (feature::MEDIA_PLAY | feature::MEDIA_PAUSE)) {
      const bool playing = media_card::playing(t.state);
      add(playing ? glyph::PAUSE : glyph::PLAY, MEDIA_PLAY_PAUSE, !(t.supported & (playing ? feature::MEDIA_PAUSE : feature::MEDIA_PLAY)));
    }
    if (had & feature::MEDIA_NEXT) add(glyph::NEXT, MEDIA_NEXT, !(t.supported & feature::MEDIA_NEXT));
  } else if (c == "chevrons") {
    // Nothing to step through is not a state that can lag: without two options there is no next one.
    add(glyph::LEFT, SELECT_PREVIOUS, t.extra().options.size() < 2);
    add(glyph::RIGHT, SELECT_NEXT, t.extra().options.size() < 2);
  }
  // A command of this tile is out and unanswered: the whole row waits with it, long enough to be worth showing.
  if (now && t.loading(now)) for (unsigned i = 0; i < n; ++i) out[i].disabled = true;
  return n;
}
inline std::string neighbour_option(const Tile &t, int direction) {
  const auto &options = t.extra().options;
  if (options.empty()) return {};
  int current = 0, count = (int) options.size();
  for (int i = 0; i < count; ++i) if (options[i] == t.state) current = i;
  return options[(current + direction + count) % count];
}
inline const char *run_label(const std::string &domain) {
  if (domain == "scene") return screen_text::tr(screen_text::txt::ha_button_activate);
  if (domain == "script" || domain == "automation") return screen_text::tr(screen_text::txt::ha_button_run);
  return screen_text::tr(screen_text::txt::ha_button_press);
}
// The Home Assistant action behind a key. STEP_* are handled locally (debounced) and return nothing.
// Play or pause by what the player shows, as Home Assistant's media player row does (hui-media-player-entity-row): the
// action of its own where the player has it, so a pause that follows a play is a pause, whatever the player said last.
inline Action media_play_action(const Tile &t) {
  const bool playing = media_card::playing(t.state);
  if (playing && (t.supported & feature::MEDIA_PAUSE)) return {"media_player.media_pause", "", ""};
  if (!playing && (t.supported & feature::MEDIA_PLAY)) return {"media_player.media_play", "", ""};
  return {};
}
inline Action key_action(const Tile &t, int command, const std::string &arg = "") {
  auto d = t.domain();
  switch (command) {
    case COVER_OPEN: return {"cover.open_cover", "", ""};
    case COVER_STOP: return {"cover.stop_cover", "", ""};
    case COVER_CLOSE: return {"cover.close_cover", "", ""};
    case COVER_OPEN_TILT: return {"cover.open_cover_tilt", "", ""};
    case COVER_STOP_TILT: return {"cover.stop_cover_tilt", "", ""};
    case COVER_CLOSE_TILT: return {"cover.close_cover_tilt", "", ""};
    case VACUUM_START: return {(t.supported & feature::VACUUM_START) ? "vacuum.start" : "vacuum.turn_on", "", ""};
    case VACUUM_PAUSE: return {"vacuum.pause", "", ""};
    case VACUUM_STOP: return {(t.supported & feature::VACUUM_STOP) ? "vacuum.stop" : "vacuum.turn_off", "", ""};
    case VACUUM_DOCK: return {"vacuum.return_to_base", "", ""};
    case MEDIA_PREVIOUS: return {"media_player.media_previous_track", "", ""};
    case MEDIA_PLAY_PAUSE:
      return media_play_action(t);
    case MEDIA_NEXT: return {"media_player.media_next_track", "", ""};
    case MEDIA_MUTE: return {"media_player.volume_mute", "is_volume_muted", t.muted ? "false" : "true"};
    case TIMER_START: return {"timer.start", "", ""};
    case TIMER_PAUSE: return {"timer.pause", "", ""};
    case TIMER_CANCEL: return {"timer.cancel", "", ""};
    case HVAC_MODE:
      if (arg.empty()) return {};
      return d == "humidifier" ? Action{"humidifier.set_mode", "mode", arg} : Action{"climate.set_hvac_mode", "hvac_mode", arg};
    case SELECT_PREVIOUS: case SELECT_NEXT: {
      std::string option = neighbour_option(t, command == SELECT_NEXT ? 1 : -1);
      return option.empty() ? Action{} : Action{d + ".select_option", "option", option};
    }
    case RUN:
      if (d == "scene" || d == "script") return {d + ".turn_on", "", ""};
      if (d == "button" || d == "input_button") return {d + ".press", "", ""};
      // Home Assistant's own Run actions (more-info-automation.ts): automation.trigger, whose skip_condition is true
      // unless asked otherwise, so only the entity goes along.
      if (d == "automation") return {"automation.trigger", "", ""};
      return {};
    case TOGGLE:
      // The switch of a type whose catalogue has it (`toggle` among its controls).
      if (has_control(d, "toggle")) return {d + (t.state == "on" ? ".turn_off" : ".turn_on"), "", ""};
      return {};
    default: return {};
  }
}
// The value a key wishes for (docs/OPTIMISTIC.md): what the tile shows at once while key_action's call is on its way.
// A key without one (a cover's open, a timer's start) is an ordinary action. Asked before anything changes the tile, as
// key_action is: both follow what the tile shows now, so a second tap in a burst undoes the first.
struct Wanted {
  bool valid = false;
  optimistic::Field field = optimistic::Field::ON_OFF;
  std::string value;
};
inline Wanted wanted(const Tile &t, int command, const std::string &arg = "") {
  using F = optimistic::Field;
  const auto d = t.domain();
  switch (command) {
    case TOGGLE: return key_action(t, command).valid() ? Wanted{true, F::ON_OFF, t.state == "on" ? "off" : "on"} : Wanted{};
    case HVAC_MODE: return arg.empty() ? Wanted{} : Wanted{true, d == "humidifier" ? F::HUMIDIFIER_MODE : F::HVAC_MODE, arg};
    case SELECT_PREVIOUS: case SELECT_NEXT: {
      const std::string option = neighbour_option(t, command == SELECT_NEXT ? 1 : -1);
      return option.empty() ? Wanted{} : Wanted{true, F::OPTION, option};
    }
    case MEDIA_PLAY_PAUSE:
      return key_action(t, command).valid() ? Wanted{true, F::PLAYING, media_card::playing(t.state) ? "0" : "1"} : Wanted{};
    default: return {};
  }
}
// ---- Vacuum card rows (firmware 0.2.39+) ----
// The value a row shows as chosen: the one just tapped while Home Assistant has not answered yet.
inline const std::string &shown_value(const Tile &t, const runtime_tiles::Choice &c, uint32_t now) {
  (void)t; (void)now;  // a chip just tapped is the row's current already: the wish wrote it (docs/OPTIMISTIC.md)
  return c.current;
}
// Role of the cleaning mode in use: 'v' vacuum only, 'm' mop only, 'b' both, 'a' automatic; 'b' when
// the robot has no mode select or reports a mode the manager did not know.
inline char vacuum_role(const Tile &t, uint32_t now) {
  const auto *mode = t.choice('m');
  if (!mode) return 'b';
  const std::string &value = shown_value(t, *mode, now);
  for (size_t i = 0; i < mode->values.size() && i < mode->roles.size(); ++i)
    if (mode->values[i] == value) return mode->roles[i];
  return 'b';
}
// Rows under the mode: suction unless the robot only mops, water (when the robot has a water select)
// unless it only vacuums; an automatic mode leaves both to the robot or its app.
struct VacuumRows { bool suction = false, water = false; };
inline VacuumRows vacuum_rows(const Tile &t, uint32_t now) {
  char role = vacuum_role(t, now);
  VacuumRows rows;
  rows.suction = role != 'm' && role != 'a' && t.choice('s');
  rows.water = role != 'v' && role != 'a' && t.choice('w');
  return rows;
}
// Labels for a manager that sends no suction row (app before 0.2.46): the vacuum's own speed names.
inline std::string speed_label(const std::string &speed) {
  if (speed == "quiet") return screen_text::tr(screen_text::txt::vacuum_speed_quiet);
  if (speed == "balanced") return screen_text::tr(screen_text::txt::vacuum_speed_balanced);
  if (speed == "turbo") return screen_text::tr(screen_text::txt::vacuum_speed_turbo);
  if (speed == "max") return screen_text::tr(screen_text::txt::vacuum_speed_max);
  return speed;
}
// The suction row a vacuum card shows: the manager's (filtered, labelled) speeds, else the first four
// of the vacuum's own list. Its value is always the vacuum's fan_speed.
inline void settle_suction(runtime_tiles::Extra &x) {
  auto *row = x.choice('s');
  if (!row && !x.fan_speeds.empty()) {
    runtime_tiles::Choice legacy; legacy.kind = 's';
    for (const auto &speed : x.fan_speeds) { legacy.values.push_back(speed); legacy.labels.push_back(speed_label(speed)); }
    x.choices.push_back(std::move(legacy));
    row = &x.choices.back();
  }
  if (row) row->current = x.fan_speed;
}
// Whether a light runs an effect worth naming on its tile (firmware 0.2.70+): WLED's "Solid" is its plain colour, a Hue's
// "off" and Home Assistant's "None" mean no effect.
inline bool effect_running(const std::string &effect) {
  std::string lower;
  for (char c : effect) lower += static_cast<char>(c >= 'A' && c <= 'Z' ? c - 'A' + 'a' : c);
  while (!lower.empty() && lower.back() == ' ') lower.pop_back();
  return !lower.empty() && lower != "solid" && lower != "off" && lower != "none" && lower != "unknown" && lower != "unavailable";
}
// The service call behind a chip: a select option on the device, or the vacuum's own fan speed.
inline Action choice_action(const Tile &t, char kind, const std::string &value) {
  if (kind == 's') return {"vacuum.set_fan_speed", "fan_speed", value};
  const auto *row = t.choice(kind);
  if (!row || row->entity.empty()) return {};
  return {"select.select_option", "option", value};
}

// The widest temperature a thermostat's -/+ can show (firmware 0.19.0), to measure a face by once: as many digits as its
// highest or lowest temperature has, each an 8, with the decimal its step shows ("88.8°" for 7 to 35 in halves, "88°" for
// 45 to 95 in wholes). A face chosen by it keeps its size from one tap to the next, a size smaller where need be.
inline std::string widest_setpoint(const Tile &t) {
  const float reach = std::max(std::fabs(std::isfinite(t.minimum) ? t.minimum : 0.0f), std::fabs(std::isfinite(t.maximum) ? t.maximum : 0.0f));
  float eights = 8;
  for (int whole = static_cast<int>(reach); whole >= 10; whole /= 10) eights = eights * 10 + 8;
  const float step = edit_step(t);
  if (step < 1) eights += 0.8f;
  return (std::isfinite(t.minimum) && t.minimum < 0 ? "-" : "") + format_value(eights, step, "°");
}
// A value as a service call takes it: a point, and no trailing zeros ("21.5", "70").
inline std::string format_number(float value) {
  char b[24]; snprintf(b, sizeof(b), "%.2f", value);
  std::string text = b;
  while (text.size() > 1 && text.back() == '0') text.pop_back();
  if (text.back() == '.') text.pop_back();
  return text;
}
// The debounced -/+ edit lands as one service call.
inline Action edit_action(const Tile &t, float value) {
  if (!std::isfinite(value) && !climate_range(t)) return {};
  const std::string text = std::isfinite(value) ? format_number(value) : std::string();
  auto d = t.domain();
  // A range goes out whole, both ends, as Home Assistant asks for it.
  if (climate_range(t)) {
    const float low = range_end(t, RANGE_LOW), high = range_end(t, RANGE_HIGH);
    if (!std::isfinite(low) || !std::isfinite(high)) return {};
    return {"climate.set_temperature", "target_temp_low", format_number(low), "target_temp_high", format_number(high)};
  }
  if (d == "climate") return {"climate.set_temperature", "temperature", text};
  // Home Assistant takes a whole percentage (set_humidity: Coerce(int)).
  if (d == "humidifier") return {"humidifier.set_humidity", "humidity", std::to_string(static_cast<int>(std::lround(value)))};
  if (d == "number" || d == "input_number") return {d + ".set_value", "value", text};
  return {};
}

// ---- What a finger on a tile does ----
// The tile's own `tap` choice comes first. `toggle` sends <domain>.toggle on every domain (firmware 0.2.58+): the app
// only offers it where Home Assistant lists that action for the entity, such as a cover, which stops while it moves.
// Otherwise the domain decides, as before: holding or `detail` opens a card, a short tap switches, runs or presses.
// CARD is the runtime detail card (show_detail), OVERLAY the board's own colour card; `busy` marks the
// tile busy for a moment while the card opens.
// CUSTOM (firmware 0.2.58+) is an action of the tile's own choosing from Home Assistant's list, with its data.
// LOCK (firmware 0.5.0+) is a lock's own tap: lock at once, or unlock after a second tap (lock_panel::tap).
enum class TapRoute : uint8_t { NONE, ACTION, CARD, OVERLAY, CUSTOM, LOCK };
struct Tap { TapRoute route = TapRoute::NONE; std::string service; bool busy = false; };
inline bool runtime_card_domain(const std::string &d) {
  return d == "sensor" || d == "binary_sensor" || d == "weather" || d == "number" || d == "input_number" || d == "select" ||
         d == "input_select" || d == "media_player" || d == "vacuum" || d == "cover" || d == "sun" || d == "person" ||
         d == "timer" || d == "climate" || d == "humidifier" || d == "alarm_control_panel" ||
         // A calendar opens its full screen: the day, the week, the month (firmware 0.56.0+).
         d == "calendar" ||
         // A remote opens its card, as Home Assistant's tile card opens its dialog: the power key and its activities
         // (firmware 0.22.0+). The tap option `toggle` switches it instead.
         d == "remote" ||
         // A text opens its field with the keyboard (module text_edit), or its plain card on a board without it.
         d == "text" || d == "input_text";
}
// Whether a light offers a colour or a colour temperature, and so opens the colour card instead of the card
// with the brightness slider. The modes come from Home Assistant as one string (`supported_color_modes`) and
// are looked for in it, the way the YAML script did before this lived here: "rgb" also matches "rgbw" and
// "rgbww", which is what we want, since each of them is a colour.
inline bool light_colour(const Tile &t) {
  if (t.domain() != "light") return false;
  for (const char *mode : {"hs", "rgb", "xy", "color_temp"})
    if (t.modes.find(mode) != std::string::npos) return true;
  return false;
}

// Whether a light can be dimmed at all. Home Assistant lists "onoff" and nothing else for a light that is only
// a switch (a relay behind a ceiling lamp), and its own dialog then shows no brightness control - so neither
// does ours: the card draws the light's icon instead of a slider that sends a brightness the light ignores.
// A light that says nothing about its modes is taken for a dimmer, which is what every screen did before.
inline bool light_dims(const Tile &t) {
  if (t.domain() != "light") return true;   // a fan's speed is its percentage, and it always has one
  if (t.modes.empty()) return true;
  return t.modes.find("brightness") != std::string::npos || light_colour(t) ||
         t.modes.find("white") != std::string::npos;
}

// A saved tall-tile selection can outlive the entity's capabilities. Keep the
// selection in configuration, but do not draw or dispatch an unsupported panel.
inline bool panel_available(const Tile &t) {
  if(!t.available())return false;
  const auto mode=panel_kind(t),domain=t.domain();
  if(is_key_row(mode)){std::array<Key,3> keys;return keys_for(t,keys)>0;}
  // A thermostat's modes are its mode bar (climate_bar_keys), the same one as under its -/+ (firmware 0.19.0).
  if(mode=="mode"){std::array<Key,6> keys;return thermostat(t)&&climate_bar_keys(t,keys)>0;}
  // Every other panel is one of the type's own controls (the tile catalogue), drawn where the entity can do it.
  if(!has_control(domain,mode))return false;
  if(mode=="brightness")return light_dims(t);
#ifdef SD_MOD_LIGHT_PRESETS
  // A light's presets: the keys where the tile has any; with the slider over them, the slider at least.
  if(mode=="presets")return light_dims(t)&&t.presets;
  if(mode=="brightness_presets")return light_dims(t);
#endif
  if(mode=="speed")return t.supported&feature::FAN_SPEED;
  if(mode=="position")return t.supported&feature::COVER_POSITION;
  if(mode=="volume")return t.supported&(feature::MEDIA_VOLUME_SET|feature::MEDIA_VOLUME_MUTE);
  if(mode=="setpoint")return domain!="climate"||(t.supported&(feature::CLIMATE_TEMPERATURE|feature::CLIMATE_RANGE)); // one or a range (firmware 0.19.0)
  // A number's -/+ and slider, a humidifier's slider, a switch, a run key: the type having it is enough.
  return mode=="slider"||mode=="stepper"||mode=="toggle"||mode=="run";
}

inline Tap tap_route(const Tile &t, bool hold) {
  const std::string d = t.domain();
  if (t.tap == "none") return {};
  // A tile whose action didn't arrive (an app before 0.2.67) taps automatically, as older firmware does.
  if (!hold && t.tap == "action" && !t.extra().action.empty()) return {TapRoute::CUSTOM, t.extra().action};
  if (!hold && t.tap == "toggle") return {TapRoute::ACTION, d + ".toggle"};
  // An automation (firmware 0.7.0+): a tap switches it on or off and holding runs its actions, or the other way round
  // when the tile is set to run (Tile::runs). Home Assistant's tile card toggles it too (DOMAINS_TOGGLE).
  if (d == "automation" && t.tap != "detail") return {TapRoute::ACTION, hold != t.runs() ? "automation.trigger" : "automation.toggle"};
  // A lock opens its card when held or set to; a tap locks or asks for the second tap that unlocks.
  if (d == "lock") return hold || t.tap == "detail" ? Tap{TapRoute::CARD, "", false} : Tap{TapRoute::LOCK, "", false};
  bool open = hold || t.tap == "detail" || d == "vacuum" || d == "cover";
  // A short tap runs or pauses the timer; holding opens the card with a cancel button.
  if (d == "timer" && !open) return {TapRoute::ACTION, t.state == "active" ? "timer.pause" : "timer.start"};
  if (runtime_card_domain(d)) return {TapRoute::CARD, "", true};
  // A light with colour keeps the board's own colour card (OVERLAY); a light that only dims and a fan open the
  // computed card with the standing slider, which every other domain has opened since firmware 0.2.80.
  if (open) return light_colour(t) ? Tap{TapRoute::OVERLAY, "", true}
                                   : d == "light" || d == "fan" ? Tap{TapRoute::CARD, "", true} : Tap{TapRoute::CARD, "", false};
  if (d == "light" || d == "switch" || d == "input_boolean" || d == "fan") return {TapRoute::ACTION, d + ".toggle"};
  if (d == "scene" || d == "script") return {TapRoute::ACTION, d + ".turn_on"};
  if (d == "button" || d == "input_button") return {TapRoute::ACTION, d + ".press"};
  return {};
}
}  // namespace tile_controls
