# Project Status

Last updated: 2026-08-13

## Current status

**Working end-to-end on real hardware against the owner's actual Home
Assistant instance, refined through an extended live-testing session.**
Boots reliably, connects to Wi-Fi, discovers and displays real entities
across multiple domains, with UI polish (icons, wrap-around navigation,
two-tone accent color, auto-refresh) added directly from owner feedback
while using the device.

## Environment

- ESP-IDF: v5.5.5 (target `esp32c6`)
- LVGL: 8.4.0 (via ESP Component Registry, `lvgl/lvgl: ^8.4.0`)
- Host: macOS 15.7.4, Apple Silicon (arm64)
- Board: Waveshare ESP32-C6-Touch-LCD-1.47, native USB-Serial-JTAG at
  `/dev/cu.usbmodemXXXX` (port number can change between reconnects)

## Working (verified on hardware against the owner's real Wi-Fi + Home Assistant)

- Display, touch, backlight, battery reading
- Wi-Fi provisioning (setup AP + web form), connects with real
  credentials, auto-reconnects on drop
- Home Assistant REST client against `http://<home-assistant-host>:8123`
  — entity discovery via the template API, per-entity state reads,
  service calls; confirmed working for Switch and Temp/Humidity sensors
- Tileview navigation (swipe left/right, wrap-around past the last tile
  back to Home): Home → Light → Media/TV → Scenes → Climate → Sensors
  (temp/humidity) → Switch → Cover → Humidifier → More
- Tiles for domains with zero entities pruned automatically at runtime
- Weather widget on the Home tile, refreshed ~every 5 minutes, with a
  same-tick retry if still empty when Home becomes visible again
- Sensors tile: `sensor.*` entities filtered server-side to
  device_class temperature/humidity (not an unfiltered dump), further
  filtered client-side to exclude equipment sensors (solar
  inverter/battery) that also report a temperature; shown as cards
  (location name + large value)
- Light/Switch/Humidifier/Climate/Cover/Sensors auto-refresh
  periodically while open (1s for the toggle domains, ~15s for
  Climate/Cover/Sensors), not just once on first visit
- Two-tone accent color (Mnemosyneum design, 2026-12-22): violet
  (#C8B4FF) for controls, cyan (#7FEEFF) for read-only readings (weather,
  sensor values), on pure black with grey borders
- German umlauts (ä/ö/ü/ß) in entity names transliterated to ASCII,
  since LVGL's default font doesn't include them

## Implemented, logic verified, spot-check still pending

- Light on/off + brightness slider
- Scenes trigger
- Climate current/target temperature +/-
- Cover open/close/stop
- Humidifier on/off
- Media/TV per-entity detail screen with `supported_features`-gated
  buttons

These share the same client code already confirmed working for Switch
and Sensors — **MANUAL TEST REQUIRED** to spot-check each individually
against real entities.

## Known issues

Extensive live debugging today surfaced and fixed many real bugs —
full writeups in `docs/en/troubleshooting.md` (kept there since that's
where a future session would search by symptom, not duplicated here).
Categories: Wi-Fi setup form encoding/crashes, HA template API syntax
(slicing a proxy object, missing `default()` on optional attributes),
stack-overflow crashes from buffers sized for real input on small task
stacks (three separate instances), a screen-deletion-ordering crash in
LVGL, a non-firing gesture event, missing font glyphs (umlauts,
mid-dot), and entity_id truncation. No open known issues at time of
writing.

## Not implemented (deliberately out of scope for now)

- `lock.*`, `vacuum.*`, `fan.*`, `binary_sensor.*` — no tile yet; adding
  one follows the same pattern as an existing domain tile
- Climate mode switching (only target temperature +/- is implemented)
- Humidifier target-humidity control (only on/off)
- Reverse wrap-around (Home → last tile via right-swipe) — LVGL tile
  column ids are non-negative, so the sentinel-tile trick used for
  forward wrap doesn't have a symmetric counterpart; would need a
  different technique
- Deep sleep / aggressive power management — deliberately deferred
  (stability first, per project priorities in CLAUDE.md)

## Home Assistant communication

REST API with polling (not WebSocket, not MQTT) — see
docs/en/decisions.md. Entities are discovered live via the template
API, not configured in firmware.

## Next steps

1. Spot-check Light, Scenes, Climate, Cover, Humidifier, and Media/TV
   against real entities.
2. Consider `lock.*`/`vacuum.*`/`fan.*` tiles if the owner has such
   devices in Home Assistant.
3. If more equipment sensors show up mixed into the Sensors tile, add
   their keyword to `CLIMATE_SENSOR_EXCLUDE_KEYWORDS` in `ha_client.c`.
4. Revisit power management once the feature set has stabilized in
   daily use.
5. Confirm the default `CET-1CEST` timezone in `time_sync.c` matches
   where the panel is actually used.
