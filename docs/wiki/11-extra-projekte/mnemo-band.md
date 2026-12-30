# Mnemo-Band (Begleiter am Handgelenk)

🇬🇧 [English](../../en/wiki/11-extra-projekte/mnemo-band.md) · 🇩🇪 **Deutsch**

Ein M5StickC am Armband als kleiner Begleiter für das Mnemosyneum: Uhr,
Server-Zustand, Einkaufsliste und Fokus-Timer im Mnemosyneum-Design
(schwarzer Grund, Violett und Cyan). **Extra-Projekt** (siehe
Extra-Projekte – Übersicht), **aktiv in Entwicklung**.

---

## Ziel

Nach diesem Artikel weißt du, was das Band anzeigt, wie du es bedienst,
wie es zu neuer Firmware kommt und wo der Quellcode liegt.

---

## Voraussetzungen

- Für die Bedienung: keine. Einmal das WLAN einrichten (siehe unten).
- Für Firmware-Änderungen: ESP-IDF 5.5 mit Toolchain für `esp32`
  (`install.sh esp32`) und LVGL 8, siehe `README.de.md` im Projektarchiv.

---

## Schritt-für-Schritt-Anleitung

1. **WLAN einrichten:** Beim ersten Start (oder Seitentaste beim
   Einschalten halten) öffnet das Band das WLAN `Mnemo-Band-Setup`. Mit dem
   Handy verbinden, `http://192.168.4.1` öffnen, WLAN-Name und Passwort
   eintragen. Das Band startet neu.
2. **Seiten wechseln:** Die große M5-Taste vorn schaltet das Display ein und
   blättert: **Uhr → Server → Einkaufen → Fokus → Einstellungen**.
3. **Uhr:** Uhrzeit, Datum, Akku. Darunter ein Punkt für den Server-Zustand.
   Seitentaste lang drücken schaltet den **Offline-Modus** ein oder aus
   (WLAN ganz aus).
4. **Server:** CPU mit Temperatur, RAM, Dienste (gesund/gesamt),
   Nachtschicht. Auf dieser Seite wird alle 10 s aktualisiert.
5. **Einkaufen:** die offenen Einträge der Liste „Einkaufen“. Seitentaste =
   nächster Eintrag, lang drücken = abhaken. Abhaken gilt **nur auf dem
   Band**, die echte Liste bleibt unverändert. Die Liste bleibt auf dem Band
   gespeichert und ist im Laden ohne WLAN lesbar.
6. **Fokus:** Timer 25 / 15 / 5 / 50 min. Seitentaste = Start / Pause, lang
   drücken = andere Dauer oder zurücksetzen. Am Ende pulsiert das Display und
   die LED blinkt.
7. **Handgelenk heben** schaltet das Display ein (Display dreht sich innerhalb
   von 2 s nach oben). Es geht nach 10 s aus. Die Ein/Aus-Taste schaltet es
   sofort aus.
8. **Einstellungen:** Seitentaste = nächster Punkt, lang drücken = Wert ändern.
   **Ausrichtung** Auto / Fest 1 / Fest 2 (feste Bildrichtung je nach
   Handgelenk), **Heben** normal / empfindlich / aus, **WLAN** an / aus.
   Oben rechts steht die Firmware-Version.

---

## Erfolgskontrolle

- Nach dem Start steht unten auf der Uhr-Seite kurz `Mnemo-Band <Version>`.
- Der Punkt unter der Uhrzeit ist cyan und daneben steht „Mnemosyneum ok“.
- Die Server-Seite zeigt eine Datenzeit von wenigen Sekunden.

---

## Typische Fehler

| Anzeige | Bedeutung | Abhilfe |
|---|---|---|
| „unterwegs“ | Heim-WLAN nicht gefunden | Normal außer Haus. Das Band sucht immer seltener (bis alle 30 min), kein Alarm. |
| „Offline-Modus“ | WLAN von Hand aus | Auf der Uhr-Seite Seitentaste lang drücken. |
| „Server offline“ (rot) | WLAN da, Server dreimal nicht erreichbar | Server prüfen. |
| „Update-Fehler ESP_ERR_…“ | Firmware-Update gescheitert | Code ins Projekt-Repo, Log per USB lesen. |
| Einkaufsseite fehlt | Kein Schlüssel für die Liste gesetzt | Schlüssel per USB eintragen (siehe unten). |
| Schrift steht auf dem Kopf | Lage zu flach | Band kurz senkrecht halten, das Bild dreht sich nach der oberen langen Seite. |

---

## Rückgängig machen

Die Original-Firmware von M5Stack ist gesichert
(`backup/original-firmware.bin` im lokalen Projektordner, nicht im Archiv)
und lässt sich per `esptool.py write_flash 0 …` zurückspielen.

---

## Dienst-Referenz

### Zweck

Ein Blick aufs Handgelenk statt aufs Handy: Uhrzeit, ob der Server gesund ist,
was auf der Einkaufsliste steht, und ein Fokus-Timer ohne Ablenkung.

