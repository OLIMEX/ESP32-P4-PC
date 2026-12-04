# BMDS 0.4.0 on the OLIMEX ESP32-P4-PC

| Hardware setup | Doom running over HDMI |
| --- | --- |
| [![OLIMEX ESP32-P4-PC connected to USB, Ethernet, and HDMI](pic/hardware-setup.jpg)](pic/hardware-setup.jpg) | [![Doom with Freedoom running on the HDMI monitor](pic/doom-hdmi.jpg)](pic/doom-hdmi.jpg) |


Installation and hardware test kit for Jason Howard's [BMDS](https://github.com/jthwho/bmds), pinned to [v0.4.0](https://github.com/jthwho/bmds/releases/tag/v0.4.0), build `0.4.0+7b0b1cd4`.

- [Installation](INSTALL.md) covers Linux, Windows, Web Serial, flash backup, and online or offline application installation.
- [Hardware test checklist](TESTING.md) covers HDMI, USB input, SD, games, audio, images, Ethernet, and time synchronization.
- [Firmware](firmware/) contains the six official flash images, including recovery, and the flash manifest.
- [Offline apps](bmds-0.4.0-packages.zip) contains the official application packages.
- [SD-card samples](sd-card/) contains a generated color chart, a short stereo melody, and a storage check.
- [Sources and licenses](sources/README.md) lists the included upstream source archives and build instructions.

The firmware boots from internal flash. Use a FAT32 or exFAT microSD card for the standard apps, sample files, and persistent SD-based settings. The tested board had ESP32-P4 v1.3 silicon and 16 MB of flash.

More photos: [first boot](pic/bmds-welcome.jpg), [desktop](pic/bmds-desktop.jpg), and [Settings](pic/bmds-settings.jpg).
