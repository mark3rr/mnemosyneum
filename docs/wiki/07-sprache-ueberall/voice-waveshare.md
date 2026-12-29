# Sprachgerät mit dem Waveshare ESP32-S3-AUDIO-Board

🇬🇧 [English](../../en/wiki/07-sprache-ueberall/voice-waveshare.md) · 🇩🇪 **Deutsch**

Das **Waveshare ESP32-S3-AUDIO-Board** wird mit ESPHome zu einem Sprach-Satelliten für Home Assistant. Es
hört auf „Okay Nabu“ oder ein eigenes Weckwort, lernt aus seinen Fehlern und kann unterwegs über das
Mnemosyneum-Relais antworten. Die Firmware der [Voice PE](voice-pe-nemo.md) passt nicht auf das Board, weil
Mikrofon- und Tonbausteine andere sind.

---

## Stand (2026-12-29)

**Am Gerät geprüft:** Betrieb im WLAN und in Home Assistant, Weckwort, Mikrofon, Antworten, Startton, Updates über das
WLAN und das Lernen aus dem Gebrauch (in den ersten 22 Stunden 46 richtige
Aufwecker und 3 falsche, bei strenger Schwelle 0,99).

**Nur am Computer geprüft, noch nicht am Gerät:** das Einrichtungs-WLAN mit seiner Seite, weitere WLANs, der Weg über
das Relais und das Passwort für Updates. Der Bau aus diesem Paket mit „Okay Nabu“ gelingt, aufgespielt wurde er so noch
nicht.

---

## Voraussetzungen

- Das Board, ein USB-C-Datenkabel und ein Computer mit macOS oder Linux
- Home Assistant mit einer Assist-Pipeline
- Zum Bauen: ESPHome ab 2026.12.1 und rund 5 GB freier Platz

---

## Schritt-für-Schritt-Anleitung

### 1. Alte Software sichern

Das Board kam mit „XiaoZhi“. Die Sicherung kann WLAN-Zugangsdaten enthalten, also nicht weitergeben.

```bash
esptool.py --port /dev/cu.usbmodem101 -b 921600 read_flash 0 0x1000000 original-16MB.bin
```

### 2. Dateien vorbereiten

```bash
git clone https://github.com/Mark3rr/mnemosyneum.git
cd mnemosyneum/apps/mnemo-voice
./prepare.sh
```