### Architektur und Einordnung

**Läuft nicht auf Mnemosyneum**, eigenständiger ESP32 (ESP-IDF + LVGL, kein
Arduino). Spricht nur HTTPS mit dem Server, geprüft gegen dessen Root-CA:

- `GET /api/stats` (wie das Dashboard, ohne Schlüssel) für den Server-Zustand
- `GET /v1/band/einkaufen` für die Einkaufsliste, mit **eigenem Schlüssel**
  nur für diese Route (ADR-0204)
- Firmware-Updates aus `https://<server>/extra-projekte/mnemo-band-ota/`

**Akku:** Der Akku ist klein (80 mAh). WLAN ist nur an, wenn etwas zu holen
ist (Uhrzeit alle 6 h, Server-Daten beim Hinsehen, im Hintergrund alle 15 min
für die Warn-LED). Dazwischen schläft der Prozessor.

**Updates über WLAN:** Das Band lädt `version.txt` und `mnemo-band.bin` aus
dem OTA-Ordner, 20 s nach dem Start, alle 6 h oder sofort, wenn die M5-Taste
1 s gehalten wird. Die Version im Image muss zu `version.txt` passen.
Startet die neue Firmware nicht bis ins WLAN, fällt der Bootloader auf die
vorherige zurück. Während ein Fokus-Timer läuft, wartet der Neustart.

### Steckbrief

| Feld | Wert |
|---|---|
| Hardware | M5StickC (ESP32-PICO-D4, 4 MB Flash, ST7735S 80×160, AXP192, BM8563, MPU6886) am Armband |
| Firmware | ESP-IDF v5.5.5 (Target `esp32`), LVGL 8.4; Version wird nach dem Start kurz angezeigt |
| Updates | über WLAN aus `extra-projekte/mnemo-band-ota/` (zwei OTA-Bereiche, Rückfall) |
| Netzwerk | WLAN, nur ausgehend HTTPS zum Server |
| Status | Aktiv in Entwicklung. Getestet: Display, WLAN-Einrichtung, Uhrzeit, Update über WLAN, Drehung. Einkaufsliste abrufen (1.1.0). Noch offen: Handgelenk-Heben ab 1.1.2 (1.1.1 war zu streng), Offline-Modus, Abhaken, Akkulaufzeit. |
| Projektarchiv (Download) | [`mnemo-band.zip`](https://mnemosyneum.fritz.box/extra-projekte/mnemo-band.zip) (Quellcode, Doku DE/EN, ohne Zugangsdaten) |

### Backup und Wiederherstellung

Firmware aus dem Projektarchiv bauen und flashen (`idf.py flash`, danach per
WLAN). WLAN-Daten, Listen-Schlüssel und die gespeicherte Liste liegen nur im
Flash des Bands (NVS). Nach einem Löschen das WLAN neu einrichten und den
Schlüssel neu eintragen.

### Benutzerverwaltung / Passwortverwaltung / API-Keys

- **WLAN-Passwort:** nur über die Einrichtungsseite eingegeben, nur im NVS.
- **Listen-Schlüssel:** eigener API-Client `band` mit Scope `band` (ADR-0204).
  Er wird per USB-Konsole geschrieben (`liste-schluessel <key>`, 115200 Baud)
  und nie ausgegeben. `liste-schluessel -` entfernt Schlüssel und Liste.
  Steht nie in Dateien oder Git.

### Reverse-Proxy- und TLS-Konfiguration

Keine eigene. Das Band nutzt die bestehenden Caddy-Adressen und trägt die
Root-CA des Servers in der Firmware (`main/mnemo_root.pem`, öffentliches
Zertifikat).

### Abhängigkeiten

Uhr und Fokus-Timer laufen ohne Server. Server-Seite und Warn-LED brauchen
`/api/stats`, die Einkaufsseite die Route `/v1/band/einkaufen` und den
Abgleich der iPhone-App ([Geteilte Erinnerungen](../02-dienste/erinnerungen.md)).

### Healthcheck

Das Band lauscht auf keinem Port. Zustand am Display: Punkt unter der Uhrzeit,
Datenalter auf der Server-Seite, Version nach dem Start.

### Bekannte Einschränkungen

- **Firmware-Images sind nicht signiert.** Wer in den OTA-Ordner schreiben
  kann, kann das Band aktualisieren (Admin-Zugriff auf die Freigabe).
- **Schrift ohne Umlaute:** Die eingebaute Schrift kennt nur ASCII; ä/ö/ü/ß
  werden als ae/oe/ue/ss angezeigt.
- **Abhaken nur lokal:** bewusst, die echte Liste ändert nur die iPhone-App.
- **Große dunkle Farbflächen** wirken auf diesem LCD blau, darum schwarzer
  Grund und Farbe nur als Akzent (wie beim Mnemote).

---

## Weiterführende Artikel

- [Geteilte Erinnerungen](../02-dienste/erinnerungen.md): woher die
  Einkaufsliste kommt
