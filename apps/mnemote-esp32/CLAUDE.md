# CLAUDE.md — Project Guide for Claude Code

This file is the entry point for any future Claude Code session working on
this project. Read this first.

## Project goal

**Mnemote** is a small, minimalist touch control panel for Home Assistant,
built on a Waveshare ESP32-C6-Touch-LCD-1.47 board. Home Assistant is the single
source of truth for devices, state, and automations. The ESP32 is a
**thin UI client**: it renders state and sends commands to Home Assistant.
It does not implement smart-home logic itself.

This is a personal embedded project, not an enterprise product. Keep it
simple. See "Priorities" below before making architectural decisions.

## Priorities (in order)

1. Function — does it actually work
2. Simplicity — the simplest technically clean solution
3. Stability — must not freeze/crash, must recover from Wi-Fi/HA outages
4. Usability — big touch targets, fast response, minimal text
5. Understandable code — readable after months away from the project
6. Documentation — DE + EN, kept in sync
7. Extensibility — don't block future entity types, but don't build for
   hypothetical futures either
8. Extra features — lowest priority; prefer fewer features that work well

## Hardware

Board: **Waveshare ESP32-C6-Touch-LCD-1.47**

All hardware facts (pin assignments, controller ICs, bus addresses,
battery measurement) MUST come from official Waveshare documentation, the
official schematic, or official example code — never guessed. See
[docs/en/hardware.md](docs/en/hardware.md) for the verified reference and
[docs/en/decisions.md](docs/en/decisions.md) for how facts were confirmed.

Primary sources:
- https://www.waveshare.com/wiki/ESP32-C6-Touch-LCD-1.47
- https://docs.waveshare.com/ESP32-C6-Touch-LCD-1.47

Known from initial bring-up on this Mac (verified locally, not guessed):
- The board enumerates via the ESP32-C6's **native USB-Serial-JTAG**
  (Espressif VID `0x303a`, PID `0x1001`) — there is no external
  USB-UART chip (no CP210x/CH340 driver needed on macOS).
- Serial port on the dev machine: `/dev/cu.usbmodem*` (port number can
  change between reconnects/reboots — always check with
  `ls /dev/cu.usbmodem*` before flashing).

Do not assume pin numbers, I2C addresses, or the display driver IC from
memory or from similar-looking Waveshare products — always cross-check
against `docs/en/hardware.md`, which is sourced from the official
schematic/docs.

## Development environment

- Framework: **ESP-IDF** (v5.5.5 pinned), **not** Arduino
- UI: **LVGL** (version pinned once the display driver is integrated —
  see decisions.md)
- Language: C (C++ only where ESP-IDF components require it)
- Host used for initial development: macOS (Apple Silicon), ESP-IDF
  installed at `~/esp/esp-idf`

### Environment setup (once per shell)

```bash
. $HOME/esp/esp-idf/export.sh
```

Do this before any `idf.py` command in a fresh terminal. Consider adding
a shell alias (`alias get_idf='. $HOME/esp/esp-idf/export.sh'`) — this is
documented in `docs/en/installation.md`, not injected into the user's
shell rc automatically.

## Build

```bash
cd firmware/touch-controller
idf.py set-target esp32c6   # only needed once per build/ dir
idf.py build
```

## Flash

```bash
ls /dev/cu.usbmodem*        # find the current port
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

Use `Ctrl+]` to exit the monitor.

## Home Assistant communication

See [docs/en/decisions.md](docs/en/decisions.md) for the chosen method and
why. Do not introduce a second protocol without updating that document.

No Wi-Fi credentials or Home Assistant tokens are ever committed to git.
Runtime secrets are provisioned at runtime (Wi-Fi AP provisioning /
NVS-stored config), never hardcoded in source files tracked by git. See
`.gitignore` for the pattern used for local-only header files, if any are
introduced.

## UI

- Visual style: Mnemosyneum design on a pure-black base -- white text,
  grey borders, violet (`#C8B4FF`) for controls, cyan (`#7FEEFF`) for
  readings, rounded panels. Never use dark tinted fills for large areas:
  this LCD shows dark navy as bright blue (see docs/en/ui.md, decisions.md).
  No unnecessary animation beyond the tileview's own swipe transition.
- Navigation: a single horizontal `lv_tileview` (swipe left/right), not
  a scrolling button menu — see `docs/en/decisions.md`. Each domain is
  one tile; `ui.c` owns the tileview as the app's only LVGL "screen".
  Tiles for domains with zero entities are pruned at runtime
  (`ui_prune_empty_tiles()`) so swiping never lands on an empty tile.
- Display resolution: 172 × 320 px, portrait (verified against the
  official Waveshare demo).
- Large touch targets, minimal text, fast response. Tile population
  (Home Assistant HTTP calls) must never run synchronously inside an
  LVGL touch/gesture event handler — see `tile_refresh_pending` in
  `ui.c` and `docs/en/troubleshooting.md` "Swiping feels stuck".
- Entities are not hardcoded anywhere; each domain tile discovers its
  entities live from Home Assistant via the template API (see
  `docs/en/home-assistant.md`) — there is no `entity_config.c`.

## Coding rules

- Descriptive names: `battery_voltage`, `home_assistant_connected`,
  `initialize_display()`, `handle_touch_event()`. No `x`, `tmp`, `bv`,
  `doStuff()`.
- Small functions with one clear responsibility. No god-functions.
- No premature abstraction: don't create a class/module for something used
  once. Three similar lines beat a speculative helper.
- No enterprise patterns (factories, DI containers, etc.) unless there is
  a concrete, present need.
- Comments are in **English**, even though prose docs are DE/EN. Comment
  the *why*, not the *what* — especially for:
  - hardware quirks / pin assignments
  - display/touch controller init sequences
  - Home Assistant protocol details
  - workarounds
  - power management
  - any non-obvious technical decision
- Prefer the simplest technically clean solution over the most flexible
  one.

## Documentation rules

- Every doc topic exists in both `docs/de/*.md` (primary, personal) and
  `docs/en/*.md` (technical/international). If you change technical
  content, update both language versions in the same change.
- `docs/*/decisions.md` records *what* was decided, *why*, alternatives
  considered, and consequences — for every non-trivial technical choice
  (protocol, library, architecture).
- `PROJECT.md` reflects current status; keep it truthful, not aspirational.
- `CHANGELOG.md` is updated for user-visible/technical changes.
- If a hardware test cannot be automated (e.g. requires physically
  observing the screen), mark it `MANUAL TEST REQUIRED` in the relevant
  doc instead of silently skipping it.

## Known issues

See [PROJECT.md](PROJECT.md) "Known issues" — kept up to date there
rather than duplicated here.

## Important technical decisions

See [docs/en/decisions.md](docs/en/decisions.md) for the full log. Do not
re-litigate a logged decision without a concrete new reason; add a new
entry instead of silently reversing course.

## Explicitly out of scope (for now)

Per project owner's instructions — do not implement without being asked:
- AI agent / RAG / own database / own backend server / cloud
- Complex Mnemosyneum backend integration
- Enterprise-style config language — a small local entity list is enough
- Aggressive sleep/power management if it destabilizes development (get
  it working reliably first, optimize battery life later)
