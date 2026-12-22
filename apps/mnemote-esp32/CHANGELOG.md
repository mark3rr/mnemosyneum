# Changelog

All notable changes to this project are documented in this file.
Format loosely based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added (Wi-Fi updates, 2026-12-22, firmware 1.1.0)
- Firmware updates over Wi-Fi: the panel pulls `version.txt` +
  `mnemote.bin` from Home Assistant's `/local/mnemote/` (1 min after boot,
  then every 6 h), installs into the other slot, restarts only after 1 min
  without touch; bootloader rollback if the new firmware doesn't confirm
  itself; a rolled-back version isn't retried (docs/en/ota.md)
- Partition table: two 3 MB OTA slots instead of one 1.5 MB app slot
  (was 98% full); nvs at the same offset so settings survive
- `tools/ota-publish.sh` to publish a build into Home Assistant's `www`
- Version number (`version.txt`) shown on the More tile instead of "v1"

### Changed (Mnemosyneum design, 2026-12-22)
- Visual style follows the Mnemosyneum dashboard: violet (`#C8B4FF`) for
  controls, cyan (`#7FEEFF`) for readings, white text, grey borders,
  rounded rows/cards/buttons, tile titles in Montserrat 20 with a violet
  accent bar; LVGL theme primary/secondary set to violet/cyan
- Background and panels stay pure black: the dashboard's dark navy showed
  as bright blue on the LCD (see docs/en/decisions.md, troubleshooting)
- Long names on full-width list buttons (Scenes, media players, sources,
  apps) wrap centered instead of being clipped at both edges
- Home hint shortened to "Swipe for more"

### Added (live-testing polish round)
- Accent colors changed to a neon pink-purple (`#E838FF`, controls) and
  neon blue (`#3D8BFF`, read-only readings) on the black background, on
  user request
- Power and Volume on the Fire TV/Android TV remote screen now delegate
  to a paired LG webOS TV entity when one exists in the same Home
  Assistant instance, instead of Fire TV's own (broken) power/volume --
  mirrors how a physical Fire TV remote sends power/volume to the TV over
  HDMI-CEC while D-pad/apps go to the streaming stick (see
  docs/en/decisions.md "Media/TV remote")
- Mute now sends the `is_volume_muted` field `media_player.volume_mute`
  requires (previously omitted, so Home Assistant rejected every mute
  call) and toggles based on the entity's current mute state
- Media/TV detail screen rebuilt as a remote-control layout (power / D-pad
  / transport / volume / app shortcuts, one row each), fixing button
  overlap that appeared once a real TV entity reported many
  `supported_features` at once
- Dynamic "Apps / Sources" list on the Media/TV screen, built from the
  entity's own `source_list` attribute via `media_player.select_source`
- webOS-specific D-pad (up/down/left/right/select), Home, Back, and a
  Netflix quick-launch button, using the `webostv` integration's custom
  services -- auto-detected per entity, not user-configured
- Android TV / Fire TV-specific D-pad, Home, Back, Menu, and Netflix/Prime
  Video quick-launch buttons, using the `androidtv` integration's
  `adb_command` service -- also auto-detected per entity (see
  docs/en/decisions.md "Media/TV remote")
- Curated "Sensors" tile: `sensor.*` entities filtered server-side to
  device_class temperature/humidity, further filtered client-side to
  exclude equipment (solar inverter/battery) sensors, shown as cards
  (location name + large value)
- Wrap-around swiping: past the last tile jumps back to Home
- Periodic auto-refresh for Climate/Cover/Sensors tiles while open
  (previously only Light/Switch/Humidifier auto-refreshed)
- Second accent color (cool blue) for read-only readings, alongside the
  original warm amber for controls
