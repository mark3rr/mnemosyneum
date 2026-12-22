# Hardware Reference — Waveshare ESP32-C6-Touch-LCD-1.47

**Verification method:** every fact below was cross-checked against the
official Waveshare schematic PDF (net list, component designators) and
Waveshare's own shipped ESP-IDF factory-demo source code, not guessed
from the product name or similar-looking boards. Anything that could not
be verified this way is explicitly flagged as unverified — do not treat
those as fact.

Primary sources:
- https://docs.waveshare.com/ESP32-C6-Touch-LCD-1.47
- https://docs.waveshare.com/ESP32-C6-Touch-LCD-1.47/Resources-And-Documents
- Official schematic PDF: `ESP32-C6-Touch-LCD-1.47-Schematic.pdf`
  (linked from the docs page above)
- Official demo archive (ESP-IDF + Arduino examples + BSP source):
  `https://files.waveshare.com/wiki/ESP32-C6-Touch-LCD-1.47/ESP32-C6-Touch-LCD-1.47-Demo.zip`
- Datasheets: JD9853 (display), AXS5106L (touch), QMI8658A (IMU), ETA6098
  (charger) — all linked from the docs page or `files.waveshare.com`.

There is **no dedicated official Waveshare GitHub repository** for this
board — all official example code ships only as the zip archive above.
Third-party GitHub repos exist but were not used as a source here.

## SoC

