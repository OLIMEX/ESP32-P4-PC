# Publishing updates without replacing user configuration

## Layout of the code and data

- `main` is the distribution branch for the app **and all** firmware packages: Home Assistant installs the app from
  it, and every screen builds its firmware from the packages on it. `dev` is where the work goes, and it reaches
  nobody until a release (next section).
- `screen_manager/config.yaml` holds the app version. A release bumps it once. A Git push alone isn't enough to offer
  an existing app an update.
- The app image contains only code (and the CHANGELOG, for the Update badge's What's new). Layouts live in `/data/screens.json`
  (`version: 2`, `screens: {...}` since 0.3.0). An update/rebuild preserves this volume data.
  Version 1 is backed up and migrated per screen when its source grid is known; see [Pages](PAGES.md).
- The device's own ESPHome YAML contains the name, Wi-Fi references, and unique API/OTA keys.
  Shared packages contain no secrets, fixed owner entities, or Wi-Fi.
- CYD calibration lives in ESP32 preferences. Preserve the preference key, structure,
  and partition layout, or write an explicit migration.
- Firmware 0.3.0 uses only protocol `v: 2`. The add-on retains a wire adapter for older screens.
  Firmware updated before its add-on shows an update message; matching versions activate automatically.
  A changed storage version must get a tested migration with a backup.
  The app refuses unknown versions instead of overwriting the data blank.

## Two branches

**dev** is where every change goes: features, fixes, issues, boards. Work there, or on a branch of your own that you
merge into dev, and push to `origin dev`. Nobody installs dev unless they ask for it (below, "Testing dev"), so a push
there reaches no ordinary Home Assistant and no screen; it is tested on a test Home Assistant with test screens
(docs/TESTING.md). On dev:

- no app version and no firmware number goes up: the release sets them once for everything since the last one;
- what a user would notice gets a line under `## Unreleased` at the top of `screen_manager/CHANGELOG.md` (add the
  heading when it is missing). What's new in the app shows releases only, and the release turns this section into its
  heading;
- the proof is a test Home Assistant with real screens: the change on the app and on the boards it concerns, looked at
  and tapped. A push to dev starts no CI and no heavy check, apart from the Docker image `:dev` when the app changed
  (docs/DOCKER.md, "Testing dev"); those run once, at the release, on the commit that goes
  out. A firmware change without its number only warns in `tools/check.sh` there (`CHECK_BRANCH`); the release sets
  it.

A pull request from someone else goes into dev as well: change its base to dev before it is merged, and its change
reaches users with the next release, under its own line in the release notes.

**main** is what every user gets. It changes only in a release, in a hotfix, or by a change to README.md,
README_EXTENDED.md or `docs/` alone (below, "Small rules"); after such a docs change, merge main into dev. A release
is asked for, never the side effect of a push of work.

## Testing dev

Someone who wants to try what is on dev before a release adds the repository with `#dev` at the end, in Settings >
Apps > App store > ⋮ > Repositories:

```
https://github.com/MaxGramser/homeassistant_espscreen#dev
```

The store then shows a second app, **Tessera Screen Manager (dev)**, under that repository: on dev the app's name in
`screen_manager/config.yaml` says dev, so the two can be told apart. A release takes that mark off (`tools/release.py
prepare`), `publish` refuses a commit that still has it, and after a release from dev `publish` puts it back on dev in a
commit of its own. It is another app for Home Assistant, so:

- it keeps its own data and starts without tiles. Screens and their YAML in the ESPHome folder are shared, the tiles
  are not;
- it uses the same port for camera images (8098) as the stable app, so stop the stable app before starting this one;
- every screen it builds or updates comes from dev: the board package, the components and the fonts. It writes
  `ref: dev` under `packages: display:` and `GITHUB_REF: "dev"` in the screen's substitutions. A `ref:` that names a
  tag, a commit or another branch is left alone;
- the editor says it is the dev app: a small **dev** chip beside the name Tessera at the top of the sidebar;
- the version number of dev stays the same from one change to the next, so a new dev is never offered as an update.
  Each screen has **Reinstall from dev** in its details in the sidebar instead, under its firmware, which builds the
  newest dev and installs it over Wi-Fi like an update. **Reinstall all from dev** in Settings, Updates does that for
  every screen, one after the other;
