# Install BMDS 0.4.0 on the OLIMEX ESP32-P4-PC

This kit contains the six prebuilt flash images and the offline application ZIP. The images were tested on an ESP32-P4 revision v1.3 with 16 MB flash. No source build is required.

## 1. Get the release files

- [Firmware ZIP](https://github.com/jthwho/bmds/releases/download/v0.4.0/bmds-0.4.0-p4r1-flash.zip). The extracted binaries and flash manifest are in [firmware/](firmware/).
- [Offline application ZIP](https://github.com/jthwho/bmds/releases/download/v0.4.0/bmds-0.4.0-packages.zip). A copy is included for installation without Ethernet.
- [Published checksums](https://github.com/jthwho/bmds/releases/download/v0.4.0/SHA256SUMS) and [release notes](https://github.com/jthwho/bmds/releases/tag/v0.4.0).

The recovery image is at `firmware/backup/bmds_recovery.bin`. The commands below save a separate backup of your board in that folder. Keep your board-specific flash dump private.

## Linux installation

Connect the USB-C data cable and identify the board's device, typically `/dev/ttyACM0`. Use the actual device shown by your system (look under `/dev/serial/by-id/` if available). If permission is denied, use your distribution's serial-port permissions, commonly membership in the `dialout` group, then log out and back in. Close any terminal using the port.

From the `firmware/` folder, run these commands. Check that the chip is an ESP32-P4 with 16 MB flash and a revision in the included manifest's supported range (v0.1 through v1.99) before continuing.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'esptool==5.2.0'
port=/dev/ttyACM0
.venv/bin/python -m esptool --chip esp32p4 --port "$port" flash-id
```

The write replaces the existing firmware and partition table. Back up your board first. The following block stops on a failed backup or an unexpected backup size.

```bash
(
    set -e
    backup=backup/esp32-p4-pc-original-flash.bin
    if [ -e "$backup" ]; then
        printf '%s\n' "Backup already exists: $backup" >&2
        exit 1
    fi
    .venv/bin/python -m esptool --chip esp32p4 --port "$port" --baud 921600 read-flash 0 ALL "$backup"
    test "$(wc -c < "$backup")" -eq 16777216
    .venv/bin/python -m esptool --chip esp32p4 --port "$port" --baud 921600 write-flash \
        --flash-mode dio --flash-freq 80m --flash-size 16MB \
        0x2000 bootloader.bin 0x8000 partition-table.bin 0x10000 bmds.bin \
        0x410000 backup/bmds_recovery.bin 0x570000 ota_data_initial.bin 0x600000 rom.bin
)
```

After esptool verifies the writes and resets the board, continue at [Step 5](#5-boot-and-install-apps). A Linux serial terminal can use the same device at 115200 baud, 8N1, no flow control.

## Windows installation

### 2. Connect the board and check the chip

On Windows, connect the board's USB-C port directly to the PC with a data cable. In Device Manager under **Ports (COM & LPT)**, find the new USB Serial/JTAG COM port. Close any terminal using the port.

Open PowerShell in the `firmware/` folder. Install Python if needed, then run the following, replacing COM70 with your board's port.

```powershell
py -m pip install "esptool==5.2.0"
$port = 'COM70'
py -m esptool --chip esp32p4 --port $port flash-id
```

Check for **ESP32-P4**, **16 MB flash**, and a chip revision supported by the included `flash.json` (v0.1 through v1.99). Use a matching build for other revisions. If the connection fails, hold **BOOT**, press and release **RESET**, then release **BOOT**. Check the COM port again and retry.

### 3. Back up the board's original flash

Use a backup filename that does not already exist.

```powershell
$backup = Join-Path $PWD 'backup\esp32-p4-pc-original-flash.bin'
if (Test-Path -LiteralPath $backup) { throw 'Backup file already exists' }
py -m esptool --chip esp32p4 --port $port --baud 921600 read-flash 0 ALL $backup
if ($LASTEXITCODE -ne 0 -or (Get-Item -LiteralPath $backup).Length -ne 16777216) {
    throw 'Flash backup failed'
}
```

### 4. Verify and flash the included images

The manifest records the SHA-256 of each image. Run these commands in the `firmware/` folder and use the same PowerShell window so `$port` is still set.

```powershell
$manifest = Get-Content -LiteralPath .\flash.json -Raw | ConvertFrom-Json
foreach ($image in $manifest.images) {
    $actual = (Get-FileHash -LiteralPath $image.file -Algorithm SHA256).Hash
    if ($actual -ne $image.sha256) { throw "Checksum mismatch for $($image.file)" }
}
```

This writes the six release images, replacing the current firmware and partition table. Keep the USB cable connected until esptool verifies the writes and resets the board.

```powershell
py -m esptool --chip esp32p4 --port $port --baud 921600 write-flash `
    --flash-mode dio --flash-freq 80m --flash-size 16MB `
    0x2000   bootloader.bin `
    0x8000   partition-table.bin `
    0x10000  bmds.bin `
    0x410000 backup/bmds_recovery.bin `
    0x570000 ota_data_initial.bin `
    0x600000 rom.bin
```

For a browser-based install, open the [BMDS Web Serial installer](https://jthwho.github.io/bmds/) in desktop Chrome or Edge. If it asks for a firmware folder, extract the official firmware ZIP and select its folder containing `flash.json`.

## 5. Boot and install apps

[![The BMDS Welcome window on first boot](pic/bmds-welcome.jpg)](pic/bmds-welcome.jpg)

See the [cabled hardware setup](pic/hardware-setup.jpg) for the board connections.

Connect a 720p-capable HDMI monitor, USB keyboard and mouse, and a FAT32 or exFAT microSD card. Select the board's HDMI input. For online installation, connect Ethernet to a LAN with DHCP and click **Install the standard set** in the Welcome window.

You can also run the following from the BMDS desktop Terminal or a Windows serial terminal on the same COM port at **115200 baud, 8N1, no flow control**.

```sh
version
ls /sd0/p0
net
pkg update
pkg install -y bmds-standard
pkg list --installed
```

If DHCP assigns an IP address and BMDS reports **no DNS server yet**, check the working LAN adapter's DNS server in Windows with `ipconfig /all`. Use that server in the example below. Our test LAN used `192.168.0.1`.

```sh
sysconf set net/dns/servers 192.168.0.1
pkg update
pkg install -y bmds-standard
```

For offline installation, extract the included `bmds-0.4.0-packages.zip` to the **root of the microSD card**. The ZIP already contains the `packages` folder. Check that `packages/index.bmpi` and the `.bmpk` files are on the card, safely eject it, and return it to the board.

```sh
pkg --source file:/sd0/p0/packages update
pkg --source file:/sd0/p0/packages install -y bmds-standard
pkg list --installed
```

## 6. Test the desktop

Open **Blocks** and **Doom** from the **Apps** menu. Use the mouse to launch them and the keyboard to play. This verifies HDMI, USB input, and app loading from microSD. Connect headphones or powered speakers to the 3.5 mm jack if you want to test audio.

[BMDS project and documentation](https://github.com/jthwho/bmds/tree/v0.4.0) · [OLIMEX board documentation](https://github.com/OLIMEX/ESP32-P4-PC)

See [the hardware test checklist](TESTING.md) for SD-card samples and NTP troubleshooting.

