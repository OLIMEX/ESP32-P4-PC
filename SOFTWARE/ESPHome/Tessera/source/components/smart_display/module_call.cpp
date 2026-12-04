// Calls between screens on the glass (module call, tier full; docs/CALLS.md). What its header promises; compiled on its
// own, as module_doorbell.cpp is. The looks follow the study of 2026-11-10: a dark ground, a disc with the screen's icon,
// the name, and round keys; a key that is off is white with dark ink.
#include "esphome/core/defines.h"
#ifdef SD_MOD_CALL
#include <algorithm>
#include <cmath>
#include <vector>
#include <ArduinoJson.h>
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#include "runtime_tiles.h"
#include "module_call.h"
#include "volume_lift.h"
#include "hw.h"
#include "plugin_host.h"
#include "settings_screen.h"
#include "talk_uplink.h"
#include "picture_engine.h"
#include "call_serve.h"
#include "picture_fetch.h"
#include "kept_sound.h"
#ifdef USE_SPEAKER
#include "plugin_sound.h"
#include "roomy.h"
#endif

namespace runtime_tiles {
namespace call {

std::function<void(const std::string &, const std::string &, bool, const std::string &)> report;
std::function<bool()> ring_on;
std::function<bool()> switch_on;
std::function<void(bool)> echo_cancel;
std::function<bool()> echo_cancel_is;
std::function<void(int)> echo_level;
float ring_top = 1.0f;

namespace {
const char *const TAG = "call";
const char *const PHONE = "\U000F03F2", *const HANGUP = "\U000F03F5", *const VIDEO = "\U000F0567", *const VIDEO_OFF = "\U000F0568";
const char *const MIC = "\U000F036C", *const MIC_OFF = "\U000F036D", *const SPEAKER = "\U000F057E", *const SILENT = "\U000F0581";
const char *const CLOSE = "\U000F0156", *const MISSED = "\U000F03FA";
// The call's two choices (docs/CALLS.md, "Echo"): voice switching, one speaks at a time, and echo cancelling.
const char *const TURNS = "\U000F05CB", *const TURNS_OFF = "\U000F0ED4", *const ECHO = "\U000F07C5", *const ECHO_OFF = "\U000F0A45";
const char *const FAKE_CAMERA = "camera.tessera_call";
constexpr uint32_t CLAIM_ID = 78, END_SHOWN_MS = 2500, RING_EVERY_MS = 3000, RING_GONE_MS = 60000;
// A key's disc a quarter larger than a tile's circle, on a dark ground (the study's key_d).
int key_d() { return std::max(ui::touch_min(), detail_bar::metrics().key * 5 / 4); }

enum class Stage : uint8_t { NONE, OUT, RING, LIVE, ENDED };
Stage stage = Stage::NONE;
std::string call_key, peer_name, peer_icon, stream_link, talk_link, end_why;
// A direct call (call_serve.h): the token this screen serves under, when it began to, and whether it already said that
// the other screen does not come for it.
std::string serve_token;
uint32_t serve_since = 0;
bool serve_failed = false;
constexpr uint32_t SERVE_WAIT_MS = 4000;
void serve_says();  // below, with the rest of the call's own server
bool with_video = false, peer_films = true, mic_off = false, camera_off = false, on_hold = false;
// The call's choices (docs/CALLS.md, "Echo"), the same on both screens: voice switching and echo cancelling, each with
// whether ESP Screens offers it (a small key then) and whether it is on.
bool can_switch = false, switching = true, can_cancel = false, cancelling = true;
// What the board's echo canceller did before the call took it: the call's end brings that back.
bool echo_taken = false, echo_before = true;
uint32_t live_since = 0, end_at = 0, last_ring = 0, ring_since = 0;
// The call that is not on the camera's view: going out, coming in, how it ended. On the top layer.
lv_obj_t *card = nullptr, *list = nullptr;
lv_obj_t *timer_label = nullptr, *mic_key = nullptr, *mic_glyph = nullptr, *speaker_key = nullptr, *speaker_glyph = nullptr,
         *camera_key_obj = nullptr, *camera_glyph = nullptr, *turns_key = nullptr, *turns_glyph = nullptr, *echo_key = nullptr, *echo_glyph = nullptr;
std::string timer_said;
live_view::Rect room{};

uint32_t red() { return theme::ha::RED; }
uint32_t green() { return theme::ha::GREEN; }
const lv_font_t *title_font() { return watch_font ? watch_font : detail_font; }

void say(const char *action, const std::string &to = "", bool video = false) {
  ESP_LOGI(TAG, "%s %s", action, to.c_str());
  if (report) report(action, to, video, call_key);
}

#ifdef USE_SPEAKER
esphome::speaker::Speaker *speaker_out = nullptr;
tessera::SoundPlayer player;
tessera::Sound ring_sound;
// While it rings the speaker's volume stands at the top: a lift of the call's (volume_lift.h), which ring_stop takes down.
// The lifts keep what the volume was, so an alarm of a plugin ringing at the same moment never leaves the speaker loud.
constexpr uintptr_t RING_LIFT = 1;
roomy::List<int16_t> ring_samples;
void make_ring() {
  // Two bursts of a bright two-tone ring at full scale, made once at 16 kHz. Bright on purpose: these small speakers carry 1.4 to
  // 1.9 kHz best, and 523 Hz at a quarter of full scale could not be heard at half volume (a reTerminal D1001, 2026-11-10).
  constexpr int RATE = 16000;
  constexpr float LENGTH = 1.1f, LOW = 1400.0f, HIGH = 1900.0f, BURST = 0.42f, GAP = 0.56f;
  ring_samples.assign(static_cast<size_t>(LENGTH * RATE), 0);
  for (size_t i = 0; i < ring_samples.size(); ++i) {
    const float t = static_cast<float>(i) / RATE;
    const float u = t < GAP ? t : t - GAP;
    if (u > BURST) continue;
    const float edge = std::min(std::min(u, BURST - u) / 0.012f, 1.0f);
    const float s = std::sin(2.0f * static_cast<float>(M_PI) * LOW * t) + std::sin(2.0f * static_cast<float>(M_PI) * HIGH * t);
    ring_samples[i] = static_cast<int16_t>(edge * s * 0.49f * 32767.0f);
  }
  ring_sound.data = reinterpret_cast<const uint8_t *>(ring_samples.data());
  ring_sound.length = ring_samples.size() * sizeof(int16_t);
  ring_sound.rate = RATE;
  ring_sound.channels = 1;
}
// The ringtone ESP Screens chose for this screen (docs/SOUNDS.md): a ring's `rt` links a WAV file of the app, kept by its
// name (kept_sound.h), so the screen downloads it once. The file holds its own pause: it plays back to back for as long
// as it rings. `none` rings without a sound; without a link or a file (an app before sounds, a download that failed) the
// screen rings with its own tone above, every RING_EVERY_MS.
kept_sound::Kept tone("ringtone");
std::string tone_link;  // the ring's `rt`
void want_tone(const std::string &link) {
  tone_link = link;
  if (!link.empty() && !kept_sound::silent(link)) tone.want(link, []() { if (player.playing(tone.sound())) player.stop(); });
}
// Whether a ring still waits for the tone it asked for.
bool tone_on_its_way(uint32_t now) { return !tone_link.empty() && !kept_sound::silent(tone_link) && !tone.has(tone_link) && tone.waiting(now); }
// Keeps the chosen tone going (true), or leaves the ring to the screen's own tone (false). The player queues it behind
// itself, so it plays without a gap however late the loop comes.
bool ring_tone(uint32_t now) {
  if (kept_sound::silent(tone_link)) return true;
  if (tone_link.empty() || !tone.has(tone_link)) return false;
  (void) now;
  if (ring_on && !ring_on()) return true;
  if (!speaker_out) return true;
  if (!player.playing()) ESP_LOGI(TAG, "ringing");
  player.add(tone.sound(), 0);
  return true;
}
void ring_stop() {
  player.stop();
  if (volume_lift::the().up(RING_LIFT)) {
    volume_lift::the().drop(RING_LIFT);
    ESP_LOGI(TAG, "ring done, volume %.3f", volume_lift::the().now());
  }
}
void ring_once() {
  if (ring_on && !ring_on()) return;
  if (!speaker_out) { ESP_LOGW(TAG, "no speaker for the ring"); return; }
  if (ring_samples.empty()) make_ring();
  ESP_LOGI(TAG, "ringing");
  player.play(ring_sound);
}
#else
void ring_once() {}
void ring_stop() {}
void want_tone(const std::string &) {}
bool tone_on_its_way(uint32_t) { return false; }
bool ring_tone(uint32_t) { return false; }
#endif

void claim_audio() {
  audio_owner::Claim claim;
  claim.role = audio_owner::Role::CALL;
  claim.id = CLAIM_ID;
  claim.lost = []() { ring_stop(); };  // a doorbell's ring takes the speaker: this ring's volume goes back at once
  audio_owner::the().claim(audio_owner::Side::BOTH, claim);
}
void release_audio() { audio_owner::the().release(audio_owner::Side::BOTH, audio_owner::Role::CALL, CLAIM_ID); }

lv_obj_t *plain(lv_obj_t *parent) {
  auto *o = lv_obj_create(parent);
  lv_obj_remove_style_all(o);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  return o;
}

// A disc with a glyph on its middle.
lv_obj_t *disc(lv_obj_t *parent, int x, int y, int d, uint32_t fill, const char *glyph, const lv_font_t *font, uint32_t ink, lv_obj_t **label = nullptr) {
  auto *o = plain(parent);
  lv_obj_set_pos(o, x, y);
  lv_obj_set_size(o, d, d);
  lv_obj_set_style_radius(o, LV_RADIUS_CIRCLE, 0);
  lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
  lv_obj_set_style_bg_color(o, lv_color_hex(fill), 0);
  auto *g = lv_label_create(o);
  if (font) lv_obj_set_style_text_font(g, font, 0);
  lv_obj_set_style_text_color(g, lv_color_hex(ink), 0);
  lv_label_set_text(g, glyph);
  lv_obj_center(g);
  if (label) *label = g;
  return o;
}

lv_obj_t *round_key(lv_obj_t *parent, int x, int y, int d, uint32_t fill, const char *glyph, lv_event_cb_t cb, lv_obj_t **label = nullptr) {
  auto *o = disc(parent, x, y, d, fill, glyph, mini_icon_font, theme::hex(theme::ON_ACCENT), label);
  lv_obj_add_flag(o, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_bg_color(o, lv_color_hex(theme::key_pressed(fill)), LV_STATE_PRESSED);
  lv_obj_add_event_cb(o, cb, LV_EVENT_SHORT_CLICKED, nullptr);
  return o;
}

lv_obj_t *text(lv_obj_t *parent, const std::string &words, const lv_font_t *font, uint32_t ink, int y) {
  auto *l = lv_label_create(parent);
  if (font) lv_obj_set_style_text_font(l, font, 0);
  lv_obj_set_style_text_color(l, lv_color_hex(ink), 0);
  lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_CENTER, 0);
  lv_label_set_long_mode(l, LV_LABEL_LONG_DOT);
  lv_obj_set_width(l, overlay_card::screen_width() - 2 * detail_bar::metrics().x);
  lv_label_set_text(l, words.c_str());
  lv_obj_align(l, LV_ALIGN_TOP_MID, 0, y);
  return l;
}

void free_card() {
  if (card) lv_obj_delete(card);
  card = nullptr;
}

lv_obj_t *new_card() {
  free_card();
  card = plain(lv_layer_top());
  lv_obj_set_size(card, lv_pct(100), lv_pct(100));
  lv_obj_set_style_bg_opa(card, LV_OPA_COVER, 0);
  lv_obj_set_style_bg_color(card, theme::color(theme::CAMERA_PAGE), 0);
  lv_obj_add_flag(card, LV_OBJ_FLAG_CLICKABLE);  // nothing reaches the tiles below
  return card;
}

const char *disc_glyph() { return peer_icon.empty() ? PHONE : peer_icon.c_str(); }

// The disc, the name and a line, on the middle of the upper part of the glass.
void who(lv_obj_t *root, const std::string &line, bool rings) {
  const int h = overlay_card::screen_height(), w = overlay_card::screen_width();
  const int d = ui::px(ui::large() ? 150 : 84), cy = h * 36 / 100;
  if (rings) {
    for (int i = 2; i >= 1; --i) {
      const int r = d + i * d * 2 / 5;
      auto *ring = plain(root);
      lv_obj_set_pos(ring, w / 2 - r / 2, cy - r / 2);
      lv_obj_set_size(ring, r, r);
      lv_obj_set_style_radius(ring, LV_RADIUS_CIRCLE, 0);
      lv_obj_set_style_bg_opa(ring, i == 2 ? 28 : 56, 0);
      lv_obj_set_style_bg_color(ring, lv_color_hex(green()), 0);
    }
  }
  disc(root, w / 2 - d / 2, cy - d / 2, d, theme::hex(theme::CAMERA_TRACK), disc_glyph(), big_icon_font ? big_icon_font : mini_icon_font, theme::hex(theme::ON_ACCENT));
  const lv_font_t *big = title_font();
  const int y = cy + d / 2 + d / 4 + (rings ? d / 3 : 0);
  text(root, peer_name, big, theme::hex(theme::CAMERA_INK), y);
  text(root, line, detail_font, theme::hex(theme::CAMERA_NOTE), y + (big ? lv_font_get_line_height(big) : 28) + ui::px(4));
}

// ---- Going out, coming in, how it ended ----
// A finger ended the call: ESP Screens is told, and answers with the call's end. Should no answer come (it started again
// in the middle of the call, the network is gone), the screen ends the call itself: nobody stays in a call they left.
uint32_t hung_up_at = 0;
constexpr uint32_t HUNG_UP_WAIT_MS = 2500;
void hang_up_cb(lv_event_t *) {
  say(stage == Stage::RING ? "decline" : stage == Stage::OUT ? "cancel" : "end");
  if (!hung_up_at) hung_up_at = esphome::millis() | 1;
}
void answer_cb(lv_event_t *) { say("answer"); }

void show_out() {
  auto *root = new_card();
  who(root, screen_text::tr(with_video ? screen_text::txt::call_calling_video : screen_text::txt::call_calling), false);
  const int d = key_d() * 4 / 3, w = overlay_card::screen_width(), h = overlay_card::screen_height();
  round_key(root, w / 2 - d / 2, h - d - detail_bar::metrics().y * 2, d, red(), HANGUP, hang_up_cb);
}

void labelled_key(lv_obj_t *root, int cx, int cy, int d, uint32_t fill, const char *glyph, const char *word, lv_event_cb_t cb) {
  round_key(root, cx - d / 2, cy - d / 2, d, fill, glyph, cb);
  auto *l = lv_label_create(root);
  if (detail_font) lv_obj_set_style_text_font(l, detail_font, 0);
  lv_obj_set_style_text_color(l, theme::color(theme::CAMERA_INK), 0);
  lv_label_set_text(l, word);
  lv_obj_align(l, LV_ALIGN_TOP_LEFT, 0, cy + d / 2 + ui::px(6));
  lv_obj_update_layout(l);
  lv_obj_set_x(l, cx - lv_obj_get_width(l) / 2);
}

void show_ring() {
  glass_moment::news(esphome::millis());  // a call comes in (a glass of ink prints it at once)
  auto *root = new_card();
  who(root, screen_text::tr(with_video ? screen_text::txt::call_video : screen_text::txt::call_audio), true);
  const int d = key_d() * 4 / 3, w = overlay_card::screen_width(), h = overlay_card::screen_height();
  const int cy = h - d / 2 - detail_bar::metrics().y * 2 - (detail_font ? lv_font_get_line_height(detail_font) : 20);
  const int gap = w > h ? w / 6 : w / 4;
  labelled_key(root, w / 2 - gap, cy, d, red(), HANGUP, screen_text::tr(screen_text::txt::call_decline), hang_up_cb);
  labelled_key(root, w / 2 + gap, cy, d, green(), with_video ? VIDEO : PHONE, screen_text::tr(screen_text::txt::call_answer), answer_cb);
}

const char *why_text(const std::string &why) {
  using namespace screen_text::txt;
  if (why == "declined") return screen_text::tr(call_declined);
  if (why == "busy") return screen_text::tr(call_busy);
  if (why == "no_answer" || why == "missed") return screen_text::tr(call_no_answer);
  if (why == "quiet") return screen_text::tr(call_quiet);
  if (why == "gone") return screen_text::tr(call_gone);
  return screen_text::tr(call_ended);
}

void show_end() {
  auto *root = new_card();
  who(root, why_text(end_why), false);
  end_at = esphome::millis();
}

// ---- In the call: the keys ----
// A key that is on is the dark track with its glyph in ON_ACCENT; one that is off trades them, a disc of ON_ACCENT
// (white in both looks) with its glyph in the page's dark.
uint32_t on_off(bool off) { return theme::hex(off ? theme::ON_ACCENT : theme::CAMERA_TRACK); }

void paint_keys() {
  const uint32_t ink = theme::hex(theme::ON_ACCENT), dark = theme::hex(theme::CAMERA_PAGE);
  if (mic_key) {
    lv_obj_set_style_bg_color(mic_key, lv_color_hex(on_off(mic_off)), 0);
    lv_label_set_text(mic_glyph, mic_off ? MIC_OFF : MIC);
    lv_obj_set_style_text_color(mic_glyph, lv_color_hex(mic_off ? dark : ink), 0);
  }
  if (speaker_key) {
    lv_obj_set_style_bg_color(speaker_key, lv_color_hex(on_off(camera_muted)), 0);
    lv_label_set_text(speaker_glyph, camera_muted ? SILENT : SPEAKER);
    lv_obj_set_style_text_color(speaker_glyph, lv_color_hex(camera_muted ? dark : ink), 0);
  }
  // The small keys stay quiet: the same disc on or off, the glyph says which, dimmer when off.
  const auto small = [](lv_obj_t *key, lv_obj_t *glyph, bool on, const char *is_on, const char *is_off) {
    if (!key) return;
    lv_label_set_text(glyph, on ? is_on : is_off);
    lv_obj_set_style_text_color(glyph, theme::color(on ? theme::CAMERA_INK : theme::CAMERA_NOTE), 0);
  };
  small(turns_key, turns_glyph, switching, TURNS, TURNS_OFF);
  small(echo_key, echo_glyph, cancelling, ECHO, ECHO_OFF);
  if (camera_key_obj) {
    lv_obj_set_style_bg_color(camera_key_obj, lv_color_hex(on_off(camera_off)), 0);
    lv_label_set_text(camera_glyph, camera_off ? VIDEO_OFF : VIDEO);
    lv_obj_set_style_text_color(camera_glyph, lv_color_hex(camera_off ? dark : ink), 0);
  }
}

void mic_cb(lv_event_t *) {
  mic_off = !mic_off;
  talk_uplink::set_muted(mic_off);
  serve_says();
  say("mic", "", !mic_off);
  paint_keys();
}
void speaker_cb(lv_event_t *) {
  camera_muted = !camera_muted;
  live_view::mute(camera.stream.handle, camera_muted);
  paint_keys();
}
// The board's echo canceller follows the call's choice while the call is up, and its own switch again after it.
void apply_echo() {
  if (!echo_cancel || !can_cancel) return;
  if (!echo_taken) {
    echo_taken = true;
    echo_before = echo_cancel_is ? echo_cancel_is() : true;
  }
  echo_cancel(cancelling);
}
void restore_echo() {
  if (echo_taken && echo_cancel) echo_cancel(echo_before);
  echo_taken = can_cancel = false;
}
void turns_cb(lv_event_t *) {
  switching = !switching;
  say("switch", "", switching);
  paint_keys();
}
void echo_cb(lv_event_t *) {
  cancelling = !cancelling;
  apply_echo();
  say("echo", "", cancelling);
  paint_keys();
}
void camera_cb(lv_event_t *) {
  camera_off = !camera_off;
  serve_says();
  say("camera", "", !camera_off);
  paint_keys();
}

// Where the keys of a call go: one column beside the picture on glass lying down, a row under it on glass that stands.
struct KeySpots { int x, y, dx, dy; };

void lay_keys(lv_obj_t *root, const KeySpots &at, int d) {
  int i = 0;
  const auto place = [&](lv_event_cb_t cb, const char *glyph, uint32_t fill, lv_obj_t **glyph_out) {
    auto *k = round_key(root, at.x + i * at.dx, at.y + i * at.dy, d, fill, glyph, cb, glyph_out);
    ++i;
    return k;
  };
  mic_key = place(mic_cb, MIC, on_off(false), &mic_glyph);
  speaker_key = place(speaker_cb, SPEAKER, on_off(false), &speaker_glyph);
  camera_key_obj = camera_glyph = nullptr;
  if (with_video) camera_key_obj = place(camera_cb, VIDEO, on_off(false), &camera_glyph);
  place(hang_up_cb, HANGUP, red(), nullptr);
  paint_keys();
}

std::string timer_text() {
  const uint32_t s = live_since ? (esphome::millis() - live_since) / 1000 : 0;
  char out[12];
  std::snprintf(out, sizeof out, "%u:%02u", (unsigned) (s / 60), (unsigned) (s % 60));
  return out;
}

void forget_view_parts() {
  timer_label = mic_key = mic_glyph = speaker_key = speaker_glyph = camera_key_obj = camera_glyph = turns_key = turns_glyph = echo_key = echo_glyph = nullptr;
  room = {};
}

// The call's own server, where this build has one: started for a direct call, told what the keys say, stopped otherwise.
void serve_says() {
#ifdef CALL_SERVE
  call_serve::set_muted(mic_off || on_hold);
  call_serve::set_picture(with_video && !camera_off && !on_hold);
#endif
}
void serve_start() {
#ifdef CALL_SERVE
  if (serve_token.empty()) {
    call_serve::stop();
    return;
  }
  const auto peer = picture_fetch::split(stream_link);
  if (!call_serve::start(serve_token, peer.ok ? peer.host : "")) ESP_LOGW(TAG, "could not serve this call");
  serve_says();
#endif
}
void serve_stop() {
#ifdef CALL_SERVE
  call_serve::stop();
#endif
  serve_token.clear();
}
// The other screen has not come for this screen's stream: said once, and ESP Screens takes the call's media over.
void serve_watch(uint32_t now) {
#ifdef CALL_SERVE
  if (serve_token.empty() || serve_failed || stage != Stage::LIVE || on_hold) return;
  if (call_serve::viewed()) {
    serve_since = now;
    return;
  }
  if (now - serve_since < SERVE_WAIT_MS) return;
  serve_failed = true;
  ESP_LOGW(TAG, "the other screen does not come for this call's stream: through ESP Screens");
  say("direct", "", false);
#else
  (void) now;
#endif
}

void talk_up() {
  if (talk_link.empty() || talk_uplink::state() == talk_uplink::State::LIVE || talk_uplink::state() == talk_uplink::State::CONNECTING) return;
  if (!talk_uplink::start(talk_link)) ESP_LOGW(TAG, "could not start the voice");
  talk_uplink::set_muted(mic_off || on_hold);
}

void open_live_view() {
  free_card();
  claim_audio();
  talk_up();
  camera_muted = false;
  camera_close();  // whatever else fills the glass
  camera_open(FAKE_CAMERA, peer_name);
}

void leave_call() {
  restore_echo();
  serve_stop();
  talk_uplink::stop();
  on_hold = false;
  release_audio();
}

// ---- The list ----
struct Row { std::string id, name, icon, state; bool sound, video; uint32_t missed; };
std::vector<Row> rows;

void close_list() {
  if (list) lv_obj_delete(list);
  list = nullptr;
}

std::string pending_to;
bool pending_video = false;

void dial_cb(lv_event_t *e) {
  const auto index = reinterpret_cast<intptr_t>(lv_event_get_user_data(e));
  if (index < 0 || static_cast<size_t>(index) >= rows.size()) return;
  pending_to = rows[index].id;
  pending_video = lv_obj_has_flag(lv_event_get_target_obj(e), LV_OBJ_FLAG_USER_1);
  // Not from inside the key's own event: closing the list deletes the key.
  lv_async_call([](void *) {
    close_list();
    say("dial", pending_to, pending_video);
  }, nullptr);
}

const char *row_line(const Row &r) {
  using namespace screen_text::txt;
  if (r.state == "busy") return screen_text::tr(call_in_call);
  if (r.state == "quiet") return screen_text::tr(call_quiet);
  if (r.state == "offline") return screen_text::tr(call_offline);
  if (r.missed) return screen_text::tr(call_missed_at);
  return screen_text::tr(r.video ? call_available : call_sound_only);
}

void fill_list() {
  if (!list) return;
  auto *panel = lv_obj_get_child(list, 0);
  auto *body = lv_obj_get_child(panel, 2);
  lv_obj_clean(body);
  // Measured only after LVGL has laid the card out: before that it is 0 wide and at the top, and a card sized from that stays empty.
  lv_obj_update_layout(list);
  const int body_y = lv_obj_get_y(body);
  const int width = lv_obj_get_content_width(body), row_h = std::max(ui::touch_min() + ui::px(10), key_d() + ui::px(12)), d = key_d();
  int y = 0;
  if (rows.empty()) {
    // No other screen can be called: the card says so, it never stands empty.
    auto *none = lv_label_create(body);
    if (detail_font) lv_obj_set_style_text_font(none, detail_font, 0);
    lv_obj_set_style_text_color(none, theme::color(theme::OFF), 0);
    lv_label_set_long_mode(none, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(none, width);
    lv_label_set_text(none, screen_text::tr(screen_text::txt::call_no_screens));
    lv_obj_update_layout(none);
    y = lv_obj_get_height(none) + ui::px(8);
  }
  for (size_t index = 0; index < rows.size(); ++index) {
    const auto &row = rows[index];
    auto *line = plain(body);
    lv_obj_set_pos(line, 0, y);
    lv_obj_set_size(line, width, row_h);
    const bool off = row.state == "offline";
    disc(line, 0, (row_h - d) / 2, d, off ? theme::hex(theme::TRACK) : theme::hex(theme::KEY), row.icon.empty() ? PHONE : row.icon.c_str(), mini_icon_font, off ? theme::hex(theme::OFF) : theme::hex(theme::INK));
    int right = width;
    const auto key = [&](bool video) {
      right -= d;
      auto *k = disc(line, right, (row_h - d) / 2, d, theme::field(green(), 40), video ? VIDEO : PHONE, mini_icon_font, theme::icon(green()));
      lv_obj_add_flag(k, LV_OBJ_FLAG_CLICKABLE);
      if (video) lv_obj_add_flag(k, LV_OBJ_FLAG_USER_1);
      lv_obj_add_event_cb(k, dial_cb, LV_EVENT_SHORT_CLICKED, reinterpret_cast<void *>(static_cast<intptr_t>(index)));
      right -= ui::px(10);
    };
    if (row.sound) key(false);
    if (row.video) key(true);
    const int left = d + ui::px(12), words = std::max(ui::px(40), right - left);
    const lv_font_t *big = title_font();
    auto *name = lv_label_create(line);
    if (big) lv_obj_set_style_text_font(name, big, 0);
    lv_obj_set_style_text_color(name, theme::color(off ? theme::OFF : theme::INK), 0);
    lv_label_set_long_mode(name, LV_LABEL_LONG_DOT);
    lv_obj_set_width(name, words);
    lv_label_set_text(name, row.name.c_str());
    const int nh = big ? lv_font_get_line_height(big) : 24, lh = detail_font ? lv_font_get_line_height(detail_font) : 16;
    lv_obj_set_pos(name, left, (row_h - nh - lh) / 2);
    auto *note = lv_label_create(line);
    if (detail_font) lv_obj_set_style_text_font(note, detail_font, 0);
    lv_obj_set_style_text_color(note, row.missed ? lv_color_hex(theme::state(theme::ha::RED)) : theme::color(theme::OFF), 0);
    lv_label_set_long_mode(note, LV_LABEL_LONG_DOT);
    lv_obj_set_width(note, words);
    lv_label_set_text(note, row_line(row));
    lv_obj_set_pos(note, left, (row_h - nh - lh) / 2 + nh);
    y += row_h;
  }
  // The card as tall as its rows, up to the glass's own limit; more rows than that scroll.
  const int pad = std::max(0, body_y - detail_bar::metrics().y), panel_h = std::min(body_y + y + pad / 2, overlay_card::screen_height() * 86 / 100);
  lv_obj_set_height(panel, panel_h);
  lv_obj_set_height(body, std::max(1, panel_h - body_y - pad / 2));
  ESP_LOGI(TAG, "the list: %u rows, card %d high", (unsigned) rows.size(), panel_h);
  lv_obj_center(panel);
}
}  // namespace

void bind_speaker(esphome::speaker::Speaker *s) {
#ifdef USE_SPEAKER
  speaker_out = s;
  player.set_speaker(s);
#else
  (void) s;
#endif
}

void open_list() {
  close_list();
  const int w = overlay_card::screen_width(), h = overlay_card::screen_height();
  list = plain(lv_layer_top());
  lv_obj_set_size(list, lv_pct(100), lv_pct(100));
  lv_obj_set_style_bg_opa(list, LV_OPA_50, 0);
  lv_obj_set_style_bg_color(list, theme::color(theme::CAMERA_PAGE), 0);
  lv_obj_add_flag(list, LV_OBJ_FLAG_CLICKABLE);
  const int panel_w = std::min(w - ui::px(40), ui::px(ui::large() ? 640 : 460)), panel_h = std::min(h - ui::px(40), h * 86 / 100);
  auto *panel = plain(list);
  lv_obj_set_size(panel, panel_w, panel_h);
  lv_obj_center(panel);
  lv_obj_set_style_radius(panel, ui::px(ui::large() ? 28 : 18), 0);
  lv_obj_set_style_bg_opa(panel, LV_OPA_COVER, 0);
  lv_obj_set_style_bg_color(panel, theme::color(theme::CARD), 0);
  const int pad = ui::px(ui::large() ? 24 : 14), d = key_d();
  auto *title = lv_label_create(panel);
  if (title_font()) lv_obj_set_style_text_font(title, title_font(), 0);
  lv_obj_set_style_text_color(title, theme::color(theme::INK), 0);
  lv_label_set_text(title, screen_text::tr(screen_text::txt::call_title));
  lv_obj_align(title, LV_ALIGN_TOP_LEFT, pad, pad + (d - (title_font() ? lv_font_get_line_height(title_font()) : 24)) / 2);
  auto *x = round_key(panel, panel_w - pad - d, pad, d, theme::hex(theme::KEY), CLOSE, [](lv_event_t *) { lv_async_call([](void *) { close_list(); }, nullptr); });
  lv_obj_set_style_text_color(lv_obj_get_child(x, 0), theme::color(theme::INK), 0);
  auto *body = plain(panel);
  lv_obj_set_pos(body, pad, pad + d + pad / 2);
  lv_obj_set_size(body, panel_w - 2 * pad, panel_h - pad - d - pad);
  // Thirty screens do not fit a card: the rows scroll under the title, whose close key stays.
  lv_obj_add_flag(body, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_scroll_dir(body, LV_DIR_VER);
  lv_obj_set_scrollbar_mode(body, LV_SCROLLBAR_MODE_ACTIVE);
  rows.clear();  // what the list held the last time is not drawn: the answer comes within a moment
  say("list");
}

void on_contacts(const std::string &text_rows, bool append, bool more) {
  // A house with many screens comes in parts (`p`, `more`: one message holds about a dozen rows); the list is drawn once.
  if (!append) rows.clear();
  JsonDocument doc;
  if (deserializeJson(doc, text_rows)) return;
  for (JsonObject o : doc.as<JsonArray>()) {
    Row r;
    r.id = o["id"] | "";
    r.name = o["n"] | "";
    r.icon = o["i"] | "";
    r.state = o["s"] | "free";
    r.sound = (o["a"] | 0) == 1;
    r.video = (o["v"] | 0) == 1;
    r.missed = o["m"] | 0;
    rows.push_back(r);
  }
  if (!more) fill_list();
}

void on_call(const std::string &state, const std::string &key, const std::string &name, const std::string &icon, bool video,
             const std::string &new_link, const std::string &talk, bool films, const std::string &why, int voice_switch, int echo, const std::string &serve,
             const std::string &ringtone) {
  if (state == "set") {
    // The call's choices, changed on either screen: nothing else of the call moves.
    if (key != call_key || stage != Stage::LIVE) return;
    if (voice_switch >= 0) switching = voice_switch == 1;
    if (echo >= 0) cancelling = echo == 1;
    apply_echo();
    paint_keys();
    return;
  }
  ESP_LOGI(TAG, "%s %s", state.c_str(), name.c_str());
  if (state != "ring") ring_stop();
  if (state == "end") {
    if (call_key != key && !key.empty() && stage == Stage::NONE && why.empty()) return;
    call_key = key;
    peer_name = name.empty() ? peer_name : name;
    end_why = why;
    const bool was_live = stage == Stage::LIVE;
    stage = Stage::ENDED;
    leave_call();
    close_list();
    if (was_live) camera_close();
    show_end();
    return;
  }
  call_key = key;
  peer_name = name;
  if (!icon.empty()) peer_icon = icon;
  const bool video_before = with_video;
  with_video = video;
  peer_films = films;
  if (state == "out") {
    stage = Stage::OUT;
    claim_audio();
    show_out();
  } else if (state == "ring") {
    if (plugin_host::wake) plugin_host::wake("call", false);
    settings_screen::close();
    close_list();
    stage = Stage::RING;
    last_ring = 0;
    want_tone(ringtone);
    ring_since = esphome::millis();
#ifdef USE_SPEAKER
    if (!volume_lift::the().up(RING_LIFT) && (!ring_on || ring_on())) {
      const float before = volume_lift::the().now();
      const bool lifted = volume_lift::the().lift(RING_LIFT, ring_top);
      ESP_LOGI(TAG, "ring volume %.3f to %.3f (top %.3f)%s", before, volume_lift::the().now(), ring_top, lifted ? "" : ", not lifted");
    }
#endif
    show_ring();
    claim_audio();
  } else if (state == "live") {
    const bool again = stage == Stage::LIVE && camera_root;
    // The other's stream is another one, or the call turned between sound alone and pictures: the view is made again.
    bool changed = new_link != stream_link || (again && video != video_before);
    stream_link = new_link;
    talk_link = talk;
    on_hold = false;
    // Direct, this screen serves its own camera and voice under `serve`; said again without it, ESP Screens took over.
    if (serve != serve_token) {
      serve_token = serve;
      serve_since = esphome::millis();
      serve_failed = false;
    }
    serve_start();
    if (!again) {
      live_since = esphome::millis();
      // The call's choices as ESP Screens has them. A screen whose own switch says its calls start without voice switching
      // turns it off for the call, and both screens hear so.
      can_switch = voice_switch >= 0;
      switching = voice_switch == 1;
      can_cancel = echo >= 0;
      cancelling = echo == 1;
      apply_echo();
      if (can_switch && switching && switch_on && !switch_on()) {
        switching = false;
        say("switch", "", false);
      }
    }
    stage = Stage::LIVE;
    if (again && !changed) {
      serve_says();
      talk_uplink::set_muted(mic_off);
      if (!camera_muted) live_view::mute(camera.stream.handle, false);
      return;
    }
    open_live_view();
  } else if (state == "held") {
    on_hold = true;
    serve_says();
    talk_uplink::set_muted(true);
    if (camera_root) live_view::mute(camera.stream.handle, true);
  }
}

bool shown() { return stage == Stage::LIVE; }
bool holds() { return stage != Stage::NONE; }
live_view::Rect area() { return room; }
const std::string &link() { return stream_link; }
void sound_changed() { paint_keys(); }

void build(lv_obj_t *root, const std::string &name) {
  forget_view_parts();
  const auto m = detail_bar::metrics();
  const int w = overlay_card::screen_width(), h = overlay_card::screen_height(), d = key_d();
  const bool lying = w * 10 > h * 12;
  const int keys = with_video ? 4 : 3, gap = m.gap * 2;
  if (with_video) {
    // The other's picture in the room beside or above the keys (the doorbell's way, until the overlay of the next step).
    if (lying) room = {m.x, m.y, w - 3 * m.x - d, h - 2 * m.y};
    else room = {m.x, m.y, w - 2 * m.x, h - 3 * m.y - d};
    timer_label = lv_label_create(root);
    if (detail_font) lv_obj_set_style_text_font(timer_label, detail_font, 0);
    lv_obj_set_style_text_color(timer_label, theme::color(theme::CAMERA_NOTE), 0);
    lv_label_set_text(timer_label, "0:00");
    KeySpots at = lying ? KeySpots{w - m.x - d, h - m.y - keys * d - (keys - 1) * gap, 0, d + gap}
                        : KeySpots{(w - keys * d - (keys - 1) * gap) / 2, h - m.y - d, d + gap, 0};
    lay_keys(root, at, d);
    if (lying) lv_obj_set_pos(timer_label, w - m.x - d, m.y);
    else lv_obj_set_pos(timer_label, m.x, h - m.y - d - ui::px(4));
  } else {
    // A call with sound alone: its stream brings no pictures, and the app asks a room of at least 64 pixels a side.
    room = {w - 64, h - 64, 64, 64};
    const int dd = ui::px(ui::large() ? 150 : 84), cy = h * 40 / 100;
    disc(root, w / 2 - dd / 2, cy - dd / 2, dd, theme::hex(theme::CAMERA_TRACK), disc_glyph(), big_icon_font ? big_icon_font : mini_icon_font, theme::hex(theme::ON_ACCENT));
    const lv_font_t *big = title_font();
    const int y = cy + dd / 2 + dd / 4;
    text(root, name, big, theme::hex(theme::CAMERA_INK), y);
    timer_label = text(root, "0:00", detail_font, theme::hex(theme::CAMERA_NOTE), y + (big ? lv_font_get_line_height(big) : 28) + ui::px(4));
    const KeySpots at{(w - keys * d - (keys - 1) * gap) / 2, h - 2 * m.y - d, d + gap, 0};
    lay_keys(root, at, d);
  }
  // The call's two choices: small keys in the top corner on the keys' side, away from the keys a call is run with. On a
  // lying glass with a picture they stand under the timer, in the keys' column; elsewhere side by side at the top right.
  const int s = ui::touch_min(), between = m.gap;
  const bool column = with_video && lying;
  int at = 0;
  const auto small_key = [&](bool there, lv_event_cb_t cb, lv_obj_t **key, lv_obj_t **glyph) {
    if (!there) return;
    const int line = detail_font ? lv_font_get_line_height(detail_font) : 20;
    const int x = column ? w - m.x - d + (d - s) / 2 : w - m.x - s - at * (s + between);
    const int y = column ? m.y + line + between + at * (s + between) : m.y;
    *key = round_key(root, x, y, s, theme::hex(theme::CAMERA_TRACK), TURNS, cb, glyph);
    ++at;
  };
  small_key(can_switch, turns_cb, &turns_key, &turns_glyph);
  small_key(can_cancel, echo_cb, &echo_key, &echo_glyph);
  paint_keys();
  if (camera_spinner) lv_obj_add_flag(camera_spinner, LV_OBJ_FLAG_HIDDEN);
  tick(esphome::millis());
}

void closing() {
  // A view that goes while the call stands (a doorbell's ring): the app's `held` says how; the voice stops with it.
  if (stage == Stage::LIVE) talk_uplink::stop();
  forget_view_parts();
}

void tick(uint32_t now) {
#ifdef USE_SPEAKER
  player.loop();
#endif
  serve_watch(now);
  // The add-on ends a ring after 45 s; if it went away meanwhile nobody says so, and a ring must not go on by itself.
  if (stage == Stage::RING && now - ring_since > RING_GONE_MS) {
    ESP_LOGW(TAG, "the ring was never ended");
    ring_stop();
    leave_call();
    free_card();
    stage = Stage::NONE;
    call_key.clear();
  }
  if (stage == Stage::RING && !ring_tone(now) && !tone_on_its_way(now) && (!last_ring || now - last_ring >= RING_EVERY_MS)) {
    last_ring = now;
    ring_once();
  }
  if (hung_up_at && (stage == Stage::NONE || stage == Stage::ENDED)) hung_up_at = 0;
  if (hung_up_at && now - hung_up_at >= HUNG_UP_WAIT_MS) {
    ESP_LOGW(TAG, "no answer to the end of the call: ended here");
    hung_up_at = 0;
    on_call("end", call_key, "", "", false, "", "", true, "gone");
  }
  if (stage == Stage::ENDED && now - end_at >= END_SHOWN_MS) {
    free_card();
    stage = Stage::NONE;
    call_key.clear();
    release_audio();
    live_since = 0;
  }
  talk_uplink::state();  // reaps a talk that ended by itself
  if (stage == Stage::LIVE && timer_label) {
    const std::string t = timer_text();
    if (t != timer_said) { timer_said = t; lv_label_set_text(timer_label, t.c_str()); }
  }
}

bool direct() {
#ifdef CALL_SERVE
  return talk_uplink::available();
#else
  return false;
#endif
}
void dial(const std::string &to, bool video) { say("dial", to, video); }
void bench_dial(const std::string &to, bool video) { say("dial", to, video); }
void bench_answer() { say("answer"); }
void bench_end() { say(stage == Stage::RING ? "decline" : stage == Stage::OUT ? "cancel" : "end"); }

}  // namespace call
}  // namespace runtime_tiles
#endif
