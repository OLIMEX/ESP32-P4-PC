# A build server on an Intel Mac cannot install the app's ESPHome 2026.11.1

## The symptom

Since the app builds with ESPHome 2026.11.1 (dev bf5d25cb, 2026-11-28), a build server on a Mac refused every build
the app sent: the app's log said
`<screen>.yaml builds here: the build server provision (failed to install esphome==2026.11.1 for a remote build (exit 1): ...7.2 (from esphome==2026.11.1)`,
and the build ran on the app's own machine instead (`Fallback('provision')`, screen_manager/app/build_server.py). The
builds succeed there, but on a Home Assistant host they take 15 to 40 minutes where the server took a few, and a
board with an ESP32-P4 close to an hour.

## Solved (2026-11-28): the cause, and what is left to do about it

The server was a Mac with an Intel chip, and ESPHome 2026.11.1 cannot be installed with pip on such a Mac at all. Its
own log named it:

```
The conflict is caused by:
    esphome 2026.11.1 depends on cryptography==50.0.2; platform_system == "Darwin" and platform_machine == "x86_64"
    aioesphomeapi 46.25.1 depends on cryptography>=48.0.0
    aioesphomeapi 46.25.1 depends on cryptography<49.0.0; platform_system == "Darwin" and platform_machine == "x86_64"
Additionally, some packages in these conflicts have no matching distributions available for your environment:
    cryptography
```

- `cryptography` 49 and newer ship a ready-made build for Macs with an Apple chip only (48.0.1 is the last with one
  for Intel). `aioesphomeapi` knows that and caps it on an Intel Mac; ESPHome 2026.11.1 pins 50.0.2 there all the
  same, so the two can never be met together, with or without a compiler.
- With that pin left out, the next one stops it: ESPHome's `smp==4.2.0` asks for `cbor2` 6, which has no build for
  Intel Macs and is built with Rust.
- ESPHome 2026.11.1 itself says, once it runs there: support for Intel Macs ends in ESPHome 2027.6.0 or earlier,
  because the packages it depends on stopped publishing Intel macOS builds.
- So neither the version of the build server nor its age was the cause, and updating it would not have helped: an
  ESPHome 2026.11 of the server's own would have to be installed the same way.

What was done on that computer: Rust installed (rustup, for the user alone), and the environment the server looks
for made by hand with every package ESPHome asks for except its pin of `cryptography`, and `cryptography==48.0.1`.
`python -m esphome version` in it says 2026.11.1, which is all the server checks before it uses an environment
(`env_provisioner.py` in ESPHome Device Builder). docs/BUILDS.md, "When it builds here instead", has the recipe.

What the app does since the same day: the Build server card says **Needs an update** after such a build, with what to
do and the server's own words under it, kept at both ends; the Builds row of Settings says it too.

Two things were read wrong on the way, both from too little text:

- The app kept the first 300 characters of what the server said, which is its own sentence and then the end of its pip
  run: pages of what pip collected, with the reason in its last lines. What was left ended in
  `Using cached argcomplete-3.8.0`, and from the fragment in the log it looked as if pip had found no `argcomplete`.
  It had.
- A server on ESPHome Device Builder 2026.10.1 failing to install 2026.11.1 looked like a server too old for it, and
  the card first told every server on an older ESPHome to update. That advice went again: a server on another
  version is what the feature is for.

## Still open

- Whether ESPHome will put its pin right for Intel Macs in a 2026.11 release (then pip installs it there again once
  Rust is on the computer), or leaves it, as its own warning suggests. Not reported upstream from here.
- The environment made by hand has to be made again for every ESPHome the app moves to, and it runs
  `cryptography` 48.0.1 where ESPHome asks for 50.0.2. One build on it is the proof it holds; see the dated notes
  below for which ran.

## 2026-11-28: the first builds in the environment made by hand

The same afternoon, on the home Home Assistant the symptom came from: a reTerminal D1001 (ESP32-P4) built on that
Intel Mac in 728 s, where a build for an ESP32-P4 on that Home Assistant host had taken 55 minutes the same morning,
and a Guition 4 inch (ESP32-S3) in 355 s. Both installed over Wi-Fi and run: their pages read back from the glass, the standby steps
and an alert in both looks pass over each screen's own API. The server took the environment by itself, with no
restart. So `cryptography` 48.0.1 in place of the 50.0.2 ESPHome pins holds for a build of these two boards.

## Pointers

`screen_manager/app/build_server.py` (`Fallback`, the `provision` reason, `_said`, `last.detail`),
`web/src/components/BuildServerCard.vue`, `web/src/model/build-server.ts`, docs/BUILDS.md "On a build server".
