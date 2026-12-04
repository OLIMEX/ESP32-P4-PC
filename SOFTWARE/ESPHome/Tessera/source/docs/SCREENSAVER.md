# The screensaver

A screen can show something when Auto standby dims it, instead of the dimmed tiles: the cover of the music that plays, a
camera, or a large clock with the date. Each screen has its own choice, and you put the three in the order the screen
tries them. It shows the first one that is there right now. It needs app 0.4.48 and firmware 0.29.0.

## Using it

1. In Tessera, open the screen and go to **Settings**. The **Screensaver** card stands under Brightness.
2. Turn on **Show in standby**. The screen also needs **Auto standby** on, since the screensaver takes the place of
   the dimmed tiles.
3. The card lists the three steps in the order the screen tries them, each with one line of what it shows and a
   switch. Click a step to open it in the drawer on the right (a sheet from the bottom on a phone): choose the media
   players under **Music playing**, a camera under **Camera**, and the temperature and the entities under **Clock**.
   An `image` entity counts as a camera too, such as the last snapshot a doorbell keeps.
4. Drag the steps into the order you want, or move the open step with the arrows at the bottom of its drawer. Turn off
   a step you never want to see.

**More than one player** (app 0.4.54). **Add a player** in the drawer of Music playing adds the next, up to four. The
screen shows the first of them that plays with a cover, in the order of the list, so drag them into place. A speaker
that also plays the television's sound is the usual case: put the speaker first and the television's player second.
While the speaker plays music you see its cover. While it plays the television's sound it has no cover, so you see the
poster of what the television plays. The cross beside a player takes it out.

