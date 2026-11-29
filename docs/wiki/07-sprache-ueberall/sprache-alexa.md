# Sprache über Alexa

Mit jedem Echo-Gerät direkt mit Mnemosyneum sprechen: „Alexa, frage Mnemo,
was ist das Mnemosyneum?“ – die Antwort kommt aus deiner eigenen
Wissensbasis, Fragen zum Zuhause („… nach der Temperatur im Badezimmer“)
beantwortet Home Assistant. Amazon erkennt nur die Sprache und liest vor;
die Antwort erzeugt dein Server (ADR-0114, am 14.11.2026 in der Alexa
Developer Console getestet).

---

## Ziel

Du kannst an allen Echo-Geräten deines Amazon-Kontos Fragen an deine
Wissensbasis stellen und Raumwerte aus Home Assistant abfragen, auch
mehrere Fragen hintereinander, und weißt, wie die Verbindung aufgebaut ist
und wie du sie prüfst oder abschaltest.

---

## Voraussetzungen

- Ein eigener Alexa-Skill „Mnemosyneum“ im Amazon-Entwicklerkonto
  (kostenlos, dein normales Amazon-Login, developer.amazon.com) im
  Entwicklungsmodus (Reiter **Test** auf „Development“). Eine
  Veröffentlichung ist **nicht** nötig: Der Skill ist damit automatisch auf
  allen Echos **desselben Amazon-Kontos** aktiv (Alexa-App → Skills & Spiele
  → Deine Skills → „Entwickler“), sofern deren **Gerätesprache Deutsch** ist.
- Auf dem Server: Dienst `mnemo-alexa-bruecke` und ein HTTPS-Weg, über den
  Amazon ihn erreicht (siehe „So funktioniert es“ und „Einrichtung von
  Grund auf“).
- Für Hausfragen (optional): ein Home-Assistant-Zugang in
  `config/mnemo/alexa.json` (siehe „Zuhause abfragen und steuern“).

---

## Schritt-für-Schritt-Anleitung

### Sprechen

Statt „Alexa“ gilt dein eigenes Aktivierungswort (z. B. „Echo“). Der Skill
heißt in der App „Mnemosyneum“, gerufen wird er mit **„Mnemo“**.

| Du sagst | Was passiert | getestet |
|---|---|---|
| „Alexa, **starte Mnemo**“ | Begrüßung, danach Fragen ohne erneutes „Alexa“ | ja |
| „Alexa, **frage Mnemo**, was ist das Mnemosyneum?“ | direkte Antwort aus der Wissensbasis | ja |
| „Alexa, frage Mnemo **nach der Temperatur im Badezimmer**“ | Messwert aus Home Assistant | ja |
| „**weiter**“ | holt eine Antwort ab, die länger als ~6 s gebraucht hat | ja (Tests) |
| „stopp“ / „nein“ | beendet | ja (Tests) |

**Sag „frage“, nicht „frag“:** „Alexa, frag Mnemo nach …“ hat Alexa im Test
selbst als Smart-Home-Befehl gedeutet („kein Gerät mit dem Namen mnemo …“),
der Skill wurde gar nicht aufgerufen. Mit „frage Mnemo …“ oder erst
„starte Mnemo“ klappt es zuverlässig.

**Womit eine Frage beginnen muss:** Amazon verlangt für freie Fragen ein
festes Wort am Anfang. Erkannt werden:

- Fragewörter: was, wie, wer, wo, wann, warum, wieso, weshalb, welche/r/s,
  wie viel, erzähl, erklär, kannst, gibt, ist, sind, hat, habe
- Befehlswörter: schalte, mach, stelle, dimme, setze, aktiviere, deaktiviere
- Artikel: der, die, das, den, dem
- „frage …“, „sag mir …“, „ich möchte wissen …“, „suche …“

„**nach**“ steht ebenfalls im Sprachmodell, wird aber in „frage Mnemo nach
der Temperatur …“ von Alexa als Bindewort verschluckt – beim Skill kommt
„der Temperatur …“ an und wird über die Artikel erkannt. Für dich heißt
das nur: Der Satz funktioniert so, wie man ihn sagt.

**Versteht ein Echo „Mnemo“ nicht** (ausgesprochen wie „Nemo“), den
Aufrufnamen so schreiben, wie Alexa ihn hört: Build → Invocations →
„nemo“, Save, Build skill (bzw. `erzeugen.py --aufrufname nemo`).

### Zuhause abfragen und steuern (Home Assistant)

Ist in `config/mnemo/alexa.json` ein Home-Assistant-Zugang hinterlegt
(`"home_assistant": {"url": "http://127.0.0.1:8123", "token": "…"}`),
gehen **Hausfragen** an den Sprachassistenten von Home Assistant (Assist),
alles andere an die Wissensbasis:

