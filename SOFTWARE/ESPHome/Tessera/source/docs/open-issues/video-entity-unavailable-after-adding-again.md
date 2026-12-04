# A screen's video entity that stays unavailable after the screen was added to ESPHome again

## The symptom

The video entity of a reTerminal D1001 (the camera "Video" that the Tessera video integration puts on the screen's
device) read `unavailable` in Home Assistant, and a still and a stream asked through Home Assistant both answered 404
at once. The screen itself was fine: a viewer straight on its RTSP port got pictures and sound at the same minute. One
reload of the entity's own Tessera video entry, by hand, brought it back: the entity read `idle`, a still answered 200
with a picture of 121 KB, and a stream gave 42 pictures in 20 seconds.

Seen once, on one screen, on 2026-11-30. Two other screens with the video in the same Home Assistant were available.

## What we know (2026-11-30)

- The app was the dev app, the screen ran firmware 0.69.0 on ESPHome 2026.11.1 with Screen camera 0.7.4. Home
  Assistant's version was not written down.
- Before the reload, Home Assistant's entity registry gave the entity to the Tessera video entry, and the same entry
  after it: the reload made no new entry and no new entity, it only set the same entry up again.
- The reload answered `require_restart: false` and the entity was available within seconds.
- The bench notes of that house say the screen's ESPHome entry had been made again about six days before (the screen
  removed from ESPHome and added again). That was not checked in Home Assistant's registries on the day, and nobody
  knows how long the entity had been unavailable.
- Not read before the reload, and so lost: the state Home Assistant gave the Tessera video entry (`loaded`,
  `setup_retry`), the id of the ESPHome entry the camera held, and whether the screen's device in the registry was
  the one the entry's data names. Read these first when it is seen again.
- What the code says should have happened: the camera asks Home Assistant for the screen's ESPHome entry by its id
  every time (`_entry()` in `camera.py`). The first time that entry is gone it schedules one reload of its own entry
  and remembers that it did (`_gone`). Set up again, the entry finds no ESPHome entry on the device and raises
  `ConfigEntryNotReady`, and the app's `Videos.sync` takes away an entry in `setup_retry` and makes a new one for the
  screen's device of today. An entity that is `unavailable` for days, and that one plain reload cures, means this
  chain stopped somewhere while the device and a good ESPHome entry were both there.

## Ruled out

- The screen, its camera and the plugin: direct viewers played while the entity was unavailable.
- The stream's password: after the reload the same screen answered Home Assistant without a change on the screen.
- A missing or doubled entry: one entry before and after, the same one.

## Candidates

A reading of the code, none of it proven.

1. The reload the camera schedules runs once for the life of the object, and it is scheduled from the `available`
   property. If that reload ran at a moment the screen's device still held its old entry (removing a screen and adding
   it again takes a person a while), the new camera object kept the old entry's id, or the set up failed in a way that
   is not `ConfigEntryNotReady`, and nothing asks a second time.
2. `available` is only asked when Home Assistant writes the entity's state. A camera whose state nobody writes may
   never be asked after the ESPHome entry returned, so it keeps `unavailable` although `_entry()` would answer.
3. The app's `Videos.sync` only acts on an entry in `setup_retry`. An entry that is `loaded` with a camera that calls
   itself unavailable is outside its rule, so nothing in the app notices it.
4. On Home Assistant 2026.11 a device belongs to one entry. If adding the screen again kept the device's id but gave
   it a new ESPHome entry, the camera's stored id points at an entry that is gone while `_screen()` would find the new
   one at once: exactly what a reload does.

## The deciding experiment

On a test Home Assistant with one screen that has the video: note the Tessera video entry's state and the entity's
state, remove the screen from the ESPHome integration, wait a minute, add it again, and read both states every ten
seconds for five minutes, with debug logging on for `custom_components.tessera_video`. Then the same with the app
stopped, to see what the integration does alone. If the entity stays unavailable with the entry `loaded`, candidate 2
or 4 holds and the camera should set its entry up again whenever the ESPHome entry it finds differs from the one it
was made with, not once. If the entry sits in `setup_retry` and the app leaves it, look at `Videos.sync`.

## Pointers

Core repository: `screen_manager/app/ha_integration/tessera_video/camera.py` (`_entry()`, `available`, `_screen()`,
`async_setup_entry`), `screen_manager/app/screen_video.py` (`Videos.sync`, the rule for `setup_retry`),
`tests/test_screen_video.py`. Plugins repository: nothing, the plugin was not part of it.
