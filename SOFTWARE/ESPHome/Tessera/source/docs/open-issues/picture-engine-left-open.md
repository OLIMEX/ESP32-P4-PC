# The picture layers: what their design left open

docs/PICTURE_ARCHITECTURE.md maps the picture engine, the glass, the streams and the Screen camera plugin as they are.
The design they were built from (2026-10-24) named a few things that were not built, or were left to a measurement of
their own. Each section here says what is known, what is built since, the candidates and the experiment that decides.
What is said of the Screen camera plugin was read in the plugins repository's dev branch on 2026-11-28.

## The camera's mode is a string and the first row of a table

`resolution: auto` (Screen camera's `plugin.yaml`) sends `VIDIOC_S_FMT` without a size and reads back what the sensor
took: the first mode of its driver's table. The OV02C10 got a 1280 x 720 mode put first for the video; a larger sensor
is told a smaller mode in the part's YAML. What the consumers need is known to the code and not to the choice: the
encoder's whole macroblocks of 16 and at most 1280 x 800 (its reference frame lives in internal RAM), its 15 frames a
second, and sensing's smallest useful frame (128 x 72).

What is known: esp_video 2.4 answers `VIDIOC_ENUM_FRAMESIZES` on the MIPI-CSI device with one entry, the size the
sensor runs at now (`common_video_enum_framesizes`, index 0 only), not the sensor's table; the mode a sensor starts in
is esp_cam_sensor's own default (a Kconfig choice for the SC202CS, the first row of the OV02C10's table). Choosing by
capability needs the sensor's format array (`esp_cam_sensor_query_format`, which esp_video does not hand out through
V4L2) and `VIDIOC_S_SENSOR_FMT` to switch the sensor and the ISP before the stream starts.

Built since: the plugin switches the sensor's format itself for a field of view a person picks (Sharp, the middle at
1280 x 720, or Full, the OV02C10's whole array with two columns averaged in the sensor): the capture task sets the
sensor's format with `VIDIOC_S_SENSOR_FMT` before the capture's format, from the sensor's own list of fields
(`esp_video_camera.cpp`, `apply_field_`; `camera_sensor.h`). So the road a chooser would take exists; the choice by
what the consumers need does not.

