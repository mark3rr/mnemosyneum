# Alarme: Bedingungen überwachen und per Push melden

Der **Alarm-Agent** beobachtet im Hintergrund Bedingungen und schickt dir eine
**Push-Benachrichtigung**, sobald eine davon zutrifft. Er ist bewusst allgemein
gebaut, damit später leicht neue Alarmtypen dazukommen. Typen sind unter
anderem **Preis** – zum Beispiel: „Sag mir Bescheid, wenn eine bestimmte
Grafikkarte unter meinen Wunschpreis fällt.“ – sowie Dienst- und
Auslastungsprüfungen (siehe „Alarmtypen“).

---

## Ziel

Du kannst Wächter anlegen, bearbeiten und aktivieren (Titel, Suchbegriff oder
Produkt-URL, Schwelle, Prüf-Intervall, Preisquellen), ihren Status sehen
(zuletzt gelesener Preis, wann zuletzt gemeldet) und eine Regel sogar **in
eigenen Worten** eingeben.

---

## Voraussetzungen

- Zugriff auf das Dashboard bzw. die Mnemosyneum-App (WLAN oder VPN)
- der API-Schlüssel der Job API (wie bei den Seiten „Jobs“ und „Wissen“) –
  Alarme sind **Verwaltern** vorbehalten
- für Push: die App muss **zum Home-Bildschirm hinzugefügt** und
  Benachrichtigungen erlaubt sein (siehe unten, Abschnitt „Push“)

---

## Schritt-für-Schritt-Anleitung

1. Dashboard öffnen, Kachel **Alarme** antippen (Adresse `/alarme`). Beim ersten
   Mal den API-Schlüssel eingeben.
2. Oben steht die **Push-Lage**: wie viele Geräte angemeldet sind. Ist keins
   angemeldet, erscheint der Hinweis, die App zum Home-Bildschirm hinzuzufügen.
3. Darunter kannst du eine **Regel in eigenen Worten** eingeben (siehe nächster
   Abschnitt) oder mit **+ Neu** einen Wächter von Hand anlegen.
4. Je Wächter einstellen:
   - **Titel** – wie der Alarm heißen soll (z. B. „RTX 5060 Ti 16GB“)
   - **Suchbegriff** *oder* eine feste **Produkt-URL** (nur `amazon.de` oder
     `geizhals.de`)
   - **Schwelle** – der Preis, **unter** dem gemeldet werden soll
   - **Prüfen alle … Minuten** – das eigene Intervall des Wächters
   - **Plausibel ab/bis** – ein Preisfenster, das Zubehör (Kabel, Halter)
     aus den Suchtreffern heraushält
   - **Preisquellen** – Amazon und/oder Geizhals
   - **Beim Tippen auf die Benachrichtigung zum Angebot springen** – ist das
     angehakt, öffnet ein Tipp auf die Push-Meldung direkt die Angebotsseite
     (der beim Treffer gefundene Produktlink, sonst die konfigurierte Such-/
     Produkt-URL). Ist es aus, öffnet der Tipp wie gewohnt die App.
5. **Preis jetzt lesen** zeigt sofort, welcher Preis gerade gefunden wird (oder
   ehrlich „nicht lesbar“).
6. **Alle speichern** – erst damit werden die Wächter aktiv.
7. **Jetzt alle prüfen** stößt eine sofortige Prüfung an (läuft im Hintergrund).

---

## Regel in eigenen Worten („Wenn …, dann …“)

Statt das Formular auszufüllen, kannst du einfach schreiben:

> „Wenn die RTX 5060 Ti 16GB unter 600 Euro fällt, dann benachrichtige mich.“

Beim Klick auf **Regel deuten** schickt der Server den Satz an das **lokale
KI-Modell** (den vorhandenen Ollama; ist ein externes Modell aktiv und für die
Ask-API freigegeben, wird dieses genutzt). Das Modell macht daraus **genau einen**
strukturierten Wächter.

Wichtig für die Sicherheit:

- Das Modell darf **nur** auf die unterstützten Wächter-Typen und -Felder
  abbilden. Das Ergebnis wird anschließend **serverseitig hart
  geprüft** – ein Freitext kann also nie zu einem beliebigen Aufruf, einer
  beliebigen URL oder einem anderen Alarmtyp werden.
- Vor dem Speichern zeigt die Seite die **Deutung** an („Verstanden als: Typ
  Preis, Suche ‚RTX 5060 Ti 16GB‘, Schwelle 600 €, Aktion Push“). Erst nach
  **Bestätigen** landet der Wächter im Formular, und erst mit **Alle speichern**
  ist er aktiv. Eine Fehldeutung legt also nie still einen falschen Alarm an.
- Lässt sich der Satz nicht als Preisalarm abbilden, kommt eine klare Meldung
  mit Beispiel.

Das Formular bleibt immer erhalten – die geparste Regel kannst du dort noch
nachbearbeiten.

---

## Wie oft wird geprüft? (Echtzeit, wo es sinnvoll ist)

