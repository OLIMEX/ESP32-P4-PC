"""The reTerminal E1001's panel in four greys, as a model of ESPHome's epaper_spi (docs/PAPER.md, "Four greys").

ESPHome drives the E1001's panel (a UC8179, the Waveshare 7.5-inch V2's) in black and white only. For four greys
the driver gives the panel a waveform of its own, the tables Seeed's own library loads into an E1001 (Seeed_GFX,
UC8179_Defines.h): only some batches of the panel carry a waveform of greys in their memory, and on one without it
the temperature that picks it (0x5F, Waveshare's EPD_7IN5_V2_Init_4Gray) printed black and white and left the greys
a mess (a unit, 2026-11-28). The image goes to the panel as two planes of one bit, whose pair says the grey. That
waveform has no partial form, so every refresh of this model is a whole one, and the paper glass prints with it on
the minute.

The model is the E1001's own with another driver class (epaper_uc8179_gray4.h, in this component), and it is added to
epaper_spi's models when this component loads: the board names it as any other model. It is the driver of the greys
alone. The board prints black and white through ESPHome's own model on the same pins, with that model's fast and
partial refresh, and the paper glass draws on and updates the one whose inks the owner chose (`grey_panel` of the
platform paper_glass; docs/PAPER.md, "Four greys"). ESPHome's class for black and white is final, so this one cannot
inherit its refresh modes, and each driver resets the panel and sends its whole setup at every update, so the two
share the panel without sharing state.

    display:
      - platform: epaper_spi
        id: paper_panel
        model: Seeed-reTerminal-E1001
        full_update_every: 255
        update_interval: never
        cs_pin: {number: GPIO10, allow_other_uses: true}   # and so the other three pins, in both
      - platform: epaper_spi
        id: paper_grey_panel
        model: seeed-reterminal-e1001-gray4
        full_update_every: 1
        update_interval: never
"""
import esphome.codegen as cg
from esphome.components.epaper_spi.models import EpaperModel
from esphome.components.epaper_spi.models.uc8179 import UC8179

NAME = "seeed-reterminal-e1001-gray4"


class UC8179Gray4(UC8179):
    """The UC8179 in four greys: every refresh whole, with a waveform of greys the driver loads."""

    def get_init_sequence(self, config: dict) -> tuple:
        """What comes before the power-on, after Seeed_GFX's EPD_INIT_GRAY for a panel without the waveform in its
        memory. The panel setting, the resolution and the waveform follow the power-on (epaper_uc8179_gray4.cpp)."""
        return (
            # POWER SETTING: VGH/VGL 20 V, VDH/VDL 15 V, VDHR
            (0x01, 0x07, 0x17, 0x3F, 0x3F, 0x07),
            # PLL
            (0x30, 0x06),
            # VCOM DC
            (0x82, 0x12),
            # BOOSTER SOFT START
            (0x06, 0x27, 0x27, 0x28, 0x17),
        )

    async def to_code(self, var, config):
        # The driver class is built only where a board names this model (epaper_uc8179_gray4.h).
        cg.add_define("USE_EPAPER_UC8179_GRAY4")
        return config


def _register():
    if NAME.upper() in EpaperModel.models:
        return
    e1001 = EpaperModel.models["SEEED-RETERMINAL-E1001"]
    defaults = dict(e1001.defaults)
    # The waveform of greys has no partial form: full_update_every must be 1.
    defaults["partial_update"] = False
    UC8179Gray4(
        NAME,
        class_name="EPaperUC8179Gray4",
        # epaper_spi builds only the sources a model names; the class itself is in this component.
        source_files=("epaper_spi_ultrachip.cpp",),
        **defaults,
    )


_register()