Candidates, for where a chooser goes: in the copy of the camera driver as a marked change (the sensor's modes are known
only once esp_video is up, inside the copy's setup), or in a component of the plugin's own that the copy hands the modes
to through one added call. Both keep the copy's NOTICE honest; the second keeps the copy smaller. The design's sketch
of the chooser: pure, the sensor's modes in, the consumers' wishes in, one mode out (the largest every wish takes, then
the one nearest the wished frame rate), tested on a PC, with an explicit `resolution` kept as an override.

The experiment that decides: both sensors on real glass (the OV02C10 on a Guition 10.1, the SC202CS on a reTerminal
D1001), the chooser's mode against today's: the video's frame rate, the PPA's time a frame beside two live tiles, and
internal RAM.

## The camera's pipeline is a word in the YAML

`device: jpeg` (an RGB565 capture, the JPEG encoder on demand, `plugin.yaml`) or `device: csi` (a YUV420 capture for the
video, `parts/video.yaml`) is set by the part's YAML, not decided from who consumes the frames. The design's next step
is one YUV420 capture for stills and video alike, the JPEG encoder on demand from the same frames, so the part Video
stops changing the camera's mode. Not measured: what the JPEG encoder costs from YUV420 against RGB565, and whether Home
Assistant's stills stay as quick. The experiment: a D1001 with the video off and its stills from a YUV420 capture, the
time a still takes and its look against today's.

## The video's cut of a camera a few pixels over the stream

In the Sharp field the Guition's OV02C10 gives 1288 x 728, which is not whole macroblocks, and the video cuts the middle
1280 x 720 out of every frame on the PPA, about 60 ms a frame on the one device the live tiles share (docs/CAMERA.md,
"What travels"). Screen camera's encoder takes only a frame whose stride is its width (`video_encoder.cpp`).

What is known: esp_h264 1.3.8 has no stride in its public input (`esp_h264_enc_in_frame_t` is a buffer and a length),
but the YUV input's 2D-DMA descriptor is set in `esp_h264_enc_hw_cfg_dma_yuv_bs` (`hw/src/esp_h264_enc_hw_param.c`,
lines 491-497, `ha` the picture's width), a function of another file than its caller, so a linker wrap could give it
the camera's stride and the window's start.

Candidates: that wrap, which leans on internal API that may move with esp_h264; or a sensor mode in whole macroblocks
(the first section). The experiment: the wrap on a Guition 10.1, the encoder reading the window of a 1288 x 728 frame:
the video's frame rate and the PPA's time beside two live tiles, against the cut.

## The video's viewers

A dev tester's Guition 10.1 (October 2026) logged "A viewer watches (one more)" dozens of times in 45 seconds, then
every second: a peer opening and closing a session again and again, with three places for viewers on the screen.

Built since: the server gives a newcomer a free place first, else the place of a connection that does not play and has
been silent longest, and refuses a newcomer only when every place plays (Screen camera's viewer places, with a PC test,
after "3 watch already" on a Guition 10.1 on 2026-11-16). And Home Assistant's `tessera_video` takes a still from the
stream go2rtc already has open; ffmpeg, which opens an RTSP session of its own for every still a dashboard asks for, is
used only without go2rtc (`screen_manager/app/ha_integration/tessera_video/camera.py`, `async_camera_image`).

Not built: a viewer as a peer address with one session, a session opened again within a cool-down of its own closing
refused with 503 and logged once with the address. Open: whether the storm still happens with the two changes above.
The experiment: a dashboard with the screen's camera on a Home Assistant with go2rtc and on one without, and the
server's log of viewers over ten minutes each.

## One budget for the streams together

What restarted P4 screens under load in October 2026 was the main loop blocked in a synchronous call to the Wi-Fi
co-processor (`wait_for_sync_response` in esp_hosted's RPC) whose answer never came, the SDIO receive path dropping a
block while its copy task was still busy with the last one (esp-hosted-mcu #197). The task watchdog of every P4 is 20
seconds since (`packages/hardware/esp32p4-core.yaml`), so a lost answer is a failed call and a 5-second stall of the main
loop, not a restart. Measured on a reTerminal D1001 with two live tiles (345 and 140 KB a second in; the larger one 10
pictures a second of 744 x 408, 87 ms of glass work each, the two together 1.3 seconds of glass work a second): the
receive side fell behind the pictures. So the inbound rate is bounded by the SDIO link and the glass work per picture,
not by the decode.

The limits there are each live in their own place (docs/PICTURE_ARCHITECTURE.md, section 6); none is for the sum. Not
built, as the design had it:

- an inbound rate for the streams together, from the Wi-Fi path's kind (a co-processor over SDIO gives about 2.6 MB/s on
  a P4 to one download and far less to several streams beside the RPC's answers; an S3's own radio less again), and a
  share of it for the streams, as a share of the PSRAM is theirs;
- the glass work of a picture of a stream's size (the copies the stream reports measure), so that the streams together
  never take more of each second than the main loop can spare;
- the streams at once from those, rather than the engine's constant;
- one floor of internal RAM every consumer honours (the streams' tasks, the video, the download), below which a part is
  dropped and reported, as the video does already (80 KB, again above 110 KB);
- the screen's stream budget in its question beside `live`, so the app sends a screen under load fewer pictures a
  second, and fewer still while two streams are up, beside the back-pressure it has (the next picture is made once the
  last has left the host).

And beside it: which synchronous call blocked the main loop in those restarts is not known. Candidates: the standby's
doze and wake (`screen_power::doze_wifi`, `esp_wifi_get_ps` and `esp_wifi_set_ps` on the main loop), the signal strength
every ten minutes, and ESPHome's own Wi-Fi calls. Under load each is a 5-second stall when its answer is lost, so the
doze's two calls belong off the main loop.

The experiment that decides: a reTerminal D1001 with two live tiles and the video, the inbound rate and the RPC's failed
calls counted for an hour, with and without a cap on the streams' pictures a second from the app; and the main loop's
record at a failed call (`loop_record.h`) to name the call.

## Pointers

`components/smart_display/picture_engine.h` (`limits`), `live_view.cpp` (the pace and the reports), `pressure.h`,
`screen_power.h`, `screen_manager/app/live_stream.py`; in the plugins repository `plugins/screen_camera/components/`
(`esp_video_camera`, `screen_video`); docs/CAMERA.md, "The screen's own camera as video in Home Assistant".
