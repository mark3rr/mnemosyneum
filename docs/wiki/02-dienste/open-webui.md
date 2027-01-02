# Open WebUI

Die Chat-Oberfläche, über die du mit der lokalen KI sprichst.

---

## Ziel

Nach diesem Artikel kannst du Open WebUI öffnen, ein Modell auswählen und
eine Frage stellen — und weißt, dass jede Antwort automatisch mit der
Mnemosyneum-Wissensbasis abgeglichen wird.

---

## Voraussetzungen

Der Server läuft und ist im Heimnetzwerk erreichbar (siehe
[Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Browser: `https://<Server-IP>/` (**mit** `https://`, ohne
   Port-Angabe — seit Sprint 015 läuft der gesamte Browser-Zugriff über
   diese gesicherte Adresse, nicht mehr über den früheren
   `http://<Server-IP>:3000`; nötig u. a. für die Mikrofonfunktion, siehe
   [Sprache in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md)).
   Der Browser warnt beim ersten Besuch, dass das Zertifikat nicht von
   einer öffentlichen Stelle stammt — normal bei einem Heimserver ohne
   Internet-Domain, auf "Trotzdem fortfahren"/"Erweitert" klicken.
2. Beim allerersten Aufruf: ein Konto anlegen (Name, E-Mail-Adresse
   deiner Wahl, Passwort). Dieses Konto existiert nur lokal auf diesem
   Server, nicht bei einer externen Firma.
3. Oben im Chat-Fenster ist bereits `qwen3:8b` vorausgewählt (Standard
   seit Sprint 019 — welche weiteren Modelle zur Auswahl stehen, hängt
   davon ab, was auf dem Server installiert ist, siehe
   [Ollama](ollama.md)).
4. Frage in das Textfeld unten eintippen und abschicken, oder einen der
   vorgeschlagenen deutschen Beispiel-Prompts auf dem leeren Chat-
   Bildschirm anklicken.

**Seit Sprint 019: Antworten sind standardmässig auf Deutsch**, auch
ohne passenden Treffer in der Wissensbasis — schreibst du deine Frage
auf Englisch (oder einer anderen Sprache), antwortet Mnemosyneum
weiterhin in dieser Sprache; die automatische Spracherkennung bleibt
erhalten, Deutsch ist nur der Standardfall.

**Seit Sprint 011: automatische Anbindung an die Wissensbasis.** Jede
Frage im Chat wird automatisch mit der Mnemosyneum-Wissensbasis
abgeglichen, bevor sie an das Sprachmodell geht — du musst nichts
manuell einfügen oder aktivieren. Findet sich etwas Passendes, nennt die
Antwort am Ende die Quelle(n) (Titel und Dateipfad des jeweiligen
Wissensobjekts). Findet sich nichts Passendes, sagt die Antwort das
ehrlich, statt zu raten. Zuständig dafür ist eine sogenannte
"Filter-Function" (Workspace → Functions → "Mnemosyneum Retrieval
(RAG)"), dort auch einstellbar, wie viele Treffer maximal einbezogen
werden.

**Seit November 2026 (ADR-0086/0088):** Das Modell bekommt zu jedem
Treffer die deutsche Zusammenfassung des Wissensobjekts plus die
passenden Auszüge, kompakt und in einer festen Größe, und hat ein
Kontextfenster von 8192 Tokens. Gesucht wird mit dem mehrsprachigen
Suchmodell `bge-m3`. Dadurch kommen auch deine importierten ChatGPT-
Chats zuverlässig in den Antworten an. **Tipp:** Begriffe getrennt
schreiben („Trans Balkan Race" statt „transbalkanrace"). Spracheingabe
(Mikrofon) nutzt Whisper „small", Vorlesen die Stimme Lena (OmniVoice auf
der Grafikkarte), ersatzweise Piper.

**Wetter, Datum, Uhrzeit (seit 2.12.2026):** Der Chat kennt immer das
aktuelle Datum und die Uhrzeit. Bei Wetterfragen holt er echte Werte von
Open-Meteo, ohne Schlüssel und ohne Konto: für den genannten Ort („in
Hamburg“) oder, ohne Ort, für den Heimatort aus Home Assistant. Übertragen
wird dabei nur der Ortsname bzw. die Koordinaten. Für andere aktuelle
Daten wie Nachrichten oder Preise hat er keinen Zugang und sagt das,
statt Werte zu erfinden. Dasselbe gilt für alle anderen Wege zum Wissen
(Assist in Home Assistant, Alexa, `mnemo ask`): Die Logik steckt im
gemeinsamen Kern `scripts/rag/core.py`.

### Bilder und SVG erzeugen

**Bilder:** einfach im Chat danach fragen, z. B. „Mal mir ein Bild von einem
roten Fuchs im Schnee“ (Deutsch genügt). Beim Chat-Modell ist **Bild
generieren** in jedem neuen Chat schon eingeschaltet (unter **Integrationen**,
Regler-Symbol neben dem „+“); das Modell erkennt selbst, wann ein Bild gewünscht
ist, und erzeugt sonst ganz normale Antworten (ADR-0151). Bei anderen Modellen
den Schalter dort von Hand einschalten. Fehlt er, die Seite einmal neu laden –
Open WebUI liest die Einstellung nur beim Laden.

Das Bild entsteht lokal mit **Qwen-Image** in ComfyUI, ca. 45–50 Sekunden in
1328×1328 (Standard seit 2026-12-06: stimmige Szenen, schreibt auch kurzen Text
meist richtig). Schneller, aber mit mehr Detailfehlern ist **FLUX.1 schnell**
(15–30 Sekunden): Admin-Einstellungen → Bilder → Modell `flux-schnell`. Für die
Zeit des Bildes wird das Chat-Modell aus dem Grafikspeicher genommen und danach
neu geladen. Eingerichtet wird alles mit `sudo scripts/bilder-einrichten.sh`
(Modelle ~49 GB auf der Systemplatte unter `/var/lib/mnemo-comfyui/models`;
Qwen-Image nur bei Grafikkarten ab 22 GB, sonst FLUX; Container `comfyui`,
Brücke `mnemo-bild-bridge.service`, ADR-0143, ADR-0150).

**Fotos bearbeiten:** ein Foto in den Chat laden (Büroklammer bzw. „+“) und
sagen, was daraus werden soll, z. B. „Mach daraus ein Bild im Stil der 90er
Jahre“ oder „Setz uns an einen Strand“. Das Modell nutzt dafür das Werkzeug
**Bild bearbeiten**. Das lokale Modell **Qwen-Image-Edit** behält Personen,
Aufbau und alles, was du nicht erwähnst, und ändert nur den gewünschten Teil
(gut eine Minute). Danach schärft ein Hochskalierer (Real-ESRGAN) das Ergebnis
auf etwa 2000 Pixel Kantenlänge nach. Nachbessern geht im selben Chat, z. B.
„Das Gesicht soll mehr dem Original entsprechen“: Dann bearbeitet das Modell
das letzte Ergebnis und nimmt das Originalfoto als Vorlage fürs Gesicht. Das hochgeladene Foto liegt dafür nur während der
Bearbeitung im Eingangsordner der Bilderzeugung und wird danach gelöscht; im
Chat selbst bleibt es wie jede Unterhaltung gespeichert (ADR-0167).

**SVG (Logos, Illustrationen):** einfach im Chat danach fragen, z. B.
„Erstelle ein Logo als SVG für einen Fahrradladen, Schriftzug 'Velo'“.
Das Werkzeug **SVG-Grafik** lässt das Bildmodell eine flache Grafik zeichnen
und wandelt sie in saubere Vektorflächen um (meist 10–200 Flächen, etwa
1–2 Minuten). Die Grafik erscheint direkt unter der Antwort, mit den Links
**SVG herunterladen** und **In der Kachel feinjustieren**: Dort stellst du
Farben und Detail mit Reglern ein und lädst auch das PNG herunter
([Logo & SVG](logo-svg.md)). Weniger Details: „mit 6 Farben“, mehr Details:
„mit 24 Farben“. Das Werkzeug ist beim Chat-Modell und beim
Mnemo-Coder schon ausgewählt (Eingabezeile → Werkzeuge). Einfache Icons,
Formen und Diagramme schreibt das Modell weiter selbst als SVG-Code
(ADR-0152, ADR-0153).

---

## Erfolgskontrolle

Du stellst eine Frage im Chat und bekommst innerhalb weniger Sekunden bis
etwa einer Minute (je nach Frage und Modell) eine Antwort.

---

## Typische Fehler

- **Kein Schalter „Bild generieren“ oder kein Bild („Unauthorized“):** Erst die Seite neu laden. Hilft das nicht: Die Bilderzeugung ist
  in Open WebUI ausgeschaltet oder die Adresse steht auf der Voreinstellung
  `api.openai.com` statt auf der lokalen Brücke – dann ginge der Wunsch an
  OpenAI. Beheben: `python3 scripts/openwebui_seed_config.py`, danach
  `docker restart openwebui`. Kontrolle: Admin-Einstellungen → Bilder →
  Adresse `http://host.docker.internal:5051/v1`, Modell `qwen-image`.
  Brücke und ComfyUI prüfen: `systemctl status mnemo-bild-bridge`,
  `docker ps | grep comfyui`.
- **Seite lädt nicht:** Das Programm läuft nicht oder der Server ist
  nicht erreichbar — siehe Systemübersicht.
- **Antwort dauert sehr lange oder bleibt aus:** Große Modelle brauchen
  Rechenleistung; wenn mehrere Anfragen gleichzeitig laufen, staut sich
  das. Bei dauerhaftem Hängen: Seite neu laden, notfalls
  `docker restart openwebui` (siehe Docker).
- **Passwort vergessen:** Es gibt aktuell keine "Passwort vergessen"-Mail
  (kein externer Mailversand, bewusst lokal). Ein neues Konto anlegen ist
  der einfachste Weg; das alte bleibt bestehen, stört aber nicht.
- **Die KI erfindet Dinge, die falsch klingen:** Seit Sprint 011 wird
  jede Frage automatisch mit der Wissensbasis abgeglichen (siehe oben) —
  eine Antwort mit genannten Quellen beruht auf echtem, gespeichertem
  Wissen. Fehlt am Ende der Antwort eine Quellenangabe, kam sie aus dem
  allgemeinen Modellwissen, nicht aus der Wissensbasis — im Zweifel
  gegenprüfen. Siehe auch [Wissensobjekte](../03-wissenssystem/wissensobjekte.md).
- **Der Chat kennt deine Wissensbasis plötzlich nicht mehr, nennt nie Quellen oder siezt dich:** Der
  Mnemosyneum-Filter ist aus. Open WebUI schaltet ihn selbst ab, wenn er sich nicht laden lässt. Am Server
  `scripts/openwebui_seed_config.py` ausführen, das schaltet ihn wieder ein. Du bekommst dazu auch eine
  [Mitteilung](mitteilungen.md) („Wartung“).
- **Die Antwort sagt, sie habe dazu nichts in der Wissensbasis
  gefunden:** kein Fehler — die Wissensbasis enthält (noch) nichts
  Passendes zu deiner Frage. Ergänze bei Bedarf eine neue Wissensquelle
  (siehe [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md)).

---

## Rückgängig machen

Ein angelegtes Konto kann in den Open-WebUI-Einstellungen (Profilsymbol
oben rechts → Konto) wieder gelöscht werden. Ein gestelltes Chat-Gespräch
lässt sich im Verlauf links löschen.

---

## Dienst-Referenz

### Zweck

Browserbasierte Chat-Oberfläche für die lokalen KI-Modelle (Ollama)
und die projekteigene Wissensbasis (RAG über Qdrant).

### Architektur und Einordnung

Ein Container, spricht mit Ollama über das interne `ai-network`, liest
`docs/` read-only für die Wissenssuche. Volle Architektur:
`docs/architecture/SYSTEM_ATLAS.md`, Abschnitt KI-Plattform.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `https://mnemo-chat.local/` (seit Sprint 025) — alte Adresse `https://192.168.178.10/` (Port 443) funktioniert weiterhin |
| Ports | `:443` (extern), intern `8080` (nur `127.0.0.1:3000`) |
| Compose-Datei | `compose/ki/ollama.yml` (gemeinsame Datei mit Ollama/Qdrant/n8n) |
| Containername | `openwebui` |
| Image | `ghcr.io/open-webui/open-webui` (Digest-gepinnt) |
| Netzwerke | `ai-network` |
| Datenverzeichnisse | `services/ki/openwebui/data` |
| Bind Mounts / Volumes | `docs/` (read-only, Wissensbasis), `scripts/rag/core.py` (read-only) |

### Backup und Wiederherstellung

`services/ki/openwebui/data` enthält Konten/Chatverlauf — nicht Teil
der Btrfs-Snapshot-Strategie (liegt auf dem System-Datenträger, nicht
im `Archive`-Pool). Siehe [Backups](../04-betrieb/backups.md) für den
genauen Abdeckungsstand.

### Benutzerverwaltung

Eigenes Konto, selbst über die Web-UI angelegt (Profilsymbol → Konto).

### Passwortverwaltung

Über das eigene Konto verwaltet, künftig auch über
[Vaultwarden](vaultwarden.md) referenzierbar.

### API-Keys

Kein externer API-Key nötig — Ollama läuft lokal, keine Cloud-KI
angebunden.

### Reverse-Proxy- und TLS-Konfiguration

`mnemo-proxy` terminiert TLS auf `:443` (Hauptport, kein Zusatzport)
— nötig, damit Safari Mikrofonzugriff erlaubt (nur über HTTPS/
"secure context"). Siehe [TLS/Zertifikate](../04-betrieb/tls-zertifikate.md).

### Abhängigkeiten

[Ollama](ollama.md) (Sprachmodelle), [Qdrant](qdrant.md)
(Wissenssuche/RAG), `mnemo-proxy` für externe Erreichbarkeit.

### Healthcheck

Kein eigener Docker-Healthcheck definiert — Erreichbarkeit über
`mnemo-proxy`/direkten Browsertest prüfen.

### Updateprozess

```bash
docker compose -p ki -f compose/ki/ollama.yml pull openwebui
docker compose -p ki -f compose/ki/ollama.yml up -d openwebui
```

### Wartungsaufgaben

Keine regelmäßigen manuellen Aufgaben.

### Troubleshooting

Siehe „Typische Fehler" oben.

### Bekannte Einschränkungen

Kein Docker-Healthcheck (s. o.) — offener Punkt, siehe `docs/TODO.md`.

---

## Weiterführende Artikel

- [Ollama](ollama.md) — welche Modelle zur Auswahl stehen
- [Qdrant](qdrant.md) — die Wissens-Datenbank dahinter
- [Wissensobjekte](../03-wissenssystem/wissensobjekte.md) — wie echtes,
  geprüftes Wissen ins System kommt
- [Eine Frage an die Wissensbasis stellen](../06-mnemo/frage-stellen.md) —
  dieselbe Wissensbasis, aber über das Terminal statt den Browser
- [Sprache in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md) —
  per Mikrofon fragen statt zu tippen
