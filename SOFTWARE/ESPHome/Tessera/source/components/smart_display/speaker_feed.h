#pragma once
// Handing sound to one of ESPHome's speakers from the main loop: the one rule every part of the firmware that plays a
// sound goes by (a plugin's or a kept sound through SoundPlayer in plugin_sound.h, a live camera's sound through
// SoundPump in live_view.h). docs/SOUNDS.md, "Handing sound to a speaker".
//
// A speaker gets sound only while it runs. One that is stopped is started and gets nothing this time; one that is
// starting or stopping gets nothing either, and the caller tries again on its next pass, as it does when a speaker is
// full. Never play() into a speaker that is not running: ESPHome's ResamplerSpeaker (ts_speaker, ts_media_speaker)
// makes a new ring buffer in its own task as it starts and stores it in a weak_ptr (resampler_speaker.cpp), while its
// play() locks that weak_ptr from the main loop, with no lock between the two. The store drops the weak_ptr's old
// control block, so a lock at that moment takes the mutex of freed memory, and the screen restarts on FreeRTOS's
// spinlock assert in xQueueSemaphoreTake (a tester's Guition 7-inch on 0.70.0, after 20 to 30 taps with a tap sound,
// a live camera with sound on the glass). play() into a stopped one also starts it itself, so every first piece of a
// sound ran into that store. Once the speaker reports it runs, the store is done.
//
// What it knows: is_running(), is_stopped(), start() and play() of a speaker. Not what is played or how fast.
// tests/test_speaker_feed.cpp.
#include <cstddef>
#include <cstdint>

namespace speaker_feed {

// Hands `length` bytes to `speaker` if it runs and returns what it took; 0 while it is not running (and starts one
// that is stopped).
template<typename Speaker> size_t play(Speaker &speaker, const uint8_t *data, size_t length) {
  if (!speaker.is_running()) {
    if (speaker.is_stopped()) speaker.start();
    return 0;
  }
  return speaker.play(data, length, 0);
}

}  // namespace speaker_feed
