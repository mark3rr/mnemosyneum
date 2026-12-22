<!--
  fritzing.md -- Benutzerdoku „Fritzing" (Test, ADR-0203).
  Spiegel: docs/en/wiki/02-dienste/fritzing.md (check-uebersetzungen.py).
  Baustein: compose/system/fritzing.yml. Noch Test auf Port :3100.
-->
# Fritzing (Test)

**Fritzing** ist ein Programm zum Entwerfen von Elektronik (Steckbrett,
Schaltplan, Platine) — nützlich für eigene ESP-/Bastelprojekte. Es ist eine
**Desktop-App** ohne Browser-Version. Darum läuft es bei Mnemosyneum als
**Desktop im Browser**: ein kleiner Container zeigt einen Arbeitsplatz mit
Fritzing, den du im Browser bedienst. Deine Entwürfe liegen lokal auf dem Server.

> **Für den großen Bildschirm (Computer/Laptop) gedacht** – Fritzing ist ein
> Maus-Werkzeug, am Handy nur die Notfall-Ansicht.

## Öffnen
- Kachel **„Fritzing"** oder `https://<server>:12443/` (hinter dem
  Mnemosyneum-Proxy, vertrauenswürdiges Zertifikat – keine Warnung).
- **Fritzing startet von selbst** im Browser-Desktop. Dann wie gewohnt arbeiten;
  Speichern landet im Container (auf eigener Platte, Volume `fritzing-config`).
- Falls du Fritzing schließt, öffnest du es wieder über das Programm-Menü des
  Desktops (Kategorie Bildung/Elektronik).
