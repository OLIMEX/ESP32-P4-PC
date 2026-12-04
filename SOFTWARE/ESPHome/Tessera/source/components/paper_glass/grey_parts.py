"""The reTerminal Sticky's panel in four greys with greys in a partial refresh, as a model of ESPHome's epaper_spi
(docs/PAPER.md, "Four greys").

ESPHome's model Seeed-reTerminal-Sticky-Gray4 prints greys with a whole refresh that flashes the panel, and its
partial refresh is black and white. This model is that one with another driver class (epaper_ssd1677_grey_parts.h,
in this component): the same two refreshes, and after a partial one a pass that lays the greys over what changed,
with a waveform of the driver's own. So a part keeps its greys and a whole refresh is asked for only where the
whole glass changes.

    display:
      - platform: epaper_spi
        id: paper_panel
        model: seeed-reterminal-sticky-grey-parts
        full_update_every: 255
        monochrome_partial_updates: true
        update_interval: never

It is added to epaper_spi's models when this component loads: the board names it as any other model.
"""
import esphome.codegen as cg
from esphome.components.epaper_spi.models import EpaperModel
from esphome.components.epaper_spi.models import ssd1677  # noqa: F401  pylint: disable=unused-import

NAME = "seeed-reterminal-sticky-grey-parts"


def _register():
    if NAME.upper() in EpaperModel.models:
        return
    own = EpaperModel.models["SEEED-RETERMINAL-STICKY-GRAY4"]

    class GreyParts(type(own)):
        """ESPHome's model of the Sticky in four greys, with the driver that keeps greys in a part."""

        async def to_code(self, var, config):
            config = await super().to_code(var, config)
            # The driver class is built only where a board names this model (epaper_ssd1677_grey_parts.h).
            cg.add_define("USE_EPAPER_SSD1677_GREY_PARTS")
            return config

    model = GreyParts(NAME, initsequence=own.initsequence, **own.defaults)
    model.class_name = "EPaperSSD1677GreyParts"
    # epaper_spi builds only the sources a model names; the class itself is in this component.
    model.source_files = own.source_files


_register()
