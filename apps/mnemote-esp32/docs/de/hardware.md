# Hardware-Referenz — Waveshare ESP32-C6-Touch-LCD-1.47

**Verifikationsmethode:** Jede Angabe unten wurde gegen den offiziellen
Waveshare-Schaltplan (PDF, Netzliste, Bauteilbezeichner) und Waveshares
eigenen mitgelieferten ESP-IDF-Factory-Demo-Quellcode geprüft — nicht
anhand des Produktnamens oder ähnlicher Boards geraten. Was sich so nicht
verifizieren ließ, ist unten explizit als unverifiziert markiert und darf
nicht als gesichert gelten.

Primärquellen:
- https://docs.waveshare.com/ESP32-C6-Touch-LCD-1.47
- https://docs.waveshare.com/ESP32-C6-Touch-LCD-1.47/Resources-And-Documents
- Offizieller Schaltplan (PDF): `ESP32-C6-Touch-LCD-1.47-Schematic.pdf`
  (verlinkt von obiger Doku-Seite)
- Offizielles Demo-Archiv (ESP-IDF- + Arduino-Beispiele + BSP-Quellcode):
  `https://files.waveshare.com/wiki/ESP32-C6-Touch-LCD-1.47/ESP32-C6-Touch-LCD-1.47-Demo.zip`
- Datenblätter: JD9853 (Display), AXS5106L (Touch), QMI8658A (IMU),
  ETA6098 (Ladeelektronik) — alle von der Doku-Seite bzw. von
  `files.waveshare.com` verlinkt.

Es gibt **kein eigenes offizielles Waveshare-GitHub-Repository** für
dieses Board — der gesamte offizielle Beispielcode wird ausschließlich
über obiges Zip-Archiv bereitgestellt. Es existieren Drittanbieter-Repos
auf GitHub, diese wurden hier aber nicht als Quelle verwendet.

## SoC

- **ESP32-C6FH8** (RISC-V, Wi-Fi 6 2,4 GHz, BLE 5, 802.15.4)
- **Flash:** 8 MB, im Gehäuse
- **PSRAM:** keins (die ESP32-C6-FH-Serie hat keine PSRAM-Variante —
  abgeleitet aus Espressifs Typenbezeichnung, keine explizite
  Waveshare-Aussage)
- RAM: 512 KB HP-SRAM, 16 KB LP-SRAM; 320 KB ROM

## USB

**Native ESP32-C6 USB-Serial-JTAG — kein externer USB-UART-Chip.**
GPIO12 (D−) / GPIO13 (D+) führen über zwei 22-Ω-Serienwiderstände direkt
zum USB-C-Anschluss. Bestätigt: kein CP2102-/CH340-/FT232-artiger Chip im
gesamten Schaltplan-BOM vorhanden. Deckt sich mit der lokalen Beobachtung:
Das Board meldet sich unter macOS als Espressif-USB-JTAG/Serial-Gerät
(VID `0x303a`) unter `/dev/cu.usbmodemXXXX`, kein Treiber nötig.

## Display

| Eigenschaft | Wert |
|---|---|
| Controller-IC | JD9853 (ST7789-Befehlssatz-kompatibel) |
| Auflösung | 172 × 320, IPS |
| Schnittstelle | 4-Wire-SPI, nur Schreiben, gemeinsamer SPI2_HOST-Bus mit dem microSD-Slot |
| SCLK | GPIO1 |
| MOSI/SDA | GPIO2 |
| CS | GPIO14 |
| DC | GPIO15 (Strapping-Pin — siehe Hinweise) |
| RST | GPIO22 |
| Backlight (BL) | GPIO23 |
| Pixeltakt | 80 MHz |
| Farbreihenfolge | RGB (`LCD_RGB_ELEMENT_ORDER_RGB`); COLMOD = `0x05` (RGB565) |
| Standardorientierung | Rotation 0 = Hochformat, 172 breit × 320 hoch |
| Spaltenversatz | 34 px (`set_gap(34, 0)`) — erforderlich, sonst verschiebt sich das Bild |
| LVGL-Anforderung | `CONFIG_LV_COLOR_16_SWAP=y` (Byte-Swap) ist für korrekte Farben nötig |

Bei Rotation 0 verwendet das offizielle BSP `mirror(false, false)`, kein
`swap_xy`, sowie `invert_color(true)`.

## Touch-Controller — AXS5106L