| Du sagst (nach „starte Mnemo“ oder hinter „frage Mnemo …“) | Antwort von | getestet |
|---|---|---|
| „Wie warm ist es im Badezimmer?“ / „… nach der Temperatur im Badezimmer“ | Home Assistant (Sensoren des Raums) | ja |
| „Wie ist die Luftfeuchtigkeit im Kinderzimmer?“ | Home Assistant | ja |
| „Welche Lichter sind an?“ | Home Assistant | ja (direkt an Assist) |
| „Schalte das Licht im Wohnzimmer ein“ | Home Assistant schaltet | Erkennung ja, über Alexa noch nicht bestätigt |
| „Kannst du die Heizung im Badezimmer einschalten?“ / „… auf 22 Grad stellen“ | Home Assistant (Heizmodus, Sollwert) | Erkennung ja, über Alexa noch nicht bestätigt |
| „Schalte die Heizung im Badezimmer für 10 Minuten auf Lüften“ | Home Assistant (lüftet, danach Zustand wie vorher) | Erkennung und Ablauf ja, über Alexa noch nicht bestätigt |
| „Was ist das Mnemosyneum?“ / „Wer ist …?“ | Wissensbasis | ja |

**Lüften über Alexa:** Der Satz muss mit einem Wort beginnen, das das
Alexa-Sprachmodell kennt (siehe oben) – „schalte …“ geht, „lüfte das
Badezimmer …“ nicht: Alexa kennt „lüfte“ nicht als Satzanfang und meldet
dann „Das habe ich nicht verstanden“. In der Home-Assistant-App gehen
beide Formen.

**Hausfrage** heißt: ein Befehlswort (schalte, mach, stelle, dimme, setze,
aktiviere, deaktiviere), ein Raumname aus Home Assistant oder ein
Gerätewort (Licht, Temperatur, warm, Steckdose, Rollladen, Fenster, Tür …).
Findet Home Assistant dabei nichts, sagt Alexa das ehrlich („kein Sensor
gefunden“) – die Wissensbasis wird dann bewusst nicht gefragt, sie könnte
nur alte Werte aus Dokumenten vorlesen.

- Raumtemperatur/-feuchte kommen aus eigenen Sätzen in Home Assistant
  (siehe [Home Assistant](../02-dienste/home-assistant.md), „Eigene
  Sprachbefehle: Raumklima“).
- Geschaltet werden nur Geräte, die für Assist freigegeben sind
  (Einstellungen → Sprachassistenten → Entitäten freigeben). Türschlösser,
  Garagentore o. Ä. dort bewusst **nicht** freigeben: jeder in Hörweite
  eines Echos könnte sie sonst öffnen.
- Neue Befehlswörter brauchen ein neues Sprachmodell (`erzeugen.py`,
  einfügen, Build skill).

### Eigene Sprachbefehle (Kommando ausführen)

Neben Fragen und Hausbefehlen kann die Brücke per Sprache ein **eigenes
Kommando** auf dem Server ausführen – z. B. „starte Mnemo … drucke den
Kalender“. Die Zuordnung steht in `config/mnemo/zugaenge/sprachbefehle.json`
(nur root, **nicht im Installationspaket** – eigene Geräte/Projekte bleiben
privat):

```json
[{ "stichwoerter": ["druck", "kalender"],
   "befehl": ["python3", "scripts/mein-skript.py"],
   "antwort": "Erledigt." }]
```

- **stichwoerter:** müssen alle (als Teilwort) in der Äußerung vorkommen.
- **befehl:** wird im Hintergrund ausgeführt; Fehler landen nur im Journal,
  nie als Ansage im Raum.
- Das **Anfangswort** (hier „drucke“/„druck“) muss im Sprachmodell als
  Träger stehen (`TRAEGER` in `alexa_bruecke.py`), danach `erzeugen.py`
  ausführen und das Modell im Skill **neu bauen** (Build skill).

### Lange Antworten

Alexa wartet höchstens etwa 8 Sekunden. Die Antwort wird im Hintergrund
berechnet; ist sie nach 6 Sekunden nicht fertig (z. B. wenn das
Sprachmodell erst geladen werden muss), sagt Alexa „Ich brauche noch
einen Moment. Sag einfach weiter.“ – nach „weiter“ kommt die Antwort.
Antworten sind auf zwei bis drei Sätze ausgelegt.

### So funktioniert es

