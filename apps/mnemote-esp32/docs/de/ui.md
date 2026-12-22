# UI-Design

## Optischer Stil

Mnemosyneum-Design (seit 22.12.2026): Das Panel nutzt dieselben
Akzentfarben wie das Mnemosyneum-Dashboard, angepasst an das kleine LCD.

| Rolle | Farbe | Verwendung |
|---|---|---|
| Hintergrund, Flächen | `#000000` | Bildschirm, Zeilen, Karten, Tasten |
| Rahmen | `#6A6A80` (neutrales Grau) | Umrandung von Zeilen/Karten, Schalter- und Reglerspur |
| Text | `#FFFFFF` | Namen, Beschriftungen |
| Gedämpfter Text | `#C9D3F2` | Hinweise |
| Violett | `#C8B4FF` | alles Bedienbare: Schalter, Regler, Tastenrahmen, Titelbalken, Bildlaufleisten |
| Cyan | `#7FEEFF` | reine Messwerte: Wetter, Sensorwerte |
| Warnung | `#FF879B` | „Home Assistant offline“ |

- **Schwarz statt Navy.** Das dunkle Navy des Dashboards (`#060912`/
  `#10192B`) erscheint auf diesem LCD als kräftiges, helles Blau. Darum
  sind Hintergrund und Flächen reines Schwarz; graue Rahmen geben die
  Form. Siehe `decisions.md`.
- **Kachelkopf:** Kachelname in Weiß (Montserrat 20) mit kurzem violettem
  Balken darunter, wie die Abschnittsköpfe im Dashboard.
- **Abgerundete Flächen** (Radius 8) für Zeilen, Karten und Tasten.
- **Lange Namen brechen um** (zentriert, bis zu zwei Zeilen) auf
  breiten Listentasten (Szenen, Mediaplayer, Quellen, Apps), statt
  abgeschnitten zu werden.
- Das LVGL-Standardtheme wird mit Violett/Cyan als Primär-/Sekundärfarbe
  initialisiert, damit eingebaute Teile (Bildlaufleisten, Drückzustände)
  passen.
- Keine Animation außer dem Wisch-Übergang. Große Touchflächen, wenig
  Text, schnelle Reaktion -- ruhig und fokusfreundlich (Mnemosyneum
  ADR-0194).

## Display

172 × 320 px, kapazitiver Touch, Hochformat (gegen die offizielle
Waveshare-Demo verifiziert — siehe `hardware.md`).

## Navigation: wischbare Kacheln, kein Menü

Die gesamte UI ist eine einzige horizontale `lv_tileview` — nach
links/rechts wischen, um zwischen Kacheln zu wechseln, dasselbe
Interaktionsmodell wie die offizielle Waveshare-Factory-Test-Firmware.
Es gibt keinen separaten "Home-Screen mit Button-Menü" mehr (das
ursprüngliche v1-Layout); jede Domäne ist eine Kachel in derselben
Reihe. Siehe `docs/de/decisions.md`, warum dies das frühere
Scroll-Menü-Design abgelöst hat.

Kachel-Reihenfolge (links nach rechts):

```
Home → Light → Media/TV → Scenes → Climate → Switch → Cover → Humidifier → Sensors → More
```

So sortiert, dass die Domänen aus dem ursprünglichen Auftrag (Licht, TV,
Szenen, Klima) direkt nach Home kommen, danach die später hinzugefügten
Domänen, mit den Domänen mit geringerer Interaktion (Sensoren, Mehr) am
Ende.

Die Media/TV-Kachel ist die einzige Ausnahme mit einer zweiten
Navigationsebene: Ein Tap auf eine media_player-Entity öffnet einen
temporären Detailscreen (ein eigener LVGL-Screen mit "‹ Zurück"-Button)
für die Steuerung dieser Entity, da das ein echt anderer Screen ist,
keine weitere Top-Level-Kachel.

## Home-Kachel (Skizze, 172×320)

```
┌──────────────────────────┐
│  14:32          Wi-Fi ▮▮▮ │  Statuszeile: Uhrzeit, WLAN
│  Mi, 13 Aug        ▮ 86%  │  Datum, Akku
├──────────────────────────┤
│                          │
│      Sonnig · 22°         │  Wetter (Akzentfarbe), falls eine
│                          │  weather.*-Entity existiert
│                          │
│  Nach links wischen für   │  Hinweistext (gedämpftes Grau)
│  Light, Media, Scenes,    │
│  Climate, Switch, ...     │
└──────────────────────────┘
```