- German umlaut transliteration (LVGL's default font lacks the glyphs)
- LV_SYMBOL_TINT icon + shortened title for the Sensors tile (the
  previous "Temp / Humidity" title clipped on the 172px screen)
- Text wrapping instead of clipping for long entity/location names

### Added
- Initial project structure (firmware/, docs/de, docs/en, hardware/)
- Git repository initialized
- ESP-IDF v5.5.5 toolchain set up for ESP32-C6
- Hardware research for Waveshare ESP32-C6-Touch-LCD-1.47 (official docs/schematic)
- Verified official Waveshare ESP-IDF factory demo builds, flashes, and boots on hardware
- Display driver (JD9853, verified pins, 172x320 portrait) and backlight PWM
- Touch controller driver (AXS5106L)
- Battery voltage reading + percentage estimate
- LVGL integration (esp_lvgl_port), black/white Home screen with navigation grid
- Wi-Fi provisioning: stored-credential connect with auto-reconnect, falling back to
  a "Mnemote-Setup" access point + web form when unconfigured
- NVS-backed device configuration (Wi-Fi + Home Assistant, no secrets in git)
- SNTP time sync for the Home screen clock
- Home Assistant REST client (esp_http_client + cJSON)
- Light screen (on/off + brightness slider where supported) and Scenes screen
- Stub screens for TV and Climate (deferred until a real entity is available to
  verify supported features against -- see PROJECT.md)

### Changed
- Renamed the project from "Mnemosyneum ESP32" to **Mnemote** (still part of
  the larger personal Mnemosyneum project, but with its own product name)
- Replaced the static `entity_config.c` entity list with live entity discovery
  via Home Assistant's template API -- every light/switch/scene/etc. already
  in Home Assistant shows up automatically, nothing to configure in firmware
  -- see docs/en/decisions.md "Entity discovery"
- Replaced the scrolling button-menu Home screen with a single horizontally
  swipeable `lv_tileview` (matching the official Waveshare demo's UX) -- see
  docs/en/decisions.md "Navigation"
- Added Switch, Cover, Humidifier, and a Media/TV per-entity detail screen
  (previously stubs); removed the Sensors tile after it turned out to be an
  unfiltered, "overloaded" dump of auto-generated diagnostic entities on a
  real Home Assistant install
- Added a weather widget to the Home tile (first `weather.*` entity found)
- Added one warm accent color (`#E0A458`) for tile titles, toggle "on" state,
  brightness sliders, and temperature readouts, on user request -- previously
  strictly black/white/gray
- Tiles for domains with zero entities are now pruned at runtime so swiping
  never lands on an empty tile

### Fixed
- LVGL heap-corruption crash on the Home screen caused by an undersized LVGL
  memory pool inherited from the official demo's simpler UI -- see
  docs/en/troubleshooting.md
- Wi-Fi setup form didn't URL-decode submitted fields, silently corrupting
  any Wi-Fi password/SSID containing spaces or special characters (found via
  live debugging with the owner's real network) -- also made the password
  field plain text and disabled autocapitalize/autocorrect on the setup page
  to reduce mistyping
- Two stack-overflow crashes (`Guru Meditation Error: Stack protection
  fault`): the Wi-Fi setup form handler and the entity-discovery code both
  put buffers sized for real-world input (a full-length Home Assistant
  token; HTTP response bodies) on task stacks too small for them -- fixed by
  heap-allocating those buffers and raising the affected tasks' stack sizes
- Home Assistant's template API rejected every entity-discovery query with
  HTTP 400 (`states.<domain>[:60]` isn't valid -- fixed as
  `(states.<domain> | list)[:60]`)
- Weather widget crashed the device at boot (called the Home Assistant
  client before Wi-Fi/HA setup had run) -- fixed, and guarded generally in
  `ha_client.c` against being called before `ha_client_init()`
- Long entity_ids (e.g. from an Anker Solarbank integration) were silently
  truncated to 48 characters, making every state lookup 404 -- raised to 96
- Swiping between tiles felt stuck/unresponsive when Home Assistant was slow
  or unreachable, because tile population ran synchronously inside the
  touch/swipe event handler -- deferred to the next tick instead
