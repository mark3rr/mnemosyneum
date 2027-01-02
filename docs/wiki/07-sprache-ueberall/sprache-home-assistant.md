# Sprache über Home Assistant (lokal, ohne Cloud)

Mit Home Assistants Sprachassistenten „Assist“ sprichst du direkt mit
deinem Zuhause und deiner Wissensbasis – komplett auf dem eigenen Server:
Spracherkennung (Whisper), Antwort (Home Assistant bzw. Mnemosyneum) und
Sprachausgabe (Piper) verlassen das Heimnetz nicht. Nutzbar über die
Home-Assistant-App auf iPhone und Apple Watch, den Browser und
Sprach-Satelliten (ADR-0115).

---

## Ziel

Du kannst per Sprache oder Text fragen „Wie warm ist es im Wohnzimmer?“,
„Schalte das Licht in der Küche aus“ oder „Was ist das Mnemosyneum?“ und
bekommst die Antwort gesprochen – ohne Amazon, Google oder Apple.

---

## Voraussetzungen

- Home Assistant läuft (siehe [Home Assistant](../02-dienste/home-assistant.md)).
- Die Sprachdienste laufen (der Installer startet sie mit):
  `docker compose -p smarthome -f compose/smarthome/sprache.yml up -d`
- Einmalig eingerichtet (siehe unten): Integrationen und Pipeline
  „Mnemosyneum“.
- Für iPhone/Apple Watch: die Home-Assistant-App, verbunden mit deinem
  Home Assistant (im WLAN oder über VPN).

---

## Schritt-für-Schritt-Anleitung

### So funktioniert es

```
Mikrofon (App, Watch, Satellit)
  → Home Assistant Assist, Pipeline „Mnemosyneum“
     → Spracherkennung:  Whisper (wyoming-whisper, auf dem Server)
     → Agent „Mnemosyneum“ mit Weiche:
          Hausfrage  → eingebauter Assist-Agent (Geräte, Räume, Sensoren)
          sonst      → Mnemosyneum-Wissensbasis (Kurzantwort, ≤ 3 Sätze)
     → Sprachausgabe:    Piper (wyoming-piper, Stimme „Thorsten“)
  → Antwort gesprochen und als Text
```

**Hausfrage** heißt: ein Befehlswort am Anfang (schalte, mach, mache,
stelle, dimme, setze, aktiviere, deaktiviere), ein Raumname aus Home
Assistant oder ein Gerätewort (Licht, Temperatur, warm, Luftfeuchtigkeit,
Steckdose, Rollladen, Fenster, Tür …). Findet Home Assistant dabei nichts,
sagt es das ehrlich („keine Leuchte gefunden“) – die Wissensbasis wird dann
bewusst nicht gefragt, sie könnte nur alte Werte aus Dokumenten vorlesen.

### Einmalige Einrichtung (Administrator)

1. In Home Assistant einen **langlebigen Zugangs-Token** erzeugen: unten
   links auf deinen Namen → Reiter **Sicherheit** → „Langlebige
   Zugangs-Token“ → „Token erstellen“ (Name z. B. „Sprache einrichten“).
2. Den Token in eine Datei legen, die nur root lesen darf, z. B.
   `config/mnemo/ha-token.secret` (`chmod 600`).
3. Einrichten:
   ```
   sudo python3 scripts/sprache-einrichten.py --token-datei config/mnemo/ha-token.secret
   ```
   Legt (falls noch nicht vorhanden) die Integrationen „Wyoming“ für
   Whisper und Piper und „Mnemosyneum“ an und setzt die Pipeline
   „Mnemosyneum“ als Standard. Mehrfach ausführbar. Erst testen mit
   `--probelauf`.
4. Den Token danach löschen, wenn er nicht mehr gebraucht wird (Profil →
   Sicherheit).

### Benutzen

**iPhone (Home-Assistant-App):** App öffnen → oben rechts
**Sprechblasen-Symbol (Assist)** → oben muss „Mnemosyneum“ stehen →
Mikrofon antippen und sprechen. Schneller: Assist als Widget oder im
Kontrollzentrum ablegen.

