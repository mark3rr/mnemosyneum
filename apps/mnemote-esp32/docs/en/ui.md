# UI Design

## Visual style

Mnemosyneum design (since 2026-12-22): the panel uses the same accent
tokens as the Mnemosyneum dashboard, adapted to this small LCD.

| Role | Color | Used for |
|---|---|---|
| Background, panels | `#000000` | screen, rows, cards, buttons |
| Border | `#6A6A80` (neutral grey) | row/card outlines, switch and slider track |
| Text | `#FFFFFF` | names, labels |
| Muted text | `#C9D3F2` | hints |
| Violet accent | `#C8B4FF` | everything you can touch: switches, sliders, button outlines, title bar, scrollbars |
| Cyan accent | `#7FEEFF` | read-only readings: weather, sensor values |
| Alert | `#FF879B` | "Home Assistant offline" |

- **Black, not navy.** The dashboard's dark navy (`#060912`/`#10192B`)
  renders as a bright, saturated blue on this LCD, so background and
  panels are pure black; grey borders carry the shapes. See
  `decisions.md`.
- **Tile header:** tile name in white (Montserrat 20) with a short
  violet bar underneath, like the dashboard's section headers.
- **Rounded panels** (radius 8) for rows, cards and buttons.
- **Long names wrap** (centered, up to two lines) on full-width list
  buttons (Scenes, media players, sources, apps) instead of being clipped.
- The stock LVGL theme is initialised with violet/cyan as primary/
  secondary colors so built-in parts (scrollbars, pressed states) match.
- No animation beyond the tileview's own swipe. Large touch targets,
  little text, fast response -- calm and focus-friendly (Mnemosyneum
  ADR-0194).

## Screen

172 × 320 px, capacitive touch, portrait orientation (verified against
the official Waveshare demo — see `hardware.md`).

## Navigation: swipeable tiles, not a menu

The whole UI is one horizontal `lv_tileview` — swipe left/right to move
between tiles, the same interaction model as the official Waveshare
factory-test firmware. There is no separate "Home screen with a button
menu" anymore (the original v1 layout); every domain is a tile in the
same row. See `docs/en/decisions.md` for why this replaced the earlier
scrolling-menu design.

Tile order (left to right):

```
Home → Light → Media/TV → Scenes → Climate → Switch → Cover → Humidifier → Sensors → More
```

Ordered to put the domains from the original brief (Light, TV, Scenes,
Climate) right after Home, then the domains added afterward, with the
lower-interaction ones (Sensors, More) last.

The Media/TV tile is the one exception with a second navigation level:
tapping a media_player entity opens a temporary detail screen (its own
LVGL screen, with a "‹ Back" button) for that entity's controls, since
that's a genuinely different screen, not another top-level tile.

## Home tile (sketch, 172×320)

```
┌──────────────────────────┐
│  14:32          Wi-Fi ▮▮▮ │  status row: time, Wi-Fi
│  Wed, 13 Aug       ▮ 86%  │  date, battery
├──────────────────────────┤
│                          │
│      Sunny · 22°          │  weather (accent color), if a
│                          │  weather.* entity exists
│                          │
│  Swipe left for Light,    │  hint text (muted gray)
│  Media, Scenes, Climate,  │
│  Switch, Cover, ...       │
└──────────────────────────┘
```

## Entity-list tiles (Light, Switch, Humidifier — sketch)

```
┌──────────────────────────┐
│  Light                    │  tile title (accent color)
├──────────────────────────┤
│  Living Room        [ON] │  tap switch = toggle
│  ▓▓▓▓▓▓▓▓▓▓░░░░░░  72%   │  brightness slider (accent), only if
├──────────────────────────┤  the entity reports "brightness"
│  Bedroom            [OFF]│
├──────────────────────────┤
│  ...                     │  scrolls vertically if it overflows
└──────────────────────────┘
```

Entities are discovered live from Home Assistant, not configured in
firmware — see `home-assistant.md`. Each row: name, on/off toggle (tap =
`light/turn_on` or `light/turn_off` / `switch/...` / `humidifier/...`),
and — only for lights that report a `brightness` attribute — a slider
below it.

## Scenes tile (sketch)

```
┌──────────────────────────┐
│  Scenes                   │
├──────────────────────────┤
│   ┌──────────────────┐  │
│   │     Morning        │  │
│   └──────────────────┘  │
│   ┌──────────────────┐  │
│   │     Evening        │  │
│   └──────────────────┘  │
│   ...                     │
└──────────────────────────┘
```

Full-width buttons, one tap = `scene/turn_on`. No confirmation dialogs
and no state to poll — scenes are fire-and-forget.

## Climate tile (sketch)

```
┌──────────────────────────┐
│  Climate                   │
├──────────────────────────┤
│  Living Room (21.5° now)  │
│   [-]     22.0°     [+]   │  target temp (accent), +/- buttons
├──────────────────────────┤
│  ...                      │  one block per climate.* entity
└──────────────────────────┘
```

Only calls `climate/set_temperature`; mode switching is not implemented
yet (see PROJECT.md).

## Cover tile (sketch)

```
┌──────────────────────────┐
│  Cover                     │
├──────────────────────────┤
│  Living Room Blinds        │
│   [▲]      [■]      [▼]   │  open / stop / close
├──────────────────────────┤
│  ...                      │
└──────────────────────────┘
```

## Media / TV tile + detail screen (sketch)

```
Tile (list):                  Detail screen (after tapping one):
┌──────────────────────────┐  ┌──────────────────────────┐
│  Media / TV                │  │ ‹ Back      Living Room TV│
├──────────────────────────┤  ├──────────────────────────┤
│   Living Room TV           │  │  [Power] ◀◀ ⏸ ▶▶       │  only buttons the
├──────────────────────────┤  │                          │  entity's
│   Kitchen Speaker          │  │  Vol-  🔇  Vol+          │  supported_features
└──────────────────────────┘  └──────────────────────────┘  actually reports
```

## Sensors tile (sketch, read-only)

```
┌──────────────────────────┐
│  Sensors                   │
├──────────────────────────┤
│  Living Room Temp: 21.3    │  name: state, no controls
│  Outdoor Humidity: 58      │
│  ...                      │
└──────────────────────────┘
```

Satisfies "viewable" for domains that don't have an obvious generic
control model — see `home-assistant.md`.

## More tile

Shows Wi-Fi status (SSID, signal), Home Assistant connection status,
firmware version. Not a general settings app; kept minimal for v1.

## Error / offline states

- Wi-Fi disconnected: the Wi-Fi icon in the status row shows a small
  cross next to it; automatic reconnect happens in the background.
- Home Assistant unreachable: "Home Assistant offline" text appears
  under the status row (Home tile) and on the More tile.

See `home-assistant.md` for exact trigger conditions.