**Only on some devices** (GitHub #182). A player that plays on more than one device, such as Spotify with its Spotify
Connect devices, can count only while it plays on the ones near the screen. A player whose Home Assistant entity lists
sources has a small key in its row in the drawer of Music playing; it opens the devices Home Assistant gives as its
sources, with Anywhere at the top. Choose the television for the living room's screen, and Spotify shows there while it
plays on the television, but not while it plays on a laptop or a phone; the row then says "Only on" and the devices.
The step moves on to the next player, the camera or the clock. Anywhere, the default, is how every player counted
before, so nothing changes until a device is chosen. A device chosen before stays in the list while it is offline.

For example, with the order Music playing, Camera, Clock:

- music plays on that player and Home Assistant has a cover for it: the screen shows the cover with the title and the
  artist;
- nothing plays, or the player shows no cover (a radio station, a paused player, a cover that can't be loaded): the
  screen shows the camera;
- the camera is unavailable: the screen shows the clock.

With every step off or unavailable, standby shows the dimmed tiles as it did before.

A tap wakes the screen, as it always did in standby, and that first touch never switches a lamp or opens a card
under the screensaver. The one exception is a player's keys.

**A player's keys** (app 0.4.55, firmware 0.33.0). Over a cover three round keys stand in the bottom right corner:
play or pause at the bottom, volume down over it and volume up at the top. A tap on one of them does what it says for
the player on the glass, and the screen stays in standby with its screensaver. A tap anywhere else wakes the screen.
A player without a volume in Home Assistant (many televisions) has the play key alone.

Hold volume down for a second and a half to mute the player. The key then shows a muted speaker. The next tap on either
volume key takes the mute off and changes nothing else, and after that the two keys are the volume again.

With the keys a paused player still counts, so the key that paused it can start it again. A player that plays always
goes first, whatever its place in the list, with one exception: the player you paused on the screen keeps the screen
for two minutes, so its play key is still there. Ten minutes after the pause the screensaver moves on to the next step,
the camera or the clock, since a speaker stays paused in Home Assistant for days.

## What you see

- **Music playing**: the cover over the whole glass, with the title and the artist small at the bottom left. On a screen
  that is much wider or taller than square (the 7 and 10-inch boards) a cover cut to the glass would lose too much, so
  there it takes the full height at the left, or the full width at the top, and the rest is the cover's own colour with
  the words in it.
  A title too long for one line takes two, above the artist (firmware 0.30.0); one longer still ends in dots.
  When the next track plays, the last cover and its title stay until the new cover has loaded (firmware 0.32.0).
  The words end before the keys, so a long title takes its second line and then its dots in the room left of them.
- **Camera**: the camera over the whole glass, cut to it the way a photo fills a frame, with its name small at the
  bottom left, refreshed every 15 seconds.
- **Clock**: the time in the bedside clock's digits and the date under it, white on black whatever the look, so the
  glass gives as little light as it can (firmware 0.31.0; before, it stood in the screen's own colours). On 12 hours AM
  or PM stands after the time. Small in the middle at the bottom is the outside temperature: Home Assistant's forecast
  for its home (Met.no's, else its first weather entity) unless you choose one under the clock in the editor (or none), whole degrees in the unit Home
  Assistant is set to (app 0.4.52).

**Entities on the clock** (app 0.4.81, firmware 0.50.0). In the drawer of Clock, under the temperature, **Add an
entity** puts up to four entities in the same line as the temperature: a sensor, a door, a lamp, anything the top bar
can show. They use the top bar's own list and drawer. For each one you choose its text, its icon or both, and the icon
is the automatic one or one you pick. They stand centred in one line at the bottom, after the temperature and with a dot between two,
white on black like the rest, whatever the colour of the entity. They look as they do in the top bar, with its words
and icons, and a moment ("5 min ago") counts on as it does there. When the line is wider than the glass, the last
entities leave until it fits, so the temperature always stays. A screen on older firmware shows the temperature alone.

**Clock faces** (boards with 8 MB of flash or more). In the drawer of Clock, **Face** picks how the clock looks, each
choice shown as a small picture of your own glass:

- **Digital**: the time with the date, the temperature and the entities, as above. Every screen has it.
- **Glass**: the dial is the glass itself. Ticks run along its edge, the numbers stand inside them, and white hands
  with an orange seconds hand turn in the middle. **Numbers** shows none, 4 (12, 3, 6 and 9) or all 12. Twelve is
  offered only on glass about as wide as it is tall, because on long glass they bunch at 12 and 6. A number never
  touches a tick: each one moves toward the middle until there is a clear gap around it.
- **Classic**: a round watch dial with 1 to 12. On long glass the day stands beside it, on standing glass under it:
  the weekday, the date large, the month, then the temperature and the entities one to a line, as many as fit. On
  square glass the date stands in a small window at 3, as on a watch.
- **Bauhaus**: the whole glass is a grid of squares, each a circle, a half or quarter circle, a half square or stripes
  in red, yellow, blue, black and cream, with a round clock on top.

For Glass, Classic and Bauhaus, **Look** is Dark, Light, or the screen's own Dark mode, and **Seconds hand** turns the
seconds hand on or off. **Minute hand** does the same for the minute hand. Without it the face shows its hour hand
alone, which tells the time by where it stands between two hours, and the screen draws the clock again every ten
minutes instead of every minute. That saves a battery and keeps an e-paper screen calm, since every drawing there is a
print. A face without its minute hand has no seconds hand either. The minute hand starts off on a screen of e-paper and
on on every other screen; the digital clock always keeps its minutes. Glass and Bauhaus show the time alone: the temperature and the entities stand on Classic and
Digital. Every size follows the glass and every letter is one of the screen's own font steps, so a face fills a small
square screen and a wide 10-inch screen alike.

A face never stands still long enough to mark the glass. Glass and Classic move up to a millimetre every minute, along
a slow circle; you do not see it, but nothing stays on the same pixels for hours. Bauhaus gives one square a new shape
every minute and paints a whole new picture every ten minutes, and its clock moves to another spot near the middle
with each new picture. A face without its minute hand takes the same steps once every ten minutes. The seconds hand
redraws only the strip of glass it passes. Boards with 4 MB of flash (the CYD
and its kin) have no room for the faces and keep the digital clock, and so does a screen whose firmware predates them.

**Photos** (app 0.4.89). The photos of a folder of Home Assistant's media, one after the other over the whole glass.
In the drawer of Photos, **Folder** browses Home Assistant's media: an album, a person or a tag of Immich (its
integration), a folder under Home Assistant's `/media`, Synology Photos, or any other media source. Then choose how long
each photo stands (30 seconds to an hour), the order (shuffled, every photo once before any comes again, or the
folder's own order) and how a photo fills the glass: **Auto** fills it with a photo of about its shape and shows a
photo of another shape whole on its own colour, **Fill** always cuts, **Whole** never does. **Motion** set to **Slow**
moves a photo that fills the glass slowly across it, a pixel every second and a half, from a corner of its own toward the
opposite one; it reads as a still photo that breathes, and nothing stands on the same pixels for long. The 10-inch
screens keep their photos still: the larger photo that moving needs does not fit their picture memory. A photo has no
words over it. The next photo is fetched and read before its turn, so it changes at once. iPhone photos (HEIC) are read too.
Google Photos cannot be used: Google lets an app read only the photos that app uploaded itself.

**Faces and steps of plugins** (app 0.4.89, plugin API 0.14). A plugin can bring a face for a step (another clock,
another player, another way to show a photo), picked under Face in that step's drawer, or a step of its own, added to
the list with **Add from plugins**. A plugin's face or step shows only on a screen that has the plugin; anywhere else
the step shows its own face. How to make one is in docs/PLUGINS.md, "A screensaver", and the plugins repository.

The cover and the camera are a little darker everywhere, so the words always read. A camera has nothing else on it,
and a cover only its three keys: no bar, no spinner.

The screensaver shows at **Standby brightness**, the level standby always dimmed to, and during the night hours at
the night brightness. Raise Standby brightness for a cover that reads from across the room. With a level of 0 the
screen goes dark and shows no screensaver. Every standby shows it the same way: the standby time running out, **Sleep**
in Home Assistant, the board's key and the home button held (firmware 0.64.0+; before that, Sleep showed the dimmed
tiles without one).

When the screensaver has nothing to show (no music playing and no camera or clock chosen), the dimmed tiles stay on the
glass. Their camera pictures and album covers keep refreshing then, as they do with the screen in use, as long as the
level is 5 % or more (firmware 0.40.0). Under a screensaver, the clock too, and on a darker glass they wait until the
screen wakes.

The CYD, the Waveshare 3.5-inch and the Hosyond 4-inch have no memory for pictures (see [CAMERA.md](CAMERA.md)). On
them the card offers the clock alone. The Waveshare 4.3, 5 and 7-inch never go into standby, so they have no
screensaver either.

## How it works

Tessera Screen Manager decides what the screensaver shows and makes its picture; the screen shows it with what it already
has.

- **The choice** is kept per Home Assistant device in `screensavers.json`, next to the layouts
  (`screen_manager/app/screen_saver.py`). The layouts' own storage does not change, so an older add-on still reads
  every layout. `PUT api/screens/<inbox>/screensaver` stores the whole choice, and the screen's entry in the editor's
  inventory carries it as `screensaver`, with `ready` (the firmware takes one), `pictures` (the board draws pictures)
  and `standby` (the board goes into standby at all).
- **The clock's entities** are `items` in the choice: entity items checked by `core.validate_header`, with the content
  `state` or `icon` and shown always, at most `ITEMS_MAX`. The app follows their entities like the weather's. A screen
  whose hello lists `saver_items` gets `wi` in the clock's message: the whole line as the top bar's wire items
  (`header_bar.entity_item`, `text` and `ago`), the temperature first and without their colour; `w` stays for older
  firmware. The screen draws it with the top bar's own parts (`saver_row_draw`): `page_header::piece` and `item_text`
  measure and word each item, and `header_bar::centre`, beside the bar's `place`, centres the line with the bar's gaps
  (`tests/test_header_bar.cpp`). The editor uses the top bar's entity list (`EntityItemPicker.vue`) and its add, move
  and remove (`itemList` in `stores/topbar.ts`), and edits one entity in `SaverClock.vue`, under the row.
- **The clock's faces** are the module `clock_faces` (docs/MODULES.md), so only a board of the full tier compiles them.
  The choice holds `face` (`digital`, `glass`, `classic` or `bauhaus`), `numerals` (0, 4 or 12), `seconds`,
  `minute_hand` and `look` (`dark`, `light` or `auto`). A screen whose hello lists `clock_faces` gets them as `cf` in
  the clock's message (`screen_saver.face`): `f`, `n`, `s` (1 or 0), `m` (1 or 0) and `l`. `minute_hand` is true, false
  or, in a choice that never set it, nothing: then `screen_saver.minute_hand` takes false for a screen of e-paper
  (`core.is_paper`) and true for any other, and the editor shows the same (`minuteHandOf` in
  `web/src/model/clock-faces.ts`). The app always sends `m`, and `s` as 0 with it; firmware from before the option
  reads past `m`, and firmware that hears no `m` from an older app takes the same default from its own glass
  (`saver_minute_hand_default`). A face without its minute hand is drawn for the step of ten minutes it stands for
  (`still_glass.h`, `CLOCK_STEP_MINUTES` and `clock_minute`; `clock_faces::stood`, `stood` in the editor), and the
  screensaver draws it again only when that step changes (`SaverFace::drawn_for`, `saver_minute_now`). The firmware
  draws the faces in
  `components/smart_display/module_clock_faces.h` with the colours of `theme.h` (`CLOCK_HAND` and `BAUHAUS_*`, read by
  the face's own look), and the editor's picture of them is `SaverFace.vue` with the same rules in
  `web/src/model/clock-faces.ts`, Bauhaus's composition from the same hash. The clock is drawn whole again once for
  each minute, which moves Glass and Classic (`clock_faces::drift`) and Bauhaus. `apply_screen_settings` asks for it
  on the minute and once more whenever Home Assistant's time arrives; `saver_sync` keeps the minute the clock on the
  glass was drawn for (`saver_minute`) and leaves a clock that already shows it, since a second drawing in the same
  minute is a second print on a screen of e-paper. `saver_tick` moves the seconds hand every second and invalidates
  only its old and new box (`clock_faces::tick`).
- **The photos** (app 0.4.89, `screen_manager/app/saver_photos.py`): the choice keeps `photos` (`source`, a
  `media-source://` id; `every`; `order`, `shuffle` or `in_order`; `fit`). The app reads the folder through Home
  Assistant's websocket (`media_source/browse_media`, three levels deep, at most 500 photos, again after an hour),
  walks it per screen, and fetches the next photo before its turn: `media_source/resolve_media` names its address and
  the app fetches it with its own token (`HomeAssistant.media_file`: a path of Home Assistant's, or a public address,
  never a redirect, at most 25 MB). Under the Supervisor, whose proxy passes `/api/` alone, a media source's file
  (`/media/local/...`) comes from Home Assistant itself by the signature `resolve_media` gave it: at the internal
  address its Network settings name, or, when they name none, at `homeassistant` on the port and scheme the
  Supervisor's `/core/info` names (`HomeAssistant.core_address`); a failed question is asked again for the next photo.
  A photo that cannot be read is passed over, and the log says why (`saver_photos.reason`: the error and its message,
  every address taken out); five in a row read the folder again.
  With `motion: slow` the word carries `"mv": 1` and the app cuts a photo that fills the glass `MOTION_OVERSCAN` (8 %)
  larger (the place's `move`, none where that does not fit the screen's picture cap: `picture_service`); the screen shows the glass's
  piece of it and moves it by `picture_motion.h` (`saver_motion_start`, `saver_motion_tick` every 250 ms, a new offset
  only when a pixel is due), a photo at the glass's size standing still as before.
  The word is `{"k": "photos", "e": "saver.photos", "x": {"pic": <mark>}}`, sent once the photo is here, to a screen
  whose hello lists `saver_photos` (a board that draws pictures). The screen opens the full view under that name, asks
  with the source `photos:`, and the app answers with a still link painted by `picture_paint`: exactly the screen's box,
  not darkened, 8-bit. `photo_loop` starts a pass when a screen's next photo is due. Nothing of a photo is logged.
- **Faces and steps of plugins** (plugin API 0.14): `media_face`, `photos_face` and `face` may name a plugin's saver,
  `order` may hold up to four plugin steps, and `plugins` keeps their options and entities. The message gains `pf`;
  docs/PLUGINS.md, "A screensaver", has the rest.
- **The editor** (app 0.4.83): `ScreensaverCard.vue` lists the steps and `SaverInspector.vue` opens one in the drawer;
  both read and change the choice through `web/src/stores/screensaver.ts`, and drag their lists with
  `web/src/composables/useSortableRows.ts`.
  `SaverGlass.vue` draws the clock in the glass's proportions, and drops the last entities of its line until it fits, as
  the screen does.
- **The pick.** The app follows the chosen players and camera like a tile's entities (`watched_entities`). After every
  pass of a screen it works out the first step that is on and available (`screen_saver.pick`): the first player of the
  list (`media`, then `more`, `screen_saver.player`) whose state is `playing` with an `entity_picture` (and, where
  `play_on` names devices for it, whose `source` is one of them: `screen_saver.plays_here`), a camera whose state is not `unavailable` or `unknown`, the clock always. A
  board without pictures has only the clock. A player whose cover could not be fetched for its current picture
  (`picture_sources.Snapshots.cover_broken`) counts as one without a cover: a screen told there is no picture keeps a black glass until
  the next track, so the app answers that once and moves on to the next step at once. It fetches the cover again by
  itself every `COVER_RETRY_SECONDS`, and a cover still on its way gets no answer, so the screen asks again.
- **On the wire** the answer is one message in the screen's session, sent when it changes and once in every new
  session: `{"op": "saver", "k": "media" | "camera" | "clock" | ""}`. One whose answer did not come is sent again on the
  next pass, also when the step went back to the one before it: it may have reached the screen. A player adds its entity (`e`), its name
  (`n`), the title (`t`) and `x`: the artist, the album, the picture's mark and the cover's colour, the things its
  picture and words are made from. Where the track is goes along with none of it, so a player that reports its
  position sends nothing new. With several players the message names the one that shows, so the screen needs nothing
  new for the list. A screen whose hello also lists `saver_keys` (firmware 0.33.0) gets two more fields with a
  player: `s`, its state (`playing` or `paused`), `f`, Home Assistant's `supported_features`, and `m: 1` while it is muted. For such a screen a
  player paused less than `PAUSED_SECONDS` ago counts after every player that plays.
- **The keys** (`saver_keys_draw`, `saver_key_event` in `saver_lvgl.h`) are the only clickable objects of the
  screensaver, so their tap never reaches the dim overlay and the screen stays in standby. A tap goes through the touch
  guard like every key and sends `media_player.media_play_pause`, `volume_up` or `volume_down` for the player on the
  glass. Volume down held for `SAVER_MUTE_HOLD_MS` sends `volume_mute` where `f` has VOLUME_MUTE, and a tap on a
  volume key of a muted player sends the unmute instead of a step. The play key and the mute show their other face
  at once and Home Assistant's word follows. Where they stand is
  `saver_view::keys`: the play key needs PLAY or PAUSE in `f`, the volume keys VOLUME_SET or VOLUME_STEP. A camera adds `e` and `n`. The screen says it takes the message
  with `screensaver` in the feature list of its hello; a screen without it never gets one.
- **On the screen** (`saver_lvgl.h`) the last word is kept until the screen goes into standby.
  Then `apply_screen_settings` sets the standby level as before and `saver_sync` draws it, when that level is above 0,
  on LVGL's top layer, under an alert, with no clickable object: the touch falls through to the dim overlay, which
  wakes the screen, and `wake_tap` leaves the tile under it alone. A new word in standby redraws at once.
- **The page under the clock is not drawn** (`saver_cover`). The page lies on the screen under the top layer, where
  the minute, a battery's level and every value from Home Assistant keep changing it, and LVGL drew each changed
  piece again with the clock over it: a round of drawing for a picture that came out the same. While Tessera's own
  clock stands, digital or a face, every part of the screen under it is hidden but one: its cards take their changes
  and draw nothing, and when the screensaver goes the page is drawn whole, as a wake draws it anyway. The one part
  left is the clear sheet that takes the tap which wakes the screen (`saver_wake_sheet`, the core's
  `dim_wake_overlay`), which lies on that same screen: hidden with the rest, no finger wakes the screen. The host
  render taps a screen awake under its clock for this (`clock_saver_wakes` in `tools/render/run.py`). This holds for the clock alone,
  which is an opaque glass of its own. A cover, a camera and a photo are the full view, which has a page of its
  own, and a plugin's face or step is left as it was.
- **On a screen of e-paper** (docs/PAPER.md, "Printing") the screensaver comes with one whole refresh, asked for
  as it comes and not again while it stands (`glass.saver` in `packages/core.yaml`); the standby says every minute
  that its screensaver is to show, and a whole refresh each time flashed a resting screen once a minute. A round of
  LVGL that drew nothing is not handed to the printer. So a clock at rest is one print for each time it changes:
  once a minute, or once in ten minutes for a face without its minute hand.
- **The picture.** A cover and a camera both open the camera's full view without its keys, its name and its spinner.
  Its request carries `saver` (`media` or `camera`), and the app answers with `t: "saver"` and a link to one picture of
  the screen's whole full box (`picture_paint`, the fit `saver`): the camera or the cover cut to the glass, or on long glass
  the cover beside its colour (`saver_shape`, five to four either way), all darkened by `SAVER_DIM`, in 8-bit on the
  picture's own palette as live pictures go. A picture under the size cap (the 10-inch's 1280 x 800 comes as
  1024 x 640) is scaled to the glass on the screen. A camera loads every 15 seconds (`SAVER_CAMERA_MS`), a cover once
  per track. The app lets the screen load the chosen camera and player although no tile shows them
  (`camera_allowed`).
- **The words** stand where `saver_view.h` puts them, by the same five-to-four rule, pure arithmetic that
  `tests/test_saver_view.cpp` checks on every glass. `tests/test_screen_saver.py` covers the choice, the pick, the
  message, the picture and the delivery.
