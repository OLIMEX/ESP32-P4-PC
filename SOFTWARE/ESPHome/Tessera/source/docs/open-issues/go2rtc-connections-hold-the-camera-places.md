# Connections of Home Assistant's go2rtc that hold every place of a screen's camera

## The symptom

A screen's own camera (Screen camera's part Video) serves three viewers at a time. On a Guition 10.1 all three places
were taken by connections from Home Assistant while nobody watched: the green dot that says the camera is being
watched was on, a still through Home Assistant answered 500, a stream through Home Assistant gave 0 pictures in 20
seconds, and another screen's tile of this camera stayed empty (the app counted 0 pictures in 124 seconds for it).
Each new viewer was refused. Restarting the screen did not help: the three connections were back within three
seconds. Only a restart of Home Assistant set the places free.

Seen once in this form, on one screen, on 2026-11-30, after a night in which the camera gave no video at all.

## What we know (2026-11-30)

- How it began. On ESPHome 2026.11.1 (ESP-IDF 5.5.6) Screen camera 0.7.3 and older start no camera: the screen logs
  `CSI: esp_cam_new_csi_ctlr(207): failed to configure format conversion` and `capture STREAMON failed: No such
  process` at every viewer. A viewer is then set up and gets no picture. Up to 0.7.3 a viewer that played left only
  when a send to it failed, and with no pictures nothing was sent, so nothing failed. The screen logged `A viewer was
  refused: 3 watch already` again and again that morning (07:18 to 07:24 local time, a still asked once a minute).
- Home Assistant's log, from go2rtc, at 07:46:41: three lines `producer.go:170 > error="read tcp ...:8554: i/o
  timeout"` for the screen's address, within three milliseconds of each other. go2rtc gave up on three connections at
  once and, by the screen's count, kept them.
- The screen was updated to Screen camera 0.7.4 and restarted at 07:49. From then the camera worked (15.1 pictures a
  second encoded). Three connections took the places within three seconds of the restart.
- With 0.7.4 a refusal says how long ago each place was heard. Between 07:51 and 08:19 the screen logged, among
  others, `(last heard from 51 s, 51 s, 50 s ago)`, `(0 s, 0 s, 54 s)`, `(4 s, 4 s, 3 s)`, `(27 s, 27 s, 26 s)`,
  `(47 s, 47 s, 46 s)`, `(54 s, 54 s, 53 s)`. The three were heard at the same second and never more than about 55
  seconds ago: a keep-alive every 55 seconds, which is go2rtc's pace for a session time-out of 60 seconds. They also
  read: the screen sent them its 15 pictures a second without a full connection.
- So to the screen they were three viewers in good standing. Home Assistant all the same had no picture to give: its
  still opened a fourth connection, was refused and answered 500.
- Tried in this order, each with the places still taken after it: the other screen turned to a page without the tile
  for two minutes; a restart of the app; a reload of Home Assistant's go2rtc entry (the screen saw no connection end,
  so that reload does not restart go2rtc's process).
- A restart of Home Assistant ended all three. After it, on the same screen: a still 200 twice, 43 and 42 pictures
  in 20 seconds through Home Assistant, three viewers play and a fourth is refused and gets in when one leaves, and
  all places free after the viewers left.
- A reTerminal D1001 and a Guition 7-inch in the same Home Assistant went through the same night and had free places
  after their update to 0.7.4, without a restart of Home Assistant. Why the 10.1 differed is not known. One difference
  that was seen: the 10.1's camera is on two tiles of another screen, so the app asks Home Assistant for its pictures
  all day. Whether the other two cameras are on a tile anywhere was not checked.

## What Screen camera 0.7.4 changes

Rules in `viewer_room.h`, proven on the three boards with viewers made for it:

- A place comes free when nothing was heard from its viewer for 75 seconds (the session's 60 seconds and a quarter):
  a silent viewer was let go at 75.0 seconds, one with a keep-alive every 25 seconds stayed 110 seconds.
- A place comes free when its connection takes nothing for 15 seconds (a viewer that stopped reading), while the
  other viewers keep their pictures.
- The camera starts again on ESPHome 2026.11.1, so the night of failures that began this does not come back.

This covers connections that were given up: they send no keep-alive, or do not read. It does not cover what held the
10.1: connections that read and send their keep-alive. The screen cannot tell those from people watching, and the
rule is right to keep them.

## Ruled out

- The screen holding dead connections: every one of the three was heard within 55 seconds and took its pictures.
- The other screen's tile as the holder: off the page for two minutes, nothing changed.
- The app as the holder: restarted, nothing changed.
- A reload of the go2rtc entry as a cure.

## Candidates

A reading, none of it proven.

1. go2rtc kept three producers for the same address that no stream of its own points at any more, left from the
   failures (its `i/o timeout` lines), and goes on connecting them again. A new ask from Home Assistant then makes a
   fourth producer instead of using one of the three.
2. Home Assistant registered the same camera with go2rtc under more than one name that night (a stream is registered
   again when its source or its entity changes), and each name keeps its own connection.
3. The pictures did reach go2rtc, and what failed was Home Assistant's still: `async_camera_image` in the Tessera
   video integration asks go2rtc first and falls back to ffmpeg with a connection of its own, which is the fourth
   one that was refused. That would explain the 500, not the empty tile.

## The deciding experiment

When a screen refuses with `3 watch already` and nobody watches, read go2rtc's own list before anything is restarted:
its API on the Home Assistant host (`/api/streams`) names every stream with its producers and consumers. Three
producers for one screen's address, under one name or three, and whether any has a consumer, separates the candidates.
To make the state on purpose: a screen on ESPHome 2026.11.1 with Screen camera 0.7.3, its camera on a tile of another
screen, left for some hours; then update the plugin and look. If go2rtc holds producers without a stream, that is its
bug to report, and a note for users belongs in the release (a restart of Home Assistant once, if the video stays
empty after the update). If Home Assistant registered the camera more than once, the Tessera video integration is the
place to look. A rule on the screen (a newcomer from an address that already holds every place takes the oldest of
them) is the last resort: it would push out real viewers behind one address.

## Pointers

Plugins repository: `plugins/screen_camera/components/screen_video/viewer_room.h` (the rules and their numbers),
`rtsp_server.cpp` (`let_go_()`, `room_()`, the refusal's log line), `tests/test_viewer_room.cpp`,
`components/esp_video_camera/csi_input_format.cpp` (why the camera did not start). Core repository:
`screen_manager/app/ha_integration/tessera_video/camera.py` (`async_camera_image`, `stream_source`),
`screen_manager/app/screen_video.py`, `screen_manager/app/picture_service.py` (the tile's pictures), docs/CAMERA.md,
and docs/open-issues/picture-engine-left-open.md, which names the video's viewers as left open.
