# Home Assistant Voice PE mit eigenem Wake-Word „Nemo"

Die **Home Assistant Voice Preview Edition** (ein kleiner Sprach-Satellit auf
ESP32‑S3-Basis) lässt sich als Mnemosyneum-Satellit nutzen: Du sagst
**„Nemo"**, danach läuft alles **lokal** über die Mnemosyneum-Pipeline
(Whisper → Ollama → Piper) – ohne Cloud.

„Nemo" ist ein **selbst trainiertes** Wake-Word (microWakeWord, deutsche
Stimmbeispiele). Da Wake-Words fest in die Geräte-Firmware kompiliert werden,
bekommt die Voice PE dafür eine **eigene ESPHome-Firmware** – gebaut aus dem
offiziellen Projekt, nur um „Nemo" ergänzt. Das löst nebenbei den
Verschlüsselungs-Konflikt (wir setzen den API-Schlüssel selbst).

---

## Ergebnis

- Aktivierungswort **Nemo** (zusätzlich wählbar: Okay Nabu, Hey Jarvis, Hey Mycroft).
- Assistent **Mnemosyneum** (lokale Pipeline), keine HA-Cloud.
- Gerät verbindet sich nach dem Flashen selbst mit dem WLAN und mit Home Assistant.

---

## Bestandteile und Ablage

| Was | Wo |
|---|---|
| Trainiertes Modell | `generated/wakeword/ergebnis/nemo.tflite` + `nemo.json` |
| Firmware-Bau (mit WLAN/Schlüssel) | `/opt/voice-pe-nemo/fw` – **nicht** im Repository/Paket |
| Geheimnisfreie Firmware zum Nachflashen | Download unter `/extra-projekte/voice-pe-nemo/` |
| WLAN + API-Schlüssel des Geräts | `config/mnemo/zugaenge/voice-pe-nemo.json` (0600, nicht im Paket) |

---

## So wird „Nemo" aufgespielt (reproduzierbar)

### 1. Modell-Manifest prüfen
`nemo.json` muss dem microWakeWord-**v2**-Format entsprechen – sonst lehnt
ESPHome es ab. Pflichtfelder (hart gelernt): `type: micro`, `wake_word`,
`author`, **`website` (gültige URL, nicht leer)**, `model` (Dateiname,
**relativ**), **`trained_languages`** (Liste, z. B. `["de"]`), `version: 2`,
`micro`. Beim Bauen werden `nemo.json` und `nemo.tflite` kurzzeitig über einen
lokalen HTTP-Server bereitgestellt und in die Firmware einkompiliert.

