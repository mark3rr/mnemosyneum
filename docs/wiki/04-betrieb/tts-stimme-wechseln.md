# Die Sprachausgabe-Stimme wechseln

Wie die deutsche Stimme, die Mnemosyneum zum Vorlesen von Antworten
benutzt, eingerichtet ist, gewechselt und bei Bedarf zurückgesetzt wird.

---

> **Kurz:** Die Antwortstimme wählst du auf der Seite
> [Eigene Stimme](../02-dienste/eigene-stimme.md). Sie gilt dann überall, auch in Open WebUI und
> Home Assistant, und geht der Auswahl dort vor. Dieser Artikel beschreibt die Technik und gilt
> für die Auswahl nur, solange dort keine Stimme gewählt ist.

---

## Ziel

Nach diesem Artikel weißt du, welche Sprachausgabe-Technik Mnemosyneum
benutzt, welche Stimmen installiert sind, wie du die aktive Stimme
direkt in Open WebUI wechselst, wie du eine neue Stimme installierst,
und wie du zu einer vorherigen Stimme zurückwechselst.

---

## Voraussetzungen

Zugang zu Open WebUI als Administrator. Für das Installieren einer
neuen Stimme zusätzlich Zugang zum Server.

---

## Hintergrund: welche Technik steckt dahinter?

Mnemosyneum spricht Antworten mit **Piper** vor — einer lokalen,
quelloffenen Sprachausgabe (Text-zu-Sprache), die komplett auf dem
eigenen Server läuft, ohne Internetverbindung und ohne Cloud-Dienst
(siehe [Glossar](../05-referenz/glossar.md) für "lokal" vs. "Cloud").
Dieselbe Piper-Stimmenauswahl gilt an zwei Stellen:

- beim [Sprachdialog im Terminal](../06-mnemo/sprachdialog.md)
  (`mnemo voice`) — benutzt immer die Standardstimme (siehe unten),
- beim Vorlesen einer Antwort in [Open WebUI](../07-sprache-ueberall/sprache-open-webui.md)
  (Lautsprecher-Symbol neben einer Antwort) — hier wählst du die
  Stimme selbst aus.

Open WebUI selbst spricht kein Piper. Dazwischen läuft eine kleine,
ständig aktive Brücke ("TTS-Bridge", `mnemo-tts-bridge.service`), die
Open WebUIs Anfrage entgegennimmt und an Piper weiterreicht — für dich
als Nutzer unsichtbar, du hörst am Ende die Stimme, die du in Open
WebUI ausgewählt hast.

**Seit dieser Stimmenverwaltung (2026-07-17) ist die aktive Stimme kein
fest einprogrammierter Dateiname mehr:** die TTS-Bridge erkennt jede
installierte Stimme automatisch und Open WebUI zeigt sie in einem
echten Dropdown an. Ein Stimmenwechsel ist damit ein Klick in Open
WebUIs Einstellungen — keine Datei- oder Code-Änderung, kein
Dienst-Neustart.

---

## Welche Stimmen sind installiert?

Installierte Stimmen liegen als Dateipaar (`.onnx` + `.onnx.json`) unter
`services/voice/piper-voices/` auf dem Server. Stand dieses Artikels:

| Stimme | Sprecher | Qualität | Bemerkung |
|---|---|---|---|
| `de_DE-thorsten-medium` | Thorsten (männlich) | medium (22050 Hz) | **Standardstimme überall** seit 15.11.2026 (Open WebUI, `mnemo voice`, Home Assistant Assist) |

Seit 15.11.2026 ist nur noch Thorsten installiert; Eva K., Kerstin (low und
medium), Ramona und der Mehrstimmen-Pool MLS wurden auf Wunsch entfernt.
Weitere Stimmen lassen sich jederzeit wieder installieren (siehe unten).