**Apple Watch (Home-Assistant-App auf der Uhr):** App öffnen → Assist/
Mikrofon → sprechen. Antwort als Text und gesprochen. Assist lässt sich
als Komplikation aufs Zifferblatt legen. Nutzt die Uhr einen anderen
Assistenten: iPhone-App → Einstellungen → Companion App → Apple Watch →
Pipeline „Mnemosyneum“.

**Browser:** Home Assistant → Sprechblasen-Symbol oben rechts (Text; das
Mikrofon braucht HTTPS).

Beispiele:

| Du sagst | Antwort von |
|---|---|
| „Wie warm ist es im Badezimmer?“ / „Wie hoch ist die Luftfeuchtigkeit im Wohnzimmer?“ | Home Assistant (Sensoren des Raums) |
| „Welche Lichter sind an?“ | Home Assistant |
| „Mache das Licht im Badezimmer aus“ | Home Assistant (schaltet freigegebene Geräte) |
| „Schalte das Licht auf warmweiß“ | Mnemosyneum stellt die Lampen ein, siehe unten |
| „Was ist das Mnemosyneum?“ | Wissensbasis |

### Farben, Weißtöne und Helligkeit

- **Weißtöne:** Kerzenlicht, warmweiß, neutralweiß, kaltweiß, Tageslicht oder eine Zahl („auf 3000 Kelvin“). „Gemütlich“ gilt
  als warmweiß.
- **Farben:** rot, orange, gelb, gold, grün, türkis, blau, lila, violett, rosa, pink und magenta, dazu hellblau, dunkelblau,
  hellgrün und dunkelgrün.
- **Schrittweise:** „Mach das Licht wärmer“ oder „kälter“. Eine Helligkeit darf dabeistehen: „Licht auf blau, 40 Prozent“.
- **Helligkeit:** „Stelle das Licht im Bad auf 50 Prozent“, „heller“, „dunkler“, „Dimme das Licht“, „ganz hell“ oder „ganz dunkel“.
  Ein Schritt sind 25 Prozent. „Dunkler“ schaltet nie ganz aus.

Nennst du einen Raum oder eine Lampe, gilt der Wunsch dort, sonst im Raum des Sprachgeräts. Weiß das Mnemosyneum den Raum
nicht, fragt es nach. Andere Namen für einen Raum (Badezimmer = „Bad“) trägst du in Home Assistant beim Bereich als Alias ein. Leuchtet im Raum schon etwas, ändern sich nur diese Lampen, sonst gehen sie an. Kann eine Lampe keine
Farben oder antwortet sie nicht, sagt es das.

### Eigene Sprachbefehle (Kommando ausführen)

Neben Wissensfragen und Hausbefehlen kann ein Satz ein **eigenes Kommando** auf
dem Server starten – zum Beispiel „Drucke den Einkaufszettel“. Das gilt auf
jedem Weg, der bei Mnemosyneum ankommt: Sprach-Satellit, Assist in Home
Assistant, iPhone- und Watch-App.

Die Zuordnung steht in `config/mnemo/zugaenge/sprachbefehle.json` (nur root,
**nicht im Installationspaket** – eigene Geräte und Projekte bleiben privat):

```json
[{ "stichwoerter": ["druck", "einkauf"],
   "befehl": ["python3", "scripts/mein-skript.py"],
   "antwort": "Ich drucke den Einkaufszettel." }]
```

- **stichwoerter:** müssen alle (als Teilwort) im Satz vorkommen – „druck“
  trifft also auch „drucke“ und „ausdrucken“.
- **befehl:** feste Argumentliste, läuft im Hintergrund ohne Shell. Aus dem
  gesprochenen Satz gelangt nichts in das Kommando.
- **ausgabe_sprechen:** mit `true` wartet das System auf das Kommando und liest dessen letzte Ausgabezeile vor, zum Beispiel
  „Der Drucker antwortet nicht“. Die feste Antwort entfällt dann.
- **antwort:** wird sofort vorgelesen; Fehler des Kommandos stehen nur im
  Journal (`journalctl -u mnemo-ask-api`).
- Änderungen an der Datei gelten sofort, ohne Neustart.
- Reihenfolge: Wetter- und Hausfragen (Licht, Temperatur, Raumnamen …) werden
  vorher abgefangen. Stichwörter also so wählen, dass kein Hauswort darin
  steckt.