Das Skript lädt die Grundlage
[esphome-waveshare-esp32-s3-audio-va](https://github.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va) v1.5.0,
prüft sie, trägt unsere Änderungen ein und legt `secrets.yaml` mit zwei zufälligen Passwörtern an: eines für das
Einrichtungs-WLAN, eines für Updates. **Notiere dir das Passwort für das Einrichtungs-WLAN**, du brauchst es in
Schritt 4. Gib `secrets.yaml` nicht weiter.

Anpassen kannst du alles in `voice.yaml`:

| Was | Zeile |
|---|---|
| Name in Home Assistant und des Einrichtungs-WLANs | `friendly_name` |
| Zeitzone | `posix_timezone` |
| Startton (MP3, FLAC oder WAV) | `boot_sound_file` |
| Eigenes Weckwort | Abschnitt `micro_wake_word` am Ende, die `#` entfernen |

„Okay Nabu“ ist der Standard, Alexa, Hey Jarvis und Hey Mycroft sind enthalten. Ein eigenes Modell wie „Nemo“ gehört
in den Ordner `model`. Es liegt nicht bei, weil es mit Stimmen der Familie trainiert ist.

### 3. Bauen und aufspielen

`erase_flash` löscht alles auf dem Board, deshalb erst die Sicherung prüfen (genau 16.777.216 Bytes).

```bash
esphome compile voice.yaml
esptool.py --port /dev/cu.usbmodem101 erase_flash
esptool.py --port /dev/cu.usbmodem101 -b 921600 write_flash 0x0 \
  .esphome/build/mnemo-voice/build/firmware.factory.bin
```

### 4. WLAN eintragen

1. Etwa eine Minute warten, bis der Ring langsam warmweiß leuchtet.
2. Mit dem Handy das WLAN **„Mnemo Voice“** wählen, das Passwort steht in `secrets.yaml`.
3. Die Seite öffnet sich meist von selbst, sonst `http://192.168.4.1` aufrufen.
4. WLAN wählen, Passwort eintragen, speichern. Das Board kann nur 2,4 GHz.

Das erste WLAN gilt als das zu Hause. Bis zu vier weitere, zum Beispiel ein Handy-Hotspot, kommen auf derselben Seite
dazu. Später öffnest du sie wieder, indem du die **mittlere Taste 5 Sekunden** hältst oder in Home Assistant auf „Open
setup network“ tippst. Nach 10 Minuten ohne Eingabe kehrt das Gerät in sein WLAN zurück.

Am Mac geht es auch per USB mit `WLAN-einrichten.command`. Der Helfer nutzt das Python von PlatformIO
(`~/.platformio/penv`).

### 5. In Home Assistant hinzufügen

Unter **Einstellungen → Geräte & Dienste** erscheint „Mnemo Voice“. Erscheint es nicht, dort die Integration
„ESPHome“ hinzufügen und die Adresse des Geräts eintragen. Danach beim Gerät den Assistenten und unter „Wake word“ das
Weckwort wählen.

**Eigene Dienste:** Welche Spracherkennung, KI und Stimme antworten, legst du in Home Assistant beim Assistenten fest.
Mnemosyneum ist dafür nicht nötig.

### 6. Unterwegs über das Relais (nur mit Mnemosyneum-Server)

Findet das Gerät in einem WLAN 20 Sekunden lang kein Home Assistant, stellt es Fragen über das Relais auf dem Webspace,
wie das [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md). Adresse, Token und Schlüssel trägst du auf der
Einrichtungsseite unter „Relais-Zugang“ ein. Es sind dieselben Werte wie beim Terminal: Wird der Zugang gesperrt, sind
beide Geräte gesperrt. Die Inhalte sind verschlüsselt. Timer, Durchsagen und Musik gehen so nicht.

**Private Inhalte** sind auf diesem Weg aus, weil alle im Raum mithören. Das Gerät zählt für den Server als eigenes Gerät
„Mnemo-Voice“ und nicht als Terminal. Erlauben kannst du es auf der Seite „Datenschutz“.

### 7. Lernen und Trainingsbeispiele

- **Lernen („Learn from use“, an):** Wird nach dem Weckwort ein Satz verstanden, war der Ruf richtig, und das Gerät wird
  langsam empfindlicher. Wird nichts verstanden, wird es strenger. Ein zweiter Ruf innerhalb von 10 Sekunden nimmt das
  zurück. Der Fernseher kann dabei als richtiger Ruf zählen.
- **Trainingsbeispiele (aus):** Mit `wake_clip_url` in `voice.yaml` schickt das Gerät bei richtigen Rufen die zwei
  Sekunden bis zum Weckwort an deine Aufnahmeseite, siehe [Voice PE](voice-pe-nemo.md). Die Frage danach ist nicht
  dabei, Stimmen von Gästen können es sein. Ohne Adresse wird nichts gespeichert oder gesendet.

### Der Lichtring

Er leuchtet bei einer Interaktion (zuhören, nachdenken, antworten, Fehler, Lautstärke, Stummschalten, klingelnder Timer)
und in den ersten fünf Minuten des Einrichtungs-WLANs. Sonst bleibt er dunkel, auch **ohne Verbindung**. Einen laufenden
Timer zeigt er nur, wenn „Timer countdown on ring“ eingeschaltet ist.

---

## Erfolgskontrolle

Das Weckwort sagen: Der Lichtring leuchtet, eine Frage danach wird gesprochen beantwortet.

---

## Häufige Fehler

| Anzeichen | Lösung |
|---|---|
| Kein `/dev/cu.usbmodem…` am Mac | Mac entsperren und „Zubehör erlauben“ bestätigen |
| Kein WLAN „Mnemo Voice“ zu sehen | eine Minute warten; ist ein bekanntes WLAN da, die mittlere Taste 5 Sekunden halten |
| Der Ring blinkt unterwegs rot | in Home Assistant steht der Grund später unter „Last wake-up“; Relais-Zugang prüfen |
| Das Weckwort reagiert zu selten | in Home Assistant „Wake word sensitivity“ höher stellen |
| Das Weckwort reagiert zu oft | dort „Slightly sensitive“ wählen. Reicht das nicht: „Wake word threshold“ auf 0,98 oder 0,99 stellen, dann „Custom“ wählen. Das gilt für alle Weckwörter des Geräts |

**Sicherheit:** Updates über das WLAN verlangen das Passwort aus `secrets.yaml`. Wer das Passwort des Einrichtungs-WLANs
kennt und in der Nähe ist, kann WLAN und Relais-Zugang ändern und eine Firmware aufspielen, solange dieses WLAN offen
ist. Gespeicherte Zugänge zeigt die Seite nie an, sie lassen sich aber mit Werkzeug aus dem Speicher des Boards lesen.

---

## Rückgängig machen

Die Sicherung zurückspielen (noch nicht ausprobiert):

```bash
esptool.py --port /dev/cu.usbmodem101 -b 921600 write_flash 0x0 original-16MB.bin
```

---

## Weiterführende Artikel

- [Voice PE mit eigenem Weckwort „Nemo“](voice-pe-nemo.md)
- [Sprache über Home Assistant](sprache-home-assistant.md)
