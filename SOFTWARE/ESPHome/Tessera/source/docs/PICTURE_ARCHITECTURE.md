# Pictures and cameras: the layers in code

docs/PICTURES.md says what a picture is and how it travels; docs/CAMERA.md says what a person sees of cameras. This
page is the map of the code under both: the files of each layer, what a layer may and may not know, where each fact of
the hardware is read, where each limit lives, and the places a change of each kind touches (section 9). Every file in
`components/smart_display/` opens with what it is, what it knows and which test proves it; this page says how they
fit, and why they are cut where they are.

Three products share these blocks, and the same rules hold in each: the firmware (`components/smart_display/`), ESP
Screen Manager (`screen_manager/app/`) and the Screen camera plugin (the plugins repository, `plugins/screen_camera/`).
Nothing of a board's name belongs in any of them (AGENTS.md, "Behaviour lives once"); what a board brings is a fact of
its chip, its panel or its sensor, and the layers below are keyed on those facts.

## 1. The files

### 1.1 On the screen

One table per layer, from the owners at the top to the glass at the bottom (section 3 says what each layer is). Every
file is in `components/smart_display/` unless its path says otherwise. Proof "glass" means no PC test can reach it:
it is proven on a board, looking at the moments it touches.

**The owners**, the parts of the tile renderer that draw pictures with LVGL. Each `*_lvgl.h` belongs to
`runtime_tiles.h`'s translation unit and holds no rule of its own: the rules are the pure headers of the next table.

| File | What it holds | Proof |
|---|---|---|
| `runtime_tiles.h` | the one sender of a question (`picture_ask`, which names the engine's formats first), a picture's pace on a still glass (`picture_pace`), and the parts below in their place | through the parts' tests |
| `picture_rounds_lvgl.h` | what every picture wants each round (`pictures_round`, `camera_want`, `alert_want`, `card_cover_want`, `tile_picture_want`, `card_picture_wants`) and what came of a download (`picture_done`); the loader bound to the store, the slots and what each slot's download holds (`in_slot`) | `tests/test_picture_loader.cpp` |
| `picture_store_lvgl.h` | the store bound to PSRAM and its budget (`budget_for` at boot), the pictures by key (`picture_of`, `pictures_collect`, `picture_cap`), a slot's hooks (`slot_hooks`), the album covers | `tests/test_picture_store.cpp` |
| `tile_picture_lvgl.h` | a tile's own picture: its question (`tile_ask`) and where it lies on the card (`tile_picture_place`) | `tests/test_tile_picture.cpp` |
| `full_view_lvgl.h` | the full view, a camera, a map or a picture over the whole glass (`camera_open`, `camera_close`, `camera_request`), its keys and its map sheet | `tests/test_camera.py`, `tests/test_map_card.py` |
| `camera_view_lvgl.h` | the three slots as the YAML binds them (`ImageHooks`: `camera_full`, `camera_thumb`, `camera_live`), what the full view, the alert and the doorbell remember of a picture, the alert card's layout | `tests/test_camera_view.cpp`, `tests/test_camera.py` |
| `camera_answer_lvgl.h` | the board's picture tick (`camera_tick`) and what an answer with a picture does (`camera_answer`: the camera's, the alert's, the screensaver's) | `tests/test_camera.py`, `tests/test_alert.py` |
| `live_spots_lvgl.h` | the live spots bound: which may stream (`live_tiles_round`), their question (`live_spot_ask`), their stream opened (`live_spot_open`) and stopped under a cover (`live_stop_covered`), their events (`live_tick`) | `tests/test_live_spots.cpp` |
| `live_view_lvgl.h` | the full view's stream: its room (`live_area`), whether it may stream (`live_wanted`), what LVGL draws over a live picture (`drawn_over`), the sound key | `tests/test_live_view.cpp` |
| `plugin_host.cpp` (its picture parts) | a plugin's places measured and laid, `ui::picture`, `ui::set_picture`, `ui::live`; the camera watched for the dot (`watch_camera`) | the host renders with a plugin |
| `capture_dot.h` | the dot while the screen's own camera is in use (`watch`, `capturing`), included by `plugin_host.cpp` alone | glass |
| `module_doorbell.cpp` | a ring's view over the camera full view | glass |

**The bookkeeping**: pure C++, free of LVGL and ESPHome, every owner goes through it.

| File | What it holds | Proof |
|---|---|---|
| `picture_question.h` | the one question every owner asks (`Question`, `Place`, `Owner`, `Fit`), its JSON (`json`), the fields an older app reads (`legacy`), the numbers by which an answer finds its owner (`Numbers`) | `tests/test_picture_question.cpp`; both sides `tests/test_pictures.py` (`FirmwareQuestions`) |
| `picture_loader.h`, `picture_loader.cpp` | one route for every picture: who wants what, one download at a time, the most urgent first; a picture without a place in the store keeps its slot once (`in_slot`, `stands_aside`). The bodies are a unit of their own for the Xtensa literal range (docs/RELEASING.md) | `tests/test_picture_loader.cpp`, `tests/test_pictures_ahead.cpp` |
| `picture_store.h` | the pictures kept within one budget (`budget_for`, `cap_for`, `ENTRIES`), taken over from a download without a copy (`adopt`), filed under a new key on a 304 (`rekey`) | `tests/test_picture_store.cpp` |
| `tile_picture.h` | a tile's frame, key and question; a plugin tile's places as the parts of one picture | `tests/test_tile_picture.cpp` |
| `camera_view.h` | the rhythm of asking and loading again (`REFRESH_MS`, `GAP_MS`, `ASK_AGAIN_MS`, `SETTLE_MS`) and when tiles are seen (`tiles_seen`) | `tests/test_camera_view.cpp` |
| `camera_turn.h` | how far the screen's own camera turns its picture to stand upright, 0 or 180 | `tests/test_camera_turn.cpp` |
| `picture_motion.h` | a picture that moves slowly over the glass (the screensaver's photos) | `tests/test_picture_motion.cpp` |

**The download**: how a picture's bytes reach the screen.

| File | What it holds | Proof |
|---|---|---|
| `http_get.h`, `http_get.cpp` | the link, the answer's head and the socket every download from the app shares (docs/SCREEN_FILES.md) | `tests/test_picture_fetch.cpp`, `tests/test_live_view.cpp` |
| `picture_fetch.h` | the BMP decoder row by row (`Decoder`), the gatherer of a whole JPEG (`Gather`), the three slots (`Slot`) | `tests/test_picture_fetch.cpp` |
| `picture_fetch.cpp` | the download task and its socket, the hand-off to the main loop (`tick`, `hand_over`), a gathered JPEG decoded by the engine | the host renders |
| `packages/features/camera.yaml` | the three slots bound to `picture_fetch` (`BOOT_CAMERA_HOOKS`), the 50 ms hand-off, `SCREEN_PICTURES`, `LV_USE_IMAGE`, `LV_USE_SNAPSHOT`, the alert's frame | the build |
| `web/wasm/image_transport.h` | the editor's preview: the same slots bound to a fetch in the browser | the preview's tests |

**The streams**: a camera's pictures written onto the glass past LVGL, on a board that streams.

| File | What it holds | Proof |
|---|---|---|
| `live_spots.h` | the one machine of the live tiles and a plugin's live places (`Spots`): what streams, asks, stops and gives up; the full view's handle and tries (`ViewStream`) | `tests/test_live_spots.cpp` |
| `live_view.h` | the stream's framing (`Reader`), a tile's look and what is laid over its picture (`Look`, `Overlay`, `overlay_shade`, `overlay_marks`, `lay_overlay`, `draw_loader`), the turn between a picture and the glass (`turn_between`), how the streams are counted (`Census`, `room_for`, `beside`), the full view's waiting link (`ViewWait`), the sound's rules (`sound_part`, `SoundPump`, `SoundClaim`), and the streams' API | `tests/test_live_view.cpp`, `tests/test_live_sound.cpp` |
| `live_view.cpp` | each stream's task: where its pictures come from (the app's link, the app's stream, the screen's own camera), the decode, the overlay and the copy under the glass, a tile's pace, the sound to the speaker, the 10 s reports | glass |
| `pressure.h`, `pressure_lvgl.h` | the governor: what a busy screen gives up first (`STEPS`, `FLOOR`, `level_of`), which a stream's pace obeys | `tests/test_pressure.cpp` |