**Kurzbefehl auf dem iPhone anstoßen:** Für alles, was nur das Handy kann
(z. B. Apples Erinnerungen), gibt es `scripts/handy-kurzbefehl.py`. Es schickt
über die Home-Assistant-App eine Mitteilung; ein Tipp darauf startet den
genannten iOS-Kurzbefehl:

```json
{ "stichwoerter": ["druck", "einkauf"],
  "befehl": ["python3", "scripts/handy-kurzbefehl.py",
             "--geraet", "mobile_app_<name>", "--kurzbefehl", "<Name des Kurzbefehls>",
             "--text", "Tippen, um den Einkaufszettel zu drucken"],
  "antwort": "Ich habe es an dein Handy geschickt." }
```

Das ist nicht freihändig – iOS lässt Kurzbefehle nicht unbemerkt von außen
starten –, braucht aber keine zweite Liste auf dem Server.

### Zweite Stimme: OmniVoice (optional)

Neben Piper (Thorsten, schnell) gibt es die Sprachausgabe **OmniVoice**:
Stimmen aus einer Beschreibung oder geklont aus einer 10–20-Sekunden-
Aufnahme, deutlich natürlicher – auf dem Prozessor aber ~18 s je Satz.
Deshalb bleibt Thorsten die Stimme der Pipeline; OmniVoice eignet sich für
Ansagen ohne Zeitdruck (z. B. in Automationen über `tts.speak` mit
`tts.omnivoice`).

- Starten: `docker compose -p smarthome -f compose/smarthome/sprache.yml --profile omnivoice up -d`
  (lädt beim ersten Mal ~3,7 GB). Die Modelldatei muss unter
  `services/smarthome/sprache/omnivoice/omnivoice/` liegen: nach dem ersten
  (fehlschlagenden) Start `omnivoice.int4.onnx` und `.onnx.data` aus dem
  Ordner `hub/models--rhasspy--omnivoice-onnx/snapshots/…/` dorthin kopieren
  (`cp -L`), neu starten – onnxruntime lehnt die Verknüpfungen des
  Zwischenspeichers ab.
- Stimmen: je Ordner `stimmen/de_DE/<name>/` entweder `instruct.txt` mit
  Eigenschaften (`female, young adult, moderate pitch`; möglich sind
  Geschlecht, Alter, Tonhöhe, Flüstern) oder `ref.wav` + `ref.txt` (Aufnahme
  und deren Text) zum Klonen.
- In Home Assistant: Integration „Wyoming“, Host `127.0.0.1`, Port `10201`.

### Sprach-Satelliten (Ersatz für Echo-Geräte)

Für freihändiges Sprechen im Raum: ESPHome-Geräte mit Mikrofon und
Lautsprecher, die das Aktivierungswort selbst erkennen und sich in Home
Assistant als Assist-Gerät anmelden – z. B. „Home Assistant Voice“
(Preview Edition), ESP32-S3-BOX-3 oder FutureProofHomes Satellite1. Sie
nutzen automatisch die Standard-Pipeline „Mnemosyneum“. Mitgelieferte
Aktivierungswörter: „Okay Nabu“, „Hey Jarvis“, „Hey Mycroft“. Mit der
Home Assistant Voice PE und dem selbst trainierten Wort „Nemo“ getestet:
[Voice PE mit Wake-Word „Nemo“](voice-pe-nemo.md).

**Lampen per Sprache gut erreichbar machen:** Assist findet eine Lampe
über ihren Namen, einen Alias oder den Raum. Gib jeder Lampe einen
sprechbaren Namen bzw. Alias (Einstellungen → Entitäten → Lampe →
Sprachassistenten → Aliase, z. B. „Stehlampe eins“) und ordne sie einem
Bereich zu; gruppierte Raum-Lampen der Hue-Bridge besser nicht für Assist
freigeben, sonst gibt es doppelte Treffer. Dann klappen „Schalte die
Stehlampe eins aus“ und „Schalte das Licht im Wohnzimmer aus“.

---

## Erfolgskontrolle

