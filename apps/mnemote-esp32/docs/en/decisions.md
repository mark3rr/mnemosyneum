# Technical decisions

This log records non-trivial technical decisions: what was decided, why,
what alternatives were considered, and what it means for the project.
New entries go at the top. Don't silently reverse a decision — add a new
entry explaining why.


## 2026-12-22 — Wi-Fi updates: pull from Home Assistant's /local/, two OTA slots

**Decision:** Replace the single 1.5 MB app partition with two 3 MB OTA
slots and let the panel pull new firmware from
`<home-assistant>/local/mnemote/` (version.txt + mnemote.bin), with
bootloader rollback.

**Why:** The owner wanted updates without a cable, and the old app slot
was 98% full. Pulling from Home Assistant needs no new secret and no
listening port on the panel (the HA URL is already configured); the
alternatives -- an upload endpoint on the device (new password, open
port) or a separate update server -- add attack surface and setup.

**Consequences:** One USB flash was needed to switch the layout (nvs kept
its offset, so settings survived). Publishing = copy into HA's `www`
folder (`tools/ota-publish.sh`). Images are unsigned; writing HA's config
already implies admin. Details: `ota.md`.

## 2026-12-22 — Visual design: Mnemosyneum accents on a pure-black base

**Decision:** Adopt the Mnemosyneum dashboard's design language (violet
for controls, cyan for readings, white text, rounded panels, title with an
accent bar), but keep the background and panels pure black with neutral
grey borders.

**Why:** The owner asked for the panel to match the Mnemosyneum design.
A first attempt used the dashboard's navy tokens (`#060912` background,
`#10192B` panels); on the device those rendered as a bright, saturated
blue with too little contrast (confirmed with photos from the owner).
The LCD lifts very dark blue values far more than expected, while pure
black stays black. Black plus grey borders gives the highest contrast and
still reads as the Mnemosyneum look through the accents.

**Alternatives:** tuning a darker navy (rejected: every tint tried read
as blue on the LCD); colored panel fills (rejected: same issue, and less
calm). Larger fonts/icons are deferred: the app partition has ~2% free.

**Consequence:** Avoid any dark tinted color for large areas on this
display; use black, and put color only on small accents.

## 2026-08-13 — Media/TV remote: per-integration control blocks, detected from entity attributes

**Decision:** The Media/TV detail screen was redesigned as a remote-control
layout (power / D-pad / transport / volume / app shortcuts, one row each),
replacing the original single unwrapped row of up to six 70px buttons that
overlapped once a real TV entity reported many `supported_features` at
once. Beyond that layout fix, two integration-specific control blocks were
added for functionality the generic `media_player` domain has no concept
of at all (D-pad up/down/left/right/select, Home, Back, Menu, and
launching a specific app like Netflix by id): one for the `webostv`
integration (LG webOS TVs, using its `webostv.button`/`webostv.command`
custom services) and one for the `androidtv` integration (ADB-based
Android TV/Fire TV, using `androidtv.adb_command`). Which block applies to
a given entity is detected at screen-open time from attributes that
integration unconditionally sets on its own entities (`adb_response` for
androidtv, `sound_output` for webostv) — not guessed from entity_id or
asked of the user every time.

**Why:** The device owner has both an LG webOS TV and (added later in the
same session) a Fire TV stick registered as separate `media_player`
entities in the same Home Assistant instance, and asked for an
"Echo/Fire TV remote"-style control screen with D-pad, Home, Back, Menu,
and direct Netflix/Prime Video buttons — none of which the standard
`media_player` `supported_features` bitmask can express, since those are
custom services specific to each integration.

**Alternatives considered:**
- **A generic `remote.*`-entity-based D-pad** — Home Assistant's `remote`
  domain (`remote.send_command`) is the "proper" generalized way to do
  this, but neither of the device owner's actual entities exposes a
  `remote.*` entity; building for it now would be speculative.
- **Ask the user which integration applies, every time a TV entity is
  opened** — works, but attribute-based detection is free (no extra
  round-trip, no extra tap) and was verified against
  home-assistant/core's actual `androidtv`/`webostv` `media_player.py`
  (`extra_state_attributes`) rather than guessed.
- **Hardcode a fixed entity_id → integration mapping in firmware** —
  rejected for the same reason the static entity list was replaced by
  discovery (see below): it would need a re-flash every time an entity is
  renamed or a new one is added.

