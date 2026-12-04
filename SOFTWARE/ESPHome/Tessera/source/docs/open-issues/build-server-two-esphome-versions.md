# A build server that built for a newer ESPHome fails every build for the older one

## The symptom

A build server that has built for an app on ESPHome 2026.11.1 fails every build for an app on ESPHome 2026.9.0, two
minutes in, at the compile step. The app's log ends with:

    The following Python requirements are not satisfied:
    Requirement 'esptool~=4.14' was not met. Installed version: 4.12.0
    To install the missing packages, please run "install.sh"
    ...
    ERROR Component discovery failed
    The build failed on <the server>; see the log.

The install fails with it. The app does not build the screen itself instead: a build that the server took and failed is
a failed build (docs/BUILDS.md, "When it builds here instead").

## What we know (2026-11-29)

Seen on the home build server during the upgrade test of app 0.4.110, when the house went from the dev app (ESPHome
2026.11.1) to the released app (ESPHome 2026.9.0) and the first screen was built there.

ESPHome keeps ESP-IDF for its builds in one cache folder per computer (`~/Library/Caches/esphome/idf` on a Mac), with a
folder per ESP-IDF version for the framework and for its Python environment:

| ESPHome | ESP-IDF | Its Python environment | esptool in it |
|---|---|---|---|
| 2026.9.0 | 5.5.5 | `penvs/5.5.5` | 4.12.0 |
| 2026.11.1 | 5.5.6 | `penvs/5.5.6` | 4.14.0 |

Beside them stands one constraints file for both, `espidf.constraints.v5.5.txt`: ESP-IDF names it by minor version, not
by patch. ESPHome 2026.11.1 fetched it again when it installed ESP-IDF 5.5.6 (the file's date is the day that
environment was made), and the newer file asks for `esptool~=4.14`. ESP-IDF 5.5.5 checks its own environment against
that file before every build (`tools/check_python_dependencies.py`), finds esptool 4.12.0, and stops. Nothing changed
in the older environment itself.

Put right by hand on that server, with the Python of the older environment:

    <cache>/idf/penvs/5.5.5/bin/python -m pip install "esptool==4.14.0" -c <cache>/idf/espidf.constraints.v5.5.txt

after which ESP-IDF's check passes for both environments, and the builds for ESPHome 2026.9.0 that followed ran
through, on a CYD, a 4-inch Guition and a reTerminal D1001.

## Ruled out

- The app's side: the same YAML built on the app's own machine before, and built on the server once esptool was put
  right.
- The environment made by hand for ESPHome 2026.11.1 on that server (docs/BUILDS.md): it is a folder of its own for
  ESPHome's package, and touches neither ESP-IDF environment.

## Candidates

1. **It is ESPHome's to solve**: one constraints file shared by two ESP-IDF patch versions, fetched again by the newer
   one, with nothing that brings the older environment along. Not reported upstream yet, and not looked for in its
   issues.
2. **The same in the app's own image**, once the app moves from one ESPHome to the next and a build server, or a data
   folder that outlives the image, holds both environments. The app's own cache is under `/data` and is kept through an
   update. Not seen there: an app only ever builds with its one ESPHome, so the older environment is never used again.
   A build server is the machine that keeps serving both, for as long as apps of both versions send it builds.
3. **Whether a build that fails on the server this way should be built here instead.** Today the app cannot tell a
   server that is broken from a YAML that does not build, and building the second again would cost ten minutes for the
   same error.

## The deciding experiment

For 1: a clean computer, ESPHome 2026.9.0 builds one ESP32 board, then ESPHome 2026.11.1 builds one, then 2026.9.0
again. If the third build fails as above, it is reproducible without a build server and can be reported as it stands.

## Pointers

docs/BUILDS.md ("On a build server", "When it builds here instead"), `screen_manager/app/build_server.py`, ESPHome's
own installer of ESP-IDF, and ESP-IDF's check of its Python environment (`check_python_dependencies.py` under its
`tools`).