- Einstellungen → Sprachassistenten: Pipeline **„Mnemosyneum“** ist mit
  Stern als Standard markiert; Spracherkennung „faster-whisper“,
  Sprachausgabe „piper“, Gesprächsagent „Mnemosyneum“.
- Assist in der App: „Wie warm ist es im …?“ antwortet mit dem
  Messwert, „Was ist das Mnemosyneum?“ mit Wissen aus der eigenen Basis.
- Fehlersuche: Einstellungen → Sprachassistenten → Mnemosyneum → ⋮ →
  **Debug**: zeigt je Durchlauf, was erkannt und geantwortet wurde.

---

## Typische Fehler

| Beobachtung | Ursache | Lösung |
|---|---|---|
| „No text recognized“ | nichts oder zu leise gesprochen | Mikrofon antippen, dann sprechen; näher ans Gerät |
| Ein Wort wird falsch erkannt (z. B. „Mnemosyneum“ → „in dem Museum“, „im“ → „und“) | ungewöhnliches Wort, Raumhall, Abstand | näher ans Gerät sprechen; Wort in `compose/smarthome/sprache.yml` unter `--initial-prompt` ergänzen; größeres Modell (`--model`) |
| „Der Sensor im Bereich … liefert gerade keinen Wert“ direkt nach einem Neustart von Home Assistant | Batteriesensoren melden sich erst beim nächsten Messintervall | ein paar Minuten warten |
| „… antwortet gerade nicht. Ist der Strom an?“ | Lampe am Schalter ausgeschaltet oder nicht im WLAN | Lampe mit Strom versorgen; sie meldet sich nach kurzer Zeit selbst |
| „… oder in der Govee-App fehlt die LAN-Steuerung“ | die Govee-Lampe hat Strom, nimmt aus dem Heimnetz aber nichts an | in der Govee-App einschalten, siehe [Govee-Lampen](../02-dienste/smarte-leuchtmittel.md#govee-lampen-einbinden) |
| Es fragt immer „In welchem Raum?“ | das Sprachgerät hat in Home Assistant keinen Bereich | unter Einstellungen → Geräte beim Sprachgerät den Bereich eintragen |
| „Im Bereich … wurde keine Leuchte gefunden“ | im Raum ist kein (freigegebenes) Licht hinterlegt | Gerät dem Bereich zuordnen bzw. für Assist freigeben |
| Antwort von Home Assistant statt Wissen (oder umgekehrt) | Weiche falsch getroffen | Satz umformulieren; Wörter der Weiche stehen in `custom_components/mnemosyneum_conversation/weiche.py` |
| „Wie wird das Wetter morgen?“ → „kein Bereich …“, „existiert nicht“ oder erfundene Werte | der eingebaute Assist-Intent kennt nur die starre Frage „Wie ist das Wetter?“ (nur Momentanwert, keine Vorhersage), das Sprachmodell würde raten | **gelöst in der Integration selbst**: Wetterfragen beantwortet `custom_components/mnemosyneum_conversation/wetter.py` direkt aus der HA-Wetter-Entität (aktuell + Vorhersage heute/morgen, inkl. Regenhinweis). Erkannt wird das an Wetterwörtern in `weiche.py` (`ist_wetterfrage`). Voraussetzung: in HA existiert eine `weather.*`-Entität (z. B. `weather.forecast_home`) |
| Wissensfragen dauern lange | Sprachmodell wird erst geladen (beim ersten Mal nach 15 min Pause) | warten; danach schneller |

---

## Rückgängig machen

Einstellungen → Sprachassistenten: andere Pipeline als Standard wählen
bzw. „Mnemosyneum“ löschen; Integrationen „Wyoming“ und „Mnemosyneum“
unter Geräte & Dienste löschen; Dienste stoppen:
`docker compose -p smarthome -f compose/smarthome/sprache.yml down`.

---


## Weiterführende Artikel

- [Home Assistant](../02-dienste/home-assistant.md) – Raumklima-Sätze, Token
- [Sprache auf der Apple Watch](sprache-apple-watch.md)
- [Sprache auf dem iPhone und iPad](sprache-iphone.md)
- [Sprache über Alexa](sprache-alexa.md) – Übergangslösung
- Architekturentscheidung: ADR-0115 in `docs/DECISIONS.md`