**Consequence:** This is deliberately scoped to the two integrations this
device owner actually uses, not a general "remote abstraction layer" for
every possible TV integration — matching the project's "don't build for
hypothetical futures" priority. A TV on a different integration (e.g. a
real `remote.*` entity, Roku, Kodi) would just show the generic
power/transport/volume/source-list controls, with no D-pad section, until
someone adds a block for it following the same attribute-detection
pattern. The Netflix/Prime Video package ids used for Fire TV
(`com.netflix.ninja`, `com.amazon.avod.thirdpartyclient`) are well-known,
stable Android package identifiers, not something read back from Home
Assistant — if they ever change, only those two string literals need
updating.

## 2026-08-13 — Entity discovery: Home Assistant Template API, not a static config file

**Decision:** The panel no longer ships a hardcoded list of entities
(the original `entity_config.c` approach, a small compiled-in array of
`light.*`/`scene.*` entity_ids). Instead, each domain tile calls
`ha_client_list_domain_entities()`, which asks Home Assistant's
**template API** (`POST /api/template`) to render a compact
`entity_id|name` list for that domain, e.g.
`{% for s in (states.light | list)[:60] %}{{ s.entity_id }}|{{ s.name }}\n{% endfor %}`.
Every light/switch/scene/etc. already in the user's Home Assistant shows
up automatically, with no firmware edit and no re-flash needed to add or
rename a device.

**Why:** The project owner explicitly asked for "alles steuerbar oder
einsehbar" (everything controllable or viewable) after finding the
curated static list too limiting in practice — the original v1 shipped
with two placeholder `light.*` entities that didn't exist in their real
Home Assistant instance, so nothing worked until they were replaced by
hand. A static list also doesn't scale to the number of domains now
supported (light, switch, scene, climate, cover, humidifier,
media_player, sensor, weather).

**Alternatives considered:**
- **`GET /api/states`** (the full state dump) — returns every entity in
  the whole system with full attributes. On a PSRAM-less ESP32-C6 with
  roughly 200KB of free heap, holding and `cJSON`-parsing a response
  that can be tens to hundreds of KB on a real Home Assistant install
  is not safe. The template API lets Home Assistant do the
  filtering server-side and return only what's needed.
- **Keep the static list, just make it easier to edit** — doesn't solve
  the actual problem (the owner has to know their own entity_ids and
  edit/reflash firmware for every change); rejected once "show
  everything" became the explicit requirement.

**A real bug found along the way:** the first template attempted
`states.light[:60]` directly — Home Assistant's `states.<domain>` is a
proxy object, not a plain list, and doesn't support Python slice syntax;
every query failed with HTTP 400. Fixed by converting to a real list
first: `(states.light | list)[:60]`. Documented in
`docs/en/troubleshooting.md` since it's a non-obvious Home Assistant
Jinja gotcha, not an ESP32-side bug.

**Consequence:**
- One extra HTTP round-trip per tile visit (discovery, then per-entity
  state as before) — acceptable given the panel already polls on a
  timer, not a live subscription (see the REST-vs-WebSocket decision
  below).
- `entity_config.c`/`.h` were deleted; there is no compile-time entity
  list anymore. If a future version needs to *limit* which entities show
  up (e.g. a big installation where showing every sensor is too much),
  that would be a Home Assistant-side concern (e.g. areas/labels) rather
  than a firmware-side filter list.

## 2026-08-13 — Navigation: swipeable tileview, not a scrolling button menu

**Decision:** The Home screen and all domain screens (Light, Switch,
Scenes, Climate, Cover, Humidifier, Media/TV, Sensors, More) are tiles in
a single horizontal `lv_tileview`, navigated by swiping left/right —
matching the official Waveshare factory demo's UX — rather than the
originally-built vertically scrolling list of menu buttons on Home.

**Why:** Direct user feedback after using the first version: a scrolling
button list felt like the wrong interaction model for a small
172x320 touch panel, and didn't match the swipe-based navigation
already familiar from the vendor's own factory-test firmware.

**A real bug found along the way:** populating a tile's content
(fetching entities from Home Assistant) directly inside the tileview's
`LV_EVENT_VALUE_CHANGED` handler blocked the LVGL task for the duration
of the HTTP call, which made swiping feel "stuck" for seconds whenever
Home Assistant was slow to respond. Fixed by deferring the actual fetch
to the next `ui_tick()` cycle (see `tile_refresh_pending` in `ui.c`):
the swipe gesture itself now always completes instantly, showing a
"Loading..." placeholder that's replaced up to ~1 second later once the
network call finishes off the touch-event path.

