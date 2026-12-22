# Session Report — 2026-08-13

Autonomous build-out of the Mnemote project (formerly "Mnemosyneum
ESP32"), from a clean Mac to a firmware confirmed working end-to-end
against the owner's real Wi-Fi network and Home Assistant instance —
including a long live-debugging phase once the owner started actually
using the device.

## What was done

**Phase 1 — bring-up (autonomous, no owner present):**
1. System inventory, ESP-IDF v5.5.5 toolchain setup, hardware research
   against Waveshare's official schematic + demo source, official
   `01_factory` demo built/flashed/verified.
2. Own firmware built from scratch: display/touch/backlight drivers
   (reusing Waveshare's Apache-2.0 chip drivers), battery reading, LVGL
   UI, Wi-Fi provisioning with a setup access point, NVS config storage,
   SNTP time sync, Home Assistant REST client.
3. Found and fixed an LVGL heap-corruption crash (undersized memory
   pool) via `addr2line` on the panic dump.

**Phase 2 — live debugging with the owner (interactive):**

The owner tried the Wi-Fi setup flow themselves and hit a chain of real
bugs, each diagnosed from serial logs and fixed in turn:

4. Wi-Fi wouldn't connect (`reason code 201`, SSID not found) — the
   setup form wasn't URL-decoding submitted fields, so a password/SSID
   with spaces or special characters got saved corrupted. Fixed
   (`url_decode()` in `wifi_provisioning.c`), and made the password
   field plain-text + disabled autocapitalize/autocorrect to reduce
   mistyping.
5. Still failing (`reason code 15`, wrong password) — turned out to be
   a case-sensitivity mismatch (`waldkauz` vs. the real `Waldkauz`), a
   user-entry issue rather than a firmware bug, but worth documenting.
6. Device crashed (`Stack protection fault`) the first time a real,
   full-length Home Assistant token was submitted — a stack-overflow
   bug in the setup form handler (large buffers on the small httpd
   worker task stack). Fixed by heap-allocating them.
7. Wi-Fi connected, but the owner reported "nothing loads" and Home
   Assistant showing offline — `ha_client` requests were returning HTTP
   400. Root cause: the entity-discovery Jinja template sliced
   `states.<domain>` directly, which isn't valid (needs `| list`
   first). Fixed.
8. Per owner feedback ("everything should be controllable or viewable"
   and "the ordering feels wrong"), replaced the original static
   `entity_config.c` entity list with live discovery via Home
   Assistant's template API, added Switch/Cover/Humidifier/Media-TV-detail
   tiles, and reordered tiles to match the original brief's shape.
9. Per owner feedback ("swiping barely works"), found and fixed a
   second stack-overflow crash (entity-discovery buffers on the small
   main/`app_main` task stack) *and* a separate responsiveness bug
   (tile population blocking the touch-event path) — both documented in
   `docs/en/troubleshooting.md`.
10. Per owner request, renamed the project to **Mnemote**, replaced the
    scrolling button-menu Home screen with a swipeable `lv_tileview`
    (matching the official Waveshare demo), added a warm accent color,
    and added a weather widget — which itself crashed the device at
    boot (Home Assistant client called before it was initialized) and
    needed its own fix.
11. Real entities from the owner's Home Assistant loaded successfully
    (confirmed: `switch.*` entities from an Anker Solarbank
    integration) — but with truncated/404ing entity_ids, traced to an
    `entity_id` buffer sized at 48 characters. Raised to 96.
12. Per owner feedback ("too many useless slides", "Sensors tile is
    overloaded"), removed the unfiltered Sensors tile and added
    automatic pruning of tiles for domains with zero entities.

## What works (confirmed against the owner's real hardware/network/Home Assistant)

- Boots reliably, no crashes across the whole debugging session once
  each bug above was fixed
- Display, touch, backlight, battery — verified via serial log
- Wi-Fi: connects to the owner's real network (`Waldkauz`), auto-reconnects
- Home Assistant: REST client confirmed working against
  the Home Assistant URL with the owner's real long-lived
  token — entity discovery, state reads, tile population all confirmed
  end-to-end for at least the Switch domain
- Tileview navigation, tile pruning for empty domains, weather widget,
  accent-colored UI

## What still needs a spot-check (MANUAL TEST REQUIRED)

Light, Scenes, Climate, Cover, Humidifier, and Media/TV all share the
same client code already confirmed working for Switch, but each has
domain-specific request logic (brightness, temperature set-points,
open/close/stop, supported_features gating) that hasn't individually
been exercised against a real entity yet — see PROJECT.md.

## Versions

- ESP-IDF: v5.5.5
- LVGL: 8.4.0
- Home Assistant communication: REST API (polling) + template API for
  entity discovery — see docs/en/decisions.md

## Problems encountered and how they were resolved

See `docs/en/troubleshooting.md` for full writeups of every bug listed
in "Phase 2" above — kept there rather than duplicated here since
they're the kind of thing a future session is likely to search for by
symptom.

## Open items / next sensible steps

1. Spot-check Light, Scenes, Climate, Cover, Humidifier, Media/TV against
   real entities (owner has a working Home Assistant connection now, so
   this just needs someone swiping through the tiles).
2. Consider `lock.*`/`vacuum.*`/`fan.*` tiles if relevant devices exist.
3. Revisit power management (backlight dimming, light sleep) once the
   feature set has stabilized in daily use.
4. Confirm the default `CET-1CEST` timezone in `time_sync.c` is correct
   for where the panel is actually used.