```
Echo ─► Amazon (Spracherkennung) ─HTTPS─► https://<eigene-domain>/<geheimer Pfad>/
     ─► Weiterleitung (z. B. Webspace + SSH-Rückwärtstunnel, vom Server aufgebaut)
     ─► Mnemosyneum 127.0.0.1:5075 (alexa_bruecke.py)
            ├─ Hausfrage ─► Home Assistant (Assist) ─┐
            └─ sonst     ─► Wissensbasis ────────────┴─► Antwort zurück an Alexa
```

- **Keine Portfreigabe** am Router nötig, wenn der Server den Tunnel
  selbst aufbaut.
- **Prüfung jeder Anfrage** nach Amazons Vorgaben: Zertifikatskette von
  Amazon, Signatur über den unveränderten Inhalt, Zeitstempel (höchstens
  150 s alt), und nur die eigene Skill-ID. Alles andere wird abgewiesen.
- **Privates bleibt privat:** Alexa spricht laut im Raum – private
  Wissensobjekte (z. B. Gesundheit) werden deshalb nicht verwendet
  (`"privat": false` in `config/mnemo/alexa.json`).
- **Datensparsam:** Fragen und Antworten stehen in keinem Protokoll – nur
  „angenommen/abgewiesen“ und der Name der erkannten Absicht (z. B.
  `Absicht: Frage_artikel`), damit sich Erkennungsprobleme finden lassen.

### Sicherheit

Die Brücke ist über die Weiterleitung aus dem Internet erreichbar. Deshalb:

- **Nur echte Anfragen deines Skills:** Zertifikat von Amazon (Adresse,
  Gültigkeit, Kette bis zu einer vertrauenswürdigen Wurzel), Signatur über
  den unveränderten Inhalt, Zeitstempel höchstens 150 s alt, eigene
  Skill-ID. Alles andere bekommt „403 nicht von Alexa“. Der geheime Pfad
  ist nur eine zusätzliche Hürde, die eigentliche Sicherheit ist die
  Signaturprüfung.
- **Rechtelos:** Der Dienst läuft als Wegwerf-Benutzer ohne Rechte
  (systemd `DynamicUser`), darf nur lesen, kein `/home`, keine Geräte,
  keine neuen Rechte (`systemd-analyze security mnemo-alexa-bruecke`: „OK“).
  Die Konfiguration bekommt er von systemd gereicht.
- **Überlastung:** Größen- und Zeitlimit je Verbindung, höchstens 8
  gleichzeitige Anfragen; Zertifikate nur von Amazons Adressen und
  fehlgeschlagene Abrufe werden eine Stunde lang nicht wiederholt.
- **Schalten nur über Assist:** Die Brücke selbst schaltet nichts; mit
  Home-Assistant-Zugang reicht sie Hausfragen an Assist weiter, der nur
  freigegebene Geräte steuert (eigener, widerrufbarer Token
  „Alexa-Brücke“). Private Wissensobjekte bleiben außen vor, Fragen und
  Antworten stehen in keinem Protokoll.
- **Bleibt:** Wer in Hörweite eines Echos ist, kann fragen – wie bei
  Alexa üblich. Die Weiterleitung (z. B. der Webspace-Anbieter) sieht
  Fragen und Antworten auf ihrem Weg; Amazon ohnehin (Spracherkennung).


### Einrichtung von Grund auf

1. **Skill anlegen** (developer.amazon.com → Alexa Developer Console →
   „Skill erstellen“): Name „Mnemosyneum“, Deutsch (DE), Typ
   „Benutzerdefiniert“, Hosting **„Eigene bereitstellen“**, „Von Grund
   auf“.
2. **Sprachmodell:** `python3 alexa/skill-package/erzeugen.py` schreibt
   `alexa/skill-package/interactionModels/custom/de-DE.json` und eine Kopie
   fürs Dashboard. Die Seite **Dashboard → `/alexa-sprachmodell.html`**
   erklärt jeden Teil (JSON selbst kennt keine Kommentare) und kopiert das
   Modell per Knopf. Umlaute stehen als `\u00e4` – reines ASCII, damit beim
   Kopieren nichts verfälscht wird. In **Build → Interaction Model → JSON
   Editor** einfügen, **Save**, **Build skill**.
3. **HTTPS-Weg einrichten:** eine Adresse mit gültigem Zertifikat, die
   POST-Anfragen an `127.0.0.1:5075` weiterreicht – z. B. eigener
   Webspace mit Rückwärtstunnel, Home-Assistant-Cloud (Nabu Casa) oder ein
   eigener Reverse-Proxy. Adresse als `endpunkt` in
   `config/mnemo/alexa.json` notieren (Vorlage: `alexa/bruecke/alexa.example.json`).