**The engine**: what turns bytes into pixels and pixels into other pixels.

| File | What it holds | Proof |
|---|---|---|
| `picture_engine.h` | the formats taken whole (`whole_formats`, `JPEG`), the limits each engine sets (`Limits`, `limits()`, `tile_pps`), where a picture goes (`fit`, `cut`, `scaled`), the copy (`Block`, `client`, `drop`, `blit`), the decode (`start`, `ready`, `input`, `output`, `info`, `decode_into`, `decode`), a P4's encode (`encode`), the one turn mapping (`ppa_angle`); inline stubs everywhere else | `tests/test_picture_engine.cpp` |
| `picture_engine_p4.cpp` | an ESP32-P4's: the hardware JPEG decoder and encoder, the PPA's copy with its scale and turn, the client with the glass's bursts | glass |
| `picture_engine_s3.cpp` | an ESP32-S3's with PSRAM: Espressif's software decoder (esp_new_jpeg) in blocks of rows with a pause between, its memory from PSRAM, a copy by the CPU at the picture's own size | glass |
| `picture_jpeg.h` | the JPEG a screen takes: whole MCUs, the decoder's stride (`decoded_width`, `decoded_height`), the notes (`jpeg_notes`, `NOTES_MARK`) and the corners made exact (`mask_corners`) | `tests/test_picture_jpeg.cpp`; both sides `tests/test_camera.py` |
| `ppa_guard.h`, `ppa_guard.cpp` | a PPA copy the 2D-DMA would never finish, turned or scaled, goes in pieces (DIG-734); every PPA call of the firmware passes it through a linker wrap | `tests/test_ppa_guard.cpp` |
| `ppa_trace.h` | the last PPA calls kept across a restart, and the watch that ends a boot whose copy never came back | `tests/test_ppa_trace.cpp` |

**The glass**: the panel as a surface.

| File | What it holds | Proof |
|---|---|---|
| `glass.h` | the panel's facts, the frame buffer, the one-writer lock, the rooms LVGL keeps out of, the veil, the counts; inline stubs without a direct glass | `tests/test_live_view.cpp` (`on_panel`, `wait_as_writer`), `tests/test_sheet_motion.cpp` (the veil's mix) |
| `glass_core.cpp` | what every panel kind shares: the lock and LVGL's refresh hooks, who keeps a stream waiting (`held_since`), the keep-out of LVGL's areas, the veil | glass |
| `glass_dsi.cpp` | a P4's MIPI-DSI panel picked up as ESP-IDF makes it (a wrap of `esp_lcd_new_panel_dpi`), its frame buffer, its underrun count and the panel watch, the PPA bursts of every client (a wrap of `ppa_register_client`) | glass |
| `glass_dsi_refresh.h`, `glass_dsi_refresh.cpp` | the panel's DMA repeating the frame buffer by itself, so no interrupt stands between two frames (docs/CAMERA.md, "A frame's restart") | the bench, with a camera on the glass |
| `glass_rgb.cpp` | an S3's RGB panel picked up as ESP-IDF makes it (a wrap of `esp_lcd_new_rgb_panel`), its frame buffer and its byte order; no underrun count | glass |
| `components/paper_glass/` | a glass of ink: not a direct glass, a layer of its own between LVGL and the e-paper driver (docs/PAPER.md) | `tests/test_paper_ink.cpp` and docs/PAPER.md's |

**The build**: which engine, glass and streams a firmware gets.

| File | What it holds | Proof |
|---|---|---|
| `engine_build.py` | the engines as rows (`ENGINES`: defines, linker wraps, IDF components) and the choice by chip, LVGL, PSRAM and a glass of ink (`picture_engine`) | `tests/test_live_view.py` |
| `p4_build.py` | a P4's network through its Wi-Fi co-processor (`P4_NETWORK`, `network_options`) | `tests/test_live_view.py` |
| `__init__.py` | applies both: `_engine_of`, `_engine` (the defines, the wraps, the components, `glass::bind`), `_p4`, the sockets the streams take (`_sockets`, `P4_STREAM_SOCKETS`), the wraps of every build (`DIAGNOSTIC_WRAPS`) | `tests/test_live_view.py` |

### 1.2 In ESP Screen Manager

