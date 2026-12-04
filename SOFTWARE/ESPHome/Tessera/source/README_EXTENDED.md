# Tessera: the full reference

> [!IMPORTANT]
> # LOOKING FOR FUNDING
>
> I have a day job that pays the bills, and it comes first. Tessera keeps getting bigger, and I simply don't have the time it needs. To keep it alive, I need funding: so I can give it the time it deserves, or hire someone to help. Help now with a donation, or mail me an offer or an idea.
>
> **[Donate now](https://buymeacoffee.com/f5j9jnkmhpv)** · **[Mail an offer or idea](mailto:maxgramser@gmail.com?subject=Funding%20for%20Tessera%3A%20an%20offer%20or%20an%20idea)**
>
> Max, maker of Tessera

<sub>Tessera is the new name for ESP Screens. Since app 0.3.18 Home Assistant shows the app as Tessera Screen Manager and its panel as Tessera. More on the [Tessera website](https://tessera-maxgramser.on-forge.com).</sub>

<sub>Looking for e-ink? [Tesserae (tesserae.ink)](https://tesserae.ink) is a separate open-source project with a similar name, for calm dashboards on e-ink panels. Tessera is for colour LCD touch screens.</sub>

The [README](README.md) shows what Tessera is and how to install it. This page has the rest:
every card and setting, what an automation can do with a screen, the top bar, the settings page
on the screen itself, and how updates work.

- [What you can configure](#what-you-can-configure)
- [Alert from an automation](#alert-from-an-automation)
- [Wake and sleep from an automation](#wake-and-sleep-from-an-automation)
- [Customizing tiles and colors](#customizing-tiles-and-colors)
- [Top bar](#top-bar)
- [Settings on the screen](#settings-on-the-screen)
- [Updates and keeping your settings](#updates-and-keeping-your-settings)
- [Guides and installation help](#guides-and-installation-help)

## What you can configure

- **One tile per cell**, across up to eight fixed pages and 64 tiles, or more on a board with PSRAM (up to 128 tiles on
  24 pages on an ESP32-S3 board, 256 on 16 pages on the larger ESP32-P4 boards, firmware 0.34.0+), as many as the screen's memory
  holds; the editor shows how full it is ([TILE_MEMORY.md](docs/TILE_MEMORY.md)): six cells a page on a CYD, a 4-inch Guition or the
  [experimental Waveshare 4B](docs/WAVESHARE4B.md), the [experimental Waveshare 4 V4.0](docs/WAVESHARE4V4.md), the [SenseCAP Indicator](docs/SENSECAP_INDICATOR.md) and the [experimental Waveshare P4](docs/WAVESHAREP4.md) (48 tiles), nine on the
  [M5Stack Tab5](docs/TAB5.md), the Waveshare 4.3-inch, the [experimental Waveshare 4.3C](docs/WAVESHARE43C.md), the [Waveshare 5-inch](docs/WAVESHARE5.md), the [experimental Guition 4.3-inch](docs/JC4880P443.md) and the [experimental Guition 5-inch](docs/JC8048W550.md), twenty-five on the 10.1-inch Guition, the [experimental CrowPanel 10.1-inch](docs/CROWPANEL101.md) and the [experimental Waveshare 10.1-inch, with either chip revision](docs/WAVESHARE101.md), sixteen on the
  [experimental Waveshare 7-inch](docs/WAVESHARE7.md), the [experimental Waveshare 7B](docs/WAVESHARE7B.md), the [experimental Waveshare P4 7B](docs/WAVESHAREP47B.md), the [experimental Waveshare P4 7-inch](docs/WAVESHAREP47.md) and the [experimental Sunton 7-inch](docs/SUNTON8048S070.md), and four on the [Waveshare 3.5-inch](docs/WAVESHARE35.md), the [experimental Freenove 4-inch](docs/FREENOVEFNK0104S.md) and the [experimental WT32-SC01 Plus](docs/WT32SC01PLUS.md) (32), lying down, where each starts (the Grid button gives
  a screen another, below). A page need not be full: every screen has eight pages from firmware 0.18.0, where
  a bigger grid had fewer before (three on the 10.1-inch Guition, then five by four). Firmware 0.2.62+; twenty tiles before.
  Search by entity, device, or room, and drag to reorder. A whole page moves the same way: drag it by its
  number to another place in the row, and its tiles, its own title and the Go to page tiles that lead to it come
  along. Remove page in the page's ··· menu takes a page away with those same tiles, with Undo beside the message.
- **On a phone** (app 0.4.40) the editor shows the screen itself, one page at a time: swipe for the next page, tap
  its name under the screen for the list of pages. **Add tile** opens a sheet to pick one, a tap on an empty place adds
  it right there, and a tap on a tile gives its name, icon and colour, with More settings for the rest. Everything else
  (preview, undo, pages, the top bar, screen settings) is in the screen's ··· menu, and **Full editor** there brings back
  the editor of a computer on that phone.
- **Per-tile settings:** a custom name, click behavior, a small slider where
  supported, or a large value for things like temperature and power usage.
  On a double-width tile the small slider stands beside the name, in the cell
  beside it, like the direct controls (firmware 0.2.81+; a strip under the name before).
  From firmware 0.2.13, the large value shows a small domain icon next to the
  title; a number that's too long is truncated with an ellipsis, the unit stays visible.
- **Pastel backgrounds per tile:** choose red for an all-off script,
  green for all-on, or any other color. The title and status stay dark and
  readable; in Dark mode the colour turns deep and the text light. The color also
  appears in the screen preview; **Default** restores
  the normal colors. Requires firmware 0.2.10 or newer. **None** drops the card
  entirely: the content then sits at the same size directly on the screen background
  (firmware 0.2.16).
- **Clock:** digital, analog, a simple dial or a flip clock (firmware 0.3.6). A new clock starts as the
  simple dial: a disc with four strokes and eight dots, dark on a light screen and light on a dark one,
  with the time and date beside it on a wide tile and under it on a tall tile or a full page. The flip
  clock shows hours and minutes on two blocks, stacked on a tall tile. With the 12-hour clock, AM or PM
  stands beside the time. The analog clock has a mark for every hour (numerals at 12, 3, 6, and 9 on
  the Guition). On a single tile it shows a calendar block next to the dial (weekday, day and month; the
  CYD the day and month); double-width shows the digital time with the date beside it, and a full-page
  clock is the dial alone. Both dials have a red second hand while the screen is awake.
- **Bedside clock** (app 0.4.12, firmware 0.8.0): a clock over the whole page, the digits as large as the glass
  allows, with up to three round keys under it, such as a bedside lamp, the front door and the alarm. A key is a tile
  in its round form: it switches, opens its card and follows its state like its tile would. It starts without a card,
  so with Dark mode the digits stand on a black page. [Bedside clock](docs/BEDSIDE.md) has the details.
- **Screensaver** (app 0.4.48, firmware 0.29.0): in standby a screen can show the cover of what plays, a camera or a
  large clock instead of the dimmed tiles, the first of the three that is there right now, in the order you choose
  under Settings. A tap wakes the screen, and a cover has keys for play or pause and the volume (firmware 0.33.0). [Screensaver](docs/SCREENSAVER.md) has the details.
- **Light control:** brightness, rainbow color, and white temperature according to
  the light's capabilities. Open the detailed control with a long touch.
- **Effects (firmware 0.2.70+):** a light that offers effects (a WLED, a Hue with
  its candle effect) gets a sparkles key at the top right of its colour card. It
  opens a page with a row per thing the lamp offers, named and ordered as Home
  Assistant lists them: the light's effect and the select entities of its device
  (a WLED's colour palette, preset and playlist), plus a slider per number entity
  (speed, intensity). A row opens a drum picker with every name Home Assistant has
  at that moment; the check at the top right sends the choice. While an effect
  runs, the tile names it instead of the brightness.
- **Light groups (firmware 0.3.9+):** a light group gets a lamps key beside the
  sparkles key on its colour card. It opens a page with a card per lamp of the
  group, in Home Assistant's order: tap a card to switch that lamp, drag its
  slider to dim it. Each card shows its lamp in the colour it is on, the way the
  group's tile does (firmware 0.4.0+). A lamp that can only switch shows a switch instead of a
  slider. A lamp that takes a colour or a white shade has a ⋮ key that opens a
  small panel with just those sliders; touching anywhere beside the panel closes
  it. A group with more lamps than fit on the glass is paged, the same way as the
  tile pages.
- **More cards:** climate, humidifiers and dehumidifiers, vacuum, fan, cover, media player, sensors,
  select/input_select, number/input_number, switches, scenes, scripts, and
  buttons.
- **Special cards (firmware 0.2.14+):** a **clock** (digital or analog)
  as a built-in tile, a **weather forecast** with five days on a
  double-width card, a **graph** of the sensor history in the tile,
  a **sun path** (`sun.sun`: horizon with the sun between sunrise and
  sunset), a **timer** (`timer.*`, tapping starts or pauses it), and
  **presence** (`person.*`). Pick them in the library like any other tile, or
  drag them straight into the screen mockup; **Double-width** is an option for every tile, and so is
  **Full page** (firmware 0.2.62+; not for a Go to page tile): the tile takes the whole page and is
  one big button, so a screen by the door switches the light when you push anywhere on it. It is white
  or its own pastel like every other tile, and its icon shows the state (firmware 0.2.77+; before that
  the whole tile took its state colour while on).
  Its small slider, direct controls or graph sit at the bottom of the page. A **Go to page** tile
  (`screen.page_1` to `screen.page_8`) opens another page: a full-page light switch on page 1, a menu on page 2.
  Under **Goes to page** the editor offers the pages the screen has and the next, empty one, where a new sub-page
  starts. From firmware 0.2.65 the same page tile may sit on several pages of a screen, such as a tile back to the
  menu on every sub-page; older firmware takes each page tile once.

<p align="center">
  <img src="docs/images/guition-full-light.png" width="32%" alt="A full-page tile on the Guition: one big amber light switch">
  <img src="docs/images/guition-full-menu.png" width="32%" alt="Navigation tiles on the Guition: Heating, Blinds and Weather open their own pages">
  <img src="docs/images/guition-full-fan.png" width="32%" alt="A full-page fan tile with its speed slider along the bottom">
</p>
<p align="center">
  <img src="docs/images/cyd-full-light.png" width="32%" alt="The same full-page light switch on the CYD">
  <img src="docs/images/cyd-full-menu.png" width="32%" alt="Navigation tiles on the CYD">
  <img src="docs/images/cyd-full-climate.png" width="32%" alt="A full-page heating tile on the CYD with the mode keys at the bottom">
</p>

- **Alarm panel** (app 0.3.8 / firmware 0.3.3): an `alarm_control_panel` entity is a tile like any other, in
  every size. It takes Home Assistant's colours and icons: grey while disarmed, green while armed, orange while it
  counts down to armed or waits for someone who just came in, red while it goes off. A tap opens its card with a
  key for every mode Home Assistant lists for that panel (home, away, night, vacation, custom bypass) and one to
  disarm. When the panel asks for a code, the card shows a keypad first, the way Home Assistant's own code dialog
  does: arming needs one only when the panel says so, and a default code stored with the entity in Home Assistant
  means the screen asks for none. Only number codes can be typed on the screen; a panel whose code has letters
  says so on its card.
  - **Animations** show what the alarm does: a ring closes around the shield when it arms, the circle beats slowly
    during the exit delay, fast during the entry delay and in Home Assistant's one-second rhythm while the alarm
    goes off, and the bell shakes. Where the integration reports how long a delay lasts (Alarmo's `delay`
    attribute), the ring and the tile count it down.
  - **Someone comes in:** when the panel goes to `pending` or `triggered`, every screen that has its tile wakes up
    and opens the card, with the keypad to disarm when a code is needed.
  - **The code stays private.** The screen sends it to Home Assistant with the action (`code`), exactly as Home
    Assistant's dialogs do, and forgets it right away. It never logs it, stores it or puts it in an event, and the
    app never sees it.
  - **Wrong codes.** Not every integration says so when a code is wrong: some refuse the action, others ignore it.
    The screen counts a code as wrong when Home Assistant refuses it or when the panel has not moved after ten
    seconds. Three wrong codes lock the keypad for 30 seconds, and every wrong code after that doubles the time, up
    to 15 minutes. The lock survives a restart, and a code that works resets the count. Each wrong code fires the
    event `esphome.screen_alarm_code_refused` with `entity_id`, `failures` and `locked` (seconds), so an automation
    can send a notification or take a camera snapshot.
- **Lock** (firmware 0.5.0): a `lock` entity is a tile like any other, in Home Assistant's colours and icons: green
  while locked, orange while it locks, unlocks or opens, red while unlocked, open or jammed.
  - **One tap locks.** Locking is the safe way round, so a tap on an unlocked lock locks it at once.
  - **Unlocking asks first.** A tap on a locked lock turns the tile orange and it says "Confirm" while its circle
    beats. A second tap within five seconds unlocks it; otherwise the tile goes back by itself. One stray tap on a
    wall screen never opens a door.
  - **The card** (hold the tile): the lock itself is the big key and does what a tap on the tile does. Under it is
    **Open door** for a lock that can open its latch (Home Assistant's `open` action), which also asks for a second
    tap, as in Home Assistant's own dialog. While a lock is jammed, the big key locks and an Unlock key stands under
    it.
  - **Codes are Home Assistant's.** When a lock has a `code_format`, the screen shows the keypad before it locks,
    unlocks or opens, exactly as Home Assistant's lock dialog does, and sends the code with the action. A default code
    stored with the lock in Home Assistant means the screen asks for none. The keypad is the alarm panel's, with the
    same rules: number codes only, the code is never logged or stored, and wrong codes lock the keypad for a while.
    Each wrong code fires the event `esphome.screen_lock_code_refused` with `entity_id`, `failures` and `locked`.
  - **Lock only.** Per tile, choose **Unlocking here: Never**. That screen can lock but never unlock or open. Use it
    for a screen in a porch, a garage or a child's room.
  - **Locks and security.** A screen runs Home Assistant actions only when it is allowed to (**Allow the device to
    perform Home Assistant actions** in the ESPHome integration's options, which Tessera turns on for the screens it
    adds, because a tile needs it to control anything). That switch is the real boundary: it
    lets a screen call any action, so a lock tile does not add a new way in. It makes locking and unlocking easy and
    visible, and the screen adds its own care on top: a confirm to unlock, lock only per tile, and the keypad when
    the lock asks for a code. To require a code, set it on the lock in Home Assistant. Many integrations set a
    `code_format` themselves (a Matter lock does when it requires a PIN for remote use), and a template lock has a
    **Code format** field. Home Assistant checks the code for locking, unlocking and opening alike, so the screen asks
    for it every time. If you set a **Default code** in the lock's entity settings, Home Assistant fills it in and
    no screen asks for a code any more.
- **Automation** (firmware 0.7.0, GitHub #62): an automation is a tile in Home Assistant's colours and icons, amber
  with a robot while it is on, grey with a crossed-out robot while it is off. A tap turns it on or off, and holding the
  tile runs its actions right away, the way **Run actions** does in Home Assistant: `automation.trigger`, conditions
  skipped. For an automation you mostly run by hand, set **On tap** to **Run automation actions**: then a tap runs it and holding
  the tile turns it on or off. That tile looks like a script's button: grey at rest with when it last ran, amber while
  its actions run, and Off while nothing starts it on its own. A double-width tile carries a switch or a Run key.
- **Remote** (firmware 0.22.0, GitHub #117): a remote, such as a Harmony hub, an Android TV or an IR blaster, is a tile
  in Home Assistant's colours and icons, amber while on and a crossed-out remote while off. A tap opens its card, as
  Home Assistant's dialog does: the power key in the top bar and, where the remote has activities, one row per
  activity, which turns it on with that activity. For a remote whose integration names its keys in its source (Apple
  TV, Android TV, Roku, Sky, LG, Panasonic, Vizio, Xbox and more) the card is a keypad instead: four arrows round OK,
  with Back, Home, Play/Pause and the volume where that remote has them. The tile names the activity it runs. Set **On tap** to **On / off**
  to switch it with a tap instead. Home Assistant lists no commands a remote knows, so a key is a tile of its own: set
  **On tap** to **Perform action**, choose **Send command** and pick the command, with the **Device** a Broadlink asks
  for, and give that tile its own name and icon. For thirteen integrations (Android TV, Apple TV, Roku, Sky, DirecTV,
  LG, Panasonic, Vizio, Xbox and more) the command field lists the commands the remote takes, read from Home Assistant
  and the library version it uses, so the list follows Home Assistant. For the others (Harmony, Broadlink, Samsung)
  type the command as Home Assistant knows it; a typed command always goes. For an IR blaster "on" means it may send, not that
  the device behind it runs: a Broadlink that is off drops every command.
- **Direct control on double-width tiles** (firmware 0.2.19+), like the rows in
  Home Assistant: temperature − / + or mode buttons (climate), a toggle (switch,
  light, fan), start/stop/dock (vacuum), open/stop/close or a
  position slider (cover), volume with mute or previous/play/next (media),
  − / + or a slider (numbers), previous/next (select), start/pause and
  cancel (timer), and a single button for scenes, scripts, and buttons. Configurable
  per tile; **None** keeps the regular card.
- **On tap** (app 0.2.67 / firmware 0.2.58): **Automatic**, **Open control**, **View only**,
  **On / off** for everything Home Assistant can toggle, covers included, or **Perform action**:
  any action Home Assistant has for the tile's entity, under Home Assistant's own names and with
  its fields, such as Set cover position at 50 %. Holding the tile still opens its card, and the
  tile settings only offer what Home Assistant supports for that entity.
- **Home Assistant's words and icons** (app 0.2.67 / firmware 0.2.58): a blind says Open or
  Closing, a speaker Playing and a door Open or Closed, a sensor shows the decimals Home Assistant
  shows, and a tile without an icon of its own gets the one Home Assistant shows, following its
  state.
- **Home Assistant's colours** (firmware 0.2.71+): a tile turns grey whenever Home Assistant calls
  its entity inactive, by the same rule its own cards use: a light, switch or fan that is off, an
  airco that is off (its tile then says Off), a closed blind, a docked robot, a player in standby,
  a paused timer. Otherwise it takes Home Assistant's colour for the state: an airco per mode, an
  alarm sensor red, a battery green, orange or red by its charge, the weather by its condition.
  Scenes, selects, numbers and sensors keep a colour of their own per kind.
- **Weather card** with current weather, the coming hours and days including chance of
  rain or millimeters; **climate card** with an on/off button, mode, fan, and swing settings.
  The target temperature sits big between − / + keys with one row of mode keys below; the
  Guition shows fan and swing right away on a card of their own, the CYD behind ···.
  A thermostat tile of two rows (firmware 0.3.3) has a − / + stepper and a mode bar with heat and
  cool first; a tap on its circle turns it on or off.
- **Humidifiers and dehumidifiers** (firmware 0.42.0), such as a dehumidifier on a smart plug with Home
  Assistant's Generic hygrostat: the thermostat's tile and card in percent. The tile says what it is doing and
  the humidity now ("Drying · 68%"); the card has the target humidity in Home Assistant's ring between − / +
  keys, the power key and its modes, as icons where Home Assistant names them and as words where the
  integration has its own. A double-width tile takes − / +, a slider, the mode keys or an on/off switch.
- **Weather tile** (firmware 0.3.3): the weather now in its colour, then the coming days with the
  high in bold, the low in grey and the chance of rain in blue when it matters; today stands on a pill.
  A tile of two rows lists the days under each other with the week's range as coloured bars.
- **Select card** (firmware 0.3.3): a select's options as a list with a check at the one it is on,
  in two columns on wide glass and over pages when there are more (up to 16).
- **Vacuum card** with the state, battery and charging, start and dock, and how the robot
  cleans: **vacuum, vacuum and mop, or mop only** for robots that offer a cleaning mode in
  Home Assistant (such as Roborock), then suction and water. Only the rows the chosen mode
  uses are shown (app 0.2.46 / firmware 0.2.39).
  Scenes, scripts, and buttons show when they last ran. A tile that waits longer than
  a moment on Home Assistant shows a small spinner over the tile (see below).
- **Cover card** for blinds, curtains, shutters, and garage doors, like Home Assistant's own:
  a tall position slider on which the blind hangs from the top, a tilt slider over slats for
  venetian blinds, open, stop, and close, and the battery of a battery-powered blind
  (such as Motionblinds). A cover shows only what it supports (app 0.2.58 / firmware 0.2.50).
- **Media card** like a phone's "now playing" (app 0.2.77 / firmware 0.2.64): the album cover, the
  title, artist and album, a progress bar with the elapsed and total time, previous, play or pause
  and next, and a volume row with mute. Keys the player doesn't offer are faded, and a player that is
  off shows a power key. A Guition fetches the cover through Tessera, like a camera picture
  ([docs/CAMERA.md](docs/CAMERA.md)); the CYD shows the player's icon in its place. A media tile of
  size **Full page** is the same card on the page, with the keys and the volume working on the tile.
- **Music from the library** (app 0.4.42 / firmware 0.24.0): the media card sits on a dark ground in the colour of
  the cover that plays, with the speaker at the top (a tap moves the music to another one), shuffle, repeat and a bar
  you drag through the track. The library key opens what Home Assistant can browse on the player (`media_player.browse_media`),
  folder by folder down to a page of up to 48 covers; a tap plays one. **Display → Favourite** turns a media tile into
  one playlist, album or artist, picked in the editor from the same library, with the speaker it plays on; a tap starts
  it and a ring marks it while it plays. A Spotify player at rest keeps its library and speakers. The library and the
  covers need a board with camera pictures; the CYD keeps the card, the speakers and the favourites with icons.
- **Speakers together** (app 0.4.45 / firmware 0.26.0): the speaker menu of a player that reports grouping lists the
  players of its own integration that do too, as Home Assistant's own join dialog does. A plus joins one
  (`media_player.join`), the tick takes it out (`media_player.unjoin`), and each speaker in the group has its own volume.
  The Spotify tile also lists every speaker whose library holds the Spotify account (a Sonos with Spotify linked shows
  it): a tap moves what plays there with `play_media`, and the card follows that speaker until Spotify plays on its own
  again. A player's `source_list` is its input in Home Assistant, so a Sonos's TV input and favourites or a TV's ports
  sit behind an input key with Home Assistant's icon for it, never among the speakers. Spotify's sources stay speakers,
  since they are the Spotify Connect devices.
- **Cameras** on a Guition (app 0.2.66 / firmware 0.2.57): a `camera.*` entity, or an `image.*` one such
  as a doorbell's last ring, is a tile like any other. A tap opens the picture full screen, refreshed every
  four seconds, with the round back key; standby and **Back to page 1** close it. The same camera can bring its
  picture to an alert ([With a camera picture](#with-a-camera-picture)). The CYD has no memory for pictures and
  the editor doesn't offer it camera tiles. How the picture travels: [docs/CAMERA.md](docs/CAMERA.md).
- **A map** on a person tile (app 0.4.33 / firmware 0.20.0): the streets around the people on the card, your
  zones, and a marker with the initials of each person or tracker (a phone, a car, a tag) on it, framed around
  everyone, around home or around that person.
  Tessera draws it in the screen's own colours, light or dark, from Home Assistant's own map tiles, and the
  screen gets a picture, never a location. It is drawn again when someone moves, and a tap opens it over the whole
  screen. The map tile (app 0.4.36 / firmware 0.21.0) is the same map without a person of its own, following everyone
  Home Assistant knows the place of or only whom you choose, with photos in the markers. [docs/MAP.md](docs/MAP.md).
- **The energy card** (app 0.4.77 / firmware 0.47.0): the power of your house right now, drawn the way Home
  Assistant's own live Energy view and power-flow-card-plus draw it: solar, grid and battery around the house, with
  dots that run faster as more power flows, and the devices drawing the most below or beside it, the rest as Other.
  It reads the Energy settings you already have in Home Assistant, so there is nothing to set up. A tap on a circle
  opens that sensor's history. It takes 2 × 2 where the diagram fits it and a page of its own on a small screen, and
  turns upright on a screen standing up. [docs/ENERGY.md](docs/ENERGY.md).
- **History card** for sensors, numbers, binary sensors, people, and switches, the way Home
  Assistant shows history: a line with an axis in round steps and clock times for numbers,
  with the highest and lowest moment, and a timeline with the time in each state for on/off,
  home and away, and a status. Choose **1 hour**, **24 hours**, or **1 week**; hold a finger on
  the graph to read the value and time of that moment at the top (app 0.2.59 / firmware 0.2.51).
- **Top bar per screen** (firmware 0.2.32+): the name on the left, up to six
  items of your choice on the right: the time, an analog clock, the date, or an
  entity from Home Assistant with an icon, such as temperature, humidity, power usage, a door
  (open/closed), the alarm, who's home, or when something or someone last
  changed ("5 min ago", "Yesterday"). See [Top bar](#top-bar).
- **Screen settings:** standby time, normal and dimmed brightness,
  night hours, **Dark mode** (firmware 0.2.54+), 24- or 12-hour clock, back to page 1 by itself
  and on standby, optional swiping between pages, **Page buttons** (firmware 0.2.69+): switched
  off, the bar under the tiles goes and the tiles take its room, and **Show home button**
  (firmware 0.2.100+): the Tessera logo at the far left of the top bar (a house before firmware 0.10.0) that takes the screen back to page 1. Change them in Tessera, where
  they apply at once, or on the screen itself. With firmware 0.2.49+ the screen keeps them, and every one of them is also an
  entity in Home Assistant, so an automation can switch **Night mode** or **Auto standby**
  (firmware 0.2.41+), for example to keep a screen on while someone is home, turn **Dark mode**
  on at bedtime (firmware 0.2.54+), and
  wake a screen or put it to sleep with its **Wake** and **Sleep** buttons (firmware 0.2.45+).
  See [Wake and sleep](#wake-and-sleep-from-an-automation).
- **Settings on the screen itself** (firmware 0.2.44+): swipe down from the top edge (firmware 0.28.0+) or hold the
  top bar for about a second and a half and the screen opens its own settings page: brightness, night,
  the clock, back to page 1, swiping, the page buttons, the home button, rotation, and what this screen is
  (name, IP address, firmware, whether Home Assistant is connected, and Restart). Changes show up in Tessera
  within a second. See [Settings on the screen](#settings-on-the-screen).
- **A board's own settings (Extras):** a screen whose board has hardware the others do not has settings for it under
  **Extras**, on the screen's settings page and in Tessera's Screen settings, and the same switch or slider in Home
  Assistant. A screen with a speaker has its **Volume** and **Microphone** there, the reTerminal D1001 also **Wake when
  moved**. Only a board with such hardware shows the Extras page.
- **Rotation:** every screen turns upside down (180°) from the management page, and a square
  screen (the Guition) a quarter turn as well: 0°, 90°, 180°, or 270°. Native LVGL rotation turns the
  display and touch together (firmware 0.2.80+; the Guition since 0.2.9).
- **Grid and orientation** (firmware 0.53.0+): the Grid button beside the pages changes a screen's columns and rows,
  from one by one up to as many as its glass holds, and stands a screen that is not square up or lays it down. The
  layout follows at once, and what no longer fits on a page moves on to a new page after it. The screen gets the new
  grid with the next save; a turn makes it start again once. No new build is needed.
- **Read current data** (the ··· menu of a screen): what Home Assistant reports for every tile right now,
  and how each tile is set. The same menu has **Identify**, which blinks the screen so you know which one
  it is (firmware 0.2.31+), **Copy layout from…** another screen, and **Export** and **Import** of a
  layout as JSON (app 0.2.73); nothing reaches the screen before **Save & send**.
- **Override YAML per screen** (app 0.2.61): your own ESPHome YAML for one screen, such as a slower display bus,
  kept through updates. A CYD with the other display controller (ST7789V) is a choice in **New screen** since app
  0.2.129. See
  [Updates and keeping your settings](#updates-and-keeping-your-settings).

<p align="center">
  <img src="docs/images/guition-tiles-controls.png" width="32%" alt="Double-width tiles with direct control: heating mode keys with heat selected, previous, pause and next for the Sonos, and a ceiling fan's speed slider">
  <img src="docs/images/guition-tiles-values.png" width="32%" alt="Power and humidity as large values, a table lamp with its dimmer on a double-width tile, and an all-off script and a welcome-home scene in pastel pink and lilac with when they last ran">
  <img src="docs/images/guition-tiles-clock.png" width="32%" alt="A digital clock with the date, a pasta timer with pause and cancel, the outside temperature as a large value, and garden lights that are off">
</p>
<p align="center">
  <img src="docs/images/cyd-tiles-controls.png" width="32%" alt="The CYD with heating mode keys, playback keys for the radio and a ceiling fan's speed slider">
  <img src="docs/images/cyd-tiles-values.png" width="32%" alt="The CYD with power and humidity as large values, the kitchen lamp and the fan, and an all-off script and a welcome-home scene in pastel pink and lilac">
  <img src="docs/images/cyd-tiles-choices.png" width="32%" alt="The CYD with a digital clock, previous and next for the house mode, and start, stop and dock for the robot vacuum">
</p>
<p align="center"><sub>What a tile can do: keys and sliders on double-width tiles, previous and next for a choice, large values, small sliders, pastel colors, a clock and a timer.</sub></p>
<p align="center">
  <img src="docs/images/guition-weather.png" width="32%" alt="Weather card: current weather, the coming hours and the coming days with chance of rain">
  <img src="docs/images/guition-climate.png" width="32%" alt="Climate card: the target temperature between big minus and plus keys, the mode keys, and fan and swing choices">
  <img src="docs/images/guition-light.png" width="32%" alt="Light control: color, color temperature and brightness">
</p>
<p align="center">
  <img src="docs/images/guition-vacuum.png" width="32%" alt="Vacuum card: docked at 100 %, Start cleaning and Dock, and the suction from Quiet to Max">
  <img src="docs/images/guition-fan.png" width="32%" alt="Fan card: the speed as a tall slider with the fan in it">
  <img src="docs/images/guition-page-3.png" width="32%" alt="The Good morning page: an analog clock with the time and the date, the weather for four days, the coffee machine in orange and Sam at home">
</p>
<p align="center">
  <img src="docs/images/guition-blind.png" width="32%" alt="Cover card for a venetian blind: its battery, the position slider with the blind hanging from the top, the tilt slider over slats, and open, stop and close">
  <img src="docs/images/guition-curtains.png" width="32%" alt="Cover card for curtains: the position slider and the sideways open, stop and close keys">
  <img src="docs/images/guition-garage.png" width="32%" alt="Cover card for a garage door that only opens and closes: its icon and the open, stop and close keys, close disabled while it is closed">
</p>
<p align="center">
  <img src="docs/images/guition-history.png" width="32%" alt="History card for a temperature: the value now, the highest and lowest moment with their times, a line over 24 hours with an axis in degrees and clock times, and keys for 1 hour, 24 hours and 1 week">
  <img src="docs/images/guition-history-touch.png" width="32%" alt="A finger on the history graph: the top of the card shows the average of that hour and its time, the graph stays as it is">
  <img src="docs/images/guition-history-person.png" width="32%" alt="History card for a person over 24 hours: at the office, away and home, with the time in each">
</p>
<p align="center">
  <img src="docs/images/cyd-vacuum.png" width="32%" alt="The vacuum card on the CYD: docked at 100 %, clean and dock, and the suction from Quiet to Max">
  <img src="docs/images/cyd-climate.png" width="32%" alt="The climate card on the CYD: the target temperature with big minus and plus keys and one row of mode keys">
  <img src="docs/images/cyd-blind.png" width="32%" alt="The cover card on the CYD: the position and tilt sliders with their values beside them, the battery, and open, stop and close">
</p>
<p align="center">
  <img src="docs/images/cyd-history.png" width="32%" alt="The history card on the CYD: power over 24 hours with its highest and lowest moment, an axis in watts and clock times">
  <img src="docs/images/cyd-history-touch.png" width="32%" alt="A finger on the CYD's history graph: the average of that hour and its time at the top">
  <img src="docs/images/cyd-history-door.png" width="32%" alt="The door's history on the CYD: a timeline over 24 hours with the time open and closed">
</p>

Features depend on the capabilities Home Assistant reports for an entity.
The app must keep running to keep the screens supplied with current data.

A short tap on a switch switches immediately; the off state gets a gray icon. A long press
opens its history card with the toggle at the top right (firmware 0.2.51+).
The tile shows the new state at once and Home Assistant's own report confirms it; a refusal
puts the old state back. A spinner only appears when Home Assistant takes longer than about
0.4 seconds, and no wait lasts longer than three (firmware 0.2.59+). Tiles with a mini-slider
keep their icon; on the CYD, the icon and text block are vertically centered.

## Alert from an automation

<p align="center">
  <img src="docs/images/guition-alert.png" width="41%" alt="An alert on the Guition: someone is at the door, with a Coming button">
  <img src="docs/images/editor-alerts.png" width="53%" alt="The Alerts cheatsheet in Tessera: a preview of the alert, a form to try one, and the action name of every screen, ready to copy">
</p>

Every screen has the action **`esphome.<screen>_show_alert`** (firmware 0.2.31+). It places
a card over the entire screen, wakes the screen, and keeps the backlight at normal
brightness until someone taps **OK**. In an automation:

```yaml
action: esphome.kitchen_screen_show_alert
data:
  title: "Someone is at the door"
  subtitle: "Door 3, back"
  icon: doorbell
  color: orange
  button_text: "Coming"
  timeout: 0
  flash: true
```

- **`title`** and **`subtitle`**: a single-line title (truncated with an ellipsis if too long) and an
  explanation that wraps across multiple lines. Empty is allowed; an empty title becomes "Notification".
- **`icon`**: a name from the tile picker, such as `doorbell`, `bell`, `alert-outline`,
  `lock`, `door-open`, `motion-sensor`, `smoke-detector`, `water-alert`, `mailbox`, `car`,
  or `account`. `mdi:doorbell` and the hex codepoint (`F12E6`) also work, as long as the glyph
  is included in the firmware. Unknown falls back to the warning triangle.
- **`color`**: `red`, `orange`, `yellow`, `green`, `mint`, `blue`, `purple`, `pink`, or
  `gray`, the same pastel shades as the tiles. Empty gives the white card.
- **`button_text`**: the text on the button; empty is "OK".
- **`timeout`**: seconds after which the card disappears on its own; `0` means it waits for the button,
  however long that takes. The button always closes the card immediately, even with a timeout. Standby and
  night mode wait as long as the card is showing.
- **`flash`**: `true` makes the backlight blink four times when the alert arrives.

In Tessera, **Events** in the sidebar opens **Alerts**: a cheatsheet with the exact action name for each screen,
a ready-to-paste example, and all fields, icons, and colors. It starts with a wizard: point to what starts the alert
(any entity of yours), fill in the same fields, choose the screens, and **Add to Home Assistant** saves the automation
for you, called "Tessera: <name>", or send a test alert now. The same page has **Doorbell**, a doorbell's ring with its
camera live on the ESP32-P4 screens (docs/DOORBELL.md).
Home Assistant asks for all seven fields; leave a field empty (`""`, `0`, `false`) if you
don't use it. A new alert replaces the current one. Every end is reported as the event
**`esphome.screen_alert`** with `action` (`ok`, `button2`, `timeout`, `replaced`, or `remote`), `title`,
`screen`, and the `device_id` that Home Assistant adds, so an automation can wait for OK.
**`esphome.<screen>_dismiss_alert`** clears the card remotely. With the event for every screen, the
button can also perform a Home Assistant action of your choice (below).

### All screens at once

From app 0.2.45, one event reaches every screen that is online, screens you add later included.
Tessera Screen Manager passes it on to each screen's `show_alert` action. The fields are the same;
the ones you leave out stay empty:

```yaml
actions:
  - event: esp_screens_show_alert
    event_data:
      title: "Mail!"
      subtitle: "There is post in the mailbox"
      icon: mailbox
      color: orange
      timeout: 0
      flash: true
```

**`esp_screens_dismiss_alert`** clears the alert on every screen. The app has to be running
for these two events; the per-screen actions work without it.

### One screen through the event

From app 0.2.133, both events take **`screen`**: only the screens it names get the alert. That is
how one screen gets a camera picture or a button that does something (both below): the per-screen
action `esphome.<screen>_show_alert` cannot take those fields, because Home Assistant makes every
field of a device's action required, so adding one would break every automation that calls it.

```yaml
actions:
  - event: esp_screens_show_alert
    event_data:
      screen: hallway-screen
      title: "Someone is at the door"
      icon: doorbell
      color: orange
      camera: camera.front_door
```

- **What to fill in:** the screen's device name (`hallway-screen`), the name Home Assistant shows
  for it (`Hallway Screen`), or a room (`Hallway`), which reaches every screen in it. Case, spaces,
  dashes and underscores don't matter, so the `hallway_screen` of its action works too.
  **Events, Alerts** in Tessera lists the value for every screen, ready to copy, and writes the example
  for the screen you choose.
- **Several screens:** give a list, such as `screen: [hallway-screen, kitchen-screen]`.
- **A name that matches no screen sends nothing,** so an alert meant for one screen never lands on
  all of them. The Tessera Screen Manager log then names the screens it knows.
- `esp_screens_dismiss_alert` with `screen` clears the alert on those screens only.

### With a camera picture

<p align="center">
  <img src="docs/images/guition-alert-camera.png" width="41%" alt="An alert on the Guition with the front door camera's picture across the top: someone is at the door, with a Coming button">
  <img src="docs/images/guition-camera.png" width="41%" alt="The front door camera full screen on the Guition, with the round back key and the camera's name at the top">
</p>

From app 0.2.66, the event takes one more field: **`camera`**, a `camera.*` or `image.*` entity.
Every screen but the CYD, with firmware 0.2.57+, shows that camera's picture of the moment on the
card; a tap on it opens the camera full screen over the alert, and Back returns to the alert. Since
firmware 0.2.103 the picture keeps the camera's own proportions: a wide camera across the top of the
card, a square or standing doorbell camera on the left of the words where the glass is wide and low
([details](docs/CAMERA.md)). The CYD, which has no memory for pictures, shows the same alert without it. The
per-screen actions have no `camera` field; for one screen, add `screen` to the event (above).

```yaml
actions:
  - event: esp_screens_show_alert
    event_data:
      title: "Someone is at the door"
      subtitle: "Front door"
      icon: doorbell
      color: orange
      button_text: "Coming"
      camera: camera.front_door
```

<p align="center">
  <img src="docs/images/guition-camera-tiles.png" width="41%" alt="Cameras as tiles on the Guition: the front door camera filling a tall tile with its name, a porch camera showing its whole picture, the porch light and Sam at home">
</p>

A camera or image entity also works as a **tile** on a Guition: a tap opens it full screen, refreshed
every four seconds. A camera tile can also show a **live picture**: in the tile's settings choose
**Display → Live picture** and a pace, every 5, 10, 15 or 30 seconds. From app 0.3.13 with firmware 0.3.7
the picture fills the whole tile on every size, a single tile, a double-width one, a 1 × 2 or 2 × 2 tile
and a tile over the whole page, with the camera's name at the bottom, so two cameras fit side by side on
a 4-inch Guition. The tile's settings choose **Fill the tile** or **Whole picture**, and **Name** or
**Nothing** on the picture. It refreshes while that page is on the screen, and a tap still opens the
camera full screen. Every camera tile loads its own picture at its own pace, so a page of several cameras
keeps each one at the full size of its tile. Older firmware shows a small
square of the camera in the icon's place (1 × 2 and 2 × 2 tiles fill the card from firmware 0.3.3).
A media player tile can show its **album cover** the same way (app 0.2.92, firmware 0.2.78):
**Display → Album cover** puts the cover of what plays in the icon's place, refreshed when the track
changes, with the tile's controls kept. How the image travels (port 8098 of the app, no token on the
screen) is in [docs/CAMERA.md](docs/CAMERA.md).

### With a button that does something

From app 0.2.91 the event takes an **`action`**: a Home Assistant action the app performs when the
button is pressed, on whichever screen, once per alert. **`data`** gives the action's fields. The
screen itself only reports the press (the `esphome.screen_alert` event it always sent), so this works
with every screen from firmware 0.2.31 and needs no update. A timeout, a new alert over it or
`esp_screens_dismiss_alert` leaves the action unperformed. The per-screen actions have no `action`
field; for one screen, add `screen` to the event.

```yaml
actions:
  - event: esp_screens_show_alert
    event_data:
      title: "Someone is at the gate"
      subtitle: "Open it?"
      icon: doorbell
      button_text: "Open"
      timeout: 120
      action: script.open_gate
  - event: esp_screens_show_alert
    event_data:
      title: "Lights are still on downstairs"
      button_text: "Turn off"
      action: light.turn_off
      data:
        entity_id: light.downstairs
        transition: 3
```

### Two buttons, and a color per button

<p align="center">
  <img src="docs/images/guition-alert-choice.png" width="41%" alt="An alert on the Guition with the front door camera's picture and two buttons: Not now in grey and Open in green">
  <img src="docs/images/guition-alert-choice-colors.png" width="41%" alt="An alert on the Guition asking to open the garage, with a red Decline and a green Accept button side by side">
</p>

From app 0.3.8 with firmware 0.3.3 an alert can offer a choice. **`button2_text`** adds a second button
on the left of the first, and **`button2_action`** with **`button2_data`** is what it does, the way
`action` and `data` work for the first. **`button_color`** and **`button2_color`** give a button a full
color of its own, from the same names as `color` (`red`, `orange`, `yellow`, `green`, `mint`, `blue`,
`purple`, `pink`, `gray`), so a yes can be green and a no red. Empty keeps the dark first button and
the light second one. The first button is always on the right; which answer goes on which side is yours
to choose.

```yaml
actions:
  - event: esp_screens_show_alert
    event_data:
      title: "Someone is at the door"
      subtitle: "Front door camera"
      icon: doorbell
      button_text: "Open"
      button_color: green
      action: script.open_gate
      button2_text: "Not now"
      button2_color: red
      button2_action: script.doorbell_decline
```

Every one of these fields is optional in the event. A screen with older firmware shows the same alert
with its first button only, and the Tessera Screen Manager log says which screens did. The second button
ends the alert as **`esphome.screen_alert`** with `action: button2`, so an automation that waits can
tell the two answers apart without the app. For one screen, add `screen` to the event, or call its own
action **`esphome.<screen>_show_alert_choice`**: the seven fields of `show_alert` plus `button_color`,
`button2_text` and `button2_color`. It is a separate action because Home Assistant makes every field
of an action required, so `show_alert` keeps its seven and no automation that calls it breaks.

### Ask Claude

Use Claude Code in Home Assistant? **Settings → Claude → Install for Claude Code** writes an
Tessera skill to `/homeassistant/.claude/skills/esp-screens`, so Claude knows the events, the
tile settings and every field, color and icon. Then ask, for example: "Put the vacuum on the living
room screen", "Give the living room lights a brightness slider and make that tile wide", "Move the
vacuum to page 1" or "Show an alert on all my screens when the mailbox is full." Claude reads what a
screen shows from `sensor.esp_screens_<screen>` and asks before it changes anything. **Download for
claude.ai** gives the same skill as a zip to upload in Claude under Customize → Skills. Nothing is
written until you press the button.

<p align="center">
  <img src="docs/images/editor-settings.png" width="80%" alt="Settings in Tessera: New screen and Firmware & USB, the firmware updates, Language & region, the Alerts cheatsheet, and the Claude skill">
</p>

## Wake and sleep from an automation

Every screen has these buttons in Home Assistant (firmware 0.2.45+, Motion 0.64.0+). An automation presses
them with the `button.press` action:

- **`button.<screen>_wake`** lights the screen up: a screen in standby goes to its normal brightness
  (the second hand of an analog clock runs again), and the standby time starts counting again. On a
  screen that is already on, only the count starts again. Wake is not a touch: **Back to page 1** keeps
  counting from the last touch, so pressing Wake on every motion doesn't keep an open card or a later
  page up, and a screen whose time ran out during standby lights up on page 1 (firmware 0.2.56+).
- **`button.<screen>_sleep`** puts the screen in standby right away, the same as when the standby
  time runs out, and also works with **Auto standby** off. The screen stays in standby until someone
  taps it, **Wake** is pressed or an alert comes in; switching Auto standby off doesn't end it. An alert
  that is showing closes (reported as `remote`).
- **`button.<screen>_motion`** is Wake for an automation that runs on motion (firmware 0.64.0+). It wakes the
  screen the same way, except right after someone sent the screen to standby by hand (Sleep, the board's key or the
  home button held): the person is still walking away, so Motion waits until it has not been pressed for a minute,
  and the next press after that lights the screen. Wake always wakes, at once.

No button saves anything on the screen, so an automation may press them as often as it likes,
on every motion too: press Motion for that. That is the difference with the **Auto standby** switch, which is a setting.
To reach several screens at once, list their buttons:

```yaml
actions:
  - action: button.press
    target:
      entity_id:
        - button.kitchen_screen_sleep
        - button.living_room_screen_sleep
```

Don't target an area or a device with `button.press`: that presses every other button there too,
the Wake, Motion and Sleep of the same screen included.

## Open a page from an automation

Every screen has the action **`esphome.<screen>_show_page`** (firmware 0.2.87+). It puts one page of the
screen's tiles in front, the way a **Go to page** tile does when someone taps it: the screen wakes if it
was in standby, an open card or the settings page closes, and that page is shown.

`page` is the page's id or its number. The id is sixteen characters that stay with the page however you
order your pages and whichever others you remove: copy it in the editor, under the page's settings, or read
it from `page_list` in the screen's sensor. Use it in automations. When that page is removed, the action
opens nothing. A number is the page's place, 1 for the first page, and a number past the last page opens the
last page; after you reorder or remove pages the same number opens another page. A page's id needs the
firmware that came with it: an older screen takes numbers alone.

```yaml
action: esphome.living_room_screen_show_page
data:
  page: "3f9a0c1d2e4b5a67"   # or a number, such as 4
```

Put a full-page player on page 4 and let an automation call this when the player starts an album, or open
the page with the camera tile when the doorbell rings. Like a touch, it starts **Back to page 1** counting
from that moment, so the screen goes back to page 1 on its own time (Settings → Screen on the panel, or
`switch.<screen>_back_to_page_1`) unless that is off; call the action again to keep the page up. An alert
that is showing stays in front. Nothing is saved on the screen, so an automation may call it as often as it
likes. The Claude skill (Settings → Claude) explains it too, so you can ask Claude for the automation.

## Customizing tiles and colors

Click a tile in the screen preview and its settings open in a drawer beside it. Under
**Pastel background**, choose a color, such as red or green. Optionally adjust the name, the
size, what a tap does (**On tap**), the small slider, or a large value. Click **Save & send**
to apply the changes.
After the first supporting firmware update, this requires no new flash.

<p align="center">
  <img src="docs/images/editor-tile-settings.png" width="39%" alt="Tile settings of the curtains: the position slider on the tile, and on tap Perform action with Set cover position at 50 %">
  <img src="docs/images/guition-controls.png" width="57%" alt="The result on the screen: the Curtains tile one cell wide and two high with its position and slider, beside the heating and above a temperature graph">
</p>
<p align="center"><sub>The settings of the Curtains tile, and that tile on the screen: open, stop and close on the tile, and a tap on its name sets the curtains to 50 %.</sub></p>

A color is a fixed choice for that tile: it stays red, for example,
even when you run the all-off script. The entity status and action feedback
stay separately visible.

## Top bar

Tap the top bar of any page in the editor's preview and the drawer shows the screen's **Top bar**:
the name on the left, up to six items on the right. **＋ Add** offers the time, an analog clock,
and the date (which
keep ticking on the screen itself, even without Home Assistant), suggestions from your own
home (temperature and power usage from the screen's room, the weather, how many people are home,
sunrise and sunset), and a search field for any entity, including a phone
(`device_tracker`), a lock, the alarm panel, or `zone.home`. Drag the items
to change their order; tap one to configure it:

- **What to show:** the state as Home Assistant writes it (21.3 °C, 65%,
  1,249 W, Open/Closed, Home/Away, Armed away), or **Last changed**: "Just now",
  "5 min ago", "Yesterday". A timestamp sensor can also count forward ("In 2 hours").
- **Icon:** automatic, matching Home Assistant (an open door gets an open-
  door icon), a custom icon from the list, or no icon.
- **Show:** always, or **only when active**: the item only appears when it's
  on, open, home, or greater than 0. Handy for an open door or a running
  washing machine. Active items are colored like in Home Assistant (open door amber,
  alarm armed green, alarm triggered red).

Two items come from the screen itself (firmware 0.38.0) and stay in the bar when Home Assistant is away, which is when
you need them most:

- **Wi-Fi signal:** the familiar Wi-Fi icon with four bars down to one, struck through without a network. Show the
  icon alone, or the signal beside it as a percentage or in dBm. **Only when weak** keeps the bar clear until the
  signal drops to one bar or the network is gone.
- **Connection warning:** a small mark that appears only while Home Assistant or Tessera is away, so you can tell at a
  glance why values are missing.

<p align="center">
  <img src="docs/images/editor-top-bar.png" width="31%" alt="The top bar in the drawer: the outdoor temperature, people at home and the time, each with how it looks on the screen">
  <img src="docs/images/guition-home.png" width="49%" alt="The top bar on the screen: outdoor temperature, people at home and the time">
</p>

The screen preview draws the bar with the same letters and rules as the screen:
all values on one line with the name, icons aligned to digit height, equal spacing.
If not everything fits next to the name, the name gets an ellipsis and the screen drops the
leading items; the editor marks those with dashes. Until updated, older firmware shows
only the name and the time (if that's in the bar).

## Settings on the screen

Everything you would want to change while standing in front of the panel is on the screen
itself (firmware 0.2.44+). Tiles, the top bar and the pages stay in Tessera, where you
have a mouse.

**Opening it:** swipe down from the top edge of the glass (firmware 0.28.0+), or hold the top bar (the strip with
the screen's name and the clock) until the blue line along the top edge is full, about a second and a half. Letting
go early cancels.
Rather have a button? Put the built-in **Settings** card on a page like any other tile. From
Home Assistant, `esphome.<screen>_open_settings` opens it too (`page` 0 menu, 1 Brightness,
2 Night, 3 Screen, 4 This screen, -1 closes it).

| Group | What is on it |
|---|---|
| Brightness | Brightness, Dark mode, Auto standby, Standby after, Standby brightness |
| Night | Night mode, Starts, Ends, Night brightness |
| Screen | Back to page 1 by itself and after how long, also on standby, swiping between pages, page buttons, the home button, rotation (boards that turn) |
| This screen | Name, IP address, the Wi-Fi network and its signal, firmware version, Home Assistant and Tessera connected, Restart |

The language, the 12 or 24-hour clock and how numbers are written are the same on every screen: Settings → Language &
region in Tessera (app 0.2.90, firmware 0.2.76). They follow Home Assistant's language unless you choose otherwise.
Tessera writes the language into each screen's YAML (`LANGUAGE: "nl"` under `substitutions:`), and the screen shows
it after its next firmware update. A screen whose YAML Tessera can't reach, such as one you build with ESPHome on
another machine, gets that line from you: a code from [`screen_manager/translations`](screen_manager/translations);
English is the default. [Translating Tessera](docs/TRANSLATING.md) says how to add or check a language.

<p align="center">
  <img src="docs/images/guition-settings-menu.png" width="32%" alt="The settings menu on the Guition: Brightness, Night, Screen and This screen">
  <img src="docs/images/guition-settings.png" width="32%" alt="The Brightness page: the brightness with minus and plus, Dark mode off, Auto standby on, standby after 10 minutes and the standby brightness">
  <img src="docs/images/guition-settings-night.png" width="32%" alt="The Night page: Night mode on, starting at 22:00 and ending at 07:00, and the night brightness at 10 %">
</p>

Tap a toggle to flip it, `-` and `+` to change a number or a time (hold them and a time walks
whole hours), and tap a chip like the clock to cycle it. Every change is saved on the screen,
takes effect at once, and appears in Tessera within a second, so both sides always show
the same value. The **Screen settings** cards in Tessera have the same rows.

<p align="center">
  <img src="docs/images/editor-screen-settings.png" width="98%" alt="Screen settings in Tessera: Brightness with Dark mode and standby, Night with its hours and brightness, and Screen with back to Home, swiping, the page buttons and the rotation">
</p>

**In Home Assistant** (firmware 0.2.49+), every setting is an entity on the screen's device, under
*Configuration*: `number.<screen>_normal_brightness`, `switch.<screen>_night_mode`,
`time.<screen>_night_starts`, `switch.<screen>_dark_mode`, `select.<screen>_rotation` on a
Guition, and the rest. An automation, the settings page and Tessera all change the same value,
and setting a value the screen already has costs nothing. The full list is in
[docs/SETTINGS.md](docs/SETTINGS.md#who-owns-a-setting).

## Updates and keeping your settings

| Change | Action |
| --- | --- |
| Tiles, names, colors, or order | Save in Tessera; no firmware flash |
| Screen settings | Change them in Tessera (they apply at once), on the screen, or on their entities in Home Assistant |
| New version of the management page | Update Tessera Screen Manager in the HA App store |
| New feature on the physical screen | The **Update** button on the screen (badge *Update x.y.z*), or **Update automatically every night** under Settings |
| Your own YAML for one screen | **Override YAML** in Tessera; kept through updates (app 0.2.61) |

Every app version belongs to one firmware version. After an app update, the list
shows per screen whether newer firmware is available. **Update** builds that screen's own profile
with the built-in CLI, installs it wirelessly, and waits until the screen is back.
With the checkbox enabled, that happens automatically at night, one screen at a time; a
failure stops the round and posts a notification in Home Assistant. Firmware
0.2.17+ reports its own device name and IP address for this; an older screen asks
for the IP address once. You can still do it manually via **Firmware & USB** in the sidebar → **Wi-Fi / OTA**.

The device's own YAML and Wi-Fi/API/OTA settings stay in the ESPHome config folder.
Tile layouts and options live in the app's persistent data. CYD calibration and
screen preferences stay stored on the device. Updates don't replace this
user data. Do still make normal Home Assistant backups and keep your
device profiles; removing an app or wiping flash memory is not an update.

**Your own YAML for one screen (app 0.2.61).** **Override YAML** in Tessera edits a small
`<screen>.local.yaml` beside the screen's profile, for hardware-specific changes such as a slower
display bus (a CYD's other display controller is a choice in **New screen** since app 0.2.129). It is loaded after the shared board package and stays in place when the app or
the firmware package updates. The screen's name, Wi-Fi, API, OTA, packages, external components and
captive portal stay managed and are refused there. **Save & check** runs ESPHome's full validation
of the complete profile, and a build never starts from an invalid one.

<p align="center">
  <img src="docs/images/editor-override-yaml.png" width="60%" alt="Override YAML for the living room screen: a small file of its own, loaded after the shared package, here with the example that changes the display controller">
</p>

**Efficient, even with many screens (0.2.39 / firmware 0.2.33).** The app sends a
screen only the tile that changed, as a single action
(`esphome.<device_name>_screen_message`) instead of chunks in a text field.
Every two minutes, a small ping follows with the layout revision; if the
screen reports that it doesn't match (after a restart, for example), everything is resent.
Firmware 0.2.49+ answers that ping, and a new layout, directly, so a screen that still
lacks a tile gets it again after 30 seconds instead of two minutes.
Graphs on sensor tiles come from Home Assistant's statistics, in one
query for all screens. Older firmware still works via the text field and the
full resend every two minutes. The diagnostic sensor `Uptime` has been
replaced by the `Last boot` timestamp.

See the [release history](screen_manager/CHANGELOG.md), [how a release is made](docs/RELEASING.md) and
[updating the app and the screens at different times](docs/PAGES.md#updating-at-different-times).

**If you publish your own fork:** every push to its main branch is a release, because the HA App store and the
screens read main. This project works on `dev` and moves main only for a release ([how a release is
made](docs/RELEASING.md)). A release bumps the add-on version in `screen_manager/config.yaml` and logs the change in
the CHANGELOG, otherwise the HA App store won't offer an update. A change to the
screen also gets a new firmware number: in `packages/core.yaml` and `FIRMWARE_VERSION` in
`screen_manager/app/core.py` when it reaches every board, or in the board file alone when it is a fix for one
board, so the other screens are not asked to update. `tools/affected_boards.py` says which, and
[releases per board](docs/BOARD_RELEASES.md) is the recipe.

## Guides and installation help

- [Complete installation from Tessera](docs/EASY_SETUP.md)
- [Tessera with Home Assistant Container (Docker)](docs/DOCKER.md)
- [Guition hardware, mounting, and rotation](docs/GUITION.md)
- [CYD calibration and USB diagnostics](docs/CALIBRATING.md)
- [Camera images and album covers](docs/CAMERA.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Instructions for developers and LLMs](AGENTS.md), with [how a screen's YAML is put together](docs/PROFILES.md),
  [settings](docs/SETTINGS.md), [colours and Dark mode](docs/THEME.md) and [releases](docs/RELEASING.md)
- [Every document in docs/](docs/README.md): the recipes for changing the code, a page per board, and the guides

Give a developer or LLM a clean copy of this repository and, for example:

> Read AGENTS.md, README.md, and docs/EASY_SETUP.md. Help me install this CYD or
> Guition screen via USB on my Home Assistant. Identify
> the board and use my existing profile if one already exists. Guide me through
> calibration, tile selection, and physical tests. Keep keys local,
> and state which checks were actually carried out.

A successful build doesn't prove the physical touch or panel image is correct. The owner
must check the display and perform the requested taps.
