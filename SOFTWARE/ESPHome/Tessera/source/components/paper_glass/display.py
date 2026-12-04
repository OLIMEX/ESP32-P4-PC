"""The paper glass as a display platform (paper_glass.h; docs/PAPER.md): the display LVGL draws on when the panel is
e-paper. It wraps a display of ESPHome's own `epaper_spi`, named by `panel`, turns what LVGL flushes into the panel's
inks and decides when the panel refreshes.

    display:
      - platform: epaper_spi
        id: paper_panel
        model: ...
        full_update_every: 255   # the driver's partial refresh on; the paper glass asks for the whole ones
        update_interval: never
      - platform: paper_glass
        id: my_display
        panel: paper_panel
        dimensions: {width: 800, height: 480}
        inks: 2

`inks` is how many greys the panel prints with, 2 or 4. `greys: 4` is for a panel that prints black and white with a
partial refresh and four greys with its setting Greys on (features/paper-greys.yaml; docs/PAPER.md, "Four
greys"): `inks`, `partial` and `minutely` then say how it prints without greys, and with them every print is a whole
one on the minute unless `grey_parts` says otherwise. Where the greys are another driver's than the black and white (the reTerminal E1001: ESPHome's own
model and the paper glass's model of four greys, on the same pins), `grey_panel` names that second display; where one
driver does both (the reTerminal Sticky's), there is none. `partial: false` is for a panel that has no partial refresh:
every print is then a whole one, after a longer quiet. `grey_parts: true` is for a panel whose driver keeps and makes
greys in a partial refresh (grey_parts.py, the reTerminal Sticky): with Greys on it prints as a panel with a partial
refresh does, a whole refresh only where the whole glass changes, and not on the minute. `minutely: true` keeps what comes by itself for the turn of the
clock's minute, so the glass changes at most once a minute and always with the clock: for a panel whose prints are
whole ones of seconds, in greys (paper_print.h, Rules::minutely). The size is stated because ESPHome's LVGL asks for
it before any display exists; it is the panel's own.

The panel of four greys of the reTerminal E1001 is a model of its own (gray4.py): ESPHome's epaper_spi drives that
panel in black and white only, so that board has both, and names the model of four greys as `grey_panel`.
"""
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import display
from esphome.const import CONF_DIMENSIONS, CONF_HEIGHT, CONF_ID, CONF_WIDTH

# The E1001's panel in four greys joins epaper_spi's models as this platform loads, before any display is validated.
from . import gray4  # noqa: F401  pylint: disable=unused-import
# And the Sticky's panel with greys in a partial refresh.
from . import grey_parts  # noqa: F401  pylint: disable=unused-import

CODEOWNERS = []
# No DEPENDENCIES: `panel` names a display of the epaper_spi platform, which is what brings that driver in.

CONF_PANEL = "panel"
CONF_INKS = "inks"
CONF_PARTIAL = "partial"
CONF_MINUTELY = "minutely"
CONF_GREYS = "greys"
CONF_GREY_PANEL = "grey_panel"
CONF_GREY_PARTS = "grey_parts"

paper_glass_ns = cg.esphome_ns.namespace("paper_glass")
PaperGlass = paper_glass_ns.class_("PaperGlass", cg.PollingComponent, display.Display)
EPaperBase = cg.esphome_ns.namespace("epaper_spi").class_("EPaperBase", cg.PollingComponent, display.Display)


def _describe(config):
    """What ESPHome's LVGL reads of a display before it exists: its size, that nothing but LVGL draws on it, and that
    it does not turn itself. LVGL then turns the picture and the touch together in software, as it does on every board
    here, and the e-paper driver is left as it lies: one way of turning for every glass, whatever a driver's own turn
    does with a panel that is mirrored."""
    size = config[CONF_DIMENSIONS]
    display.add_metadata(config[CONF_ID], size[CONF_WIDTH], size[CONF_HEIGHT], has_hardware_rotation=False,
                         byte_order=cv.UNDEFINED, has_writer=False, rotation=0, draw_rounding=0)
    return config


def _greys(config):
    if CONF_GREY_PANEL in config and not config[CONF_GREYS]:
        raise cv.Invalid("grey_panel is the driver of the greys: state greys: 4 with it", path=[CONF_GREY_PANEL])
    if config[CONF_GREYS] and config[CONF_INKS] != 2:
        raise cv.Invalid("greys: 4 is what a panel prints with Greys on; without them it prints inks: 2", path=[CONF_GREYS])
    return config


CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(PaperGlass),
            cv.Required(CONF_PANEL): cv.use_id(EPaperBase),
            cv.Required(CONF_DIMENSIONS): cv.Schema(
                {cv.Required(CONF_WIDTH): cv.positive_int, cv.Required(CONF_HEIGHT): cv.positive_int}
            ),
            cv.Optional(CONF_INKS, default=2): cv.one_of(2, 4, int=True),
            cv.Optional(CONF_PARTIAL, default=True): cv.boolean,
            cv.Optional(CONF_MINUTELY, default=False): cv.boolean,
            cv.Optional(CONF_GREYS, default=0): cv.one_of(0, 4, int=True),
            cv.Optional(CONF_GREY_PANEL): cv.use_id(EPaperBase),
            cv.Optional(CONF_GREY_PARTS, default=False): cv.boolean,
        }
    ).extend(cv.polling_component_schema("never")),
    _greys,
    _describe,
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_panel(await cg.get_variable(config[CONF_PANEL])))
    cg.add(var.set_inks(config[CONF_INKS]))
    cg.add(var.set_partial(config[CONF_PARTIAL]))
    cg.add(var.set_minutely(config[CONF_MINUTELY]))
    cg.add(var.set_greys(config[CONF_GREYS]))
    cg.add(var.set_grey_parts(config[CONF_GREY_PARTS]))
    if CONF_GREY_PANEL in config:
        cg.add(var.set_grey_panel(await cg.get_variable(config[CONF_GREY_PANEL])))
    # The display itself is built under this define (paper_glass.h): a program on paper without a panel has none.
    cg.add_define("USE_PAPER_GLASS")
