# Installation & Build

## Voraussetzungen (auf dem Referenzrechner bereits eingerichtet)

- macOS mit Xcode Command Line Tools (`xcode-select -p` sollte einen Pfad
  ausgeben)
- Homebrew-Build-Tools: `brew install cmake ninja dfu-util`
- ESP-IDF v5.5.5, geklont nach `~/esp/esp-idf` und installiert für das
  Zielsystem `esp32c6`:

  ```bash
  mkdir -p ~/esp && cd ~/esp
  git clone -b v5.5.5 --recursive --depth 1 --shallow-submodules \
    https://github.com/espressif/esp-idf.git
  cd esp-idf
  ./install.sh esp32c6
  ```

## ESP-IDF-Umgebung aktivieren

Die Umgebungsvariablen von ESP-IDF (`IDF_PATH`, `PATH`, Python-venv)
**bleiben nicht über Shell-Sitzungen hinweg erhalten** — in jedem neuen
Terminal vor der Nutzung von `idf.py` ausführen:

```bash
. $HOME/esp/esp-idf/export.sh
```

Tipp: `alias get_idf='. $HOME/esp/esp-idf/export.sh'` in die Shell-rc-Datei
eintragen. Das ist eine persönliche Komfort-Einstellung, wird nicht
automatisch von den Projekt-Skripten vorgenommen.

Prüfen:

```bash
idf.py --version
# ESP-IDF v5.5.5
```

## Firmware bauen

```bash
cd firmware/touch-controller
idf.py set-target esp32c6   # einmalig pro neuem build/-Verzeichnis
idf.py build
```

## Seriellen Port des Boards finden

Der ESP32-C6 nutzt seine **native USB-Serial-JTAG-Peripherie** — unter
macOS ist keine Treiberinstallation nötig. Er erscheint als:

```bash
ls /dev/cu.usbmodem*
```

Der genaue Gerätename (z. B. `/dev/cu.usbmodem1101`) kann sich zwischen
Neuverbindungen ändern — vor dem Flashen immer erneut prüfen.

## Flashen und Monitor

```bash
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

Monitor mit `Ctrl+]` verlassen.

## Ersteinrichtung WLAN / Home Assistant

Die Firmware enthält keine WLAN-Zugangsdaten oder Home-Assistant-Tokens im
Quellcode. Beim ersten Start (oder nach einem Werksreset) öffnet sie einen
temporären WLAN-Access-Point zur Einrichtung. Siehe
[home-assistant.md](home-assistant.md) für die einzugebenden Werte und wie
das Long-Lived Access Token in Home Assistant erzeugt wird.

## Bekannte Toolchain-Hinweise

- Für das ESP-IDF-Tooling verwendetes Host-Python: System-Python 3.9.12
  (macOS, Apple Silicon). Der Installer von ESP-IDF v5.5 akzeptierte diese
  Version ohne Beanstandung; falls eine künftige ESP-IDF-Version eine
  höhere Mindest-Python-Version verlangt, ein neueres Python über
  Homebrew installieren (`brew install python@3.11`) und `install.sh`
  erneut ausführen.
- `source ~/esp/esp-idf/export.sh | tail ...` (den source-Befehl in eine
  Pipe einzuspeisen) funktioniert **nicht** — durch die Pipe läuft der
  Befehl in einer Subshell, wodurch die exportierten Umgebungsvariablen
  verloren gehen. Immer direkt `source`/`.` verwenden, nicht über eine
  Pipe.

## Updates über WLAN

Nach dem ersten Flashen von Firmware 1.1.0 oder neuer per USB laufen
weitere Updates über WLAN via Home Assistant -- siehe `ota.md`.
