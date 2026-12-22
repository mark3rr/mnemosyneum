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

> **Noch im Test.** Für den großen Bildschirm (Computer/Laptop) gedacht –
> Fritzing ist ein Maus-Werkzeug, am Handy unpraktisch.

## Öffnen
- Kachel **„Fritzing"** oder `https://<server>:3100/`.
- Beim ersten Mal warnt der Browser wegen des (noch) eigenen Zertifikats →
  **„Details → trotzdem öffnen"** (im Test normal; später hinter dem
  Mnemosyneum-Proxy mit vertrauenswürdigem Zertifikat).
- Im Browser-Desktop **Fritzing aus dem Programm-Menü** starten (Kategorie
  Bildung/Elektronik). Dann wie gewohnt arbeiten; Speichern landet im Container.

## Hinweis
Dies ist ein erster Test. Wenn es sich bewährt, kommt es hinter den Proxy
(vertrauenswürdiges Zertifikat), ggf. mit automatischem Start von Fritzing.