- automatic updates at night leave a screen on dev's number alone, so nothing is built again every night. A screen
  gets the nightly update after a release raised the number on dev, or for another language, and it builds from dev;
- getting the newest app from dev: App store > ⋮ > Check for updates, then the app's ⋮ > Rebuild;
- dev is tried on a few boards before it is pushed, not on every board, and it can break. Report what goes wrong on
  GitHub, with the board and the app's log.

To go back, stop the dev app and start the stable one. When it starts, it points every screen at its own release
again (both lines say its tag, below), and the screen's next update builds that release.

How the app knows: the Supervisor names an app `<hash>_<slug>`, where the hash comes from the repository URL as it
was added. `screen_manager/app/core.py` (`CHANNELS`) knows the two hashes of this repository. An app from any other
URL (a local copy, a fork) has no channel: new screens build from main and existing ones keep their `ref:`, so a
screen pointed at dev or `release-candidate` by hand stays there. Without a Supervisor, `SCREEN_CHANNEL` says it
(`core.start_channel`): the Docker image of dev, `:dev`, carries `SCREEN_CHANNEL=dev`, so Docker has the dev app too
(docs/DOCKER.md, "Testing dev").

## Which firmware a screen builds

The stable app builds its screens from the tag of its own release, `screens-v<app version>` (app 0.4.85+). When it
starts, it writes that tag as the `ref:` of the screen's package and as `GITHUB_REF` in every screen's YAML in the
ESPHome folder, and the same at every build and in every new screen (`core.ref()`, `Firmware.follow_release`). So
whatever starts a build, the app's Update, Home Assistant's firmware update of the device or ESPHome Device Builder,
the screen gets the firmware this app knows. Newer firmware reaches a screen only once the app is updated: the app
then points its screens at its new tag and offers their Update.

The app moves only a `ref:` that says main, dev or one of its own tags. A tag, a commit, another branch or a fork that
the owner wrote stays theirs. An app older than 0.4.85 leaves its screens on main, which moves on with every release.

`tools/release.py publish` pushes main and the tag in one atomic push: the version on main is what the store offers, and
an app of that version must find its tag.

## The release

About once a week, or when a fix can't wait for the next one, everything on dev goes out as one release. `tools/release.py`
does the steps that can go wrong by hand, and refuses when something is missing. These are the steps of a release that
changes a firmware source; one that changes only the app and the editor takes the short route of "An app and editor
release" below, and `tools/release.py status` says which of the two it is.

1. **Freeze dev.** Nobody pushes to dev until the release is out; whoever has work in progress keeps it on a branch of
   their own. `tools/release.py status` lists the commits since main, the notes under `## Unreleased` and the firmware
   it is. When main has commits dev lacks (a hotfix, a docs change), merge `origin/main` into dev first. The tool
   works on dev, or on a branch that follows `origin/dev`: Git lets one checkout hold a branch, so a second working
   tree of the repository is on a branch of its own name, and what the tool pushes names dev as its target.
