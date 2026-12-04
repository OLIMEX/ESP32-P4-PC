"""Firmware updates for paired screens: on demand, all at once, or nightly. Each is a build in the app's one build line
(build_queue, docs/BUILDS.md), so one screen at a time and never refused because something else builds."""
import asyncio
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import re
import time
from types import SimpleNamespace
import atomic
import changelog
import ha_notice
from build_failures import PASSING, failure_kind
from build_queue import Round
from core import FIRMWARE_VERSION, SHAPES, board_of, channel, firmware_target, parse_firmware
from i18n import Text, english, screen_t, shown, t

LOG = logging.getLogger('screen_manager')
# The hour the nightly round may start, chosen in the Updates card (wish 113: screens beside a bed restart at full
# brightness): 3 at night unless chosen; the round may start within three hours from it.
DEFAULT_HOUR = 3
WINDOW_HOURS = 3
# What a screen with 4 MB of flash says about its partition table in its "Screen flash" sensor (components/flash_layout)
# that this app acts on: it has the wide one, it is ready to take it, or it is ready after one more update (it runs
# from its second slot, and ESPHome replaces the table of a screen in its first). Any other word, and no word at all,
# is a screen that keeps the table it has. docs/FLASH_LAYOUT.md.
SLOT_WORDS = ('wide', 'widen', 'widen_next')

# Strict X.Y.Z, the one rule the feature gates follow too: an update goes by what the screen's sensor reports now.
parse_version = parse_firmware

def result_text(result):
    """A kept result's message: a Text from its key where it has one (app 0.2.90+), else the English it was kept in."""
    key, params = result.get('key'), result.get('params')
    if isinstance(key, str) and key:
        return Text(str(result.get('message', '')), key, params if isinstance(params, dict) else {})
    return result.get('message', '')

def shown_result(result):
    """A kept result as the editor shows it, its message in the editor's language."""
    if not isinstance(result, dict) or not isinstance(result.get('key'), str):
        return result
    return {**result, 'message': shown(result_text(result))}

