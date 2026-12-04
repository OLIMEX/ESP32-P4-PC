// clang++ -std=c++17 -Wall -Wextra -Werror -I. tests/test_speaker_feed.cpp -o /tmp/test_speaker_feed && /tmp/test_speaker_feed
// The rule for handing sound to a speaker (speaker_feed.h): only a speaker that runs gets sound; one that is stopped is
// started and gets nothing that time; one that is starting or stopping gets nothing. ESPHome's ResamplerSpeaker stores
// a new ring buffer from its own task while it starts, and a play() from the main loop at that moment took the mutex of
// freed memory (docs/SOUNDS.md, "Handing sound to a speaker").
#include "../components/smart_display/speaker_feed.h"
#include <cassert>
#include <cstdio>

enum State { STOPPED, STARTING, RUNNING, STOPPING };

struct Speaker {
  State state = STOPPED;
  int starts = 0, plays = 0;
  size_t room = 100;
  bool is_running() const { return state == RUNNING; }
  bool is_stopped() const { return state == STOPPED; }
  void start() {
    ++starts;
    // ESPHome's speakers take a start as a command; the state follows in their own loop.
  }
  size_t play(const uint8_t *, size_t length, uint32_t ticks) {
    assert(ticks == 0);  // the main loop never waits on a speaker
    assert(state == RUNNING);
    ++plays;
    return length < room ? length : room;
  }
};

int main() {
  const uint8_t sound[64] = {};

  // Stopped: started, nothing handed over.
  Speaker s;
  assert(speaker_feed::play(s, sound, sizeof sound) == 0);
  assert(s.starts == 1 && s.plays == 0);

  // Starting: its task may be storing its ring buffer now; nothing handed over, no second start of our own.
  s.state = STARTING;
  assert(speaker_feed::play(s, sound, sizeof sound) == 0);
  assert(s.starts == 1 && s.plays == 0);

  // Running: what it takes.
  s.state = RUNNING;
  assert(speaker_feed::play(s, sound, sizeof sound) == sizeof sound);
  s.room = 10;
  assert(speaker_feed::play(s, sound, sizeof sound) == 10);
  assert(s.plays == 2 && s.starts == 1);

  // Stopping: nothing, and not started again until it has stopped.
  s.state = STOPPING;
  assert(speaker_feed::play(s, sound, sizeof sound) == 0);
  assert(s.starts == 1 && s.plays == 2);
  s.state = STOPPED;
  assert(speaker_feed::play(s, sound, sizeof sound) == 0);
  assert(s.starts == 2 && s.plays == 2);

  std::puts("speaker_feed: ok");
  return 0;
}