## Entity-Listen-Kacheln (Light, Switch, Humidifier — Skizze)

```
┌──────────────────────────┐
│  Light                    │  Kachel-Titel (Akzentfarbe)
├──────────────────────────┤
│  Wohnzimmer          [AN]│  Tap auf Schalter = Umschalten
│  ▓▓▓▓▓▓▓▓▓▓░░░░░░  72%   │  Helligkeitsregler (Akzent), nur falls
├──────────────────────────┤  die Entity "brightness" liefert
│  Schlafzimmer       [AUS]│
├──────────────────────────┤
│  ...                     │  scrollt vertikal bei Überlauf
└──────────────────────────┘
```

Entities werden live aus Home Assistant erkannt, nicht in der Firmware
konfiguriert — siehe `home-assistant.md`. Jede Zeile: Name,
An/Aus-Schalter (Tap = `light/turn_on` bzw. `light/turn_off` /
`switch/...` / `humidifier/...`), und — nur bei Lichtern mit
`brightness`-Attribut — ein Regler darunter.

## Szenen-Kachel (Skizze)

```
┌──────────────────────────┐
│  Scenes                   │
├──────────────────────────┤
│   ┌──────────────────┐  │
│   │      Morning        │  │
│   └──────────────────┘  │
│   ┌──────────────────┐  │
│   │      Evening        │  │
│   └──────────────────┘  │
│   ...                     │
└──────────────────────────┘
```

Vollbreite Buttons, ein Tap = `scene/turn_on`. Keine
Bestätigungsdialoge und kein Zustand zum Pollen — Szenen sind
Fire-and-Forget.

## Klima-Kachel (Skizze)

```
┌──────────────────────────┐
│  Climate                   │
├──────────────────────────┤
│  Wohnzimmer (21.5° jetzt) │
│   [-]     22.0°     [+]   │  Solltemperatur (Akzent), +/- Buttons
├──────────────────────────┤
│  ...                      │  ein Block pro climate.*-Entity
└──────────────────────────┘
```

Ruft nur `climate/set_temperature` auf; Moduswechsel ist noch nicht
implementiert (siehe PROJECT.md).

## Rollladen-Kachel (Skizze)

```
┌──────────────────────────┐
│  Cover                     │
├──────────────────────────┤
│  Wohnzimmer-Rollladen      │
│   [▲]      [■]      [▼]   │  öffnen / stoppen / schließen
├──────────────────────────┤
│  ...                      │
└──────────────────────────┘
```

## Media-/TV-Kachel + Detailscreen (Skizze)

```
Kachel (Liste):                Detailscreen (nach Tap):
┌──────────────────────────┐  ┌──────────────────────────┐
│  Media / TV                │  │ ‹ Zurück    Wohnzimmer-TV │
├──────────────────────────┤  ├──────────────────────────┤
│   Wohnzimmer-TV             │  │  [Power] ◀◀ ⏸ ▶▶       │  nur Buttons, die
├──────────────────────────┤  │                          │  das
│   Küchen-Lautsprecher       │  │  Vol-  🔇  Vol+          │  supported_features-
└──────────────────────────┘  └──────────────────────────┘  Attribut meldet
```

## Sensoren-Kachel (Skizze, nur Lesen)

```
┌──────────────────────────┐
│  Sensors                   │
├──────────────────────────┤
│  Wohnzimmer-Temp: 21.3     │  Name: Zustand, keine Steuerung
│  Außen-Luftfeuchte: 58     │
│  ...                      │
└──────────────────────────┘
```

Erfüllt "einsehbar" für Domänen ohne offensichtliches generisches
Steuerungsmodell — siehe `home-assistant.md`.

## Mehr-Kachel

Zeigt WLAN-Status (SSID, Signal), Home-Assistant-Verbindungsstatus,
Firmware-Version. Keine allgemeine Einstellungs-App, für Version 1
bewusst minimal gehalten.

## Fehler-/Offline-Zustände

- WLAN getrennt: Das WLAN-Symbol in der Statuszeile zeigt daneben ein
  kleines Kreuz; automatischer Reconnect läuft im Hintergrund.
- Home Assistant nicht erreichbar: Text "Home Assistant offline"
  erscheint unter der Statuszeile (Home-Kachel) und auf der
  Mehr-Kachel.

Siehe `home-assistant.md` für die genauen Auslösebedingungen.
