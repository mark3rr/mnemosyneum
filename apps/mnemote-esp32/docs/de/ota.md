# Firmware-Updates über WLAN (OTA)

Seit Firmware 1.1.0 aktualisiert sich das Panel selbst über WLAN. Ein
USB-Kabel braucht es nur einmal, um die erste OTA-fähige Firmware
aufzuspielen (oder zur Rettung).

## So funktioniert es

- **Abholen, kein offener Port.** Das Panel lauscht nie im Netz. Eine
  Minute nach dem Start und danach alle 6 Stunden liest es
  `<home-assistant>/local/mnemote/version.txt`. Home Assistant liefert
  seinen Ordner `config/www/` unter `/local/` ohne Anmeldung aus.
- Weicht diese Version von der laufenden ab, lädt es
  `/local/mnemote/mnemote.bin` in den **anderen** App-Bereich. Vor dem
  Schreiben prüft es, ob die im Image eingebaute Version zu `version.txt`
  passt (veraltete oder falsche Uploads werden übersprungen).
- Neu gestartet wird erst nach **1 Minute ohne Berührung** -- nie
  während der Bedienung.
- **Rückfall:** Die neue Firmware bestätigt sich, sobald Oberfläche und
  WLAN laufen. Stürzt sie vorher ab, startet der Bootloader wieder die
  vorherige Firmware. Eine zurückgerollte Version wird nicht erneut
  versucht.
- Die Kachel „More“ zeigt die laufende Version.

## Speicheraufteilung (8 MB Flash)

| Name | Offset | Größe | Zweck |
|---|---|---|---|
| nvs | 0x9000 | 24 KB | WLAN- + Home-Assistant-Einstellungen (Position unverändert) |
| otadata | 0xF000 | 8 KB | welcher Bereich startet |
| phy_init | 0x11000 | 4 KB | Funk-Kalibrierung |
| ota_0 | 0x20000 | 3 MB | App-Bereich A |
| ota_1 | 0x320000 | 3 MB | App-Bereich B |

Die alte Aufteilung hatte einen App-Bereich mit 1,5 MB (zu 98 % voll).
`nvs` behielt Offset und Größe, darum bleiben die gespeicherten
Einstellungen beim Wechsel per USB erhalten.

## Ein Update veröffentlichen

1. `firmware/touch-controller/version.txt` erhöhen (z. B. `1.1.1`).
2. `idf.py build`
3. `tools/ota-publish.sh <home-assistant-config-ordner>` -- kopiert das
   Image nach `www/mnemote/mnemote.bin` und schreibt danach
   `www/mnemote/version.txt`.
4. Innerhalb von 6 Stunden (oder nach einem Neustart des Panels)
   aktualisiert es sich selbst.

Sicherheit: Wer in den `www`-Ordner von Home Assistant schreiben kann, kann
das Panel aktualisieren -- das ist ohnehin voller Admin-Zugriff. Images
sind nicht signiert. `/local/` ist im Heimnetz für alle lesbar (dort liegt
nur das Firmware-Image, keine Geheimnisse -- Zugangsdaten liegen im NVS
des Panels).