**Zweite Sprachausgabe OmniVoice** (optional, ADR-0115, ADR-0139): Stimmen
aus einer Beschreibung („weiblich, jung“) oder aus einer kurzen Aufnahme
geklont, natürlicher als Piper. Ein Ordner je Stimme unter
`services/smarthome/sprache/omnivoice/stimmen/de_DE/`. In Open WebUI erscheinen
sie als `omnivoice-<name>`, in Home Assistant als Sprachausgabe „omnivoice“
(Sprache „de-DE“). Einrichtung siehe [Sprache über Home
Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

- **Mit NVIDIA-Grafikkarte** läuft OmniVoice auf der GPU: etwa 1,5 s für
  einen Satz (gemessen). Damit taugt sie als Antwortstimme.
- **Ohne Grafikkarte** braucht sie ~18 s je Satz, dann besser nur für
  Ansagen ohne Zeitdruck.

**Zentrale Antwortstimme:** `"stimme"` in `config/mnemo/ki-modelle.json`,
z. B. `"omnivoice-lena"` oder `"de_DE-thorsten-medium"` (Standard der
Vorlage). Sie gilt für `mnemo voice` und als Vorgabe für Open WebUI
(`scripts/openwebui_seed_config.py --force`) und Home Assistant
(`scripts/sprache-einrichten.py`). Ist OmniVoice nicht erreichbar, spricht
automatisch Thorsten.

Welche der installierten Stimmen **aktiv** ist, siehst du in Open WebUI
selbst (siehe nächster Abschnitt) — es gibt keinen separaten Ort mehr,
an dem das nachgeschlagen werden muss.

---

## Schritt-für-Schritt-Anleitung: aktive Stimme wechseln

1. Öffne Open WebUI → **Admin-Bereich** → **Einstellungen** → **Audio**
   → Abschnitt **Sprachausgabe (TTS)**.
2. Im Feld **Stimme** öffnet sich ein Dropdown mit allen aktuell
   installierten Piper-Stimmen (siehe Tabelle oben) — kein Freitextfeld
   mehr.
3. Gewünschte Stimme auswählen, **Speichern**.
4. Fertig. Die nächste Antwort, die du dir vorlesen lässt
   (Lautsprecher-Symbol), benutzt sofort die neue Stimme — **kein
   Neustart eines Dienstes, keine Datei- oder Code-Änderung** nötig.

Die Auswahl wird von Open WebUI selbst dauerhaft gespeichert (in
`services/ki/openwebui/data/webui.db`, Tabelle `config`, Schlüssel
`audio.tts.voice`) — sie bleibt auch nach einem Neustart von Open WebUI
oder des Servers erhalten.

**Für `mnemo voice` im Terminal** gilt das Dropdown nicht — der
Terminal-Sprachdialog benutzt immer die in `scripts/rag/voice.py`
hinterlegte `DEFAULT_VOICE_ID`. Sie kommt aus `"stimme"` in
`config/mnemo/ki-modelle.json`, ohne diesen Eintrag ist es
`de_DE-thorsten-medium`. Zum Ändern genügt die Datei, Code muss nicht
angefasst werden.

---

## Schritt-für-Schritt-Anleitung: neue Stimme installieren

1. Auf der [Piper-Stimmen-Übersicht](https://github.com/rhasspy/piper/blob/master/VOICES.md)
   den gewünschten Stimmennamen und die tatsächlich existierende
   Qualitätsstufe heraussuchen (Format:
   `<sprache>_<land>-<stimme>-<qualität>`, z. B. `de_DE-thorsten-medium`).
   **Nicht jede Sprecher/Qualität-Kombination existiert** — vor dem
   Herunterladen gegen die tatsächliche Liste prüfen (z. B.
   `voices.json` im `rhasspy/piper-voices`-Repository auf Hugging
   Face), nicht nur gegen einen erinnerten oder vermuteten Namen.
2. Die beiden zugehörigen Dateien (`<name>.onnx` und
   `<name>.onnx.json`) nach `services/voice/piper-voices/` auf dem
   Server herunterladen. Üblicherweise über:
   ```
   python3 -m piper.download_voices <name> --data-dir services/voice/piper-voices
   ```
   **Hinweis:** Falls der direkte Download vom Server selbst aus nicht
   möglich ist (z. B. weil neue Netzwerkbefehle in einer Sitzung nicht
   freigegeben sind), können die zwei Dateien ersatzweise über einen
   bereits laufenden Container mit Internetzugriff (z. B. `openwebui`)
   geladen und mit `docker cp` nach `services/voice/piper-voices/`
   kopiert werden. Beide Wege führen zum gleichen Ergebnis.
3. Fertig — **kein Neustart nötig.** Die neue Stimme erscheint
   automatisch im Dropdown aus "Aktive Stimme wechseln" oben, sobald du
   die Admin-Einstellungsseite in Open WebUI neu lädst (die TTS-Bridge
   scannt `services/voice/piper-voices/` bei jeder Anfrage neu, statt
   die Liste nur einmal beim Start einzulesen).
4. Weiter mit "Aktive Stimme wechseln" oben, um die neue Stimme
   tatsächlich auszuwählen.

**Hinweis:** Stimmendateien werden nicht mit ins Projekt-Repository
aufgenommen (genau wie KI-Modelle und Wiki-Bilder) — sie liegen nur
lokal auf dem Server unter `services/voice/piper-voices/`. Nach einer
Server-Neueinrichtung müssen benötigte Stimmen erneut heruntergeladen
werden (siehe [Wiederherstellung](wiederherstellung.md)).

---

## Erfolgskontrolle

- `systemctl status mnemo-tts-bridge.service` zeigt `active (running)`.
- In Open WebUI: Admin-Bereich → Einstellungen → Audio → das
  Stimmen-Dropdown zeigt alle installierten Stimmen (siehe Tabelle
  oben) zur Auswahl an.
- Eine beliebige Antwort abspielen (Lautsprecher-Symbol) — die
  ausgewählte Stimme ist hörbar.
- Im Terminal: `mnemo voice` durchlaufen lassen (siehe
  [Sprachdialog](../06-mnemo/sprachdialog.md)) — die Standardstimme
  ist zu hören (unabhängig vom Open-WebUI-Dropdown, siehe oben).
- Bei Unsicherheit, ob wirklich die gewählte Stimme läuft (mehrere
  Stimmen können ähnlich klingen): `journalctl -u
  mnemo-tts-bridge.service -n 20` zeigt die letzten bearbeiteten
  Anfragen.

---

## Typische Fehler

- **Stimme aus dem Dropdown wird nicht übernommen:** In Open WebUI nach
  der Auswahl auch tatsächlich **Speichern** geklickt? Die Auswahl wird
  erst beim Speichern in `webui.db` geschrieben.
- **Neu installierte Stimme erscheint nicht im Dropdown:** Admin-
  Einstellungsseite einmal neu laden (F5) — das Dropdown wird beim
  Öffnen der Seite frisch von der TTS-Bridge abgefragt, nicht laufend
  aktualisiert. Falls sie dann immer noch fehlt: prüfen, ob beide
  Dateien (`.onnx` und `.onnx.json`, gleicher Dateiname) tatsächlich
  unter `services/voice/piper-voices/` liegen und nicht leer sind.
- **Keine Stimme mehr zu hören, TTS-Bridge meldet einen Fehler:** Eine
  angeforderte Stimmen-ID passt zu keiner installierten Datei mehr
  (z. B. eine gelöschte Stimme, die noch in `webui.db` ausgewählt war)
  — die Bridge fällt in diesem Fall automatisch auf die
  Standardstimme (`DEFAULT_VOICE_ID` in `scripts/rag/voice.py`)
  zurück; komplett stumm bleibt sie nur, wenn *gar keine* Stimme mehr
  installiert ist.
- **Knacken auf dem iPhone, nur im Sprachmodus von Open WebUI:**
  Bestätigt am 2.12.2026. Solange die Webseite das Mikrofon offen hält,
  schaltet iOS die Wiedergabe auf Telefonie-Betrieb mit
  Echounterdrückung, das knackt. Dieselbe Antwort über das
  Lautsprecher-Symbol („Vorlesen“) und die Sprachdateien selbst sind
  sauber. Vom Server aus nicht behebbar. Für Sprachgespräche besser die
  Assist-Funktion der Home-Assistant-App nutzen (nativ, gleiche Stimme,
  gleiches Wissen).

---

## Rückgängig machen

1. In Open WebUI → Admin-Bereich → Einstellungen → Audio → Stimme:
   die vorherige Stimme aus dem Dropdown auswählen, Speichern. Kein
   Neustart, keine Datei-Änderung nötig.
2. Für die **Standardstimme** (die `mnemo voice` im Terminal und jeder
   Aufruf ohne explizite Stimmenauswahl benutzt): in
   `config/mnemo/ki-modelle.json` `"stimme"` auf die gewünschte Stimmen-ID
   setzen (z. B. wieder `"de_DE-thorsten-medium"`), dann
   `systemctl restart mnemo-tts-bridge.service`. Für Home Assistant
   zusätzlich `scripts/sprache-einrichten.py --token-datei <datei>`.

Die alte Stimmendatei muss dafür nicht neu heruntergeladen werden,
solange sie nicht zwischenzeitlich manuell gelöscht wurde — Piper-
Stimmendateien werden beim Wechseln nicht automatisch entfernt.

---

## Weiterführende Artikel

- [Sprache in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md)
- [Sprachdialog mit der Wissensbasis (Terminal)](../06-mnemo/sprachdialog.md)
- [Open WebUI](../02-dienste/open-webui.md)
- [Wiederherstellung](wiederherstellung.md)