- **ESP32-C6FH8** (RISC-V, Wi-Fi 6 2.4 GHz, BLE 5, 802.15.4)
- **Flash:** 8 MB in-package
- **PSRAM:** none (ESP32-C6 FH-series has no PSRAM SKU — inferred from
  Espressif's part numbering, not an explicit Waveshare statement)
- RAM: 512 KB HP SRAM, 16 KB LP SRAM; 320 KB ROM

## USB

**Native ESP32-C6 USB-Serial-JTAG — no external USB-UART bridge chip.**
GPIO12 (D−) / GPIO13 (D+) go through two 22 Ω series resistors straight to
the USB-C connector. Confirmed: no CP2102/CH340/FT232-class chip anywhere
in the schematic BOM. This matches what we observed locally: the board
enumerates on macOS as an Espressif USB JTAG/serial device
(VID `0x303a`) at `/dev/cu.usbmodemXXXX`, no driver needed.

## Display

| Property | Value |
|---|---|
| Controller IC | JD9853 (ST7789-command-compatible) |
| Resolution | 172 × 320, IPS |
| Interface | 4-wire SPI, write-only, shared SPI2_HOST bus with the microSD slot |
| SCLK | GPIO1 |
| MOSI/SDA | GPIO2 |
| CS | GPIO14 |
| DC | GPIO15 (strapping pin — see caveats) |
| RST | GPIO22 |
| Backlight (BL) | GPIO23 |
| Pixel clock | 80 MHz |
| Color order | RGB (`LCD_RGB_ELEMENT_ORDER_RGB`); COLMOD = `0x05` (RGB565) |
| Default orientation | Rotation 0 = portrait, 172 wide × 320 tall |
| Column offset | 34 px (`set_gap(34, 0)`) — required or the image shifts |
| LVGL requirement | `CONFIG_LV_COLOR_16_SWAP=y` (byte swap) is required for correct colors |

At rotation 0 the official BSP uses `mirror(false, false)`, no `swap_xy`,
and `invert_color(true)`.

## Touch controller — AXS5106L

| Property | Value |
|---|---|
| Interface | I2C, address **0x63** (7-bit) |
| SDA | GPIO18 (shared bus with the IMU) |
| SCL | GPIO19 (shared bus with the IMU) |
| RST | GPIO20, active-low pulse (10 ms low, then high) |
| INT | GPIO21, active-low, falling-edge (`GPIO_INTR_NEGEDGE`) |
| Init sequence | none — Waveshare's driver resets the chip and reads directly, no register init table |
| Data registers used | point count `0x01` (low nibble); point 1 X/Y `0x03–0x06`; point 2 X/Y `0x09–0x0C`; 12-bit coordinates, up to 2 touch points |
| Coordinate mapping at rotation 0 | `swap_xy=0, mirror_x=1, mirror_y=0` — **X must be mirrored**, no axis swap, to align with the display's default portrait orientation |

The chip physically lives on the display module (behind the 17-pin FPC
connector `J3`), not on the main PCB.

**Not verified:** the AXS5106L's full register map beyond the 5 registers
Waveshare's own driver actually reads — the datasheet PDF text could not
be machine-extracted. This doesn't block firmware work since the driver
only needs those 5 registers, but don't assume more of the chip than
that without further research.

## Backlight

GPIO23, PWM via ESP-IDF LEDC (timer 0 / channel 0, low-speed mode, 10-bit
duty, 5 kHz). Functionally active-high: higher duty = brighter. Drives an
NPN transistor (SS8050) that sinks the backlight LED's cathode to GND —
you are not driving the LED directly from the GPIO.

## IMU — QMI8658A

| Property | Value |
|---|---|
| Interface | I2C, address **0x6B** (SA0 pin tied to GND on this board) |
| SDA | GPIO18 (same bus as touch) |
| SCL | GPIO19 (same bus as touch) |
| INT1 | GPIO5 (strapping pin — see caveats) |
| INT2 | GPIO6 |
| Init sequence (as used by Waveshare's demo) | WHO_AM_I check expects `0x05`; `RESET=0xB0` → wait 10 ms → `CTRL1=0x40` (auto-increment) → `CTRL7=0x03` (enable accel+gyro) → `CTRL2=0x95` (accel ±4g, 250 Hz) → `CTRL3=0xD5` (gyro ±512 dps, 250 Hz) |

## Battery / power management

| Property | Value |
|---|---|
| Charging IC | ETA6098 (2.5 A switching Li-ion charger), fast-charge current set by `R18=82 kΩ` on ISET |
| 3.3 V regulator | ME6217C33M5G |
| Power-path protection | AO3401 P-MOSFET (Q1) + MBR230LSFT1G Schottky (D1) on VBUS↔VSYS |
| Battery voltage sensing | **GPIO0** (ADC1_CH0, `ADC_ATTEN_DB_12`), via a resistor divider **R21 = 200 kΩ (VBAT side) / R22 = 100 kΩ (GND side)** → ratio 1/3, so **VBAT = 3 × V(GPIO0)**. This matches Waveshare's own documented formula. |
| Charge-status GPIO | **None** — the ETA6098's STAT pin drives an on-board LED directly; it is not wired to any ESP32-C6 GPIO. The firmware cannot read charge status, only battery voltage. |
| Battery connector | **Not verifiable from the schematic** — no connector reference designator was found in the extracted net list for VBAT/GND. Check the physical board / Waveshare's product photos before selecting a mating connector. Do not guess a pinout. |

Given only a raw voltage measurement (no fuel-gauge IC), a percentage
derived from voltage is an approximation, not a precise reading — see
"Battery percentage caveats" below.

### Battery percentage caveats

There is no dedicated fuel-gauge chip. The firmware converts the raw ADC
voltage to an approximate percentage using a simple 1S Li-ion discharge
curve mapping (e.g. ~3.3 V ≈ 0%, ~4.2 V ≈ 100%, with a non-linear curve
in between since Li-ion voltage sag isn't linear). This is inherently
imprecise (±10–15% is realistic under load/temperature variation) — the
UI should present it as a coarse indicator (a battery icon with a few
levels), not a precise "73.4%"-style readout that implies false accuracy.

## Buttons

| Button | GPIO | Notes |
|---|---|---|
| BOOT | GPIO9 | strapping pin (download-boot mode); 10 kΩ pull-up, active-low |
| RESET | EN/CHIP_PU (not a numbered GPIO) | hardware reset only, 10 kΩ pull-up + 100 nF cap |

## microSD / TF card

| Property | Value |
|---|---|
| Interface | SPI (not 4-bit SDMMC), shares SPI2_HOST with the LCD |
| SCLK | GPIO1 (shared with LCD) |
| MOSI | GPIO2 (shared with LCD) |
| MISO | GPIO3 (SD-only, LCD doesn't use MISO) |
| CS | GPIO4 (SD-only, strapping pin — see caveats) |
| Mount method (official demo) | `esp_vfs_fat_sdspi_mount()`, `host.slot = SPI2_HOST` |

## I2C / SPI bus sharing

- **One shared I2C bus** (GPIO18 SDA / GPIO19 SCL) for both the touch
  controller and the IMU, plus broken out to the 22-pin expansion header
  `H1`. 10 kΩ external pull-ups (R11/R12) plus internal pull-ups also
  enabled in the official driver config.
- **One shared SPI bus** (SPI2_HOST: GPIO1 SCLK / GPIO2 MOSI) for the LCD
  and the microSD card, differentiated by separate CS lines (LCD =
  GPIO14, SD = GPIO4). MISO (GPIO3) is only used by the SD card.

## Other GPIOs

- UART0 TX/RX = GPIO16/GPIO17 — broken out to header `H1` only, **not**
  on the USB port (the USB port carries native USB-Serial-JTAG instead).
- GPIO7 and GPIO8 are free/unused on-board, broken out to `H1`. GPIO8 is
  also a strapping pin.
- 22-pin expansion header `H1` exposes: VBUS, GND, IO1-4, IMU INT1/2,
  EN(reset), IO7, IO8, BOOT, VBAT, 3V3, I2C SDA/SCL, USB D+/D−, BAT_ADC.
  **The exact physical pin-1→22 order on the connector is not confirmed**
  from the extracted schematic text — verify visually against the
  schematic image before wiring anything to this header.

## Strapping-pin caveats

These GPIOs affect ESP32-C6 boot mode / are otherwise sensitive at reset:
**GPIO4** (SD CS), **GPIO5** (IMU INT1), **GPIO8** (free/header),
**GPIO9** (BOOT button), **GPIO15** (LCD DC). Avoid driving these to
non-default levels during early boot / deep-sleep entry unless you
understand the consequences for boot mode selection.

## ESP-IDF / LVGL versions used by the official examples

- ESP-IDF: `>=5.1` (this project uses the newer v5.5.5 LTS-track release —
  compatible, no known conflicts found)
- LVGL: `^8.4.0` (pinned/tested version; the display glue code has a
  `LVGL_VERSION_MAJOR >= 9` branch, so it's *written* to tolerate LVGL 9,
  but 8.4.0 is what Waveshare actually ships and tests)
- Component deps used by the official demo: `espressif/esp_lcd_touch
  ^1.1.2`, `espressif/esp_lvgl_port ^2.5.0`, `espressif/button ^4.1.0`

## Official example projects (all in one zip archive)

`ESP32-C6-Touch-LCD-1.47-Demo.zip`, containing:

**ESP-IDF/**
- `01_factory` — the peripheral bring-up / "factory test" firmware.
  Initializes Wi-Fi (soft-AP "WSTEST"), battery ADC, QMI8658, shared SPI
  bus, display+touch+LVGL, and SD card; runs a touch-drawing test
  (dismissed with the BOOT button), then an LVGL tileview UI. **This is
  the example to build first for hardware validation.**
- `02_sd_card_test` — isolated SD card test
- `03_lvgl_example` — general LVGL widget/benchmark/stress/music demos
- `04_lvgl_image` — LVGL image decode demo

**Arduino/examples/** — not used by this project (ESP-IDF only per
project decision), but present for reference: hello-world, QMI8658
output, SD card test, LVGL v8 demo, battery demo, brightness demo, QMI8658
+ LVGL demo, image demo.

## Build gotchas found in the official config

1. Console output: primary on UART0 (GPIO16/17, header-only) **and**
   secondary on native USB-Serial-JTAG — so `idf.py monitor` over the
   USB-C port works even though UART0 physically isn't on that port.
2. `CONFIG_LV_COLOR_16_SWAP=y` must be set or on-screen colors are wrong
   — easy to lose if copying BSP code into a fresh sdkconfig.
3. Naming inconsistency between SDKs: the touch driver header is
   `esp_lcd_touch_axs5106.h` in ESP-IDF but `esp_lcd_touch_axs5106l.h`
   (trailing "l") in the Arduino library — don't mix them up.

## Summary pin table

| Function | GPIO | Notes |
|---|---|---|
| Battery ADC | GPIO0 | ADC1_CH0, divider ×3 |
| SPI SCLK (LCD + SD) | GPIO1 | shared |
| SPI MOSI (LCD + SD) | GPIO2 | shared |
| SPI MISO (SD only) | GPIO3 | |
| SD CS | GPIO4 | strapping pin |
| IMU INT1 | GPIO5 | strapping pin |
| IMU INT2 | GPIO6 | |
| free / header | GPIO7 | |
| free / header | GPIO8 | strapping pin |
| BOOT button | GPIO9 | strapping pin, active-low |
| USB D− | GPIO12 | native USB-Serial-JTAG |
| USB D+ | GPIO13 | native USB-Serial-JTAG |
| LCD CS | GPIO14 | |
| LCD DC | GPIO15 | strapping pin |
| UART0 TX | GPIO16 | header only |
| UART0 RX | GPIO17 | header only |
| I2C SDA (touch + IMU) | GPIO18 | shared |
| I2C SCL (touch + IMU) | GPIO19 | shared |
| Touch RST | GPIO20 | |
| Touch INT | GPIO21 | active-low |
| LCD RST | GPIO22 | |
| LCD Backlight | GPIO23 | PWM (LEDC) |
| Reset button | EN/CHIP_PU | not a GPIO number |

**I2C addresses:** AXS5106L (touch) = `0x63`, QMI8658A (IMU) = `0x6B`.

## Explicitly unverified — do not treat as fact

1. Battery connector physical type/pinout (no connector designator found
   in the schematic net list)
2. Full AXS5106L register map beyond the 5 registers actually used
3. Full JD9853 datasheet text (the actual init sequence used in
   production firmware *was* recovered from source and is listed above)
4. Exact physical pin-1→22 order of the `H1` expansion header
5. Any Waveshare "Working with ESP-IDF" prose guide — the docs subpage
   was unreachable (403/404) at research time; build steps above are the
   standard ESP-IDF workflow, not a verbatim Waveshare quote
6. PSRAM absence (inferred from the SoC part number, not an explicit
   Waveshare statement)