| Eigenschaft | Wert |
|---|---|
| Schnittstelle | I2C, Adresse **0x63** (7-bit) |
| SDA | GPIO18 (gemeinsamer Bus mit dem IMU) |
| SCL | GPIO19 (gemeinsamer Bus mit dem IMU) |
| RST | GPIO20, aktiv-low-Puls (10 ms low, dann high) |
| INT | GPIO21, aktiv-low, fallende Flanke (`GPIO_INTR_NEGEDGE`) |
| Init-Sequenz | keine — Waveshares Treiber setzt den Chip zurück und liest direkt, keine Register-Init-Tabelle |
| Verwendete Datenregister | Punktanzahl `0x01` (unteres Nibble); Punkt 1 X/Y `0x03–0x06`; Punkt 2 X/Y `0x09–0x0C`; 12-bit-Koordinaten, bis zu 2 Touchpunkte |
| Koordinatenzuordnung bei Rotation 0 | `swap_xy=0, mirror_x=1, mirror_y=0` — **X muss gespiegelt werden**, kein Achsentausch, um mit der Standard-Hochformat-Orientierung des Displays übereinzustimmen |

Der Chip sitzt physisch auf dem Display-Modul (hinter dem 17-poligen
FPC-Steckverbinder `J3`), nicht auf der Hauptplatine.

**Nicht verifiziert:** die vollständige Registerkarte des AXS5106L über
die 5 Register hinaus, die Waveshares eigener Treiber tatsächlich liest —
der Datenblatt-PDF-Text ließ sich nicht maschinell extrahieren. Das
blockiert die Firmware-Arbeit nicht, da der Treiber nur diese 5 Register
benötigt, aber ohne weitere Recherche sollte nicht mehr über den Chip
angenommen werden.

## Backlight

GPIO23, PWM über ESP-IDF LEDC (Timer 0 / Kanal 0, Low-Speed-Modus,
10-Bit-Duty, 5 kHz). Funktional aktiv-high: höherer Duty = heller.
Steuert einen NPN-Transistor (SS8050) an, der die Kathode der
Backlight-LED gegen GND schaltet — die LED wird nicht direkt vom GPIO
angesteuert.

## IMU — QMI8658A

| Eigenschaft | Wert |
|---|---|
| Schnittstelle | I2C, Adresse **0x6B** (SA0-Pin auf diesem Board auf GND) |
| SDA | GPIO18 (gleicher Bus wie Touch) |
| SCL | GPIO19 (gleicher Bus wie Touch) |
| INT1 | GPIO5 (Strapping-Pin — siehe Hinweise) |
| INT2 | GPIO6 |
| Init-Sequenz (laut Waveshare-Demo) | WHO_AM_I erwartet `0x05`; `RESET=0xB0` → 10 ms warten → `CTRL1=0x40` (Auto-Increment) → `CTRL7=0x03` (Accel+Gyro aktivieren) → `CTRL2=0x95` (Accel ±4g, 250 Hz) → `CTRL3=0xD5` (Gyro ±512 dps, 250 Hz) |

## Akku / Power Management

| Eigenschaft | Wert |
|---|---|
| Lade-IC | ETA6098 (2,5-A-Schaltregler-Li-Ion-Lader), Schnelllade-Strom über `R18=82 kΩ` an ISET eingestellt |
| 3,3-V-Regler | ME6217C33M5G |
| Power-Path-Schutz | AO3401 P-MOSFET (Q1) + MBR230LSFT1G-Schottky (D1) auf VBUS↔VSYS |
| Akkuspannungsmessung | **GPIO0** (ADC1_CH0, `ADC_ATTEN_DB_12`), über Spannungsteiler **R21 = 200 kΩ (VBAT-Seite) / R22 = 100 kΩ (GND-Seite)** → Verhältnis 1/3, also **VBAT = 3 × V(GPIO0)**. Entspricht exakt Waveshares eigener dokumentierter Formel. |
| Ladestatus-GPIO | **Keins** — der STAT-Pin des ETA6098 steuert direkt eine LED auf der Platine; er ist mit keinem ESP32-C6-GPIO verbunden. Die Firmware kann den Ladestatus nicht auslesen, nur die Akkuspannung. |
| Akku-Steckverbinder | **Aus dem Schaltplan nicht verifizierbar** — in der extrahierten Netzliste für VBAT/GND wurde kein Steckverbinder-Bezeichner gefunden. Vor der Wahl eines passenden Steckers das physische Board bzw. Waveshares Produktfotos prüfen. Keine Pinbelegung raten. |

Da kein Fuel-Gauge-IC vorhanden ist, ist eine aus der Spannung
abgeleitete Prozentangabe eine Näherung, keine präzise Messung — siehe
"Einschränkungen der Akku-Prozentanzeige" unten.

### Einschränkungen der Akku-Prozentanzeige

Es gibt keinen dedizierten Fuel-Gauge-Chip. Die Firmware rechnet die rohe
ADC-Spannung über eine einfache 1S-Li-Ion-Entladekurve in eine
Näherungs-Prozentangabe um (z. B. ~3,3 V ≈ 0 %, ~4,2 V ≈ 100 %, dazwischen
nichtlinear, da der Spannungsabfall bei Li-Ion nicht linear ist). Das ist
grundsätzlich ungenau (±10–15 % sind unter Last-/Temperaturschwankungen
realistisch) — die UI sollte dies als groben Indikator darstellen (ein
Akkusymbol mit wenigen Stufen), nicht als präzise "73,4 %"-Anzeige, die
eine falsche Genauigkeit suggeriert.