Der Alarm-Agent läuft als **Dauerdienst** (`mnemosyneum-alarme.service`) und
schaut alle paar Sekunden, welche Wächter fällig sind. Jeder Wächter hat sein
eigenes Intervall (`intervall_sek`):

- **Lokale Bedingungen** (Dienst läuft nicht, Auslastung, fehlgeschlagene
  Dienste): Standard alle 30–60 Sekunden, auf Wunsch bis 10 Sekunden – also
  nahezu Echtzeit.
- **Preise**: mindestens 30 Minuten Abstand (Standard 3 Stunden). Das ist
  Absicht: Shops sperren häufige Abrufe, und Preise ändern sich nicht im
  Sekundentakt.

Damit nicht mehrfach dieselbe Meldung kommt: Es wird erst wieder gemeldet, wenn
die Bedingung zwischendurch **weg war** (der Wächter wird dann neu „scharf“) –
oder nach 24 Stunden als Erinnerung. Gegen Flattern gibt es die
**Entprellung**: erst nach so vielen Treffern in Folge wird gemeldet.

---

## Alarmtypen

| Typ | Meldet, wenn … | Wichtige Felder |
|---|---|---|
| **Preis** | ein Produkt unter die Schwelle fällt | Produkt-URL oder Suchbegriff, Schwelle in Euro |
| **Dienst läuft nicht** | ein Container oder systemd-Dienst nicht läuft | Container-/Dienstname |
| **Auslastung** | CPU, Arbeitsspeicher, GPU oder Platte über der Schwelle liegt | Messwert, Schwelle in Prozent, bei Platte der Pfad |
| **Fehlgeschlagene Dienste** | irgendein systemd-Dienst fehlgeschlagen ist | optional eine Ignorier-Liste |
| **3D-Drucker** | ein Druck startet, fertig ist, abgebrochen wird oder der Drucker einen Fehler meldet | „Melden bei“ (Druck gestartet / fertig / abgebrochen / Druckfehler), Entitäts-Präfix aus Home Assistant |

Neu anlegen: auf der Seite den Typ wählen und **+ Neu**, oder die Regel in
eigenen Worten schreiben („Wenn die Platte über 90 % voll ist, sag es mir“).

### 3D-Drucker (OctoPrint)

Liest den Zustand über die OctoPrint-Integration von Home Assistant (keine
eigene Verbindung zum Drucker). Das **Entitäts-Präfix** ist der Teil zwischen
Punkt und `_printing` in den Entitäten, z. B. `werkstatt_octoprint` bei
`binary_sensor.werkstatt_octoprint_printing`.

- **Druck fertig**: einmal pro Druck, sobald der Auftrag 100 % erreicht hat und
  der Drucker nicht mehr druckt. Keine Wiederholung am nächsten Tag; der
  Wächter ist erst beim nächsten Druck wieder scharf.
- **Druckfehler**: wenn OctoPrint einen Fehler meldet (z. B. „Offline after
  error“).
- Drucker aus oder OctoPrint nicht erreichbar: keine Meldung (kein Fehlalarm).

### Dreifacher Schutz vor falschen Preisalarmen

1. **Titel-Filter**: bei der Suche zählt nur ein Treffer, dessen Titel alle
   Pflichtwörter enthält.
2. **Plausibilitätsfenster**: Preise außerhalb „von/bis“ werden ignoriert.
3. **KI-Gegenprüfung** (anhakbar, bei Suche empfohlen): Das Sprachmodell
   bestätigt, dass der Treffer wirklich das gesuchte Produkt ist (kein Zubehör,
   kein Bundle). Ist es unsicher oder nicht erreichbar, wird **nicht** gemeldet.

Am zuverlässigsten bleibt eine feste **Produkt-URL**.

---

## Melden per Benachrichtigung oder Ansage

Je Alarm wählbar (auch beides):

- **Benachrichtigung** (Push) an die App.
- **Ansage** über Home Assistant auf einem Sprach-Satelliten oder Lautsprecher.
  Den Lautsprecher wählst du unter [Mitteilungen](../02-dienste/mitteilungen.md) →
  **Wege einrichten**.
  Scheitert die Ansage und war keine Benachrichtigung gewählt, kommt die
  Meldung ersatzweise als Benachrichtigung – sie geht nie still verloren.
- **Weitere Wege** (ein einzelnes Gerät, Mnemo-Terminal, Telegram, iMessage) und die
  Ruhezeit: ebenfalls unter [Mitteilungen](../02-dienste/mitteilungen.md).

**So lesen sich die Meldungen (ADR-0160):** Sie sagen in Alltagssprache, was
betroffen ist, was das für dich bedeutet und was zu tun ist; der technische
Name steht nur am Ende in Klammern. Beispiele:

- „**Störung: Zertifikatsprüfung** – Die stündliche Prüfung der HTTPS-Zugänge hat
  einen Fehler gefunden. Dashboard und App laufen meist trotzdem. Antippen für
  Details. (mnemosyneum-tls-warmup)“
