# Hardware test checklist

Copy the contents of `sd-card/` to the root of a FAT32 or exFAT microSD card. Merge the folders if they already exist. For offline app installation, also extract the separate package ZIP to the root as described in [INSTALL.md](INSTALL.md).

| Check | How to test | Observed on the test board |
|---|---|---|
| Boot and HDMI | Open the desktop and run `version` in Terminal or on USB serial. | BMDS 0.4.0 and 1280 × 720 near 60 Hz. |
| USB keyboard and mouse | Launch Blocks and Doom from Apps and play with the keyboard. | Both games ran and accepted input. |
| SD read and write | Run `sh /sd0/p0/System-Test/sd-check.sh` from Terminal. | Write and read-back passed. |
| Images | Open `System-Test/color-test.png` and `System-Test/color-test.jpg` in Image Viewer. Try zooming. | BMDS decoded JPG and PNG samples. The included chart replaces the local photos. |
| Audio | In Media Player, open `Music/bmds-melody.wav` and play it through the board's 3.5 mm jack. | A short 48 kHz, 16-bit stereo WAV played. |
| File Manager and Edit | Copy the chart, edit the test README, save a copy, and reopen it. | Manual follow-up. |
| Ethernet and time | Run `net`, `ntp`, and `date` from Terminal. | 100 Mbps full duplex, DHCP and NTP synchronization. |
| Cold boot | After shutdown, disconnect and reconnect power. Confirm the settings, SD files and clock sync. | Manual follow-up. |

If DHCP assigns an address but the board has no DNS server, set the DNS server used by your LAN and trigger an NTP poll. Replace the sample address below with your LAN's DNS server.

```sh
sysconf set net/dns/servers 192.168.0.1
ntp poll
ntp
date
```

BMDS 0.4.0 documents audio playback in Media Player. The kit includes a WAV for playback testing.

## Photos from the test board

The [BMDS desktop](pic/bmds-desktop.jpg) and [General Settings](pic/bmds-settings.jpg) show the graphical environment and the installed build. The [Doom photo](pic/doom-hdmi.jpg) shows Freedoom running over HDMI.
