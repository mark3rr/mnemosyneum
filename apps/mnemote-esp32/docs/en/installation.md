# Installation & Build

## Prerequisites (already set up on the reference machine)

- macOS with Xcode Command Line Tools (`xcode-select -p` should print a path)
- Homebrew build tools: `brew install cmake ninja dfu-util`
- ESP-IDF v5.5.5, cloned to `~/esp/esp-idf` and installed for the
  `esp32c6` target:

  ```bash
  mkdir -p ~/esp && cd ~/esp
  git clone -b v5.5.5 --recursive --depth 1 --shallow-submodules \
    https://github.com/espressif/esp-idf.git
  cd esp-idf
  ./install.sh esp32c6
  ```

## Activate the ESP-IDF environment

ESP-IDF's environment variables (`IDF_PATH`, `PATH`, Python venv) are
**not persistent across shells** — run this in every new terminal/session
before using `idf.py`:

```bash
. $HOME/esp/esp-idf/export.sh
```

Tip: add `alias get_idf='. $HOME/esp/esp-idf/export.sh'` to your shell rc
file for convenience. This is a personal shell convenience, not something
the project's setup scripts modify automatically.

Verify:

```bash
idf.py --version
# ESP-IDF v5.5.5
```

## Build the firmware

```bash
cd firmware/touch-controller
idf.py set-target esp32c6   # once per fresh build/ directory
idf.py build
```

## Find the board's serial port

The ESP32-C6 uses its **native USB-Serial-JTAG** peripheral — no driver
installation is needed on macOS. It shows up as:

```bash
ls /dev/cu.usbmodem*
```

The exact device name (e.g. `/dev/cu.usbmodem1101`) can change between
reconnects — always re-check before flashing.

## Flash and monitor

```bash
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

Exit the monitor with `Ctrl+]`.

## First-time Wi-Fi / Home Assistant setup

The firmware does not contain any Wi-Fi credentials or Home Assistant
tokens in source code. On first boot (or after a factory reset), it opens
a temporary Wi-Fi access point for provisioning. See
[home-assistant.md](home-assistant.md) for what to enter and how the
long-lived access token is obtained from Home Assistant.

## Known toolchain notes

- Host Python used for ESP-IDF's tooling: system Python 3.9.12 (macOS,
  Apple Silicon). ESP-IDF v5.5's installer accepted this version without
  complaint; if a future ESP-IDF release raises its minimum Python
  version, install a newer Python via Homebrew (`brew install python@3.11`)
  and re-run `install.sh`.
- `source ~/esp/esp-idf/export.sh | tail ...` (piping the source command)
  does **not** work — piping runs it in a subshell, so the exported
  environment variables are lost. Always `source`/`.` it directly, not
  through a pipe.

## Updates over Wi-Fi

After the first USB flash of firmware 1.1.0 or newer, later updates go over
Wi-Fi through Home Assistant -- see `ota.md`.