- „**Ausgefallen: Bilderzeugung** – Bilder, Logos und SVG lassen sich gerade nicht
  erzeugen. Der Dienst „mnemo-bild-bridge“ läuft nicht.“
- „**Backup fehlgeschlagen: Zweitkopie Fotos** – Die Sicherung hat nicht geklappt:
  <Grund>. Die letzte erfolgreiche bleibt erhalten.“

Die Klartext-Namen stehen in `scripts/jobs/klartext.py`. Ein neuer Dienst
bekommt dort einen Eintrag, sonst erscheint seine systemd-Beschreibung.

---

## Push: Reichweite ehrlich betrachtet

Web-Push erreicht iPhone und Apple Watch über die **PWA** – also die zum
Home-Bildschirm hinzugefügte Mnemosyneum-Web-App (ab iOS 16.4) – und über den
Browser. Das deckt den Alarm vollständig ab.

Die **nativen** iOS-/Watch-Apps bräuchten für echten nativen Push zusätzlich
**APNs** (Apple-Developer-Push). Das ist **nicht** Teil dieser Funktion und ein
möglicher Folgeschritt; die PWA genügt für die Alarme.

**Tipp öffnet das Angebot:** Hakst du beim Wächter „Beim Tippen … zum Angebot
springen“ an, trägt die Meldung den Angebotslink; ein Tipp öffnet ihn in einem
neuen Fenster. Aus Sicherheitsgründen sind nur Links auf `amazon.de`/`geizhals.de`
(http/https) erlaubt – dieselbe Whitelist wie beim Abruf. Die Meldungen zu
Sprints und Backups verhalten sich unverändert (sie öffnen die App).

Mehr zum Einrichten der App: [Mnemosyneum-App auf dem iPhone](../00-einstieg/mnemosyneum-app.md).

---

## Grenzen (wichtig zu wissen)

- **Amazon ist fragil.** Amazon verändert und blockiert Seiten (ein „200“ kann
  auch ein Captcha sein). Der Preis-Wächter liest deshalb defensiv (mehrere
  Selektoren) und behandelt eine nicht lesbare Seite ehrlich als „nicht lesbar“
  – er löst dann **keinen** Fehlalarm aus.
- **Geizhals ist robuster**, weil es viele deutsche Shops bündelt. Zum Zeitpunkt
  der Einrichtung (Stand: Test) antwortete Geizhals vom Server aus allerdings mit
  „403“ (Bot-Schutz); dann liefert nur Amazon einen Wert. Beide Quellen sind
  eingetragen, damit der Alarm greift, sobald eine davon lesbar ist.
- **Die Suche ist ungenau, die Produkt-URL ist zuverlässig.** Eine Amazon-Suche
  liefert auch lose passende Artikel (Zubehör, andere Modelle, andere
  Speichergrößen). Genau das führte zu einem ersten **Fehlalarm** (ein falscher
  Treffer für 479,95 €). Deshalb gilt jetzt: Bei der Suche zählen **nur Treffer,
  deren Titel alle Pflicht-Tokens enthält** (Feld „Titel muss enthalten", z. B.
  `5060, ti, 16gb`; Default aus dem Suchbegriff). Passt kein Treffer streng, gilt
  die Quelle als „nicht lesbar" – es gibt dann **keinen** Alarm. Das
  Plausibilitätsfenster (Preis ab/bis) filtert zusätzlich grobe Ausreißer. Für
  einen punktgenauen Wert trägst du am besten eine **feste Produkt-URL**
  (`.../dp/…`) ein – die wird direkt gelesen, ganz ohne Titel-Filter.
- **Keine Konten, keine Logins.** Abgerufen wird nur die öffentliche Seite, mit
  einem generischen Browser-Kennzeichen („Mnemosyneum-Preiswecker“) – **nie** mit
  einer persönlichen Angabe wie einer E-Mail-Adresse.

---

## Für Technische

- Code: `scripts/jobs/alarme_manager.py` (Logik und Dauerdienst, Aufruf
  `alarme_manager.py dienst`), Seite `scripts/jobs/static/alarme_ui.html`,
  Endpunkte in `scripts/jobs/job_api.py` (`/v1/alarme…`, nur Verwalter).
- Neuer Typ = eine Prüf-Funktion + Eintrag in `TYP_REGISTRY`, `TYPEN`,
  `_TYP_DEFAULTS` und ein Zweig in `_validiere_parameter`.
- Konfiguration: `config/mnemo/alarme.json` (Laufzeit, nicht in Git; aus
  `alarme.example.json`), Ansage-Ziel: `config/mnemo/zugaenge/alarme-stimme.json`,
  Laufzeit-Zustand: `generated/alarme/state.json`.
- Dienst: `scripts/systemd/mnemosyneum-alarme.service` (läuft dauerhaft).
- Entscheidung: ADR-0123. Push baut auf ADR-0105 (Web Push) auf.