| Module | What it holds | Test |
|---|---|---|
| `picture_question.py` | the question read and checked (`parse`, `owner_of`, the keys it reads: `KEYS`), the caps (`cap_of`), what a board can show (`BOXES` from `boards.json`), the answer | `tests/test_pictures.py` |
| `picture_legacy.py` | every older shape read into the same question | `tests/test_pictures.py` |
| `picture_sources.py` | the rules per source and owner (`may`), getting each source (`get`), the cameras' snapshots and the players' covers fetched once per camera in the screen's rhythm (`Snapshots`); what it reads of the app is `Providers` | `tests/test_pictures.py`, `tests/test_camera.py` |
| `picture_paint.py` | one painter: fit, corners, shade, dim, turn, mirror, the atlas, a glass of ink's greys (`inked`, `INKS`), and the three formats (`bmp8`, `bmp24`, `jpeg` with whole MCUs and the `TSSR` notes) | `tests/test_picture_paint.py` |
| `picture_links.py` | the links on the camera port, stills and recipes, the 304s | `tests/test_pictures.py` |
| `lan_address.py` | the app's address on the LAN the links carry (`base_url`, `lan_address`, `published_port`) | `tests/test_camera.py` |
| `picture_service.py` | a question in, a link or a stream out; the painted pictures kept by what they show and the inks they are in; what streams and how it fits (`stream_of`) | `tests/test_pictures.py` |
| `plugin_pictures.py` | what a plugin's manifest allows its places; its addresses fetched and kept | `tests/test_plugins.py` |
| `camera_source.py` | a camera live: the source per camera (WebRTC or snapshots, its stills first), the sound resampled | `tests/test_camera_source.py` |
| `live_pictures.py` | the JPEG per room (`Encoder`, `remake`, `size_for`, `size_to_cover`, `Pictures`) | `tests/test_live_pictures.py` |
| `live_stream.py` | the MJPEG writer on the camera port, the links, `hold`, `live_pace`, the app's own count (`MAX_STREAMS`) | `tests/test_live_stream.py`, `tests/test_pictures.py` |
| `rest_mosaic.py`, `alert_layout.py`, `media_library.py` (thumbnails) | sources that draw themselves, the alert's frame, the library's covers | their own tests |
| `ha_integration/tessera_video/` | the screen's own camera as a Home Assistant camera: its RTSP address and the password rule | `tests/test_screen_video.py` |
| `server.py` (`Manager`) | `answer_camera`, `camera_allowed`, `saver_entities`, `plugin_picture`, `saver_picture`, `thumbnail`, `map_render`, `rest_render`, `link_base`, the hello's `pictures` and `live` | |

### 1.3 In the Screen camera plugin