### 2. Firmware bauen (ESPHome im Container)
Grundlage ist das offizielle Projekt
[`esphome/home-assistant-voice-pe`](https://github.com/esphome/home-assistant-voice-pe).
In `home-assistant-voice.yaml`:
- unter `micro_wake_word → models` einen Eintrag für Nemo ergänzen
  (`model:` zeigt auf das lokal bereitgestellte `nemo.json`),
- `api → encryption → key:` auf einen **festen, selbst erzeugten** Schlüssel setzen,
- im `wifi:`-Block `ssid`/`password` für das Heim-WLAN eintragen.

Gebaut wird die **Factory**-Variante (`home-assistant-voice.factory.yaml`,
bindet die Haupt-YAML ein und bringt die Provisionierung mit):

```bash
docker run --rm --network host -v /opt/voice-pe-nemo/fw:/config \
  ghcr.io/esphome/esphome:latest compile /config/home-assistant-voice.factory.yaml
```

Ergebnis: `…/build/firmware.factory.bin` (flasht bei `0x0`).

### 3. Gerät in den Flash-Modus bringen und flashen
Die Voice PE nutzt das **native USB des ESP32‑S3** (ohne Brückenchip) – das ist
**empfindlich**: ein **gutes Daten-USB‑C-Kabel** direkt an einem Mainboard-Port
verwenden (ein reines Ladekabel oder ein schwacher Hub reichen nicht; Symptom:
`unable to enumerate`, `error -71`).

Die **Mittel-Taste der Voice PE liegt auf GPIO0** = der Download-Pin:
**Mittel-Taste gedrückt halten, USB einstecken, ~3 s weiter halten.** Dann
erscheint am Server `/dev/ttyACM0` (Espressif USB JTAG/serial). Flashen:

```bash
docker run --rm --network host --device=/dev/ttyACM0 -v /opt/voice-pe-nemo/fw:/config \
  ghcr.io/esphome/esphome:latest upload /config/home-assistant-voice.factory.yaml --device /dev/ttyACM0
```

Danach **einmal stromlos machen** (USB ab- und wieder anstecken, **ohne** Taste):
Der esptool-Reset über USB‑JTAG verlässt den Download-Modus oft nicht von
selbst. Erst nach dem Stromzyklus bootet die neue Firmware und verbindet sich
mit dem WLAN.

### 4. In Home Assistant einbinden
Das Gerät meldet sich per Zeroconf. ESPHome-Integration hinzufügen und als
Verschlüsselungscode **denselben festen Schlüssel** aus Schritt 2 eintragen
(liegt in `config/mnemo/zugaenge/voice-pe-nemo.json`). War zuvor ein **falscher**
Schlüssel gespeichert (rotes Gerät, „dropped after encrypted hello"), den alten
ESPHome-Eintrag vorher löschen.

### 5. Wake-Word und Pipeline wählen
Am Gerät in HA:
- **Aktivierungswort → Nemo**,
- **Assistent → Mnemosyneum**.

Fertig – „Nemo" sagen und lokal sprechen.

---

## „Nemo“ reagiert zu selten oder zu oft?

Stell es in Home Assistant um: **Einstellungen → Geräte → Home Assistant Voice →
„Wake word sensitivity“**. Die Wahl gilt sofort, ohne Neubau.

| Einstellung | Schwelle | „Nemo“ gehört (leise, mit Rauschen) | Fehlauslöser je Stunde Film |
|---|---|---|---|
| Slightly sensitive | 0,97 | 70 % | 39 |
| Moderately sensitive | 0,90 | 76 % | 91 |
| Very sensitive | 0,80 | 81 % | 139 |

Gemessen am 2026-12-29 am Computer: mit 107 eigenen Aufnahmen, die leiser gerechnet und
mit Rauschen gemischt wurden, und mit 7,3 Stunden deutschem Filmton. Es sind also
Vergleichswerte, keine Messung im Raum. Läuft oft der Fernseher, nimm die strengere Stufe.

Die Einstellung wirkt erst ab der Firmware vom 2026-12-29 auf „Nemo“. Vorher änderte sie
nur die drei mitgelieferten Weckwörter. In `home-assistant-voice.yaml` setzt dafür das Skript
`apply_wake_word_sensitivity` am Ende auch `id(nemo).set_probability_cutoff(…)`.

### Anderen Wert fest einbauen (OTA, ohne USB)

Ein frisch trainiertes Modell erreicht die hohe Standard-Schwelle oft nicht.
„Nemo" wurde zunächst mit `probability_cutoff: 0.97` gebaut und **gar nicht**
erkannt; das damalige Modell sprang erst mit **0.6** zuverlässig an (gemessene
gleitende Wahrscheinlichkeit beim Sprechen ~0,64–0,66). Die drei Werte in
`apply_wake_word_sensitivity` ändern, neu bauen und – weil die Firmware den ESPHome-OTA mitbringt – **per OTA über
WLAN** aufspielen, ganz ohne USB/Download-Modus:

```bash
docker run --rm --network host -v /opt/voice-pe-nemo/fw:/config \
  ghcr.io/esphome/esphome:latest upload /config/home-assistant-voice.factory.yaml --device <GERÄT-IP>
```

Löst die Erkennung zu oft bei anderer Sprache aus, den Wert wieder etwas
anheben. Live mitlesen (zeigt „Detected 'Nemo' … probability …"):
`… esphome:latest logs … --device <GERÄT-IP>`.

**Stand 2026-12-05:** Nach dem nächtlichen Nachtrainieren sprang „Nemo“ zu oft
an. Die Schwelle steht jetzt auf **0.97** und das Messfenster auf **10**
(`sliding_window_size`, vorher 0.95/8), in `/opt/voice-pe-nemo/model/nemo.json`.
Seit 2026-12-29 ist das die Stufe „Slightly sensitive“.

Wichtig: Nach dem Wake-Word **einen Befehl hinterherschicken** – nur das Wort
allein ergibt „stt-no-text-recognized" und wirkt wie „keine Reaktion".

## Typische Stolpersteine (alle erlebt)

| Symptom | Ursache | Lösung |
|---|---|---|
| `unable to enumerate`, `error -71` | reines Ladekabel / schwacher Port | datenfähiges USB‑C-Kabel, direkter Mainboard-Port |
| Kein `/dev/ttyACM0` | Gerät nicht im Download-Modus | Mittel-Taste (GPIO0) halten beim Einstecken |
| Nach dem Flashen kein WLAN | hängt im ROM-Bootloader | einmal Strom trennen (ohne Taste) |
| Gerät in HA **rot**, „dropped after encrypted hello" | Schlüssel von HA ≠ Firmware | mit festem, bekanntem Schlüssel flashen und in HA eintragen |
| `Invalid manifest file` beim Bauen | `nemo.json` unvollständig | `website` (gültige URL) + `trained_languages` ergänzen |
| Roter LED-Ring im Betrieb | Mikrofon stummgeschaltet | physischen Mute-Schalter / Mute-Entität prüfen |

---

## Aufnahmeseite & nächtliche Auto-Aktualisierung

> **Training pausiert (seit 2026-12-05).** Die Trainingsdaten (rund 40 GB:
> Negativ-Datensätze, Merkmale, Python-Umgebung, synthetische Beispiele) wurden
> auf Wunsch gelöscht und die nächtliche Aktualisierung abgeschaltet; der
> Installer richtet sie auch nicht mehr ein. Erhalten sind die echten Aufnahmen
> (`samples_real*`), die Modelle (`ergebnis/`) und die Skripte, die Aufnahmeseite
> sammelt weiter. „Nemo“ auf dem Gerät funktioniert unverändert. Ein neuer,
> schlankerer Ansatz ist offen (`docs/TODO.md`). Wieder einrichten von Hand:
> `bash generated/wakeword/setup.sh`, dann `systemctl enable --now
> mnemosyneum-wakeword-update.timer`.

Echte Stimmen machen „Nemo" deutlich robuster. Dafür gibt es eine
Aufnahmeseite und eine nächtliche Automatik:

- **Aufnahmeseite** (Dienst `mnemosyneum-wakeword-recorder`, Port 5071, über
  den Caddy-Proxy unter `/nemo-sammeln/`, Dashboard-Kachel „Weckwort
  aufnehmen"): Familie spricht per Handy/Browser ein Weckwort ein (freies
  Wortfeld + Name). Die Clips landen als 16-kHz-WAV unter
  `generated/wakeword/samples_real/<wort>/<person>/`. HTTPS nötig fürs Mikrofon
  (läuft daher über den Proxy).
- **Negativ-Beispiele** (Umschalter „🗣️ Negativ-Beispiel" auf derselben Seite):
  Springt „Nemo" **zu oft** fälschlich an, hilft echtes Negativ-Material. Hier
  redet man einfach **irgendetwas Normales** (nur nicht das Weckwort) — ein paar
  Sekunden plaudern, vorlesen, auch TV/Küchengeräusche. Die Clips landen unter
  `generated/wakeword/samples_real_negativ/<person>/` (ohne Wort-Ordner, denn sie
  gelten für jedes Weckwort). Das Training bezieht sie als zusätzliche
  **Negativ-Daten** ein (höher gewichtet als die mitgelieferten Datensätze), damit
  das Modell genau diese Haus-Geräusche ignorieren lernt. Das ist der nachhaltige
  Weg gegen Fehlauslöser — besser als die Erkennungsschwelle immer weiter
  hochzudrehen (irgendwann reagiert es sonst nicht mehr aufs echte „Nemo").
- **Nächtliche Aktualisierung** (`mnemosyneum-wakeword-update.timer`, ~3:30):
  liegen **neue** Aufnahmen vor (Positive **oder** Negative), trainiert
  `train_wakeword.py` ein **kombiniertes** Modell (synthetisch + ALLE echten
  Stimmen + alle Negativ-Aufnahmen, echte Positive höher gewichtet und stärker
  augmentiert; Training auf **GPU mit CPU-Fallback**), baut die Firmware und
  spielt sie per OTA auf. Die getunte Erkennungsschwelle in `nemo.json` bleibt
  erhalten. Der Marker `.letzte-aktualisierung` vergleicht die **Summe** aus
  Positiv- und Negativ-Aufnahmen (mindestens 20 Weckwort-Aufnahmen nötig).
- **Fallstricke (dokumentiert):** GPU-Training braucht `LD_LIBRARY_PATH` auf die
  nvidia-pip-Libs des venv (per glob, `import nvidia` schlägt fehl); das große
  Feature-Laden sprengt sonst den RAM → **Swap** ergänzt (OOM-Schutz). Skripte
  immer mit `./venv/bin/python` starten.
- So kann sich **jede*r ein eigenes Weckwort** antrainieren: Wort auf der Seite
  einsprechen, dann `./venv/bin/python train_wakeword.py <id> <text> <Anzeige> <wort>`.

**Im Installationspaket enthalten.** Die **Skripte** liegen als Paket-Vorlage
unter `services/ki/wakeword/`, der Installer rollt sie nach
`generated/wakeword/` aus und aktiviert die Aufnahmeseite
(`mnemosyneum-wakeword-recorder`). Trainingsumgebung und nächtliches
Neutraining richtet er derzeit nicht ein (pausiert, siehe oben). Die
**Aufnahmen** (`samples_real*/`) sind persönliche Sprachdaten und bleiben
ausschließlich in `generated/` — **nie im Git/Paket**. Die **OTA-Ziel-IP** der
Voice PE ist ebenfalls privat und steht nicht im Paket, sondern wird zur
Laufzeit aus `config/mnemo/zugaenge/voice-pe-nemo.json` (Feld `geraet_ip`)
gelesen. Details: `services/ki/wakeword/LIESMICH.md`.

## Begleit-Apps (Apple Watch & iPhone)

Native SwiftUI-Apps, die über die Home-Assistant-REST-API bedienen: **Fragen**
(über den Conversation-Agenten der Mnemosyneum-Pipeline), **Aktionen** (eure
HA-Szenen/Skripte als Knöpfe), **Status**. Quellprojekte als Download unter
`/extra-projekte/mnemo-watch/` (watchOS) und `/extra-projekte/mnemo-ios/` (iOS),
Bau auf dem Mac mit Xcode. HA ist nur per HTTP im Heimnetz erreichbar → in der
App eine ATS-Ausnahme setzen. Siehe die jeweilige `LIESMICH.txt` im ZIP.
Mit einem kostenlosen Apple-Entwicklerkonto gebaute Apps müssen alle 7 Tage
neu signiert werden (sonst verschwinden sie vom Gerät).

## Weiterführende Artikel

- [Sprache über Home Assistant](sprache-home-assistant.md) – die Mnemosyneum-Pipeline
- [Ollama](../02-dienste/ollama.md) – das lokale Modell der Pipeline
- [Die Sprachausgabe-Stimme wechseln](../04-betrieb/tts-stimme-wechseln.md) – Piper
