"""The tiers and the modules of the firmware (docs/MODULES.md).

A screen's tier follows from its flash, never from a board's name or its look: a board with less than 8 MB is `lite`
(the CYD and every other 4 MB board, close to their update slot), every other board is `full`. A host build has no
flash and says the one it stands in for (`smart_display: flash_mb:`, tools/render/host.py).
A module is a piece of the UI that only a tier has room for. It lives in module_<name>.h beside the shared code
(ESPHome copies a component's own folder, not folders inside it), is reached from the shared code only inside `#ifdef`
of its define, and so a lite screen never compiles a byte of it.

tools/generate_board_shapes.py reads this table for boards.json (what the add-on and the editor know a board has), and
tests/test_modules.py checks that no module code is reached without its define, and that a module's screens say its
`hello` features inside its define alone.
"""

TIERS = ("lite", "full")
# Below this the board is lite.
FULL_FLASH_MB = 8

# name: the lowest tier that has it, the define its code is gated by, whether the editor's firmware preview
# (web/wasm, docs/EMULATOR_ARCHITECTURE.md) is built with it, and what its screens say in their hello.
#
# `preview`: the preview is this firmware compiled for the browser. It takes every module that draws from what the
# add-on sends, and leaves out the ones that need a part it has none of (a finger's edge swipe, live pictures, a
# microphone). web/wasm/build.py and generate_renderer_manifest.py read this column; until 2026-11-15 they named three
# modules by hand, so the preview drew no sections while the app said it did.
#
# `units`: the source files of a module, module_<unit>.cpp, when it has more than module_<name>.cpp (the preview's
# build compiles them by this; ESPHome compiles every file of the component).
#
# `hello`: the features a screen with the module says in its hello (`features.add(...)` in packages/core.yaml, inside
# the module's #ifdef and nowhere else), which the add-on checks before it sends what only the module draws. A feature
# is named for what the screen does, not always for its module (todo says `todo_card`, cover_groups `group_covers`); a
# module that needs no answer of its own says none. tests/test_modules.py holds core.yaml to this column.
MODULES = {
    # Up from the bottom edge opens a window of every page to pick from; lite goes home as before. It says nothing in
    # its hello: a page left out of it says `"dock": false` in its own message, which a screen without it reads past.
    "dock": {"min_tier": "full", "define": "SD_MOD_DOCK", "preview": False, "hello": ()},
    # The vacuum card with its map, its rooms and its routines; lite keeps the card it had.
    # Its larger tile (the map, the rooms and the keys) is the module's second unit, module_vacuum_tile.cpp.
    "vacuum_card": {"min_tier": "full", "define": "SD_MOD_VACUUM_CARD", "preview": True,
                    "hello": ("vacuum_card", "vacuum_tile"), "units": ("vacuum_card", "vacuum_tile")},
    # A cover group's page, a card per cover, behind a key on its card; lite keeps the cover card alone.
    "cover_groups": {"min_tier": "full", "define": "SD_MOD_COVER_GROUPS", "preview": False, "hello": ("group_covers",)},
    # The screensaver's clock faces beside the digital clock: Glass, Classic and Bauhaus; lite keeps the digital clock.
    "clock_faces": {"min_tier": "full", "define": "SD_MOD_CLOCK_FACES", "preview": False, "hello": ("clock_faces",)},
    # A doorbell's ring opens its camera live with a chime, on a screen that streams (a P4); lite shows alerts only.
    "doorbell": {"min_tier": "full", "define": "SD_MOD_DOORBELL", "preview": False, "hello": ("doorbell",)},
    # Calls between screens (docs/CALLS.md): needs a microphone, a speaker and live pictures, which only a P4 has together.
    "call": {"min_tier": "full", "define": "SD_MOD_CALL", "preview": False, "hello": ("call", "call_direct")},
    # The template tile: a text Home Assistant renders from a template, as rows the app sends; lite is not offered it.
    "text_card": {"min_tier": "full", "define": "SD_MOD_TEXT_CARD", "preview": True, "hello": ("text_card",)},
    # A light's presets: round keys on its tile and its card that set a colour and a brightness; lite draws the slider.
    "light_presets": {"min_tier": "full", "define": "SD_MOD_LIGHT_PRESETS", "preview": True,
                      "hello": ("light_presets",)},
    # The to-do card: a list to tick, its full screen and the keyboard that adds an item; lite has no to-do tile.
    "todo": {"min_tier": "full", "define": "SD_MOD_TODO", "preview": True, "hello": ("todo_card",)},
    # A text's field: a Home Assistant text or input_text edited with the keyboard; lite shows the value only.
    "text_edit": {"min_tier": "full", "define": "SD_MOD_TEXT_EDIT", "preview": True, "hello": ("text_edit",)},
    # Sections on a page (docs/PAGES.md "Sections"): blocks of cells with a title, an icon and a panel; lite gets the
    # same tiles in the same cells, without the sections.
    "sections": {"min_tier": "full", "define": "SD_MOD_SECTIONS", "preview": True, "hello": ("sections",)},
}


def preview_modules():
    """The names of the modules the editor's firmware preview is built with, in the table's order."""
    return [name for name, m in MODULES.items() if m["preview"]]


def units_of(name):
    """The source files of module `name`, as module_<unit>.cpp names: its `units`, or the one named after it."""
    return list(MODULES[name].get("units", (name,)))


def tier_for_flash(flash_mb):
    """The tier of a board with `flash_mb` MB of flash; None (a host build) is full."""
    return "full" if flash_mb is None or flash_mb >= FULL_FLASH_MB else "lite"


def modules_for(tier):
    """The names of the modules a screen of `tier` gets, in the table's order."""
    rank = TIERS.index(tier)
    return [name for name, m in MODULES.items() if TIERS.index(m["min_tier"]) <= rank]