## Taster

| Taster | GPIO | Hinweise |
|---|---|---|
| BOOT | GPIO9 | Strapping-Pin (Download-Boot-Modus); 10-kΩ-Pull-up, aktiv-low |
| RESET | EN/CHIP_PU (keine GPIO-Nummer) | reiner Hardware-Reset, 10-kΩ-Pull-up + 100-nF-Kondensator |

## microSD / TF-Karte

| Eigenschaft | Wert |
|---|---|
| Schnittstelle | SPI (nicht 4-Bit-SDMMC), teilt sich SPI2_HOST mit dem LCD |
| SCLK | GPIO1 (gemeinsam mit LCD) |
| MOSI | GPIO2 (gemeinsam mit LCD) |
| MISO | GPIO3 (nur SD, LCD nutzt kein MISO) |
| CS | GPIO4 (nur SD, Strapping-Pin — siehe Hinweise) |
| Mount-Methode (offizielle Demo) | `esp_vfs_fat_sdspi_mount()`, `host.slot = SPI2_HOST` |

## Gemeinsame I2C-/SPI-Busse

- **Ein gemeinsamer I2C-Bus** (GPIO18 SDA / GPIO19 SCL) für Touch-Controller
  und IMU, zusätzlich auf den 22-poligen Erweiterungsheader `H1`
  herausgeführt. 10-kΩ-externe Pull-ups (R11/R12) plus im offiziellen
  Treiber zusätzlich aktivierte interne Pull-ups.
- **Ein gemeinsamer SPI-Bus** (SPI2_HOST: GPIO1 SCLK / GPIO2 MOSI) für LCD
  und microSD-Karte, unterschieden über separate CS-Leitungen (LCD =
  GPIO14, SD = GPIO4). MISO (GPIO3) wird nur von der SD-Karte genutzt.

## Weitere GPIOs

- UART0 TX/RX = GPIO16/GPIO17 — nur auf Header `H1` herausgeführt,
  **nicht** am USB-Port (dieser führt stattdessen natives
  USB-Serial-JTAG).
- GPIO7 und GPIO8 sind auf der Platine frei/unbenutzt, auf `H1`
  herausgeführt. GPIO8 ist zusätzlich ein Strapping-Pin.
- Der 22-polige Erweiterungsheader `H1` führt heraus: VBUS, GND, IO1-4,
  IMU INT1/2, EN(Reset), IO7, IO8, BOOT, VBAT, 3V3, I2C SDA/SCL,
  USB D+/D−, BAT_ADC. **Die genaue physische Pin-1→22-Reihenfolge am
  Steckverbinder ist aus dem extrahierten Schaltplan-Text nicht
  gesichert** — vor jeglicher Verkabelung an diesem Header visuell gegen
  das Schaltplanbild prüfen.

## Hinweise zu Strapping-Pins

Diese GPIOs beeinflussen den ESP32-C6-Bootmodus bzw. sind beim Reset
anderweitig sensibel: **GPIO4** (SD CS), **GPIO5** (IMU INT1), **GPIO8**
(frei/Header), **GPIO9** (BOOT-Taster), **GPIO15** (LCD DC). Diese GPIOs
während des frühen Boots bzw. beim Eintritt in Deep Sleep nicht auf
untypische Pegel legen, ohne die Auswirkungen auf die Bootmodus-Wahl zu
verstehen.

## Von den offiziellen Beispielen verwendete ESP-IDF-/LVGL-Versionen

- ESP-IDF: `>=5.1` (dieses Projekt nutzt die neuere v5.5.5-LTS-Version —
  kompatibel, keine bekannten Konflikte gefunden)
- LVGL: `^8.4.0` (gepinnte/getestete Version; der Display-Glue-Code hat
  einen `LVGL_VERSION_MAJOR >= 9`-Zweig, ist also *vorbereitet* für
  LVGL 9, aber 8.4.0 ist das, was Waveshare tatsächlich ausliefert und
  testet)
- Von der offiziellen Demo genutzte Komponentenabhängigkeiten:
  `espressif/esp_lcd_touch ^1.1.2`, `espressif/esp_lvgl_port ^2.5.0`,
  `espressif/button ^4.1.0`

## Offizielle Beispielprojekte (alle in einem Zip-Archiv)

`ESP32-C6-Touch-LCD-1.47-Demo.zip`, enthält:

**ESP-IDF/**
- `01_factory` — die Peripherie-Bringup-/"Factory-Test"-Firmware.
  Initialisiert WLAN (Soft-AP "WSTEST"), Akku-ADC, QMI8658, gemeinsamen
  SPI-Bus, Display+Touch+LVGL sowie SD-Karte; führt einen
  Touch-Zeichentest aus (mit BOOT-Taster beendbar), danach eine
  LVGL-Tileview-UI. **Dies ist das Beispiel, das zuerst für die
  Hardware-Verifikation gebaut werden sollte.**
- `02_sd_card_test` — isolierter SD-Karten-Test
- `03_lvgl_example` — allgemeine LVGL-Widget-/Benchmark-/Stress-/Musik-Demos
- `04_lvgl_image` — LVGL-Bild-Decode-Demo

**Arduino/examples/** — für dieses Projekt nicht verwendet (laut
Projektentscheidung ausschließlich ESP-IDF), aber als Referenz vorhanden:
Hello-World, QMI8658-Ausgabe, SD-Kartentest, LVGL-v8-Demo, Akku-Demo,
Helligkeits-Demo, QMI8658+LVGL-Demo, Bild-Demo.

## Build-Besonderheiten aus der offiziellen Konfiguration

1. Konsolenausgabe: primär über UART0 (GPIO16/17, nur Header) **und**
   sekundär über natives USB-Serial-JTAG — daher funktioniert
   `idf.py monitor` über den USB-C-Port, obwohl UART0 physisch nicht an
   diesem Port anliegt.
2. `CONFIG_LV_COLOR_16_SWAP=y` muss gesetzt sein, sonst sind die Farben
   auf dem Bildschirm falsch — geht leicht verloren, wenn BSP-Code in ein
   frisches sdkconfig kopiert wird.
3. Namensinkonsistenz zwischen den SDKs: Der Touch-Treiber-Header heißt
   in ESP-IDF `esp_lcd_touch_axs5106.h`, in der Arduino-Bibliothek aber
   `esp_lcd_touch_axs5106l.h` (mit angehängtem "l") — beim Portieren
   zwischen den beiden SDKs nicht verwechseln.

## Pin-Übersichtstabelle

| Funktion | GPIO | Hinweise |
|---|---|---|
| Akku-ADC | GPIO0 | ADC1_CH0, Teiler ×3 |
| SPI SCLK (LCD + SD) | GPIO1 | gemeinsam |
| SPI MOSI (LCD + SD) | GPIO2 | gemeinsam |
| SPI MISO (nur SD) | GPIO3 | |
| SD CS | GPIO4 | Strapping-Pin |
| IMU INT1 | GPIO5 | Strapping-Pin |
| IMU INT2 | GPIO6 | |
| frei / Header | GPIO7 | |
| frei / Header | GPIO8 | Strapping-Pin |
| BOOT-Taster | GPIO9 | Strapping-Pin, aktiv-low |
| USB D− | GPIO12 | natives USB-Serial-JTAG |
| USB D+ | GPIO13 | natives USB-Serial-JTAG |
| LCD CS | GPIO14 | |
| LCD DC | GPIO15 | Strapping-Pin |
| UART0 TX | GPIO16 | nur Header |
| UART0 RX | GPIO17 | nur Header |
| I2C SDA (Touch + IMU) | GPIO18 | gemeinsam |
| I2C SCL (Touch + IMU) | GPIO19 | gemeinsam |
| Touch RST | GPIO20 | |
| Touch INT | GPIO21 | aktiv-low |
| LCD RST | GPIO22 | |
| LCD Backlight | GPIO23 | PWM (LEDC) |
| Reset-Taster | EN/CHIP_PU | keine GPIO-Nummer |

**I2C-Adressen:** AXS5106L (Touch) = `0x63`, QMI8658A (IMU) = `0x6B`.

## Explizit unverifiziert — nicht als gesichert behandeln

1. Physischer Typ/Pinbelegung des Akku-Steckverbinders (kein
   Steckverbinder-Bezeichner in der Schaltplan-Netzliste gefunden)
2. Vollständige AXS5106L-Registerkarte über die tatsächlich genutzten
   5 Register hinaus
3. Vollständiger JD9853-Datenblatttext (die tatsächlich in der
   Produktions-Firmware verwendete Init-Sequenz *wurde* aus dem
   Quellcode rekonstruiert und ist oben aufgeführt)
4. Genaue physische Pin-1→22-Reihenfolge des `H1`-Erweiterungsheaders
5. Jegliche Waveshare-Anleitung "Working with ESP-IDF" im Fließtext — die
   Doku-Unterseite war zum RechercheZeitpunkt nicht erreichbar
   (403/404); die obigen Build-Schritte sind der Standard-ESP-IDF-Ablauf,
   kein wörtliches Waveshare-Zitat
6. Fehlen von PSRAM (aus der SoC-Typenbezeichnung abgeleitet, keine
   explizite Waveshare-Aussage)
