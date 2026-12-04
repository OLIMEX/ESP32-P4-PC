# Tessera on the Olimex ESP32-P4-PC

![Tessera dashboard running on the Olimex MIPI LCD](images/dashboard.png)

A wired Home Assistant status panel using the Olimex ESP32-P4-PC, the 2.8-inch V2 MIPI LCD, and the MOD-ENV environmental sensor. Tessera Screen Manager lets you arrange sensor tiles in Home Assistant and send the layout to the LCD. An optional Home Assistant automation advances the pages every 15 seconds.

The tested hardware was an **ESP32-P4-PC Rev.D with ESP32-P4 silicon v1.3**, 16 MB flash, and 32 MB PSRAM. The LCD runs at 640 × 480 in landscape. The firmware uses Tessera 0.71.0 and ESPHome 2026.11.2.

## Requirements

Have a **running Home Assistant instance** on the local network. Home Assistant connects directly to the P4-PC through its **ESPHome integration**, which is added during pairing. **Tessera Screen Manager** runs alongside Home Assistant and sends the layouts and sensor values to the LCD. The separate **ESPHome Device Builder** app is optional. The prebuilt image can be flashed with `esptool`, and the source can be built with the ESPHome CLI on your computer.

| Item | Connection or purpose |
| --- | --- |
| [Olimex ESP32-P4-PC](https://www.olimex.com/Products/IoT/ESP32-P4/ESP32-P4-PC/open-source-hardware) | The included image targets pre-v3 ESP32-P4 silicon. |
| [Olimex MIPI-LCD2.8-640×480 V2](https://www.olimex.com/Products/RaspberryPi/MIPI-LCD2.8-640x480/) | Use the panel marked **WLK2802MIPI-15P-V2** and its 15-pin, 1.0 mm FFC. Connect the ribbon to **MIPI-DSI1** on the P4-PC and **P1** on the panel. |
| [Olimex MOD-ENV](https://www.olimex.com/Products/Modules/Sensors/MOD-ENV/open-source-hardware) | Use its keyed 10-pin UEXT cable. The BME280 measures temperature, humidity and pressure. The CCS811B reports estimated CO₂ and total VOCs. |
| RJ45 Ethernet cable | Connect **LAN1** to a DHCP-enabled network that can reach Home Assistant. |
| USB-C data cable | Connect the P4-PC **USB Serial/JTAG** port to the Windows or Linux computer for power and programming. |
| Home Assistant and Tessera Screen Manager | Home Assistant OS can install Screen Manager through the App store. For Home Assistant Container, see the [Tessera Docker guide](https://github.com/MaxGramser/homeassistant_espscreen/blob/7fedd8509aa0a653bdfe4542b7ec194c8eff7d22/docs/DOCKER.md). |

The V2 LCD is a display-only panel. Choose pages from Home Assistant or use the page-rotation automation below.

## Connect the hardware

1. Disconnect power before fitting the display ribbon or MOD-ENV cable. Open both FFC latches, insert the ribbon squarely with its exposed contacts facing the connector contacts, and close both latches.
2. Connect MOD-ENV to the P4-PC's **UEXT** header with the keyed cable. The profile uses SDA GPIO22 and SCL GPIO23. MOD-ENV uses I²C addresses `0x77` for BME280 and `0x5A` for CCS811B.
3. Connect Ethernet to **LAN1**. Connect the USB-C data cable last.

![P4-PC connected to the LCD, MOD-ENV, Ethernet and USB-C](images/hardware-setup.png)

[Original hardware photo for reading connector labels](images/hardware-connector-reference.jpg)

## Flash the prebuilt firmware

Use the [factory image](binaries/olimex-p4-pc-tessera-demo.factory.bin) for the initial USB flash. It contains the bootloader, partition table, initial OTA metadata, and application at their required offsets. Flashing replaces the board's installed firmware and partition table. Back up flash data you need to keep.

The factory image is a **trusted-LAN demo**. Its ESPHome API uses unencrypted local connections and requires no pairing key. Use **Build from source** below to make a unit-specific image with an encrypted API and password-protected OTA updates. Keep the demo device on a trusted local network.

For tooling that requires separate images, use [binaries/flash_args](binaries/flash_args) and the component files alongside it. Run `python -m esptool --chip esp32p4 --port PORT write-flash '@flash_args'` from inside `binaries`, substituting your serial port. Either flash method installs the same demo profile.

Run the commands from this package's top-level directory. Install Python first if needed.

### Windows PowerShell

1. Plug in the board and find its COM port in **Device Manager → Ports (COM & LPT)**. Close any serial monitor using it.
2. Run the following, replacing `COM7` with the port you found.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install esptool==5.6.0
Get-FileHash .\binaries\olimex-p4-pc-tessera-demo.factory.bin -Algorithm SHA256
.\.venv\Scripts\python.exe -m esptool --chip esp32p4 --port COM7 flash-id
.\.venv\Scripts\python.exe -m esptool --chip esp32p4 --port COM7 --baud 460800 write-flash 0x0 .\binaries\olimex-p4-pc-tessera-demo.factory.bin
```

### Linux

1. Find the port before and after connecting the board with `ls /dev/ttyACM*`. The examples use `/dev/ttyACM0`. Give your account access to the serial port if needed, typically by joining `dialout` on Debian or Ubuntu and signing out and back in.
2. With Python 3.13 and its `venv` support installed, run the following.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install esptool==5.6.0
sha256sum -c binaries/SHA256SUMS
.venv/bin/python -m esptool --chip esp32p4 --port /dev/ttyACM0 flash-id
.venv/bin/python -m esptool --chip esp32p4 --port /dev/ttyACM0 --baud 460800 write-flash 0x0 binaries/olimex-p4-pc-tessera-demo.factory.bin
```

Compare the Windows hash with [SHA256SUMS](binaries/SHA256SUMS). `flash-id` should report an ESP32-P4 with 16 MB flash and pre-v3 silicon. If automatic bootloader entry is unavailable, hold **BOOT1**, press and release **RST1**, then release **BOOT1** and run the flash command again. When the flash verifies, the board reboots and Tessera displays its Home Assistant connection screen. [Espressif flash and boot mode documentation](https://docs.espressif.com/projects/esptool/en/latest/esp32p4/advanced-topics/boot-mode-selection.html)

## Pair with Home Assistant

1. Open **Settings → Devices & services → Integrations**. Under **Discovered**, select **Add** for **Olimex P4-PC**. If discovery is unavailable, select **Add integration → ESPHome** and enter the board's DHCP address from your router. The ESPHome API port is `6053`.
2. Finish the pairing dialog. For the encrypted source build, supply the `api_encryption_key` from your own `source/checkout/secrets.yaml` when Home Assistant prompts for it.
3. Open the device in the ESPHome integration to confirm the MOD-ENV entities appear. Allow at least a minute for the first gas sensor reading. The estimated CO₂ value is derived from VOC readings.

![Home Assistant discovers the existing Olimex P4-PC ESPHome device](images/01-esphome-discovery.png)

## Install Tessera Screen Manager

1. In Home Assistant OS, open **Settings → Apps → App store → ⋮ → Repositories**. Add `https://github.com/MaxGramser/homeassistant_espscreen`.

   ![Add the Tessera repository in the Home Assistant App store](images/02-add-repository.jpg)

2. Find **Tessera Screen Manager** in the App store and select **Install**.

   ![Tessera Screen Manager listed in the App store](images/03-install-tessera.jpg)

3. Start the app, enable **Start on boot** and **Show in sidebar**, then select **Open Web UI**. Leave the app running to deliver the screen's layout and current entity states.

   ![Tessera Screen Manager app controls](images/04-screen-manager.jpg)

4. Open **Tessera → Screens → Olimex P4-PC** and select **Layout**. Use the existing paired screen. Search the **Library** for room humidity, air pressure, estimated CO₂ or room temperature. Add the tiles, choose sizes and meter styles, then select **Save & send**. To add another page, select **Add page**, populate it, and send the layout again.

   ![Tessera layout editor with sensor tiles and the sent status](images/05-configure-layout.jpg)

The screen supports a 2 × 2 landscape layout. To make a meter easier to read, open its tile settings and choose **Ring**, **Bar**, or **Tape**. For a color-coded estimated CO₂ trend, try a custom 400–2,000 ppm range and three segments with thresholds at 800 and 1,500 ppm. [Tessera meter documentation](source/docs/METER.md)

## Rotate dashboard pages automatically

1. Create at least two pages in Tessera and select **Save & send**.
2. In Home Assistant go to **Settings → Automations & scenes → Create automation → Create new automation**.
3. Open **⋮ → Edit in YAML**, paste the contents of [page-rotation.yaml](page-rotation.yaml), and select **Save**.
4. If you have more than two pages, change `% 2` to `% 3`, `% 4` or the total number of pages. If you changed the ESPHome device name, find its `show_page` action under **Developer Tools → Actions** and use that action name in the automation. To select a page manually, run the action with `page: "2"`.

![Temperature meter on the second Tessera page](images/temperature-page.png)

## Build from source

The [source directory](source/) is a complete Tessera source snapshot with the Olimex profiles already applied. The Home Assistant app is available separately via the App store steps above. The source includes the upstream [license](source/LICENSE) and [notices](source/NOTICE).

Use Python **3.13**, Git, and an internet connection for the ESPHome and ESP-IDF dependencies. The first compilation downloads the ESP32-P4 toolchain and can take several minutes. On Windows, a short extraction path such as `C:\tessera` keeps ESP-IDF paths manageable. On Debian or Ubuntu, install `git` and `build-essential` if needed and use a Python 3.13 installation with `venv` support.

### Windows PowerShell

```powershell
Set-Location source
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install esphome==2026.11.2
.\.venv\Scripts\python.exe -c "from pathlib import Path; import base64, secrets; Path('checkout/secrets.yaml').open('x', encoding='utf-8').write('api_encryption_key: ' + base64.b64encode(secrets.token_bytes(32)).decode() + '\n' + 'ota_password: ' + secrets.token_hex(24) + '\n')"
.\.venv\Scripts\esphome.exe compile checkout/olimex-p4-pc.yaml
.\.venv\Scripts\esphome.exe upload checkout/olimex-p4-pc.yaml --device COM7
```

### Linux

```bash
cd source
python3.13 -m venv .venv
.venv/bin/python -m pip install esphome==2026.11.2
.venv/bin/python -c "from pathlib import Path; import base64, secrets; Path('checkout/secrets.yaml').open('x', encoding='utf-8').write('api_encryption_key: ' + base64.b64encode(secrets.token_bytes(32)).decode() + '\n' + 'ota_password: ' + secrets.token_hex(24) + '\n')"
.venv/bin/esphome compile checkout/olimex-p4-pc.yaml
.venv/bin/esphome upload checkout/olimex-p4-pc.yaml --device /dev/ttyACM0
```

Use your actual serial port in the upload command. Generate `checkout/secrets.yaml` once and keep it for later updates. Use the `api_encryption_key` in the ESPHome integration, and reconfigure that integration if you switch from the demo image to the encrypted build. After the first USB upload of the encrypted build, `esphome upload checkout/olimex-p4-pc.yaml --device BOARD_IPV4` updates it over Ethernet with the same secrets. To build the exact demo configuration, use `checkout/olimex-p4-pc-demo.yaml` in the compile command. The merged image is normally written to `checkout/.esphome/build/olimex-p4-pc/build/firmware.factory.bin`.

## Apply the patch to Tessera upstream

From this package's top-level directory, run the following in PowerShell or a Linux shell. The patch targets the exact Tessera commit below and includes both checkout profiles, the Olimex panel configuration, and the RGB888 output conversion.

```sh
git clone https://github.com/MaxGramser/homeassistant_espscreen.git tessera-upstream
git -C tessera-upstream checkout --detach 7fedd8509aa0a653bdfe4542b7ec194c8eff7d22
git -C tessera-upstream apply --check ../olimex-p4-pc-tessera.patch
git -C tessera-upstream apply ../olimex-p4-pc-tessera.patch
```

Follow **Build from source** from inside `tessera-upstream` in place of `source`. [Pinned upstream source](https://github.com/MaxGramser/homeassistant_espscreen/tree/7fedd8509aa0a653bdfe4542b7ec194c8eff7d22) · [Olimex firmware patch](olimex-p4-pc-tessera.patch)