| Folder | What it holds | Hardware it touches |
|---|---|---|
| `components/esp_video_camera/` | a copy of the ESP32-P4 camera driver of ESPHome pull request 16944 (its NOTICE lists the copy's own changes): esp_video (V4L2) brought up with the sensors it auto-detects, the capture task, the mode negotiated as a string (`resolution`), an optional PPA transform (a turn, a scale down) for the JPEG path, the hardware JPEG encoder, two taps (`RawVideoFrameConsumer`, `JpegFrameConsumer`, one of each), ESPHome's camera API for Home Assistant's stills and streams, the sensor's exposure read for a consumer | MIPI-CSI, ISP, PPA, JPEG encoder |
| `components/sc202cs/`, `components/ov02c10/` | a sensor's black level, a sensor driver and its tuning that esp_cam_sensor lacks | I2C, the driver's own section |
| `components/screen_camera/` | the plugin: light level and motion from the frames on the camera's task, the dot (`tessera::capturing`), wake on motion; the frame hub every consumer takes the camera's frames from (`frame_hub.h`), the reader of a frame (`frame_reader.h`, `tests/test_frame_reader.cpp`) and the sensors the camera finds by itself (`sensors.py`) | the camera's task |
| `components/screen_video/` | the part Video, one of the hub's consumers: a cut to whole macroblocks by the PPA and the H.264 encoder (`video_encoder.cpp`), the RTSP server with its viewers, RTP and RTCP (`rtsp_server.cpp`), the microphone as Opus (`opus_sound.cpp`), the memory rules | PPA, H.264 encoder, sockets, microphone |
| `components/esp_h264_placeholder/` | an empty encoder for a build without the video | the build |
| `plugin.yaml`, `parts/video.yaml` | the camera in its JPEG mode, or in its raw mode with the video | |

### 1.4 The transports

Three ways a picture or a stream crosses a boundary, each with a contract both sides keep:

1. **The screen and the app**: the question as the event `esphome.screen_camera` (`q`, `n`, and the older fields), the
   answer as the screen message `op camera` (`t`, `n`, `u`, `m`), and the camera port (`/camera/<token>.bmp`, `.jpg`,
   `.mjpeg`: BMP 8 or 24 bits, the JPEG profile of section 3.7, `multipart/x-mixed-replace` with `X-Picture: still`,
   `X-Turn` and `audio/x-s16le` parts), with the screen's voice going up on the same port (docs/SCREEN_FILES.md).
2. **The screen and Home Assistant**: ESPHome's own camera API for stills and streams of the screen's camera
   (`camera::Camera`, `CameraListener`, `CameraRequester`), and, with the video, RTSP on port 8554 (user `tessera`, the
   password from the API key, RTP over the connection, H.264 as RFC 6184, Opus as RFC 7587) read by Home Assistant's
   `tessera_video`, which takes a still from go2rtc's open stream and opens one of its own through ffmpeg only without
   go2rtc.
3. **The app and Home Assistant**: Home Assistant's camera proxy and media player proxy for snapshots and covers, its
   WebRTC offer and answer over the websocket for a camera's stream and sound, its states for what a camera is.

### 1.5 What the layers stand on

- The question, the loader, the store and a tile's picture are pure and tested on a PC; every owner on the screen goes
  through them, and the app answers every question with one service, one painter and one link table. That is the
  spine: the engine, the glass and the streams stand beside it and below it, never through it.
- The download slots (`ImageHooks`) are an interface with three implementations: the device and the host renders
  (`picture_fetch`), and the editor's preview (`web/wasm/image_transport.h`). It is the one way a still's bytes reach
  the screen.
- `live_view.h` keeps what a PC can check apart from the task in `live_view.cpp`, whose concerns are each bounded by a
  comment: the source, the decode, the overlay, the copy, the pace, the sound.
- The plugin's sensor drivers stand beside the camera driver, keyed on a sensor's id at run time; no board file names a
  sensor, only its bus and its clock pin.
- The password of the video is one rule in two places, and a test keeps them equal.

## 2. Facts of the hardware, and what is open

### 2.1 What is still open

Each in docs/open-issues/, with what was measured and the experiment that decides:

- `docs/open-issues/picture-engine-left-open.md`: the camera's mode chosen by what its consumers need (no chooser is
  built), the camera's pipeline chosen by who consumes its frames, the video's cut of a camera a few pixels over the
  stream (the H.264 encoder's stride), the video's viewers, and one budget for the streams together.
- On the glass: `docs/open-issues/p4-panel-underrun.md`, `docs/open-issues/own-camera-tile-blit-cost.md`,
  `docs/open-issues/camera-tile-picture-left-on-the-next-page.md`, `docs/open-issues/governor-slow-loop-feedback.md`.
- In the store: `docs/open-issues/pictured-tiles-take-turns-without-a-store.md` (a kept page's picture making way when
  every place is taken), `docs/open-issues/pictures-ahead-on-a-tight-store.md`.

### 2.2 No board's name

`grep` finds boards in the shared code only in comments that say where a number was measured. What a board brings is
a fact of its chip, its panel, its memory or its sensors, read where section 2.4 says.

### 2.3 The rule for a chip's fact

Shared code reads a chip's fact from `picture_engine::limits()`, `fit`, `cut` or a linker wrap, never from a header of
its own. Outside the engine's and the glass's own files (`picture_engine.h`, `picture_engine_p4.cpp`, `ppa_guard.h`,
`ppa_guard.cpp`, `picture_jpeg.h`, `glass_dsi.cpp`, `glass_dsi_refresh.cpp`, `glass_rgb.cpp`) the code names no
sixteenths, no PPA, no JPEG driver and no panel driver; `tests/test_live_view.py` (`ChipFactsBehindTheEngine`) keeps it
so. A new chip or panel kind is then one implementation beside the others, never an `#if` in the shared files.

### 2.4 Every fact, where it is read and where it has effect

| Fact | Where it is read | Where it has effect |
|---|---|---|
| the chip is an ESP32-P4 with LVGL | `engine_build.picture_engine`, from `__init__.py` (`_engine_of`) | `PICTURE_ENGINE_P4`, `GLASS_DSI`, `USE_LIVE_VIEW` and the wraps of `esp_lcd_new_panel_dpi`, `esp_lcd_dpi_panel_register_event_callbacks`, `ppa_register_client`, `ppa_do_scale_rotate_mirror`, `dw_gdma_new_channel` (`engine_build.ENGINES`) |
| the chip is an ESP32-S3 with LVGL and PSRAM | the same | `PICTURE_ENGINE_S3`, `GLASS_RGB`, `USE_LIVE_VIEW`, the esp_new_jpeg component and the wraps of its allocator and of `esp_lcd_new_rgb_panel` |
| the glass is paper (a display of the `paper_glass` platform) | `__init__.py` (`_engine_of`), `engine_build.picture_engine(..., paper=True)` | the software engine on any chip: no direct glass, no streams, stills as BMP rows painted in the screen's inks by the app (docs/PAPER.md, "Pictures") |
| how many live tiles at once | `picture_engine::limits().live_tiles` (four on the P4, one on the S3: each tile's Wi-Fi and lwIP buffers cost the S3 about 11 KB of internal RAM, CAMERA.md "Live on an ESP32-S3") | `hw::caps`, the hello, the editor |
| how many streams of every kind at once | `picture_engine::limits().streams` (seven on the P4, one on the S3, one still ending counted) | `live_view::open` (`Census`, `room_for`, `beside`) |
| the pictures a second the live tiles share | `picture_engine::limits().tile_budget_pps` (40 on the P4, 6 on the S3), shared by `picture_engine::tile_pps`, at most `hw::LIVE_TILE_PPS` each | each tile's pace (`live_view.cpp`, `tile_gap_us`) |
| the core a stream decodes on | `picture_engine::limits().stream_core` (1 on the P4, 0 on the S3, away from LVGL) | the stream's task (`live_view.cpp`) |
| whether a decode holds the glass, and a full view's pace | `picture_engine::limits()` (`decode_on_glass`: the P4's decoder runs on the 2D-DMA, the S3's on the CPU; `view_pps` 8 on the S3) | `live_view.cpp`, `picture_engine::decode` |
| the largest picture a stream's part may be | `picture_engine::limits()` (`picture_bytes`, `tile_picture_bytes`: 1 MB and 384 KB on the P4, over a busy camera's 150 to 250 KB at 1280 x 800, CAMERA.md 2026-10-10; 256 KB and 128 KB on the S3) | `live_view::Reader`, a stream's input buffer |
| the panel is MIPI-DSI | `glass_dsi.cpp` (the wrap of `esp_lcd_new_panel_dpi`) | `glass::direct()`; a P4 with another panel finds no frame buffer and shows stills |
| the panel is an S3's RGB panel | `glass_rgb.cpp` (the wrap of `esp_lcd_new_rgb_panel`, its frame buffer; no underrun count, `misses` 0) | `glass::direct()`; an S3 with a SPI or QSPI panel finds no frame buffer and shows stills |
| LVGL draws big-endian | `glass_rgb.cpp` (`LV_COLOR_16_SWAP` up to LVGL 9.5, `LV_COLOR_FORMAT_DEFAULT` of `RGB565_SWAPPED` from LVGL 9.6, `glass::Panel::swapped`) | `picture_engine::Block::swap`, the S3's blit |
| the frame buffer is RGB565 | `glass_dsi.cpp`, `glass_rgb.cpp` (`glass::Panel::rgb565`) | `glass::direct()`, `live_view::available()` |
| each 2D-DMA client's burst | `picture_engine::limits().burst_bytes` (64 on the P4: the panel's bridge runs dry on ESP-IDF's 128, lvgl/lvgl #9590) | the streams' and LVGL's PPA clients (`glass_dsi.cpp`) |
| how the engine scales | `picture_engine::fit`, `cut` (the P4's PPA in sixteenths) | every copy's `scale`, which the shared code hands on and never counts in |
| the PPA scales YUV420 in eighths, writes the whole scaled block, and is one device | ESP-IDF 5.5.5 `esp_driver_ppa/src/ppa_srm.c`, read 2026-10-25: for YUV420 output the scale's fraction is made even (lines 301-305, `scale_x_frag & ~1`: an odd sixteenth runs as the even one below it while the output block was sized with the odd one, lines 229-240); the output block is the input block times the scale, floored (line 236), and one that does not fit the output picture is refused (line 242), so there is no "scale over and cut the overhang"; YUV420 blocks, pictures and offsets are even (lines 198-215) | Screen camera's video cuts in the PPA only (CAMERA.md, "The screen's own camera as video"): a scale pass of a 1280 x 720 frame took 77 to 89 ms and the live tiles' blits waited behind it |
| the P4's silicon revision | `CHIP_REVISION` in `packages/hardware/esp32p4-core.yaml` (docs/CHIP_REVISIONS.md); the macro block from the PPA's own register (`ppa_guard.cpp`: 16 rows on a build for the first revisions, the register's on revision 3) | the guard's pieces |
| the Wi-Fi goes through a co-processor over SDIO | `p4_build.P4_NETWORK`, keyed on the chip, applied by `__init__.py` (`_p4`) | the TCP window and send buffer, the network's buffers in PSRAM |
| how the glass is turned | `glass::turn()`, LVGL's rotation read every time and never kept (the app can stand a screen up at run time): at a stream's opening and at every `live_view::tick` | every copy's angle (`live_view::turn_between`), a stream ended with `TURNED` |
| the board has PSRAM | `packages/features/camera.yaml` included or not (`SCREEN_PICTURES`); the store's budget from the PSRAM (`picture_store::budget_for`) | pictures at all, `picture_store::ENTRIES`, the S3's engine |
| the board has a speaker | `packages/features/audio.yaml` (`bind_speaker`) | the camera's sound |
| the board has a camera sensor | the board file's `CAMERA_I2C`, `CAMERA_XCLK_PIN` (the feature `camera_sensor`), its mounting (`CAMERA_ORIENTATION`, `camera_turn.h`) | the plugin's `esp_video_camera` |
| which sensor | the sensor's id over I2C at run time (esp_cam_sensor's auto-detect, `sc202cs`, `ov02c10`) | its driver and tuning |

## 3. The layers on the screen

```
 owners: the full view, the alert, the cards, the tiles, the library, a plugin's places
   (picture_rounds_lvgl, full_view_lvgl, tile_picture_lvgl, camera_answer_lvgl, plugin_host)
   |  want / ask / answer                                  |  may stream / covered / events   (live_spots_lvgl)
 picture_loader -- picture_store -- tile_picture -- picture_question         live_spots
   |  load / cancel / done                                 |  open / close / tick
 download: ImageHooks -> picture_fetch (device, host) | image_transport (editor)   live_view: a task per stream
   |  BMP rows  |  a whole JPEG                            |  decode, overlay, copy
 picture engine: picture_engine_p4 (hardware JPEG, PPA, ppa_guard) | picture_engine_s3 (esp_new_jpeg, CPU) | stubs
   |  under the glass's lock
 glass: glass_core (lock, hooks, rooms) with glass_dsi | glass_rgb, or stubs (a glass of ink is paper_glass's layer)
```

The arrows point down only. A layer knows the one under it by its interface and nothing above it. The owners never
name a chip; the engine never names an owner; the glass never names a picture. That is why a new chip is an engine file
and a row of `engine_build.py`, a new panel kind a glass file, and neither touches an owner.

### 3.1 Glass: the panel as a surface

What the panel is and who may write it (`glass.h`):

- **The panel**: `panel()` (its size, `rgb565`, `swapped`), `turn()` (LVGL's rotation now, clockwise), `direct()` (a
  frame buffer a task may write past LVGL, and LVGL bound by `bind`), `frame_buffer()`, `on_panel()` (where a
  rectangle of the screen lies on a turned panel, ESPHome's own sums, pure).
- **One writer at a time**: `hold`, `release`, `try_hold` (the screen's own camera, which never waits), `hold_counted`;
  `watch()` puts LVGL's refresh under the lock for good; a writer waits at `WRITER_PRIORITY` (`wait_as_writer`,
  `leave_as_writer`, pure).
- **The rooms**: `reserve` a room for a stream, `place` its picture (the room is armed: LVGL draws nothing of that spot
  from then on), `armed`, `disarm`, `follow` (the picture lies elsewhere now), `give_back`, `redraw` and `redraw_all`
  (LVGL draws the room or the glass again once a stream's task ended, as its last picture may land after the redraw
  at closing), `streaming` (where the armed rooms lie).
- **The veil**: `veil` dims the glass outside a rectangle in the frame buffer itself, between LVGL's refreshes, to the
  bit as LVGL mixes (`veiled`, `unveiled`); `veilable`, `drawing`.
- **The counts**: `misses` and the panel watch (`tick`, `watch_said`, `note_log_line`, `note_finger`), who held the
  glass (`holder_now`, `flushing_now`, `held_since`, `engine_took`).

Two writers reach the frame buffer, and the lock covers both. LVGL's refresh, which on a turned glass goes through
ESPHome's own PPA turn of each strip into a buffer in PSRAM and then the panel's DMA copy, holds the glass from
`LV_EVENT_REFR_START` to `REFR_READY`; a stream's task holds it for each decode and each copy. Without the lock a
stream's first picture could land while LVGL was still drawing what lay there before. It is also the one user of the
2D-DMA at a time: the decoder, the PPA and the panel's copy of LVGL's strips all go through it, and two of them at once
from different tasks is what hangs in ESP-IDF's reports on the P4 (espressif/esp-idf #18999, #19108). The P4 boards
draw with a draw buffer of half the screen (`LVGL_BUFFER_SIZE`), so on a turned glass every strip LVGL flushes is a
turned PPA copy too; that is why the panel's share of the bus and the guard hold for LVGL's copies as much as for a
stream's.

May know: ESP-IDF's panel, LVGL's display and refresh events, the DSI bridge's underrun flag. May not know: pictures,
streams, JPEG, the decoder, owners. Without a direct frame buffer (every board without `GLASS_DSI` or `GLASS_RGB`, the
host renders, the editor's preview, a glass of ink) `direct()` is false and the rest are inline stubs that cost no
flash.

### 3.2 The picture engine: decode, scale, turn

What turns bytes into pixels and pixels into other pixels (`picture_engine.h`). Three engines, chosen when the firmware
is built, as the firmware chooses its modules (section 3.9):

- `picture_engine_p4.cpp`: the hardware JPEG decoder for the stills and the streams alike, the PPA's copy with its
  scale and turn through `ppa_guard`, the decoder's own buffers, and the hardware encoder (a call's picture).
- `picture_engine_s3.cpp`: Espressif's software decoder, a block of rows a call with a pause between so the RGB
  panel's refills find the bus, and a copy by the CPU that neither scales nor turns, since the app sends a live tile's
  pictures at its card's size and turned as the glass is.
- Everywhere else the inline stubs: no format taken whole, no copy; the BMP rows of `picture_fetch::Decoder` and LVGL
  draw every still.

What the shared code reads of an engine: `whole_formats()` (named first in every question), `limits()` (section 2.4),
`fit` and `cut` (where a picture goes, in the engine's own scale), `decode` (a still into a buffer of its own, the
glass held by the engine), `info` and `decode_into` (a stream's picture into the stream's buffer, the glass held by the
caller), `client`, `drop` and `blit` (a copy, the glass held by the caller).

The 2D-DMA's own facts are the engine's and nobody else's: its units of 64 pixels for 16-bit output and 32 for 24- and
32-bit, its macro block, its FIFO of 1536 bits, and the block with a small leftover that it never finishes (DIG-734),
as `ppa_guard.h` holds them. Every PPA call of the firmware, the streams', LVGL's and a plugin's, passes the guard
through the linker's wrap, and `ppa_trace.h` notes each one so a copy that never comes back is named at the next boot.
The guard is proven on glass with every turned copy forced through its planner's cuts (ten thousand pieces in three
minutes, pieces one pixel wide among them, the chrome correct).

May know: the decoder, the PPA, the guard, the decoder's memory, the glass's lock as a rule for its callers. May not
know: streams, sockets, owners, LVGL objects.

### 3.3 The download transport

`ImageHooks` is the interface between an owner's slot and whatever brings the bytes; `picture_fetch` is the device's
and the host's implementation and `web/wasm/image_transport.h` the editor's. `picture_fetch.cpp` asks the engine
whether it takes JPEG (`picture_engine::JPEG`, which it then names in its `Accept` header), gathers a JPEG answer whole
(`Gather`, into a buffer of the engine's `input`) and hands it to `picture_engine::decode`; a BMP it decodes row by row
as it comes. It knows nothing of the streams.
`runtime_tiles::picture_ask` names the engine's formats first in every question. The link, the head and the socket are
`http_get.h`'s, which the streams, the voice going up and the files share (docs/SCREEN_FILES.md).

### 3.4 The streams: live_view

The API (`live_view.h`): `available` (this screen streams), `full_view` (and a camera over the whole glass too), `open`
(a link into an area of the screen with a `Look`, its sound and the audio role, a `Handle` or -1), `close` (returns
once nothing of the stream writes the glass), `ending`, `room_for_another`, `beside`, `tick` (every 50 ms: frees what
finished tasks left and tells each owner its `Event`: `FIRST`, `FAILED`, `TURNED`, `ENDED`, `SOUND`, `LIVE`), `mute`,
`has_speaker`, `held_bytes`, `misses`; the screen's own camera on a tile (`own_offer`, `own_offered`, `own_wanted`,
`own_frame`); `bind_speaker`.

Each stream is a task of its own with its own buffers and PPA client, owned by the main loop, at `STREAM_PRIORITY`,
below the wake word. Its task reads its source, decodes each picture with the engine (`decode_into` under the glass),
lays a tile's card over it as one overlay made once (`Overlay`: its shade and its marks), copies it onto the glass
(`blit`, under the glass, only while nobody stopped the stream), and keeps a tile to its pace and a busy screen's tile
to a share of it (the governor, `pressure.h`). A stream takes the glass's turn when it opens, and `tick` reads it again
every time: a stream whose glass turned since ends with `TURNED`, and its owner asks again for the new shape. A picture
the app already turned (`X-Turn`) is turned no further on its way (`turn_between`). Every 10 seconds it reports what it showed and what each step cost.

### 3.5 The live spots

The live tiles and the live places of a plugin are one pure machine, `live_spots::Spots` (`live_spots.h`). A spot
(`Spot`: its `Kind`, `TILE` or `PLACE`, its tile's index, its place, its camera, its room, whether it shows whole) says
every round whether it may stream: `begin`, then `want(spot)` for each that may, then `end(now)`, after which what is
not wanted stops and what is wanted asks in its turn. The binder hands it four callbacks (`ask`, `open`, `close`,
`log`); an answer comes back by kind and index or by its number (`answer`, `question`), a cover ends a spot
(`covered(spot, now, why)`), a stream's event counts its tries (`event`), and `halt` stops them all. What the owners
read: `active(index)`, `streaming(index)`, `empty`.

The full view is not a spot: the loader asks for the view's picture and the stream comes back as that question's
answer. What it shares with the spots, the handle and the tries of one opening, is `live_spots::ViewStream`, with the
same `live_view::TRIES`. `live_spots_lvgl.h` keeps what needs LVGL (`drawn_over`, the page clear, a card's room, the
look of each kind) and binds the callbacks.

### 3.6 The owners and the loader

The owners say what they want, the loader decides, the store keeps (docs/PICTURES.md, "On the screen"). `camera_answer`
finds an answer's owner by its number and kind; a live answer goes to `live_spots`. A picture no store took over is drawn
from its slot's download (`picture_done`), and the loader lets it keep its slot once (`in_slot`, `stands_aside`).

### 3.7 The JPEG profile, named once

`picture_jpeg.h` holds the constants and the pure functions of the profile the app and the screen share: the MCU of
16, the stride of a decoded picture for each sampling (`decoded_width`, `decoded_height`), the `TSSR` segment read
(`jpeg_notes`) and the corners made exact (`mask_corners`). `picture_paint.py` holds the app's half (`MCU`,
`_whole_mcus`, `encode`, `corners_of`, `jpeg_notes`). `tests/test_camera.py` compiles the screen's numbers
(`tests/fixtures/picture_numbers.cpp`) and keeps `MCU`, the `TSSR` layout and the shade's numbers (`live_view::FADE_PERCENT`
and `FADE_DEPTH`, `picture_paint.FADE_SHARE` and `FADE_DEPTH`) equal between the two.

### 3.8 The capture indicator

`capture_dot.h` holds the screen's own rule that its camera is in use: the camera watched (`watch`, bound through
`plugin_host::watch_camera` when a plugin provides the camera), the plugins that use it on the screen itself
(`capturing`, from `tessera::capturing`), and the dot on LVGL's system layer, over everything. The plugin API only reports to it.

