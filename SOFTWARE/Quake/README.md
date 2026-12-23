# Quake on the Olimex ESP32-P4-PC

This guide builds on Luke's ESP32-P4-PC Quake port. The Olimex patch applies to upstream commit 29420d21302a095bd20accc3f4e63ac430626b33. [Upstream source](https://github.com/lukes-assistant/esp32-quake/tree/29420d21302a095bd20accc3f4e63ac430626b33)

## What changed and why

| Change | Why |
| --- | --- |
| TinyUSB host from BMDS | Ordinary low-speed keyboards and mice failed to enumerate with the upstream USB host setup. BMDS's patched TinyUSB driver uses the onboard high-speed hub's transaction translator to handle low- and full-speed devices. |
| Public-domain Unscii 2.0 font | The original 8×16 bitmap had no clear source-font license. Unscii has explicit redistribution terms and supplies the same-size glyphs for Quake's DOS-style quit screen. |
| WASD, Always Run, mouse look, and 75% mouse speed | The game starts with the requested keyboard-and-mouse controls. W and S move forward and back, and A and D strafe. Space and Mouse 2 jump. Q and `/` cycle to the next weapon. The firmware reapplies these settings after loading the saved configuration at startup. |
| Single-player restart fix | The New Game confirmation waited on an empty keyboard polling function. It now polls the existing input handler and yields while waiting for Y, N, or Esc. |
| Native 640×480 @ 60 Hz by default | This mode reached 51.74 FPS on the board compared with 37.35 FPS at native 800×600. HDMI carries the native 640×480 image. |
| Removed unused BSP camera support | Quake uses the HDMI display path. Removing the camera helper dropped esp_video and the hardware-restricted prebuilt esp_ipa library from the firmware. |

[BMDS TinyUSB notes](https://github.com/jthwho/bmds/tree/ef05be9fc8bd8bbd9762befd7dd07bf0aa7bbed4/thirdparty/tinyusb) · [Unscii and its license](https://viznut.fi/unscii/)

## Build and flash

Use ESP-IDF **v5.5.6** with the esp32p4 toolchain activated. Download [the setup ZIP](downloads/ESP32-P4-PC-Quake-setup.zip) and extract it. Run these commands from the extracted setup folder in an ESP-IDF shell and substitute your serial port for COM75.

```text
git clone --config core.autocrlf=false https://github.com/lukes-assistant/esp32-quake.git
cd esp32-quake
git checkout 29420d21302a095bd20accc3f4e63ac430626b33
git rm -- main/font_8x16.c
git apply --check ../patches/quake-esp32-p4-pc-tinyusb.patch
git apply ../patches/quake-esp32-p4-pc-tinyusb.patch
idf.py set-target esp32p4
idf.py build
idf.py -p COM75 flash monitor
```

The patch adds the replacement font after the removal step. Flashing replaces the board's firmware. Connect HDMI before booting, and use the board's USB-A ports for the keyboard and mouse. If serial reports waiting for download, release BOOT and press RESET.

[ESP-IDF v5.5.6](https://github.com/espressif/esp-idf/releases/tag/v5.5.6)

## Prepare the microSD card

Format a microSD card as FAT32. Download the original Quake 1.06 shareware archive separately. Open quake106.zip, open its resource.1 with 7-Zip, and extract ID1/PAK0.PAK. Copy it to the card as id1/pak0.pak, with id1 at the card root. You can also use your own Quake game files. Insert the card and reset the board.

[Quake 1.06 shareware download](https://www.dosgamesarchive.com/file/quake/quake106) · [id Software's engine and game-data terms](https://github.com/id-Software/Quake)

## Hardware check

On an ESP32-P4-PC with v1.3 silicon, the 10-second attract demo averaged **51.74 FPS** at native **640×480 @ 60 Hz**, versus **37.35 FPS** at native 800×600. Serial confirmed HDMI and headphone codec startup, low-speed keyboard and mouse enumeration, and zero frame-scaling time. The single-player restart fix was verified with three starts in one boot. To see the new font, confirm **Quit** and look at the final screen, then reset to play again.

## Package contents

- [Patch](patches/quake-esp32-p4-pc-tinyusb.patch) for the pinned upstream commit, including the TinyUSB host sources and the replacement font.
- [License notices](licenses/) for TinyUSB and BMDS.
- [Setup ZIP](downloads/ESP32-P4-PC-Quake-setup.zip) with this guide, the patch, and the notices.

The build commands fetch the upstream engine and ESP-IDF dependencies. Obtain
the game data separately using the shareware instructions above.

## Credits

- **Quake and its ports.** id Software released the engine. erysdren's quakegeneric provides the portable engine layer, Espressif's ESP32 Quake port brought it to the ESP32-P4, and Luke's fork added HDMI support and renderer optimizations for this board. [Quake](https://github.com/id-Software/Quake) · [quakegeneric](https://github.com/erysdren/quakegeneric) · [Espressif port](https://github.com/espressif/esp32-quake) · [Luke's port](https://github.com/lukes-assistant/esp32-quake)
- **USB input.** Ha Thach and TinyUSB contributors developed the USB stack. Jason Howard's BMDS project supplied the patched DWC2 host driver for the onboard hub. Quake's existing HID event layer is by Jeroen Domburg and uses BSD libusbhid code, including work by Lennart Augustsson and contributors. [TinyUSB](https://github.com/hathach/tinyusb) · [BMDS](https://github.com/jthwho/bmds) · [HID parser in the upstream port](https://github.com/lukes-assistant/esp32-quake/tree/29420d21302a095bd20accc3f4e63ac430626b33/components/hid_ev)
- **Board and display support.** Espressif supplies ESP-IDF and the ESP32-P4 Function EV Board BSP. Olimex adapted the BSP for the ESP32-P4-PC and its HDMI bridge. The BSP also uses LVGL. [ESP-IDF](https://github.com/espressif/esp-idf) · [Espressif BSP](https://github.com/espressif/esp-bsp) · [Olimex board demo](https://github.com/OLIMEX/ESP32-P4-PC/tree/main/SOFTWARE/ESP-IDF/p4_board_demo) · [LVGL](https://github.com/lvgl/lvgl)
- **Quit-screen font.** Viznut created Unscii 2.0. The patch adapts the public-domain Unscii-16 glyphs for Quake's code page 437 quit screen. [Unscii](https://viznut.fi/unscii/)