4. **Endpunkt** (Build → Endpoint): **HTTPS**, Default Region = Wert
   `endpunkt` aus `config/mnemo/alexa.json`, Zertifikat „My development
   endpoint has a certificate from a trusted certificate authority“,
   **Save Endpoints**.
5. **Skill-ID** (steht auf der Endpoint-Seite) als `skill_id` in
   `config/mnemo/alexa.json` eintragen.
6. **Dienst:** `sudo systemctl enable --now mnemo-alexa-bruecke` (startet
   nur, wenn `config/mnemo/alexa.json` existiert).
7. **Testen:** Reiter **Test** auf „Development“ stellen, ins Feld
   `starte mnemo` tippen (ohne „Alexa“/„Echo“ davor, „ö“ statt „oe“), dann
   `was ist das mnemosyneum`; mit Home Assistant zusätzlich
   `frage mnemo nach der temperatur im badezimmer`. Erst testen, wenn der
   Build „successful“ meldet – vorher hängt der Simulator oder nutzt das
   alte Modell.


---

## Erfolgskontrolle

- `curl https://<eigene-domain>/<pfad>/` liefert
  `{"status": "ok", "dienst": "mnemo-alexa-bruecke"}` – der ganze Weg
  bis zum Server steht.
- Eine Anfrage ohne Amazon-Signatur (`curl -X POST …`) bekommt **403
  „nicht von Alexa“** – die Prüfung greift.
- `journalctl -u mnemo-alexa-bruecke` zeigt bei jeder Frage
  `Absicht: Frage_…` und `"POST / HTTP/1.1" 200`. Steht dort
  `AMAZON.FallbackIntent`, hat kein Eintrag des Sprachmodells gepasst.
- Tests: `python3 -m unittest alexa/bruecke/test_alexa_bruecke.py`.

---

## Typische Fehler

| Alexa sagt … | Ursache | Lösung |
|---|---|---|
| „Kann kein Gerät mit dem Namen mnemo … finden“ | Alexa hat „frag Mnemo …“ selbst als Smart-Home-Befehl gedeutet, der Skill wurde nicht aufgerufen | „**frage** Mnemo …“ sagen oder erst „starte Mnemo“, dann die Frage |
| „Das habe ich nicht verstanden. Beginne die Frage mit …“ | kein Eintrag im Sprachmodell passte (Journal: `Absicht: AMAZON.FallbackIntent`); oft altes Modell im Skill | Modell über `/alexa-sprachmodell.html` neu einfügen, **Build skill**, auf „Build successful“ warten |
| „Ich weiß nicht, wie ich dir dabei helfen kann“ | Aktivierungswort im Test-Feld getippt, „oeffne“ statt „öffne“, oder Sprachmodell nicht gebaut | nur `starte mnemo` tippen; Build → **Build skill** |
| „Bei der Antwort des angeforderten Skills ist ein Problem aufgetreten“ | Endpunkt falsch/nicht gespeichert, Weiterleitung oder Brücke aus | Endpoint-Seite prüfen; `systemctl status mnemo-alexa-bruecke` (und ggf. den Tunnel) |
| Build-Fehler „invalid characters“ (z. B. „erzÃ¤hl“) | Umlaute beim Kopieren verfälscht | über die Seite `/alexa-sprachmodell.html` mit dem Knopf kopieren |
| „Ich brauche noch einen Moment“ bei jeder Frage | Sprachmodell nicht geladen oder GPU belegt (Open WebUI, Nachtschicht) | „weiter“ sagen; die erste Frage lädt das Modell für 15 min |
| Journal: `abgewiesen: fremder Skill` | Skill-ID in `alexa.json` passt nicht | Skill-ID von der Endpoint-Seite übernehmen, Dienst neu starten |
| Journal: `abgewiesen: Zertifikatskette` | Systemzertifikate veraltet | `sudo apt install --reinstall ca-certificates` |

Nach einem DSL-Neuverbinden (neue IP) baut sich der Tunnel binnen etwa
1–2 Minuten selbst neu auf.

---

## Rückgängig machen

- Sofort abschalten: `sudo systemctl disable --now mnemo-alexa-bruecke`
  (bzw. die Weiterleitung/den Tunnel abschalten – dann erreicht Amazon den
  Server nicht mehr).
- Den Skill in der Developer Console löschen.

---

## Weiterführende Artikel

- [Sprache über Home Assistant](sprache-home-assistant.md) – dieselbe Wissensbasis per Assist
- [Amazon Alexa (Integrations-Anleitung)](../09-integrationen/amazon-alexa.md) – Hintergrund, alter Weg über AWS Lambda
- [Sprachdialog mit der Wissensbasis (Terminal)](../06-mnemo/sprachdialog.md)
- Architekturentscheidung: ADR-0114 in `docs/DECISIONS.md`