### 3.9 Which engine, decided by the build

`__init__.py` reads the facts and applies the engine; the C++ selects by define, as it does for modules. The facts and
the engines are a table in `engine_build.py` (free of ESPHome, `tests/test_live_view.py`), one row a chip, each with
three things that may come apart: the engine (`PICTURE_ENGINE_P4`, `PICTURE_ENGINE_S3`), the glass (`GLASS_DSI`,
`GLASS_RGB`) and the streams (`USE_LIVE_VIEW`, which need an engine that copies pixels and a glass), with the linker
wraps and the IDF components each needs. A glass of ink takes the software row on any chip. Whether the display gave a
frame buffer a task may write is a fact the glass finds at run time (`glass::direct`), so a P4 or an S3 whose panel is
of another kind shows stills.

What each layer may and may not know, in one table:

| Layer | May know | May not know |
|---|---|---|
| owners (the `*_lvgl.h` parts, `plugin_host`, `module_doorbell`) | LVGL objects, the model, the loader, the store, `live_spots`, `live_view`'s API, `picture_engine::whole_formats` | the decoder, the PPA, the frame buffer, sockets |
| `live_spots` | time, the spots' rooms, the events of a stream | LVGL, hardware |
| `picture_loader`, `picture_store`, `tile_picture`, `picture_question` | nothing of hardware | |
| download transport (`picture_fetch`, the preview's) | sockets (`http_get`), the slots, `picture_engine` | `live_view`, owners, the glass |
| `live_view` | sockets (`http_get`), `Reader`, the overlay, `picture_engine`, `glass`, the speaker, the governor | which owner opened it, LVGL objects |
| `picture_engine` | the decoder, the PPA, `ppa_guard`, its memory, the glass's lock as a rule for its callers | streams, sockets, owners, LVGL objects |
| `glass` | ESP-IDF's panel, LVGL's display events | pictures, the decoder, owners |
| `__init__.py`, `engine_build.py` | the chip, the display platform, LVGL and PSRAM in the config | a board's name |

## 4. The layers in ESP Screen Manager

- **`picture_sources` reads the app through `Providers`, not the Manager.** `Providers` has one field per fact, named
  after what the Manager offers (`tiles`, `states`, `mosaic`, `step_picture`, `plugin_refused` and the rest), and
  `Providers.of(manager)` binds each as a callable that reads the Manager when it is asked, so a dict the Manager keeps
  is read as it is then and a method a test replaces is the one called. `tests/test_pictures.py` also builds one from
  fakes alone, every fact it does not hand in failing when read.
- **A live camera is three modules**: what a camera gives (`camera_source.py`: `Source`, the WebRTC and snapshot
  routes, the stills first, the sound), what a screen gets of a frame (`live_pictures.py`: `size_for`, `size_to_cover`,
  `jpeg_size`, `remake`, `Encoder`, `Pictures`, kept by `LiveFeed` beside each source, so `camera_source` knows no
  screen's room) and how it travels (`live_stream.py`: `Link`, `LiveFeed`, the MJPEG writer, `hold`, `live_pace`). The
  fit of a stream is one function, `picture_service.stream_of`: the full view whole, a Live tile as its tile says, a
  plugin's place as its fit says.
- **Where the screens reach the app** (`base_url`, `lan_address`, `_read_lan`, `published_port`) is `lan_address.py`;
  the link table (`picture_links.py`) keeps the links.

The three transports of section 1.4 are the contract; the tests split along the modules (`tests/test_camera_source.py`,
`tests/test_live_pictures.py`, `tests/test_live_stream.py`), and the P4 build's check of the component is in
`tests/test_live_view.py`.

## 5. The layers in the Screen camera plugin

```
 Home Assistant: stills and streams over ESPHome's camera API | the video over RTSP (tessera_video)
   |                                                          |
 consumers: HA stills (esp_video_camera's own), sensing (screen_camera), the video encoder (screen_video)
   |  frames, each at its own format and pace
 frame hub (screen_camera): the camera's one raw consumer, fanned out
   |  raw frames on the camera's task
 camera source: esp_video_camera (the copy, its changes marked in its NOTICE)
   |  esp_video, V4L2
 sensor drivers: esp_cam_sensor's own, ov02c10, the sc202cs black level     (keyed on the sensor's id)
   |
 the board: CAMERA_I2C, CAMERA_XCLK_PIN, the sensor's power                 (the only lines a board file has)
```

- **The sensor drivers**: a driver and its tuning beside the copy, found by the sensor's id. The sensors esp_cam_sensor
  drives, and the SC202CS's tuning, are the rows of `screen_camera/sensors.py`, applied with the Kconfig options and
  build file the copy set.
- **The camera source** is the copy of pull request 16944, with its changes marked and listed in its NOTICE. The mode
  it runs in is what `resolution` says (`auto`: what the sensor takes without a size), or a field of view a person
  chose; section 2.1 has what is open there.
- **The frame hub** (`screen_camera/frame_hub.h`) is the camera's one raw consumer and fans every frame out to the
  consumers that added themselves, each with the pixel format it reads and its own pace. The video adds itself in its
  setup with the encoder's YUV420; sensing adds itself in its own setup, reading either layout through a
  `FrameReader`, and is on while its setting is. The hub starts the camera when the first consumer is on and stops it
  when none is.
- **The consumers**: sensing (light and motion) and the video, whose one class has its code in three files by concern
  beside its life (`screen_video.cpp`): the frame path (`video_encoder.cpp`: the cut by the PPA, H.264), the server
  (`rtsp_server.cpp`: viewers, requests, RTP and RTCP) and the sound (`opus_sound.cpp`: the microphone, the encoder,
  the clock).
- **The pipeline** is `device: jpeg` or `device: csi`, set by the part's YAML.

What each may and may not know: a sensor driver knows I2C and its registers, never a consumer; the camera source knows
esp_video, the PPA for its own transform and the modes, never who watches; the hub knows frames and consumers, never
what a consumer makes of them; a consumer knows frames through the reader and its own encoder, never the sensor or the
bus; the transports know their protocol and a consumer's output, never the sensor. Nothing in the plugin names a board;
the README may.

## 6. Budgets and back-pressure

What a screen may take on at once is a set of limits, each written once and worked out from facts, never from a
board's name:

| Limit | Where it is written | Who keeps to it |
|---|---|---|
| the pictures kept: a fifth of the PSRAM, at most 6 MB | `picture_store::budget_for` (`picture_store.h`), set at boot in `picture_store_lvgl.h` | the store, which drops the picture used longest ago that nothing draws |
| the places of the store: 48 | `picture_store::ENTRIES` | the store; a picture beyond them is drawn from its slot (`picture_loader::Loader::in_slot`) |
| one picture: a third of the budget where that is more than `MAX_BYTES`, at most `LARGE_SIDE` a side | `picture_store::cap_for`; the app's `picture_question.cap_of`, at most `LARGE_BYTES` | the question's `cap`; the app sizes every picture within it |
| the streams' share of the pictures' budget: at most half, while they run | `pictures_round` in `picture_rounds_lvgl.h`, from `live_view::held_bytes` | the store's budget shrinks by it |
| a stream's part | `picture_engine::limits()` (`picture_bytes`, `tile_picture_bytes`) | `live_view::Reader`, the stream's input buffer |
| the streams at once | `picture_engine::limits().streams`; the sockets for them `live_view::MAX_STREAMS` and `P4_STREAM_SOCKETS` in `__init__.py`, held equal by `tests/test_live_view.py` | `live_view::open` (`Census`, `room_for`): beyond it the owner shows its stills |
| the live tiles at once and their pictures a second | `picture_engine::limits()` (`live_tiles`, `tile_budget_pps`), `picture_engine::tile_pps`, `hw::LIVE_TILE_PPS` | `hw::caps`, the hello, the editor, each tile's pace |
| the app's streams, of every screen together: 8 | `live_stream.MAX_STREAMS` | `LiveFeed.why_refused`: a stream over it is refused with 503, save a full view of a screen whose own live tiles it covers |
| what a busy screen gives up first | `pressure.h` (`STEPS`, `FLOOR`) | a live tile's pace, the camera's video, sensing, the pictures fetched ahead |
| a P4's network buffers: the TCP window and send buffer, in PSRAM | `p4_build.P4_NETWORK` | ESP-IDF's lwIP |
| the video's floor of internal RAM: frames skipped under 80 KB, taken again above 110 KB | Screen camera's `screen_video` | the video |
| a P4's task watchdog: 20 seconds | `packages/hardware/esp32p4-core.yaml` (`watchdog_timeout`) | a lost answer of the Wi-Fi co-processor is a failed call and a stall of the main loop, not a restart |

The watchdog is that long because of what restarts under load were: the main loop blocked in a synchronous call to
the Wi-Fi co-processor (`wait_for_sync_response` in esp_hosted's RPC) while the co-processor's answer never came, as
the SDIO receive path drops a block when its copy task is still busy with the last one (esp-hosted-mcu #197). The call
waits the RPC's 5 seconds, ESPHome's task watchdog was 5 seconds too, and the watchdog won. Measured on a reTerminal
D1001 with two live tiles (345 and 140 KB a second in; the larger one 10 pictures a second of 744 x 408, 87 ms of glass
work each, the two together 1.3 seconds of glass work a second): the receive side fell behind the pictures. So the
inbound rate is bounded by the SDIO link and the glass work per picture, not by the decode. One budget for the streams
together, from those facts, is not built (section 2.1).

The back-pressure there is: the app makes the next picture of a stream only once the last has left the host, a live
tile keeps to its pace and the governor's share of it, and a screen's stream beyond its count shows stills.

## 7. Diagnostics

What the layers give a person looking at a screen from afar:

- **The glass as it is.** `ui_snapshot` (`packages/features/snapshot.yaml`) renders LVGL's tree, where a live tile is a
  black room. `glass_snapshot` reads the frame buffer under the glass's lock, the truth of what the panel shows, every
  n-th pixel so no side passes 240; `glass_burst(count, every)` copies the frame buffer now and after each of LVGL's
  refreshes that follow, at least `every` ms apart (up to 8 copies, as PSRAM allows), and `glass_send` streams one copy;
  `glass_part(x, y, w, h)` sends a part of the frame buffer at its own size, at most 240 pixels each way, in the
  panel's coordinates (`screen_diagnostics.h`).
- **What the main loop waited on.** `loop_record.h` keeps, at a task watchdog, every word of the main loop's stack that
  points at code, and the esp_timer task's state and stack, in memory a reset leaves alone; the next boot logs them and
  the troubleshooting report decodes them with the ELF (docs/REPORTS.md). It is what named the co-processor's RPC above.
- **The last copies.** `ppa_trace.h` keeps the last PPA calls across a restart (block, angle, place, pieces, task,
  whether it came back), and a call still out after its limit ends the boot with its name.
- **The counts.** Each stream's 10-second report (`live_view.cpp`): pictures shown, bytes, decode, copy and lay-out
  times, waits for the glass and who held it (`glass::held_since`), the panel's misses; the panel watch's minute
  (`glass::watch_said`, the "Panel watch" sensor).

## 8. Where a change goes

Each kind of change, and the places it touches:

- **A new chip with its own decoder or 2D engine**: a `picture_engine_<chip>.cpp` with the engine's API and its
  `limits()` in `picture_engine.h` beside the P4's and the S3's; a row in `engine_build.ENGINES` and its choice in
  `engine_build.picture_engine`, with the wraps and IDF components it needs; the engine's file in the allowed files of
  `tests/test_live_view.py` (`ChipFactsBehindTheEngine`) when it names its driver; the facts of section 2.4; a chip
  whose network differs as the P4's does, a module beside `p4_build.py`. Nothing in `picture_fetch`, `live_view`,
  `live_spots` or the owners changes.
- **A new panel kind a task may write**: a `glass_<panel>.cpp` beside `glass_dsi.cpp` and `glass_rgb.cpp` (the panel
  picked up through a linker wrap of the call ESP-IDF makes it with, its frame buffer, its counts), its define in the
  engine's row of `engine_build.py` and in `glass.h`'s condition, the file in the allowed files of
  `tests/test_live_view.py`, its row in section 2.4. A panel no task writes (e-paper) is a layer of its own instead
  (docs/PAPER.md, docs/GLASS_KINDS.md).
- **A new consumer of the engine** (an owner that decodes, copies or encodes): it calls `picture_engine`'s API with the
  glass held as that call's comment says (`decode` holds it itself; `decode_into`, `blit` and `encode` want the caller
  to), reads its limits from `limits()`, and never names the decoder or the PPA. A stream of a new kind is a `Source`
  in `live_view.cpp`; a spot of a new kind a `live_spots::Kind` with its binding in `live_spots_lvgl.h` and its case
  in `tests/test_live_spots.cpp`.
- **A new owner of stills** (a card that shows a picture): its question built as `picture_question::Question`, its want
  in `picture_rounds_lvgl.h`, its answer in `camera_answer_lvgl.h`, the app's rule for it in `picture_sources.py` and
  `picture_question.OWNERS` (with its `Owner` in `picture_question.h`), its line in the fixture of
  `tests/fixtures/picture_questions.cpp`, and docs/PICTURES.md's sources and owners.
- **A new field in the question**: `picture_question.h` (`json`, and `legacy` only when an older app needs it),
  `picture_question.py` (`parse` and `KEYS`), the fixture and `tests/test_pictures.py` (`FirmwareQuestions`), and
  docs/PICTURES.md's list. An older app ignores a key it does not read, so the field must be one it can do without.
- **A new limit**: written once beside its kind in the table of section 6, read from the fact it follows, and named
  there.