class Updater:
    verify_timeout = 240
    settle_seconds = 60
    poll_seconds = 5
    # The partition table of a board with 4 MB of flash (app 0.4.56). How long a screen gets to say its word after a
    # restart: its features sensor speaks every minute. And for a screen on its bridge, which Home Assistant cannot
    # see: how often the steps are tried, how long a restart gets, and how long until a round that did not finish is
    # tried again. A firmware is on trial for a minute after an update (ESPHome's rollback): the screen says "widen"
    # only once it is confirmed, and the bridge gets that minute too (bridge_trial).
    word_timeout = 240
    bridge_attempts = 6
    bridge_pause = 20
    bridge_trial = 75
    bridge_retry = 300

    def __init__(self, manager, path):
        self.manager, self.path = manager, Path(path)
        self.auto, self.hosts, self.results, self.last_round = False, {}, {}, None
        self.hour = DEFAULT_HOUR
        # Screens this app left on their bridge (app 0.4.56): {inbox: {'profile', 'host', 'since'}}, finished by the
        # next round however it ended, also after a restart of the app.
        self.bridging, self.bridge_tried = {}, 0.0
        # What's new since a screen's firmware, for the Update badge (app 0.2.73).
        self.changelog = changelog.load()
        # A file of another app's version stays as it is and is never written (atomic.read_json): the app starts with
        # the defaults, and a save says so in the log instead of writing an older file over a newer one.
        raw = atomic.read_json(self.path, 1)
        if raw is not None:
            self.auto = raw.get('auto') is True
            hour = raw.get('hour')
            self.hour = hour if isinstance(hour, int) and not isinstance(hour, bool) and 0 <= hour <= 23 else DEFAULT_HOUR
            self.hosts = {k: v for k, v in raw.get('hosts', {}).items() if isinstance(v, str)}
            self.results = {k: v for k, v in raw.get('results', {}).items() if isinstance(v, dict)}
            self.last_round = raw.get('last_round') if isinstance(raw.get('last_round'), str) else None
            self.bridging = {k: v for k, v in raw.get('bridging', {}).items()
                             if isinstance(v, dict) and isinstance(v.get('profile'), str) and isinstance(v.get('host'), str)}

    def save(self):
        # 'bridging' only while a screen is on its bridge, so the file reads as before for an older app.
        atomic.write_json(self.path, {'version': 1, 'auto': self.auto, 'hosts': self.hosts, 'results': self.results,
                                      'last_round': self.last_round,
                                      # The hour only once it was chosen, so the file reads as before for an older app.
                                      **({'hour': self.hour} if self.hour != DEFAULT_HOUR else {}),
                                      **({'bridging': self.bridging} if self.bridging else {})})

    @property
    def line(self):
        return self.manager.build_queue

    def build_of(self, inbox):
        """The update of this screen that runs or waits in the build line, or None."""
        inbox = self.current_id(inbox)
        return next(iter(self.line.on_the_way(screen=inbox, by='update')), None)

    @property
    def current(self):
        """The screen whose update runs now, or None."""
        running = self.line.running
        return running.screen if running and running.by == 'update' else None

    @property
    def queue(self):
        """The screens whose update waits its turn, in order."""
        return [build.screen for build in self.line.line if build.by == 'update']

    def busy(self):
        """Whether an update runs or waits: the nightly round waits for it."""
        return bool(self.line.on_the_way(by='update'))

    def screen(self, inbox):
        return self.manager.screen(inbox)

    def current_id(self, inbox):
        """The id a screen reports under now; firmware 0.2.34 gave the inbox entity a new id."""
        return getattr(self.manager, 'aliases', {}).get(inbox, inbox)

    def renamed(self, old, new):
        """A screen's inbox entity got a new id: its address, last result and place in a running round follow."""
        changed = False
        for store in (self.hosts, self.results, self.bridging):
            if old in store:
                if new not in store:
                    store[new] = store[old]
                del store[old]
                changed = True
        if changed:
            self.save()
        self.line.renamed(old, new)
        return changed

    def forget(self, inbox):
        """A screen that was removed on purpose (app 0.2.112): its address and its last result go with it."""
        changed = False
        for store in (self.hosts, self.results, self.bridging):
            if store.pop(inbox, None) is not None:
                changed = True
        if changed:
            self.save()
        self.line.drop_screen(inbox)
        return changed

    def resolve(self, screen, profiles=None):
        """Profile file and OTA address for a screen; None when the add-on cannot tell."""
        if profiles is None:
            profiles = self.manager.firmware.profile_names()
        profile = next((f for f, p in profiles.items() if screen.get('node') and p['node'] == screen['node']), None)
        if profile is None and screen.get('device'):
            # Screens on firmware before 0.2.17 do not report their node name yet.
            matches = [f for f, p in profiles.items() if p['friendly'] == screen['device']]
            profile = matches[0] if len(matches) == 1 else None
        return profile, screen.get('ip') or self.hosts.get(screen['id'])

    def language_due(self, screen):
        """True when a screen speaks another language than Settings -> Language & region says (app 0.2.90): its
        "Screen language" sensor, or English for firmware from before that sensor. A sensor without a state yet (the
        screen restarts) says nothing."""
        region = getattr(self.manager, 'region', None)
        if not region or (screen.get('language_sensor') and not screen.get('language')):
            return False
        return (screen.get('language') or 'en') != region.language()

    def speaks_region(self, screen):
        """Whether the screen says it speaks the language of Settings -> Language & region: what an update waits for."""
        region = getattr(self.manager, 'region', None)
        if not region:
            return True
        return (screen.get('language') if screen.get('language_sensor') else 'en') == region.language()

    def target_for(self, screen, profiles=None):
        """The firmware this screen is offered (app 0.3.21): its board's (core.firmware_target), so a fix for one board is
        no update for the others. The board is the one its profile builds, because that is what an update flashes;
        without a profile here, the board the screen reports."""
        if profiles is None:
            profiles = self.manager.firmware.profile_names()
        profile, _ = self.resolve(screen, profiles)
        package = (profiles.get(profile) or {}).get('package') if profile else None
        board = (SHAPES.get(package) or {}).get('board') if isinstance(package, str) else None
        return firmware_target(board or board_of(screen))

    def state_for(self, screen, profiles=None):
        if profiles is None:
            profiles = self.manager.firmware.profile_names()
        version = parse_version(screen.get('firmware'))
        language = self.language_due(screen)
        profile, host = self.resolve(screen, profiles)
        target = self.target_for(screen, profiles)
        build = self.build_of(screen['id'])
        state = build.state if build else 'idle'
        result = self.results.get(screen['id'])
        # A failed round is over once the screen runs what it went for (installed another way, or a later round): it
        # runs well, so the failure is no longer news. Not while the language it went for is still due.
        if (result and result.get('state') == 'failed' and screen.get('online') and version and not language
                and parse_version(result.get('version')) and version >= parse_version(result.get('version'))):
            result = None
        return {'available': bool(version and version < parse_version(target)) or (bool(version) and language),
                'language': bool(version) and language, 'target': target,
                'profile': profile, 'host': host, 'state': state, 'phase': build.phase if state == 'running' else None,
                'result': shown_result(result)}

    def summary(self, screens=None, profiles=None):
        # The changelog goes with the full inventory only (app 0.2.78): this summary is in every live update of the page.
        # `target` is the shared version; what one screen is offered is its own `update.target` (app 0.3.21). `channel`
        # is the branch the screens build from, when the app was added from this repository (docs/RELEASING.md).
        return {'auto': self.auto, 'hour': self.hour, 'window': WINDOW_HOURS, 'target': FIRMWARE_VERSION, 'busy': self.current,
                'pending': len(self.pending(screens, profiles)), 'last_round': self.last_round, 'channel': channel(),
                # How many screens Reinstall all from dev would build again; only on the dev channel.
                **({'reinstallable': len(self.reinstallable(screens, profiles))} if channel() == 'dev' else {})}

    def pending(self, screens=None, profiles=None):
        # Callers that already hold the inventory and profile list pass them in; the inventory
        # handler otherwise re-reads every ESPHome profile several times per request.
        if screens is None:
            screens = self.manager.screens()
        if profiles is None:
            profiles = self.manager.firmware.profile_names()
        # A screen whose update is on its way already is no longer one to start.
        return [s['id'] for s in screens
                if s['online'] and self.state_for(s, profiles)['available'] and all(self.resolve(s, profiles))
                and not self.build_of(s['id'])]

    def set_auto(self, enabled):
        self.set_choices(auto=enabled)

    def set_hour(self, hour):
        """The hour the nightly round may start (0 to 23), in Home Assistant's time."""
        self.set_choices(hour=hour)

    def set_choices(self, **choices):
        """The nightly round's choices, checked all before any is kept: `auto` (on or off) and `hour` (0 to 23)."""
        if 'auto' in choices and not isinstance(choices['auto'], bool):
            raise ValueError(t('addon.errors.updates.automatic'))
        hour = choices.get('hour', self.hour)
        if not isinstance(hour, int) or isinstance(hour, bool) or not 0 <= hour <= 23:
            raise ValueError(t('addon.errors.updates.hour'))
        self.auto, self.hour = choices.get('auto', self.auto), hour
        self.save()

    def start(self, inbox, host=None, reinstall=False):
        """Update one screen. `reinstall` builds and installs it again although it runs this firmware already: on the
        dev channel only, where the firmware number stays the same from one commit to the next (docs/RELEASING.md,
        "Testing dev"), so the newest dev is never an update by its number."""
        if reinstall and channel() != 'dev':
            raise ValueError(t('addon.errors.updates.reinstall_dev'))
        screen = self.screen(inbox)
        inbox = self.current_id(inbox)
        if not screen:
            raise ValueError(t('addon.errors.updates.unknown_screen'))
        # Asked again while it runs or waits (a second click, another tab, a round that has it): it stays the one update it
        # is, and one asked for by itself no longer counts in a round, so another screen's failure leaves it in the line.
        build = self.build_of(inbox)
        if build:
            if build.state == 'queued':
                build.round = None
            return self.state_for(screen)
        if not screen['online']:
            raise ValueError(t('addon.errors.updates.offline'))
        if not reinstall and not self.state_for(screen)['available']:
            raise ValueError(t('addon.errors.updates.latest'))
        if host is not None:
            if not isinstance(host, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}', host.strip()):
                raise ValueError(t('addon.errors.updates.enter_ip'))
            self.hosts[inbox] = host.strip()
            self.save()
        profile, host = self.resolve(screen)
        if not profile:
            raise ValueError(t('addon.errors.updates.no_profile'))
        if not host:
            raise ValueError(t('addon.errors.updates.ip_unknown'))
        self.manager.preflight_update(inbox)
        self.launch([inbox])
        return self.state_for(screen)

    def reinstallable(self, screens=None, profiles=None):
        """The screens Reinstall all from dev builds again (dev channel only): every one that is online, that this app
        has a profile and an address for, and that has no update on its way yet."""
        if channel() != 'dev':
            return []
        if screens is None:
            screens = self.manager.screens()
        if profiles is None:
            profiles = self.manager.firmware.profile_names()
        return [s['id'] for s in screens if s['online'] and all(self.resolve(s, profiles)) and not self.build_of(s['id'])]

    def start_all(self, reinstall=False):
        """Every screen with an update that is not on its way yet, as one round after whatever builds or waits.
        `reinstall` (dev channel only, docs/RELEASING.md "Testing dev"): every screen again, with the newest dev, since
        a new dev keeps the number and is never an update by itself."""
        if reinstall and channel() != 'dev':
            raise ValueError(t('addon.errors.updates.reinstall_dev'))
        pending = self.reinstallable() if reinstall else self.pending()
        if not pending:
            if reinstall:
                raise ValueError(t('addon.errors.updates.nothing_to_reinstall'))
            # Nothing left to start: every screen with an update has it on its way already, or none has one.
            raise ValueError(t('addon.errors.updates.all_on_the_way' if self.busy() else 'addon.errors.updates.all_updated'))
        for inbox in pending:
            self.manager.preflight_update(inbox)
        self.launch(pending)
        return pending

    def launch(self, inboxes, automatic=False):
        """The updates of these screens as one round in the build line: one that fails ends the rest of the round."""
        round = Round(automatic)
        for inbox in inboxes:
            inbox = self.current_id(inbox)
            note = self.bridging.get(inbox)
            screen = self.screen(inbox)
            file = note['profile'] if note else (self.resolve(screen)[0] if screen else None)
            self.line.add('update', file, self.run_build, screen=inbox, round=round)
        return round

    def record(self, inbox, state, message, version=None):
        """A screen's last result. `message` keeps its key and params (a Text) next to the English, so the editor shows it
        in its own language and an app from before 0.2.90 still reads the English. `version` is the firmware the round
        went for, the screen's own target unless given."""
        if version is None:
            screen = self.screen(inbox)
            version = self.target_for(screen) if screen else FIRMWARE_VERSION
        result = {'time': time.time(), 'state': state, 'message': str(message), 'version': version}
        if isinstance(message, Text) and message.key:
            result.update(message=message.into('en'), key=message.key, params=message.params)
        self.results[self.current_id(inbox)] = result
        self.save()

    async def run_round(self, inboxes, automatic=False):
        """The updates of these screens as one round, waited for until each has ended or was left out."""
        await self.launch(inboxes, automatic).wait()

    async def run_build(self, build):
        """An update's turn in the build line: the screen's update, then what it means for its round. A failure ends the
        round (the build line leaves its waiting updates out) so a bad build never reaches the next screen. A failure that
        says nothing about the firmware (a download that did not come, a screen that was away for its upload) puts the
        screen back at the end of the line once (`retry`), and the round goes on (docs/BUILDS.md, "Building ahead")."""
        inbox = build.screen = self.current_id(build.screen)
        outcome = await self.update_one(inbox, build)
        why = self.passing(build) if outcome == 'failed' and build.attempt == 1 else None
        # A screen that was away goes once more only with other screens of its round between: alone it would build again
        # while it is still away.
        if why == 'offline' and (build.round is None or len(build.round.builds) < 2):
            why = None
        if why:
            # The same build once more: what it brought for the screen's plugins and whoever waits for its end go along.
            again = self.line.add('update', build.file, self.run_build, screen=inbox, round=build.round, join=False,
                                  plugins={**build.plugins, 'fresh': build.fresh})
            again.attempt = build.attempt + 1
            again.ends += [end for end in build.ends if end not in again.ends]
            LOG.info('Update of %s goes once more, at the end of the line (%s)', inbox, why)
            return 'retry'
        if outcome == 'failed' and build.round and build.round.automatic:
            # For whoever reads Home Assistant: in the screens' language, Home Assistant's own unless another was chosen
            # (app 0.2.90).
            await self.notify(screen_t('addon.notify.update_stopped', name=self.name(inbox),
                                       reason=result_text(self.results[self.current_id(inbox)])))
        return outcome

    def passing(self, build):
        """Why a failed update says nothing about its firmware, or None: 'network' (a download it needs did not come) or
        'offline' (built, but the screen was away for its upload). Such a screen goes once more; any other failure ends
        its round."""
        if build.verified is False or not build.stepped:
            return None   # its screen came back without the firmware, or it never built: that says something
        # Its steps' lines are its own (BuildQueue.step); the memory of its last job is the slot's while it holds it.
        memory = (getattr(self.manager.firmware, 'job', None) or {}).get('memory') if self.line.running is build else build.memory
        kind = failure_kind(build.logs, memory)
        return kind if kind in PASSING else None

    async def build_and_install(self, inbox, profile, host, build):
        """The screen's firmware built and installed. In a round the build is made ahead: the slot goes to the next build
        while this one waits for every screen before it in the round to have passed its check, and its upload takes the
        slot back. True when it went on, False when it did not, None when the round stopped before its turn (a screen
        before it failed)."""
        # A screen alone (its own Update) builds and installs in one go: there is no next screen to build ahead for.
        if build.round is None or len(build.round.builds) < 2:
            return await self.job(profile, 'install', host)
        build.phase = 'install'
        if not await self.job(profile, 'build'):
            return False
        if not await self.turn(build):
            return None
        return await self.job(profile, 'upload', host)

    async def turn(self, build):
        """A build made ahead in a round waits, beside the line, until every screen before it in the round has ended:
        it touches its screen only once those passed their check. False when one of them failed (the round stopped)."""
        before = self.ahead_of(build) if build.round is not None else []
        if any(not other.done.is_set() for other in before):
            # Built: the slot goes to the next build while this one waits for its turn to install.
            build.phase = 'ready'
            self.line.handoff(build)
            for other in before:
                await other.done.wait()
        if any(other.state == 'failed' for other in before):
            return False
        build.phase = 'install'
        return True

    @staticmethod
    def ahead_of(build):
        """The builds of the build's round before it: it installs only once they have ended."""
        builds = list(build.round.builds)
        return builds[:builds.index(build)] if build in builds else []

    def name(self, inbox):
        screen = self.screen(inbox)
        return screen['name'] if screen else inbox

    async def update_one(self, inbox, build=None):
        """Update one screen in the build that runs (`build`, whose phase the page shows)."""
        # Called without a build (a test, a bridge round to finish): one that is in no round and whose phase nobody reads.
        build = build or SimpleNamespace(phase=None, round=None, verified=None)
        screen = self.screen(inbox)
        # A screen this app left on its bridge is away for Home Assistant, and still this app's to finish.
        note = self.bridging.get(self.current_id(inbox))
        if note and screen and screen['online'] and parse_version(screen.get('firmware')):
            # It runs a screen's firmware again (installed by hand, or the last step did land): nothing to finish.
            await self.close_bridge(inbox, note['profile'])
            note = None
        if not note and (not screen or not screen['online']):
            self.record(inbox, 'skipped', english('addon.updates.offline'))
            return 'skipped'
        profile, host = (note['profile'], note['host']) if note else self.resolve(screen)
        if not profile or not host:
            self.record(inbox, 'skipped', english('addon.updates.unknown_target'))
            return 'skipped'
        # Worked out before the build: the screen goes offline while it flashes, and this is what the build makes.
        target = self.target_for(screen) if screen else FIRMWARE_VERSION
        firmware = self.manager.firmware
        wide = self.takes_wide_table(profile)
        build.phase = 'install'
        try:
            # Recheck when a queued/nightly screen reaches the front of the
            # queue; its saved configuration can change while another builds.
            self.manager.preflight_update(inbox)
            if wide:
                installed = await self.install_wide(inbox, profile, host, build)
                if installed is None:
                    self.record(inbox, 'skipped', english('addon.updates.round_stopped'))
                    return 'skipped'
            else:
                # A plugin suggested for the screen's board that its owner said yes to (plugin_defaults.py) comes with
                # this build. The update never fails on it: a build that stops goes once more without it.
                plugins = getattr(self.manager, 'plugins', None)
                joined = await plugins.join_accepted(inbox) if plugins and not note else []
                try:
                    installed = await self.build_and_install(inbox, profile, host, build)
                except ValueError:
                    if joined:
                        plugins.settle_joined(inbox, joined, False, 'interrupted')
                    raise
                except asyncio.CancelledError:
                    # Cancelled by a person (BuildQueue.cancel, GitHub #499): what came along stays out, or the next
                    # look at the plugins (Plugins.settle) would start the build again by itself. A restart of the app
                    # leaves it to that look.
                    if joined and getattr(build, 'cancelled', False):
                        plugins.settle_joined(inbox, joined, False, 'cancelled')
                    raise
                if installed is None:
                    if joined:
                        plugins.settle_joined(inbox, joined, False, 'interrupted')
                    self.record(inbox, 'skipped', english('addon.updates.round_stopped'))
                    return 'skipped'
                if joined and not installed:
                    plugins.settle_joined(inbox, joined, False, logs=list(getattr(firmware, 'logs', None) or []))
                    installed = await self.build_and_install(inbox, profile, host, build)
                    if installed is None:
                        self.record(inbox, 'skipped', english('addon.updates.round_stopped'))
                        return 'skipped'
                elif joined:
                    plugins.settle_joined(inbox, joined, True)
        except ValueError as error:
            # The sentence firmware.start refused with, kept with its key.
            self.record(inbox, 'failed', error.args[0] if len(error.args) == 1 else str(error))
            return 'failed'
        if not installed:
            # A build the machine had no memory for says so (build_memory, app 0.4.65), the rest points at the log.
            memory = (firmware.job or {}).get('memory') or {}
            if memory.get('reason') == 'out':
                free = f'{memory["free_mb"] / 1024:.1f} GB' if memory.get('free_mb') is not None else '?'
                self.record(inbox, 'failed', english('addon.updates.build_memory', free=free,
                                                     need=f'{memory.get("need_mb", 0) / 1024:.1f} GB'))
            elif memory.get('reason') == 'limit':
                self.record(inbox, 'failed', english('addon.updates.build_memory_limit'))
            elif culprit := self.manager.plugins.blame(inbox, list(getattr(firmware, 'logs', None) or [])):
                # The core built, a plugin of this screen did not: say which, and that its update is the way out.
                key = 'plugin_update_needed' if culprit['update'] else 'plugin_failed'
                self.record(inbox, 'failed', english(f'addon.updates.{key}', name=culprit['name'],
                                                     version=culprit['update'] or culprit['version'] or ''))
            else:
                self.record(inbox, 'failed', english('addon.updates.build_failed'))
            return 'failed'
        build.phase = 'verify'
        # The screen restarts and is checked: that is waiting, not building, so the slot goes to the next build.
        self.line.handoff(build)
        if not await self.wait_for_target(inbox, target):
            build.verified = False
            self.record(inbox, 'failed', english('addon.updates.no_report', version=target), target)
            return 'failed'
        if wide:
            try:
                back = await self.widen(inbox, profile, host)
            except ValueError as error:
                LOG.warning('%s keeps the partition table it has (%s)', profile, error)
                back = True
            if not back:
                self.record(inbox, 'failed', english('addon.updates.dropped_off'), target)
                return 'failed'
        build.phase = 'settle'
        await asyncio.sleep(self.settle_seconds)
        current = self.screen(inbox)
        if not current or not current['online']:
            build.verified = False
            self.record(inbox, 'failed', english('addon.updates.dropped_off'), target)
            return 'failed'
        if self.current_id(inbox) in self.bridging:
            await self.close_bridge(inbox, profile)
        build.verified = True
        self.record(inbox, 'success', english('addon.updates.updated', version=target), target)
        return 'success'

    # ---- the partition table of a board with 4 MB of flash (app 0.4.56, docs/FLASH_LAYOUT.md)
    async def job(self, profile, action, host=''):
        """One ESPHome job for a profile in the update's own turn of the build line, waited for. True when it succeeded;
        a refusal (ValueError) is the caller's."""
        return await self.line.step({'file': profile, 'action': action, **({'target': host} if host else {})})

    def takes_wide_table(self, profile):
        """Whether this profile's board builds for the wide partition table (boards.json `wide_slots`)."""
        check = getattr(self.manager.firmware, 'wide_slots', None)
        return bool(check and check(profile))

    def slot_word(self, inbox):
        """What the screen says about its partition table now, when it is one of SLOT_WORDS, else None: firmware from
        before the sensor, a table of its owner's own, a firmware ESPHome has not confirmed yet, or a screen that is
        restarting."""
        word = (self.screen(inbox) or {}).get('flash')
        return word if word in SLOT_WORDS else None

    async def wait_for_word(self, inbox, wanted=SLOT_WORDS):
        """The screen's word about its table once it is one of `wanted`, or None when word_timeout passes without."""
        wanted = (wanted,) if isinstance(wanted, str) else wanted
        deadline = time.monotonic() + self.word_timeout
        while True:
            screen = self.screen(inbox)
            word = self.slot_word(inbox) if screen and screen['online'] else None
            if word in wanted:
                return word
            if time.monotonic() >= deadline:
                return None
            await asyncio.sleep(self.poll_seconds)

    async def send_table(self, inbox, profile, host):
        """The wide table to a screen that says "widen", from the build just made. True when the screen is back and
        says "wide"."""
        LOG.info('%s: sending the wide partition table', profile)
        if not await self.job(profile, 'widen', host):
            return False
        return await self.wait_for_word(inbox, 'wide') == 'wide'

    async def install_wide(self, inbox, profile, host, build=None):
        """Build and install the firmware of a board whose flash takes the wide table. True when it is on the screen.

        A screen that already says "widen" gets the table first, from the firmware it runs. A screen that still has
        ESPHome's table and no way to change it (firmware from before the component) cannot take a firmware larger than that
        table's slot: it goes over its bridge. Anything else installs as every screen does."""
        firmware = self.manager.firmware
        if not await self.job(profile, 'build'):
            return False
        # In a round: built ahead, it touches the screen only once the screens before it passed their check.
        if build is not None and not await self.turn(build):
            return None
        note = self.bridging.get(self.current_id(inbox))
        if note:
            return await self.over_bridge(inbox, profile, host, started=True)
        word = self.slot_word(inbox)
        if word == 'widen':
            if not await self.send_table(inbox, profile, host):
                return False
        elif word != 'wide' and (firmware.image_size(profile) or 0) > firmware.NARROW_SLOT:
            return await self.over_bridge(inbox, profile, host)
        return await self.job(profile, 'install', host)

    async def widen(self, inbox, profile, host):
        """After an update: the wide table for a screen that still has ESPHome's and says it is ready. False only when
        the screen was sent the table and did not come back; a screen that says nothing keeps what it has."""
        word = await self.wait_for_word(inbox)
        if word == 'widen_next':
            # It runs from its second slot: the same firmware once more puts it in its first.
            if not await self.job(profile, 'install', host):
                LOG.warning('%s: the second install before the partition table failed; it keeps its table for now', profile)
                return True
            word = await self.wait_for_word(inbox, 'widen')
        if word == 'widen':
            return await self.send_table(inbox, profile, host)
        return True

    async def over_bridge(self, inbox, profile, host, started=False):
        """The firmware of `profile`, already built and too large for the slot the screen has, by way of its bridge:
        the bridge, the wide table, the firmware. True when the firmware is on the screen.

        Home Assistant cannot see a screen on its bridge, so each step goes by what ESPHome's upload answers, and the
        screen itself refuses what it cannot take without writing anything: a firmware too large for its slot, a table
        before the bridge runs. On a slow flash chip it may also refuse the table while the bridge runs from its
        second slot; installing the bridge once more moves it to the first. After an install the bridge gets the
        minute ESPHome takes to confirm a new firmware, because a restart before that goes back to the one before.
        The note in `bridging` stays until update_one has seen the screen back in Home Assistant with its firmware
        and through its settle time: a restart in a new firmware's first minute puts the firmware from before back
        (ESPHome's rollback), and from before is the bridge here. So a round that stops anywhere is picked up again
        (`started`), from whatever step the screen is at."""
        firmware = self.manager.firmware
        inbox = self.current_id(inbox)
        bridge = firmware.bridge(profile)
        if not await self.job(bridge, 'build'):
            return False
        if not started:
            LOG.info('%s: its firmware no longer fits the partition table it has; going over its bridge', profile)
            self.bridging[inbox] = {'profile': profile, 'host': host, 'since': time.time()}
            self.save()
            if not await self.job(bridge, 'install', host):
                # Nothing on the screen changed: it still runs what it ran.
                await self.close_bridge(inbox, profile)
                return False
            await asyncio.sleep(self.bridge_trial)
        for attempt in range(self.bridge_attempts):
            # A round picked up again does not know how far the last one came: the firmware fits once the table is wide.
            if (started or attempt) and await self.job(profile, 'install', host):
                return True
            if await self.job(bridge, 'widen', host):
                await asyncio.sleep(self.bridge_pause)
                if await self.job(profile, 'install', host):
                    return True
            if await self.job(bridge, 'install', host):
                await asyncio.sleep(self.bridge_trial)
        return False

    async def close_bridge(self, inbox, profile):
        """The screen runs its own firmware again: its note and its bridge go."""
        if self.bridging.pop(self.current_id(inbox), None) is not None:
            self.save()
        try:
            await self.manager.firmware.drop_bridge(profile)
        except (OSError, ValueError) as error:
            LOG.warning('Could not remove the bridge of %s (%s)', profile, error)

    async def wait_for_target(self, inbox, target=None):
        """Whether the screen reports the firmware the round flashed (`target`, its own by default) and the region's
        language within verify_timeout."""
        wanted = parse_version(target or self.target_for(self.screen(inbox) or {'id': inbox}))
        deadline = time.monotonic() + self.verify_timeout
        while time.monotonic() < deadline:
            screen = self.screen(inbox)
            version = parse_version(screen.get('firmware')) if screen else None
            if screen and screen['online'] and version and version >= wanted and self.speaks_region(screen):
                return True
            await asyncio.sleep(self.poll_seconds)
        return False

    async def notify(self, message):
        await ha_notice.show(self.manager.ha, 'esp_screens_update', message)

    def firmware_waiting(self, screen):
        """The firmware a screen has waiting that this app can install (it has the screen's YAML), or None
        (update_notice.py)."""
        try:
            state = self.state_for(screen)
        except Exception:   # a screen half known (no profile list yet) has nothing to say
            return None
        return state.get('target') if state.get('available') and state.get('profile') else None

    def round_day(self, now):
        """The day a round at `now` counts for: the day its window began, so a window past midnight (from 23:00) is one
        round, not two."""
        return (now - timedelta(hours=(now.hour - self.hour) % 24)).date().isoformat()

    def due(self, now):
        return self.auto and (now.hour - self.hour) % 24 < WINDOW_HOURS and self.last_round != self.round_day(now)

    async def run(self):
        while True:
            await asyncio.sleep(60)
            try:
                self.look()
            except Exception as error:
                LOG.warning('Nightly update check skipped (%s)', type(error).__name__)

    def look(self, now=None):
        """The minute's look (run): a screen left on its bridge is finished first, and in the night the screens with an
        update get it, as one round. Nothing while an update runs or waits. On the dev channel the firmware number stays
        the same from one dev to the next, so the round leaves a screen on that number alone, every night: it updates
        after a release raised the number, or for the language, and builds from dev. The round that started, or None."""
        if self.busy() or not self.manager.ha.online:
            return None  # an update runs or waits: the next minute looks again
        now = now or datetime.now(getattr(self.manager.ha, 'time_zone', None) or timezone.utc)
        # A screen left on its bridge is finished first, whatever the hour and with or without the nightly round.
        waiting = [inbox for inbox in self.bridging if self.screen(inbox)]
        if waiting and time.monotonic() - self.bridge_tried >= self.bridge_retry:
            self.bridge_tried = time.monotonic()
            LOG.info('Finishing the update of %d screen(s) on their bridge', len(waiting))
            return self.launch(waiting, automatic=True)
        if not self.due(now):
            return None
        self.last_round = self.round_day(now)
        self.save()
        pending = self.pending()
        if not pending:
            return None
        LOG.info('Nightly firmware round: %d screen(s)', len(pending))
        return self.launch(pending, automatic=True)