2. **Prepare.** `tools/release.py prepare` writes the release's edits into the working tree: the app version (the last
   number up, or `--version`), the app's name without " (dev)", the CHANGELOG heading in place of `## Unreleased` with the firmware it ships with, the
   firmware numbers `tools/affected_boards.py` works out (the shared one in `packages/core.yaml` and
   `FIRMWARE_VERSION`, or a board file's own), and `screen_manager/app/boards.json`. docs/BOARD_RELEASES.md explains the
   numbers. Read the CHANGELOG section once more: it is what Home Assistant shows under the update, with concrete test
   results. With a new firmware number, rebuild the preview (below, "Firmware preview").
3. **Check everything** (below, "The checks of a release"): `tools/check.sh` on the release's working tree, and the
   renders when the release changes what screens draw. The firmware of every board, on both ESPHome versions and with
   the flash budget, is built by CI on the release commit (step 4), so a laptop does not have to. Only compatible
   changes go out (docs/PAGES.md, "Updating at different times"). This is where a week of work on dev meets every check
   at once; what fails is fixed here, in the release.
4. **Commit and push to dev**: `Release X.Y.Z (firmware A.B.C): what it brings`. `tests/test_release_lint.py` holds
   `config.yaml`'s version, the first CHANGELOG heading and the firmware it names, keeps the CHANGELOG headings unique
   and newest first, holds the firmware numbers to core and board (a shared release the next X.Y.0, a board fix a
   revision on it), and checks that every `fonts/...` file the packages fetch from GitHub is in the tree. Then
   `tools/release.py ci` starts CI on that commit: `tools/check.sh`, then every board on the app's ESPHome and on the
   packages' `min_version`, and on the newest ESPHome release as a warning. The checks take three quarters of an
   hour and the boards three to four hours after them (2026-11, 34 boards), so start it first and run the upgrade test
   meanwhile. When a fix cannot wait that long, `publish --without-ci` says so in so many words: use it only with the
   whole check passed on the commit, the upgrade test done, and a change small enough to say why the boards will
   build, and read the run to its end afterwards.
5. **The upgrade test.** `tools/release.py candidate` pushes the branch `release-candidate`: this commit with the
   published packages pointing at it, so a test screen builds the release from GitHub, the way it will from main.
   docs/TESTING.md, "6. The upgrade", is the test: the test Home Assistant (the owner's home Home Assistant, with
   its build server) on main's app and firmware, then the app of the release, then each
   screen's own Update. Its builds fetch every
   component and font from GitHub, which is also the test that the remote YAML is complete.
6. **Publish.** Write the GitHub release notes in English, in a file, the way the earlier releases read. Then
   `tools/release.py publish --notes <file> --yes`: it checks that HEAD is pushed, green in CI and the commit the
   candidate was made of, then fast-forwards main to it, tags it `screens-vX.Y.Z`, makes the GitHub release, removes
   the candidate, and on dev names the app "(dev)" again in a commit it pushes to dev. Without `--yes` it says what it
   would do.
   **The plugins go along** (`tools/release_plugins.py`; the plugins repository's AGENTS.md, "Branches"): a plugin that
   needs a newer plugin API waits on the plugins repository's dev, and would fit no screen of main before this release.
   So before anything is published, `publish` checks that the plugins' check is green on their dev, that every plugin
   of dev's index fits this release's plugin API, and that their dev merges into their main without a conflict outside
   `index.json`, `likes.json` and `stats.json`; any of these refuses the release. Right after main moved, it merges their dev into
   their main, runs their index workflow on main (built against the released core; a run that a run of the hour pushed out
   is started once more), and checks main's index: it names
   this plugin API, every plugin in it fits, every plugin dev offered is there in at least that version, and their check
   is green on main. Then their dev moves up to main, so every app offers the plugins the same day. Last it looks at the
   editor's modules (docs/EMULATOR_ARCHITECTURE.md, "Plugins"): every plugin main offers must have its module, or the
   reason it has none, for the number of this release's preview on the plugins repository's branch `modules`. What is
   missing is built by the plugins' workflow `modules`, waited for and looked at again; a plugin still without one
   leaves the release not done. A step that fails
   leaves the release out and says what is left: `tools/release.py plugins --yes` finishes it, again from the start (a
   main that has dev already only gets its index built and checked). `status` and `prepare` say what the plugins bring;
   `--without-plugins` publishes without them when there is a reason. A hotfix leaves the plugins alone.
7. **After.** Put the test Home Assistant on the app from GitHub, now the release, and have it build the test screens from main. Users find the update in the App store and update Tessera Screen
   Manager; for new screen features they use **Update** on the screen in Tessera (or the nightly round), and ESPHome
   Device Builder's Install, Wirelessly, on the existing device works too: the updated app points every screen's YAML
   at the new release's tag when it starts ("Which firmware a screen builds"). Every issue the release's CHANGELOG section names gets a short
reply (which version has it, and how to get it) and is closed; `publish` lists them. Keep an eye on new issues that
day.

## An app and editor release

A release that changes only the app (`screen_manager/`) and the editor (`web/`, its bundle in
`screen_manager/app/static`, the `editor` and `addon` texts of the translations, docs, tests, tools) builds no screen
anything new. A new firmware number, a rebuilt preview, CI on every board and the upgrade test would prove nothing
about it, so it takes a short route. What changed picks the route, never a flag: `tools/affected_boards.py` sorts every
path that differs from main, and the route is the short one when none of them is a firmware source. A firmware source
is:

- a path that reaches a board: the core, a board file or a package a board includes, `components/`, `fonts/`, an
  entry file, and the `screen` section of a translation file. The section decides, not the file: a text under
  `editor` or `addon` reaches no screen, a text under `screen` is firmware for every board;
- any other file under `packages/`, `components/`, `fonts/` or `checkout/`, also when it reaches no screen that exists
  yet (a new board, a change in comments alone);
- `screen_manager/Dockerfile`, which names the ESPHome the app builds every screen with;
- `web/wasm/`, the preview's own code (not `web/wasm/generated/`, which its build writes).

`tools/affected_boards.py --app-only` answers the question alone: exit 0 for the short route, exit 1 with the files
when a firmware source changed.

1. **Freeze dev and look.** `tools/release.py status` says "App and editor only" and lists the short checks. When it
   names a firmware number instead, this is "The release" above.
2. **Prepare.** `tools/release.py prepare` bumps the app version in `screen_manager/config.yaml`, takes " (dev)" off
   the app's name and turns `## Unreleased` into the release's heading. The firmware number stays: the heading names
   the firmware main already has, `packages/core.yaml`, `FIRMWARE_VERSION` and `boards.json` are not touched, and the
   preview is not rebuilt.
3. **Check.** `PYTHON=.venv-portal/bin/python tools/check.sh --app`, one command:
   - first that this still is an app and editor release (it stops there when a firmware source changed);
   - the Python tests, `tests/test_release_lint.py` among them;
   - the generated files of the app and the editor: board shapes, entry files, issue templates, icons, the tile
     catalogue;
   - `tools/i18n.py check`, every language against English;
   - that the firmware preview in Git is the one the firmware sources build to (asked, not rebuilt);
   - the editor: `npm ci`, `npm test`, lint, both `vue-tsc` passes, its sizes against the firmware's, `npm run build`,
     and that the bundle in `screen_manager/app/static` in Git is that build.

   It runs no C++ tests, no preview tests, no firmware builds and no renders.
4. **Commit and push**: `Release X.Y.Z (firmware A.B.C): what it brings`, with the firmware number main has.
5. **Publish.** Write the GitHub release notes in a file, then `tools/release.py publish --notes <file> --yes`. It asks
   for no CI run and no `release-candidate`, and takes neither `--without-ci` nor `--without-upgrade-test`: it runs
   `tools/check.sh --app` on the pushed commit itself, and publishes only when every check passed. Everything else is
   as in step 6 of "The release": the tag, main, the GitHub release, the app named "(dev)" on dev again, and the
   plugins. Without `--yes` it says what it would do and runs nothing.
6. **After**, as in step 7 of "The release". No screen is offered an update, so there is none to run.

With a firmware source among the changes, `publish` is the full release again: it refuses without green CI and a
candidate of that commit, and its refusal names the files that make it one. A hotfix that changes only the app or the
editor takes this route on its `hotfix` branch.

## A hotfix

For something broken for users now, that can't wait for the next release: a screen that doesn't start, an app that
doesn't start, data that is lost. Make a branch from main (`hotfix-<what>`), fix it there with its line under
`## Unreleased`, and take steps 2 to 7 above on that branch (`prepare` and `publish` accept a branch whose name starts
with `hotfix`). Then merge main into dev, so the next release has the fix and counts its numbers on from it.

The upgrade test of a hotfix has one step in another order. The test Home Assistant installs the released app from
main and the dev app from dev, and a hotfix's app is on neither until it is published. So before publishing the test
is: main's app with main's firmware on the test screens, then the release candidate built by that app on each of them
("The other order" in docs/TESTING.md), with the documents and settings compared before and after. Right after
publishing, the released app takes its own update from the store, as every user's does, and a screen takes its Update
there. A push of the release commit also starts the preview job on the hotfix branch, which may land a commit of its
own on it: fetch before the next push, and put the release commit on top of what is there.

## The checks of a release

Where things go: `packages/core.yaml` (shared by every board), the board files under `packages/boards/` and the shared
components; docs/PROFILES.md says what goes where. `python3 tools/check_packages.py` checks that the boards define every
name the core uses (tools/check.sh runs it). The editor is the Vue app in `web/`: after a change under `web/src`, run
`cd web && npm ci && npm test && npm run check && npm run build` and commit `screen_manager/app/static` with it (that
folder is the build output; never edit it by hand).

Run `tools/check.sh` (with `PYTHON=.venv-portal/bin/python` on a development machine). It runs all
Python tests with aiohttp, PyYAML, Pillow, fontTools and jinja2 installed, every `tests/*.cpp` with
`clang++ -std=c++17 -Wall -Wextra -Werror -I.`, `tools/check_packages.py`, `tools/generate_icons.py --check`, and the editor's
`npm ci`, `npm test`, `npm run check` and `npm run build`, and fails when that fresh build differs from the
`screen_manager/app/static` in Git (committed or staged). For a firmware change, `tools/check.sh --firmware --affected`
compiles the boards the change reaches with placeholder secrets from a temporary folder (never the real
`secrets.yaml`) and applies the flash budget below. A change that reaches one board or a few builds only those
(docs/BOARD_RELEASES.md); one that reaches every board builds the sample of four boards in `tools/profiles.py`
`SAMPLE` (the CYD and the Guition always, and two that differ in chip, flash layout or glass): with the list of
boards growing, a full build of every board is kept for when a change needs it (`--firmware` alone, or
`--affected --every-board`). `--sample` builds the sample directly. `tools/check.sh --render` builds every board as a program for
this computer (tools/render/run.py, needs SDL2; `--render --sample` only the three of `RENDER_SAMPLE`): its self test must pass lying down and standing up, and it saves
what every board draws under `.esphome/render/out`. Run it by hand when a change reaches what a screen draws; CI does
not run it (a run took up to four hours, and the next push nearly always cancelled it). What the renders were mostly
for, whether cards fit, is checked on every run without drawing: tests/test_layout_audit.py lays out every type of
the tile catalogue with each of its faces and control sets, in every size, on every board, through the firmware
preview, and checks where every object and text ended up and that no control shrinks below its type's touch floor.
A new catalogue type fails it until it has a case (or a reason it has none); what the firmware does today that the
checks would flag is listed in its `KNOWN` and `TOUCH_FLOORS` with the code behind it. Without Node or the preview
it is skipped on a laptop and fails in CI, and a preview older than the firmware sources fails everywhere.
**Firmware preview.** The editor's preview is the shared firmware compiled to WebAssembly (web/wasm/README.md), and
`tools/check.sh` fails when it is older than the firmware sources, which every firmware number bump makes it. On dev,
`.github/workflows/preview.yml` rebuilds it after a push that changed the firmware and commits it to dev: pull that
commit before your next push. The release commit changes the firmware number, so rebuild it there
locally with `sh web/wasm/build.sh` (Emscripten) and `cd web && npm run build`, and commit it with the release.

The built editor says whether its preview is older than the firmware (`web/preview-age.ts`). A commit on a firmware
path after the preview's last commit only raises the question; the answer is the same check `tools/check.sh` runs,
`web/wasm/generate_renderer_manifest.py --check`, so a change the preview is not built from (a pin in a board file)
leaves the preview current and asks for no rebuild. That check needs a Python with PyYAML and jinja2: `npm run build`
takes the one `PYTHON` names, else `python3`, and without one it goes by the commits alone and prints a line that
says so. Build the bundle that is committed with the same Python `tools/check.sh` runs with, or CI's "bundle in Git
is fresh" builds another one.

The job builds for about ten minutes and dev moves meanwhile, so it keeps to one rule: a built file is committed on
the head it was built from, and is never merged or rebased. The WebAssembly is made from the firmware sources alone
(`web/wasm/generate_renderer_manifest.py --check` knows which), so one build of it is good for every later head on
which that check passes. The editor's bundle is made from the WebAssembly and `web/src`, and its files are named after
their content, so two builds of it cannot be merged: it is built again on the head it lands on, which takes about a
minute. `web/wasm/land.py` does the landing, and what it does follows from the head dev has by then:

- The head already has a current preview (someone built it by hand): nothing to land.
- The built preview fits the head, because the head is still the one the job started from or the firmware sources did
  not change since: the editor is built on that head, and both go to dev as one commit.
- The firmware sources changed while the job built: the run is out of date. It ends without a commit and without
  failing, because the push that changed them started a run of its own.
- dev moved again between taking the head and the push, so the push is refused: the same again on the new head, a
  few times (`ATTEMPTS` in `land.py`), and then the run fails.

A run that builds is never cancelled, or none would finish on a day with a push every few minutes. One run per branch
runs at a time, the run of the newest push waits behind it, and a push that arrives while one waits takes its place
(GitHub's `concurrency` without `cancel-in-progress`). So a run that failed says something is broken: the preview does
not build, one of its tests fails, or the editor does not build on the head of dev. A run that passed without a commit
was overtaken, and the run after it has the work. The preview lands once the firmware sources stand still for the
length of one build, whatever else is pushed in that time. The preview's tests are one list, `web/wasm/test.sh`, which
the job and `tools/check.sh` both run, and `tests/test_preview_land.py` walks the landing between two repositories on
one machine, with a branch that moves during the build.

docs/TESTING.md describes the levels of testing, up to the whole chain through a real Home Assistant. Compile sequentially: profiles with the same `DEVICE_NAME` share one build folder,
and a parallel build can make an upload pick the wrong `firmware.bin` (the check builds are called `check-<board>` and
build under `.esphome/check`, apart from the profiles of real screens). Check that no secrets are in Git.

**Flash budget of the CYD and every 4 MB board** (app 0.2.78). The CYD has 4 MB of flash and two update slots of
2,031,616 bytes since it builds with the wide partition table (app 0.4.56, docs/FLASH_LAYOUT.md); with ESPHome's
own table they were 1,835,008 bytes. A screen that still has that table gets the wide one after an update, and a
firmware that no longer fits its old slot reaches it over a bridge, so the budget goes by the wide slot. The
Guition's 16 MB leave it far from any limit. The same budget holds for every board with 4 MB
of flash (`flash_mb` in tools/profiles.py: the CYD, its ILI9342 variant `cyd9342` and the Hosyond 4.0-inch
`hosyond40`), and `tools/check.sh --firmware` applies it to each one it builds. A change that reaches every board
builds the sample, which has the CYD only: the other two share its chip, code and look and sit within a few KB of
it, so the nightly build of every board gates them, and when the CYD is over 90 % the check warns until they are
built too (`tools/check.sh --firmware --board cyd9342 --board hosyond40`). Measure the CYD on the build users get: the YAML
`core.installation_yaml()` writes has the Wi-Fi fallback access point (`wifi: ap:`) and `captive_portal:` only on a
board with more than 4 MB of flash (`hotspot` in boards.json, app 0.4.5+). On the CYD they cost 97 KB (1,720,768
against 1,623,552 bytes with ESPHome 2026.9), so a screen of a 4 MB board is written without them, and the manager
takes them out of an older screen's YAML before it builds (`Firmware.drop_hotspot`). The checkout profiles follow
the same flag (tools/generate_entries.py), and `tools/check.sh --firmware` refuses one that doesn't, so it measures
that shape; it reads the slot from the build's `partitions.csv` (`app0`, `ota_0`) and the image from
`firmware.ota.bin`, and `--baseline <bytes>` prints the delta against the last release. A check build without the shape users get reads
low: at 0.2.72 one without the hotspot read 1,453,647 bytes (79.2 %) where the user-shaped build was 1,538,032
bytes (83.8 %). Build with the add-on's pinned ESPHome (`screen_manager/Dockerfile`)
and, when the ESPHome Device Builder ships a newer ESPHome, with that one too (`ESPHOME=<its esphome command>`),
because users build their updates there.

| Image of a 4 MB board, share of its 2,031,616-byte slot | Rule |
|---|---|
| up to 90 % | normal |
| 90-93 % | tight: every release states its flash delta; a delta over 8 KB needs a matching saving or the maintainer's explicit OK |
| 93-97 % | only fixes ship |
| over 97 % | never: that keeps about 60 KB for ESPHome upgrades and users' own overrides |

**The Xtensa literal range** (app 0.3.8). On the ESP32 and the ESP32-S3 an `l32r` instruction loads a constant
from at most 256 KB back, and ESP-IDF puts a function's literals in front of the code that follows them. Every
header of the component compiles into `main.cpp`, so growing code there can push a function out of reach. The build
then fails at the link step with `dangerous relocation: l32r: literal target out of range`, often on an S3 board
while the CYD still links. The fix is its own compilation unit for a large part (the protocol parser has lived in
`components/smart_display/page_receiver.cpp` since 0.3.8, the picture loader's bodies in `picture_loader.cpp` since
2026-11-24), not a global compiler flag. `tools/literal_margin.py BUILD.map` prints the margin: for each function, the
distance from its own `.literal.<name>` to the end of its own `.text.<name>`, against the 256 KB reach, the tightest
first. `tools/check.sh --firmware` runs it on every build and fails under `LITERAL_FLOOR` (8 KB). It reads the map from
ESP-IDF's build folder, or from PlatformIO's (`.pioenvs/<name>/firmware.map`) where an older ESPHome builds there. 0.3.8 left about
14 KB on the S3 boards and 66 KB on the CYD; on 2026-11-24 the S3 boards failed at -16 KB (picture_loader::Loader::end,
an inline function laid out far from its literals) and stood at 24 KB on the Guition and 50 KB on the CYD once the loader
left main.cpp. The ESP32-P4 is RISC-V and has no such limit.

Before a release, test app start, saving, restarting and updating with existing layouts, reconnecting to Home
Assistant and an ESP restart (the upgrade test walks them), and a new card on real hardware. A good build doesn't
replace physical touch acceptance.

## ESPHome versions

Screens build their firmware from the packages of their app's release (or main, before app 0.4.85), with whatever
ESPHome builds them: this add-on's (`screen_manager/Dockerfile`), an add-on not updated yet, or the owner's ESPHome Device Builder. So a release
uses nothing the packages' `min_version` (in `packages/core.yaml`) lacks, and CI's firmware job builds with both the
add-on's ESPHome and `min_version` to catch a form that is too new. On `min_version` a change that reaches every board
builds one board (`MIN_VERSION_SAMPLE` in `tools/profiles.py`), plus a board for each changed file that one doesn't
build: the shared code is the same on every board. Raise `min_version` only in a release of its own.
One move waits for that release: `ota:` with `encryption:` and the api key in `core.installation_yaml()` in place of
the OTA password. A board that needs a newer ESPHome states its own
`min_version` in its board file; `tools/check.sh` then skips it on an older ESPHome instead of failing.

**The app stays on ESPHome 2026.11** (since 2026-11-28), for a year at least. The `FROM` of `screen_manager/Dockerfile`
moves only when the maintainer asks for a step to another ESPHome, a patch release of 2026.11 included: never as part
of other work, and no update bot moves it. A step reaches the whole product at once (the preview and the icon boxes
below, and every build server, which has to install the new version beside its own: docs/BUILDS.md, "When it builds
here instead"), so a fix that a newer ESPHome has is made here, or written down in docs/open-issues/. Staying does not
hold back the ESPHome users build with: an ESPHome Device Builder moves every month, and a package cannot refuse a
newer one. So a release keeps building with the Device Builder's newer ESPHome too ("The checks of a release"), and a
troubleshooting report is read with the ESPHome its screen was compiled with, which the report states
(docs/REPORTS.md).

When a step is asked for, moving the app's ESPHome (the `FROM` of `screen_manager/Dockerfile`) means running
`sh web/wasm/build.sh` with it in the same change: the preview's generator reads the code that ESPHome generates and
builds with the LVGL it pins
(web/wasm/README.md, "Building"). And `tools/generate_icons.py`, which writes the box that ESPHome builds around every
icon for the editor (docs/ICONS.md, "An icon in its circle") and refuses another ESPHome than the app's.

## Compile caches made ahead

A build in the app compiles some 1,500 files for a board, and all but a few are the same for every screen of that
board: `main.cpp` holds the screen's own name, keys, Wi-Fi and language. `.github/workflows/build-cache.yml` builds
every board each night and on every push that changes `screen_manager/config.yaml` (every release), in the app's own
image (the `FROM` of `screen_manager/Dockerfile`) with the app's own paths, through the app's own `Firmware` class
(`tools/build_cache.py`). Each board's ccache becomes `ccache-<board>-esphome-<version>.tar.gz` on the pre-release
`build-cache`; a board that fails keeps its previous one.

Before a build the app (`screen_manager/app/build_cache.py`) fetches its board's cache when the release has a newer
one than it unpacked last, unpacks it into `/data/idf/ccache` and builds as before. Two ccache options in
`Firmware.build_env` let that cache answer here: `-fmacro-prefix-map`, `-fdebug-prefix-map` and `-DLV_CONF_PATH` stay
out of the hash (they carry the screen's build folder and only map paths), and the compiler is known by its
`--version` instead of its file date. Without them a cache made elsewhere answers none of the compiles.

- It only ever adds speed. No cache for the board or this ESPHome, no network, a download past five minutes
  (`build_cache.TIME_LIMIT`) or a broken file: the build runs as before. ccache answers a compile only for its exact
  inputs, so a stale cache costs time and never changes the firmware.
- `ESP_SCREENS_BUILD_CACHE` points the app at another release list (a local test) or turns the fetch off (`off`,
  which the tests and `tools/build_cache.py` set).
- The ESPHome Device Builder builds in its own container with its own cache, so its builds don't get this.
- To test locally with Docker: `docker build -t esp-screens:test screen_manager`, then
  `docker run --rm -v "$PWD":/repo:ro -v /tmp/out:/out esp-screens:test python3 /repo/tools/build_cache.py cyd /out`
  makes the cache GitHub would. Serve it next to a JSON file shaped like GitHub's release (`assets` with `name`,
  `updated_at`, `size` and `browser_download_url`) and build in a second container with an empty `/data` and
  `ESP_SCREENS_BUILD_CACHE` set to that file's URL.

## Small rules

- Images in `screen_manager/README.md` (the App store description) use absolute
  `https://raw.githubusercontent.com/...` URLs: the App store does not resolve relative paths.
- A change to README.md, README_EXTENDED.md or `docs/` alone may go to main without a version bump: Home Assistant
  installs nothing new for it, and `tools/affected_boards.py` reports no firmware change. Merge main into dev after it.
  A change that only touches `tools/` or `tests/`, which nobody installs, goes to dev like any other work.

## Local development

Editor experiments are controlled separately from the development HTTP server. Set
`SCREEN_EDITOR_ENV=development` on the add-on process and restart it to expose
experimental editor features. Omit the variable for the normal editor. No feature
is experimental at the moment; taller tiles became standard in 0.3.1. The server advertises named flags in
`inventory.editor_features`; future editor experiments can add flags there.
This variable does not change authentication, networking, storage or firmware.
Do not set it in the distributed Dockerfile. `SCREEN_DEV` continues to control
the local development server independently.

Copy only `screen_manager/` to the shared `addons/esp_screen_manager/`.
Reload the App store, install the local version, and rebuild after code changes.
A local test version has a different add-on identity than the GitHub version; the
data doesn't move over automatically. For the final installation, test the
GitHub version and turn off the local version to avoid two writers.

For backend tests on a development machine:

```sh
python3 -m venv .venv-portal
.venv-portal/bin/pip install aiohttp PyYAML Pillow fonttools jinja2
.venv-portal/bin/python -m unittest discover -s tests
```

For the editor (`web/`, Vue 3 + Vite + TypeScript): `cd web && npm ci`, then `npm run dev` serves
http://localhost:5173 with hot reload and proxies `/api` to a server on 127.0.0.1:8099 (SCREEN_DEV or a demo
home). `npm test` runs the Vitest suite in `web/tests` (grid and top bar rules, the store, the components in jsdom),
`npm run check` type-checks the page and its tests (`tsconfig.tests.json`), `npm run build` does the same and writes
the page into `screen_manager/app/static` (clearing `assets/` first). Vite names every file after a hash of its content, which is what keeps a browser
from combining an old script with a new page; `server.py` serves `index.html` as built and `/assets/`.
Everything the page asks for is a relative URL (`api/...`, `./assets/...`), so it works under Home
Assistant's ingress path as well as on a bare localhost. The Python tests read the source through
`tests/editor_sources.py`.

A temporary development server supports `SCREEN_DEV=1`, `HA_API` (ending in
`/api`), `HA_TOKEN_FILE`, and `SCREEN_DATA`. It only binds on localhost. Never put a
token in source code, URLs, or Git. Production uses Supervisor and only accepts
the Ingress proxy address; there is no additional public port.

