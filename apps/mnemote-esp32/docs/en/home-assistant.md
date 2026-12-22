# Home Assistant Integration

Home Assistant is the single source of truth. The panel only displays
state and calls services — it holds no smart-home logic of its own.

See [decisions.md](decisions.md) for why the REST API (not WebSocket or
MQTT) was chosen, and for why entities are discovered live from Home
Assistant rather than configured in firmware.

## What you need in Home Assistant

1. A **Long-Lived Access Token**: Home Assistant → your profile (click
   your name, bottom left) → "Security" tab → "Long-Lived Access Tokens"
   → "Create Token". Copy it immediately, it is shown only once.
2. Home Assistant reachable from the panel's Wi-Fi network (same LAN, or
   a URL reachable from it) — e.g. `http://homeassistant.local:8123`,
   a router-provided or `.local` hostname, or the instance's local IP.

That's it — you do **not** need to look up or configure individual
`entity_id`s. The panel discovers everything live (see below).

## How the panel talks to Home Assistant

- Base URL and access token are entered once during Wi-Fi/HA provisioning
  (temporary setup access point — see installation.md) and stored in NVS
  (ESP-IDF's non-volatile storage), never in source code, never in git.
- **Discovering entities**: `POST {base_url}/api/template` with a small
  Jinja template per domain, e.g. for lights:
  `{% for s in (states.light | list)[:60] %}{{ s.entity_id }}|{{ s.name }}\n{% endfor %}`.
  Home Assistant renders this server-side and returns a compact
  `entity_id|name` list — this is what populates each domain tile, with
  no firmware-side entity list to maintain. See `ha_client_list_domain_entities()`
  in `ha_client.c`.
- **Reading state**: `GET {base_url}/api/states/{entity_id}` with header
  `Authorization: Bearer {token}`.
- **Calling a service**: `POST {base_url}/api/services/{domain}/{service}`
  with a JSON body, e.g.
  `{"entity_id": "light.living_room"}` for `light/turn_on`.
- The panel fetches a tile's entities when the user swipes to it (and
  re-fetches every time they swipe back), plus polls the currently
  visible entity-list tile every second while it stays open. This keeps
  the UI responsive to swipes (the fetch runs off the touch-event path —
  see decisions.md) without an event-subscription mechanism.
- If a request fails (network error, timeout, HTTP error, HA down), the
  panel shows a clear offline state (see below) and keeps retrying — it
  never blocks or freezes the UI.

## Which entity domains are supported

The firmware is written against generic Home Assistant concepts, not one
specific device or a fixed list of entities. Every tile discovers its
entities live (see above); these are the domains with a tile today:

| Domain | Tile | Purpose | Notes |
|---|---|---|---|
| `light.*` | Light | on/off, brightness | brightness slider only if the entity reports `brightness` in its attributes |
| `switch.*` | Switch | on/off | outlets etc. |
| `scene.*` | Scenes | trigger | calls `scene/turn_on`, no state to poll |
| `climate.*` | Climate | show current temp, set target temperature | calls `climate/set_temperature`; actual supported modes come from the entity's `hvac_modes`/`supported_features` attributes — not assumed |
| `cover.*` | Cover | open / close / stop | calls `cover/open_cover`, `cover/close_cover`, `cover/stop_cover` |
| `humidifier.*` | Humidifier | on/off | same simple toggle model as Switch; target-humidity control not implemented yet |
| `media_player.*` | Media / TV | power, play/pause, volume, mute, navigation | see below — capabilities vary a lot per integration |
| `sensor.*` | Sensors | read-only value display | no generic "control" model for sensors, so this tile is view-only — satisfies "viewable" for domains without an obvious action |
| `weather.*` | shown on Home | condition + temperature of the first `weather.*` entity found | refreshed every ~5 minutes, not every second (weather doesn't change that fast) |

Domains without a tile yet (e.g. `lock.*`, `vacuum.*`, `fan.*`,
`binary_sensor.*`) aren't wired up — adding one is a matter of adding
another tile + calling `ha_client_list_domain_entities()` for that
domain string, following the pattern of an existing tile.

## TV / media player: don't assume features

Not every `media_player` entity supports the same services. The Media/TV
tile lists discovered `media_player.*` entities; tapping one opens a
detail screen that checks the entity's `supported_features` bitmask
(from `/api/states/<entity_id>` attributes) and only shows the buttons
that bitmask actually reports (power, play/pause, previous/next track,
volume up/down, mute) — see the `MEDIA_SUPPORT_*` bit constants in
`ui.c`. If a feature isn't supported by a given entity, that button is
hidden entirely rather than shown disabled or sent anyway.

**MANUAL TEST REQUIRED**: confirm against your actual TV integration
which buttons appear and whether they do what's expected — this depends
entirely on the specific integration and can't be verified generically.

## Entity discovery (what the panel displays)

There is no entity configuration file anymore (the original
`entity_config.c` approach was replaced — see decisions.md). Every
domain tile calls `ha_client_list_domain_entities("light", ...)` (etc.)
when the user swipes to it, which asks Home Assistant's template API to
list that domain's entities. Anything you have in Home Assistant shows
up automatically; nothing needs to be added, renamed, or removed in
firmware when your Home Assistant setup changes.

The response is capped at 60 entities per domain (`(states.X | list)[:60]`
in `ha_client.c`) to keep the response small enough for the ESP32-C6's
limited RAM (no PSRAM) — if a domain has more entities than that on a
very large installation, only the first 60 (in Home Assistant's own
ordering) are shown.

## Error states

| Situation | What the panel shows |
|---|---|
| Wi-Fi not connected | Wi-Fi icon shows a cross; automatic reconnect |
| Wi-Fi OK, Home Assistant unreachable | "Home Assistant offline" on the Home tile / More tile |
| HA reachable, entity not found (404) | That specific request fails silently (logged as a warning); doesn't crash the tile |

## Polling interval

A short, fixed interval (about 1 second, only while an entity-list tile
is open) is used, plus an immediate poll right after a user action. This
is deliberately simple (no event-subscription bookkeeping); the tradeoff
is documented in [decisions.md](decisions.md).