**Consequence:** `ui.c` owns one `lv_tileview` object as the app's only
LVGL "screen"; per-domain content lives in per-tile containers rather
than screens created/destroyed via `lv_scr_load()`. The one exception is
the Media/TV per-entity control screen, which still uses a temporary
`lv_scr_load()` overlay since it's a genuine second level of navigation,
not another top-level tile.

## 2026-08-13 — Framework: ESP-IDF + LVGL, not Arduino

**Decision:** Use ESP-IDF (v5.5.5) with LVGL directly, not the Arduino
framework/PlatformIO-Arduino.

**Why:** The project owner explicitly wants ESP-IDF as the primary
framework. ESP-IDF gives direct access to ESP32-C6 peripherals (I2C, SPI,
ADC, USB-Serial-JTAG) without an Arduino compatibility layer, and is
Espressif's actively maintained native SDK. Waveshare ships official
ESP-IDF example code for this board, which we build on directly.

**Alternatives considered:**
- Arduino/PlatformIO — faster to prototype, but adds an abstraction layer
  the project owner wants to avoid, and official Waveshare Arduino demos
  are secondary to their ESP-IDF ones for this board.
- ESPHome — would turn the device into a YAML-configured ESPHome node.
  Rejected: ESPHome's native API is designed for *exposing* a device's own
  entities to Home Assistant, not for building a custom multi-entity touch
  UI that *controls* arbitrary existing HA entities. Also conflicts with
  "no big framework" requirement.

**Consequence:** All firmware code lives under `firmware/touch-controller`
as a standard ESP-IDF project (`idf.py build/flash/monitor`).

## 2026-08-13 — Home Assistant communication: REST API (polling), not WebSocket or MQTT

**Decision:** Communicate with Home Assistant over its **REST API**
(`GET /api/states`, `POST /api/services/<domain>/<service>`) using a
long-lived access token sent as `Authorization: Bearer <token>`. The panel
polls the small set of configured entities on a timer (and immediately
after a user-initiated action, for fast UI feedback) rather than keeping a
persistent connection open.

**Why:** Priorities for this project are function → simplicity →
stability, in that order. The REST API needs only a plain HTTPS request
with one header — straightforward with `esp_http_client` and `cJSON` on
ESP-IDF, easy to reason about, and easy to make robust (timeout + retry
per request, no persistent-connection state machine to keep alive).

**Alternatives considered:**
- **WebSocket API** — is Home Assistant's recommended approach for
  real-time clients (push-based `state_changed` events instead of
  polling) and is what the official frontend uses. But it requires: an
  `auth_required` → `auth` → `auth_ok` handshake, a persistent TLS
  connection that must be detected-dropped and reconnected, and JSON
  messages correlated by integer `id` (JSON-RPC-like). That's meaningfully
  more embedded complexity and more failure modes for a v1 panel with a
  small, fixed set of entities. Left as a documented future option if
  instant cross-device state sync becomes important.
- **MQTT** — would need a running MQTT broker as additional
  infrastructure. The project owner explicitly wants MQTT only if it
  provides a concrete advantage; since the REST API alone satisfies v1
  requirements, MQTT is not used.
- **ESPHome native API** — see framework decision above; not a fit for
  controlling arbitrary existing HA entities.

**Consequence:**
- A short poll interval (a few seconds) is used for on-screen entities;
  this means state shown on the panel can lag reality by up to one poll
  interval if changed elsewhere (e.g. via the HA app). Acceptable for a
  wall panel; documented in `troubleshooting.md`.
- The long-lived access token is provisioned at runtime (never committed
  to git) — see `hardware.md`/`installation.md` for how it's entered.
- If real-time push turns out to be needed later, the WebSocket API can be
  added without changing the overall architecture (HA stays the single
  source of truth either way).

## 2026-08-13 — Project structure

**Decision:** Flat structure: `firmware/touch-controller/` (single
ESP-IDF project), `docs/de/`, `docs/en/`, `hardware/` (schematics/notes),
plus root-level `CLAUDE.md`, `PROJECT.md`, `CHANGELOG.md`, two READMEs.

**Why:** This is a single-board, single-firmware personal project — no
need for a multi-package repo, monorepo tooling, or nested app
directories. Keeping firmware in one directory avoids indirection for a
project of this size.

**Alternatives considered:** Separate repos for firmware vs. docs
(rejected — unnecessary split for a project this size); deeply nested
`src/`, `lib/`, `modules/` layers inside firmware (rejected until actual
code volume justifies it — ESP-IDF's own `main/` + `components/`
convention is enough for now).

**Consequence:** If the project later needs multiple boards/firmware
variants, revisit this — not before.
