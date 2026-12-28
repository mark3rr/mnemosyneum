# Sprachgerät mit dem Waveshare ESP32-S3-AUDIO-Board

🇬🇧 [English](../../en/wiki/07-sprache-ueberall/voice-waveshare.md) · 🇩🇪 **Deutsch**

Das **Waveshare ESP32-S3-AUDIO-Board** wird mit ESPHome zu einem Sprach-Satelliten für Home Assistant, mit dem
eigenen Weckwort **„Nemo“** wie auf der [Voice PE](voice-pe-nemo.md). Die Voice-PE-Firmware selbst passt nicht auf
das Board, weil Mikrofon- und Tonbausteine andere sind.

---

## Stand (2026-12-28)

**Geprüft:** Bau mit ESPHome 2026.12.2, Aufspielen per USB mit bestätigter Prüfsumme, 45 Sekunden Start ohne Fehler
im Protokoll, „Nemo“ geladen, WLAN-Suche über USB, Betrieb im WLAN und in Home Assistant, Weckwort, Mikrofon und
Antworten. Der Lichtring meldet sich nur während einer Interaktion.

**Noch offen:** Am ersten Tag wachte das Board 16-mal auf, ohne dass danach Worte erkannt wurden, bei 13 beantworteten
Anfragen, also auch ungerufen. Seitdem steht die Schwelle strenger auf 0,99; ob das reicht, wird noch beobachtet. Das Modell wurde mit der Voice PE
abgestimmt, auf diesem Board kann eine andere Empfindlichkeit nötig sein.

---

## Voraussetzungen

- Das Board, ein USB-C-Datenkabel und ein Mac
- Home Assistant mit einer Assist-Pipeline
- Zum Bauen: ESPHome ab 2026.12.1 und rund 5 GB freier Platz

---

## Schritt-für-Schritt-Anleitung

### 1. Alte Software sichern

Das Board kam mit „XiaoZhi“. Die Sicherung kann WLAN-Zugangsdaten enthalten, also nicht weitergeben.

```bash
esptool.py --port /dev/cu.usbmodem101 -b 921600 read_flash 0 0x1000000 original-16MB.bin
```

### 2. Dateien zusammenstellen

Grundlage ist
[esphome-waveshare-esp32-s3-audio-va](https://github.com/MichalZaniewicz/esphome-waveshare-esp32-s3-audio-va),
v1.5.0, Commit `2248601`. Unsere Dateien liegen in `apps/mnemo-voice`.

1. `base/core.yaml` und `base/sounds/startup.mp3` neben `voice.yaml` legen (als `core.yaml`, `sounds/startup.mp3`).
2. `patch core.yaml < core.patch` ausführen.
3. `nemo.json` und `nemo.tflite` in den Ordner `model` legen, siehe [Voice PE](voice-pe-nemo.md).

Unsere Änderungen: keine WLAN-Daten in der Firmware, verschlüsselte Verbindung zu Home Assistant, „Nemo“ als
Standard-Weckwort. Alexa, Okay Nabu, Hey Jarvis und Hey Mycroft bleiben enthalten.

Der Lichtring leuchtet nur bei einer Interaktion: zuhören, nachdenken, antworten, Fehler, Lautstärke, Stummschalten,
klingelnder Timer. Beim Start und **ohne WLAN oder Home Assistant bleibt er dunkel**, ein dunkler Ring heißt also nicht,
dass alles verbunden ist. Einen laufenden Timer zeigt er nur, wenn „Timer countdown on ring“ eingeschaltet ist.

### 3. Bauen und aufspielen

`erase_flash` löscht alles auf dem Board, deshalb erst die Sicherung prüfen (genau 16.777.216 Bytes).

```bash
esphome compile voice.yaml
esptool.py --port /dev/cu.usbmodem101 erase_flash
esptool.py --port /dev/cu.usbmodem101 -b 921600 write_flash 0x0 \
  .esphome/build/mnemo-voice/build/firmware.factory.bin
```

### 4. WLAN eintragen

Board am Mac anstecken und `WLAN-einrichten.command` doppelklicken. Netz wählen, Passwort eingeben. Das Passwort geht
nur per USB ans Board und wird auf dem Mac nicht gespeichert. Das Board kann nur 2,4 GHz. Der Helfer nutzt das Python
von PlatformIO (`~/.platformio/penv`).

### 5. In Home Assistant hinzufügen

Unter **Einstellungen → Geräte & Dienste** erscheint „Mnemo Voice“. Hinzufügen, dann beim Gerät den Assistenten
und unter „Wake word“ das Weckwort wählen.

---

## Erfolgskontrolle

„Nemo“ sagen: Der Lichtring leuchtet, eine Frage danach wird gesprochen beantwortet.

---

## Häufige Fehler

| Anzeichen | Lösung |
|---|---|
| Kein `/dev/cu.usbmodem…` am Mac | Mac entsperren und „Zubehör erlauben“ bestätigen |
| „Nemo“ reagiert zu selten | in Home Assistant „Wake word sensitivity“ höher stellen |
| „Nemo“ reagiert zu oft | dort „Slightly sensitive“ wählen. Reicht das nicht: „Wake word threshold“ auf 0,98 oder 0,99 stellen, dann „Custom“ wählen. Das gilt für alle Weckwörter des Geräts |

**Sicherheit:** Firmware-Updates über das WLAN sind in dieser Fassung **nicht durch ein Passwort geschützt**. Wer im
Heimnetz ist, könnte also eine andere Firmware aufspielen.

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
