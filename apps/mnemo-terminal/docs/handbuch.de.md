# Handbuch zum Mnemo-Terminal 1.2.1

🇬🇧 [English](handbook.en.md) · 🇩🇪 **Deutsch** · [Zurück zur Übersicht](../README.de.md)

1. [Was du brauchst](#1-was-du-brauchst)
2. [Firmware aufspielen](#2-firmware-aufspielen)
3. [Einrichten](#3-einrichten)
4. [Bedienung und alle Tasten](#4-bedienung-und-alle-tasten)
5. [Die Seiten](#5-die-seiten)
6. [Eigene Dienste statt Server](#6-eigene-dienste-statt-server)
7. [Alle Einstellungen](#7-alle-einstellungen)
8. [Name, Logo und Startton](#8-name-logo-und-startton)
9. [Akku und Strom sparen](#9-akku-und-strom-sparen)
10. [SD-Karte](#10-sd-karte)
11. [Sicherheit und Datenschutz](#11-sicherheit-und-datenschutz)
12. [Fehlersuche](#12-fehlersuche)
13. [Selbst bauen](#13-selbst-bauen)

## 1. Was du brauchst

- einen **M5Stack Cardputer ADV**
- eine **microSD-Karte**, FAT32. Notizen, Listen, Podcasts und Sprachfragen brauchen sie.
- ein **WLAN mit 2,4 GHz**. 5 GHz kann das Gerät nicht.
- zum Aufspielen: den M5Launcher auf dem Gerät **oder** ein USB-Kabel und einen Computer

Alles Weitere ist freiwillig: ein Mnemosyneum-Server, Home Assistant oder eine eigene KI.

## 2. Firmware aufspielen

### Mit dem M5Launcher (empfohlen)

Der [M5Launcher](https://github.com/bmorcelli/Launcher) startet Programme von der SD-Karte, andere bleiben erhalten.

1. `mnemo-terminal-1.2.1.bin` auf die SD-Karte kopieren.
2. Im Launcher die Datei auswählen und installieren.

### Per USB

**Das ersetzt alles auf dem Gerät, auch den Launcher.** Nimm die Datei mit `-usb` im Namen.

1. Den Cardputer mit einem Datenkabel anschließen und einschalten.
2. Diesen Befehl ausführen (braucht Python und `pip install esptool`):

```
esptool --chip esp32s3 write-flash 0x0 mnemo-terminal-1.2.1-usb.bin
```

Wird das Gerät nicht gefunden: ausschalten, die Taste **G0** gedrückt halten, einschalten, noch einmal versuchen.

### Prüfsumme vergleichen

`shasum -a 256 mnemo-terminal-1.2.1.bin` (Windows: `certutil -hashfile DATEI SHA256`) muss die Zahl aus
[`SHA256SUMS`](../firmware/SHA256SUMS) ergeben.

## 3. Einrichten

### Nur WLAN: direkt am Gerät

**Fn + 9** öffnet SETUP. Taste **n**, Netzname, Enter, Passwort, Enter. Bis zu 8 Netze passen hinein, mit **p** wählst du
das bevorzugte. Ein Handy-Hotspot geht genauso.

### Alles andere: Einrichtungsdatei

1. Die [Vorlage](../sd-card/mnemo-setup.example.txt) in einem einfachen Texteditor öffnen.
2. Vor den Zeilen, die du brauchst, das `#` entfernen und deine Werte eintragen.
3. Als **`mnemo-setup.txt`** im obersten Ordner der SD-Karte speichern und das Terminal starten.

Das Terminal übernimmt die Werte, überschreibt die Datei und löscht sie, weil Schlüssel darin stehen können.
Dieselben Zeilen gehen auch per USB, in einer seriellen Konsole mit 115200 Baud.

### Mit einem Mnemosyneum-Server

```
terminal-server https://mein-server.local:1443
terminal-zertifikat ca.pem
terminal-schluessel DER-SCHLÜSSEL-VOM-SERVER
```

`ca.pem` ist das Stammzertifikat deines Servers und liegt mit auf der Karte. Für unterwegs gibt es das verschlüsselte
Relais, siehe [Technik](technik.de.md#relais). Kalender, Notizen und iCloud-Listen brauchen einen Server mit ADR-0229.

## 4. Bedienung und alle Tasten

Oben hat jede Seite ein Symbol, die offene Seite steht mit Namen da. Rechts: Zahl der Meldungen, Uhr oder Restzeit eines
Timers, Akku.

| Taste | Wirkung |
|---|---|
| **Tab**, **Fn + Tab** | nächste, vorige Seite |
| **Fn + 1** bis **Fn + 9**, **Fn + 0** | direkt zur ersten bis zehnten Seite |
| **;** und **.** | auf KALENDER, NOTIZEN, LISTEN, WECKER, PODCAST: auf und ab |
| **Fn + ;** und **Fn + .** | überall blättern |
| **Enter** | absenden, öffnen, abhaken, ein- und ausschalten |
| **Del** | Zeichen löschen; bei leerer Eingabe den gewählten Eintrag |
| **Esc** (oben links) | zurück, Eingabe verwerfen; auf FRAGEN **halten** = sprechen |
| **Fn + E** | auf LISTEN: Eintrag ändern oder Liste umbenennen |
| **Fn + -**, **Fn + =** | leiser, lauter |
| **Fn + ,**, **Fn + /** | dunkler, heller |
| **Fn + M** | Meldungen des Servers |
| **Fn + L** | sofort sperren |
| **Fn + R** | Neustart |
| **Fn + T** | Ton-Test gegen Knacken |

Sobald du etwas getippt hast, sind **;** und **.** normale Zeichen. Ist das Display dunkel, weckt die erste Taste nur.

## 5. Die Seiten

### STATUS und FRAGEN

<img src="bilder/status.png" alt="Seite STATUS" width="360"> <img src="bilder/fragen.png" alt="Seite FRAGEN" width="360">

STATUS zeigt den Server, **Fn + .** weitere Werte. Auf FRAGEN tippst du und drückst Enter. Oder du hältst **Esc**, wartest auf
„Sprich jetzt ...“, sprichst (höchstens 60 Sekunden) und lässt los.

### KALENDER

<img src="bilder/kalender.png" alt="Seite KALENDER mit Terminen für heute, morgen und Mittwoch" width="360">

Die nächsten 14 Tage, nur zum Lesen. **Enter** lädt neu, sonst alle 15 Minuten, solange die Seite offen ist. Der letzte Stand
liegt auf der Karte und ist auch ohne Netz da; das Alter steht unten.

- **Mit Mnemosyneum-Server:** geht von selbst. Welche Kalender, steht auf dem Server in
  `config/mnemo/terminal-kalender.json`, zum Beispiel `{"kalender": ["calendar.familie"], "tage": 14}`.
- **Direkt aus Home Assistant:** einen Langzeit-Token anlegen (Profil → Sicherheit) und eintragen:

```
terminal-kalender http://homeassistant.local:8123
terminal-kalender-schluessel DER-LANGZEIT-TOKEN
terminal-kalender-namen calendar.familie,calendar.arbeit
```

Der Token darf alles, was dein Home-Assistant-Konto darf. Lege dafür ein eigenes Konto ohne Verwalterrechte an.

### NOTIZEN

<img src="bilder/notizen.png" alt="Seite NOTIZEN mit zwei Notizen" width="360">

Einfach lostippen, **Enter** speichert (höchstens 1.000 Zeichen). Jede Notiz ist sofort eine Textdatei auf der Karte.
**Enter** auf einer Notiz öffnet sie, zweimal **Del** löscht sie vom Terminal.

- **Mit Mnemosyneum-Server** geht sie danach als Vorschlag an die iPhone-App. Nach deinem Ja legt der Mac sie in
  Apple Notizen im Ordner „Mnemo“ an, damit ist sie auch in iCloud. Der Mac muss dafür wach sein.
- **Ohne Netz** steht „wartet“ daneben, das Terminal überträgt sie später.
- **Vom Terminal gelöscht** heißt nicht aus iCloud gelöscht.

### LISTEN

<img src="bilder/listen.png" alt="Übersicht der Listen" width="360"> <img src="bilder/liste.png" alt="Eine Liste mit drei Einträgen" width="360">

**Lokale Listen** (weiß) liegen auf der Karte und brauchen kein Netz:

| Du willst | So geht es |
|---|---|
| neue Liste | Namen tippen, Enter |
| neuer Eintrag | Liste öffnen, tippen, Enter |
| abhaken | Eintrag wählen, Enter; noch einmal = wieder offen |
| ändern | Eintrag wählen, **Fn + E**, Text ändern, Enter; Esc bricht ab |
| umbenennen | in der Übersicht **Fn + E** |
| löschen | **Del** zweimal; Erledigtes sofort |

Jede Liste ist eine Textdatei in `/listen`, eine Zeile je Eintrag: `[ ] offen` oder `[x] erledigt`. Du kannst sie am Computer
bearbeiten. Grenzen: 30 Listen, 100 Einträge je Liste.

**iCloud-Listen** (cyan) sind Listen aus Apple Erinnerungen, die du in der Mnemosyneum-App fürs iPhone freigegeben hast.
Du siehst die offenen Einträge und kannst **hinzufügen** und **abhaken**. Beides ist ein Vorschlag und steht als „wartet“ da, bis du
in der App Ja sagst. Ändern und Löschen geht nur in Apple Erinnerungen. Listen, die der Mac selbst abgleicht, sind nur zum Lesen.

### WECKER

<img src="bilder/wecker.png" alt="Seite WECKER mit zwei Weckern und einem Timer" width="360">

| Eingabe | Bedeutung |
|---|---|
| `7:30` | einmal, beim nächsten 7:30 Uhr |
| `7:30 mo-fr Aufstehen` | Montag bis Freitag, mit Text |
| `9 sa,so` | Samstag und Sonntag um 9 Uhr |
| `6:45 täglich` | jeden Tag; auch `werktags`, `wochenende` |
| `+10 Tee` | Timer, in 10 Minuten |

**Enter** schaltet einen Wecker aus und wieder an, **Del** löscht ihn. Es klingelt laut, auch dunkel, gesperrt und ohne Netz.
Die **Leertaste** gibt 5 Minuten Aufschub, jede andere Taste beendet, sonst hört es nach 2 Minuten auf.

- **Ausgeschaltet klingelt nichts.** Der Schalter an der Seite muss auf ON stehen.
- Nach dem Einschalten braucht das Terminal einmal WLAN für die Uhrzeit.
- Wecker überstehen einen Neustart, Timer nicht. Grenze: 12 Wecker.

### PODCAST

<img src="bilder/podcast.png" alt="Folgen eines Podcasts" width="360"> <img src="bilder/laden.png" alt="Laden einer Folge mit Balken" width="360"> <img src="bilder/player.png" alt="Abspielen einer Folge" width="360">

1. Namen tippen, Enter. Gesucht wird im Verzeichnis von Apple Podcasts. Du kannst auch die Adresse eines Feeds eintippen.
2. Ergebnis wählen, Enter: abonniert, die 15 neuesten Folgen erscheinen.
3. **Enter** lädt die Folge und spielt sie danach ab, **l** lädt sie nur. „da“ heißt: liegt auf der Karte.

**Laden** läuft im Hintergrund weiter: auf anderen Seiten, bei dunklem Display und nach einem Neustart. **Esc** verlässt die Anzeige, **Del**
bricht ab. Spielt ein Podcast, pausiert das Laden so lange, weil der Speicher nicht für beides reicht.

**Hören** läuft ebenfalls auf allen Seiten und im Dunkeln weiter. Sprechen und Wecker unterbrechen es, danach geht es von selbst weiter.

| Taste beim Hören | Wirkung |
|---|---|
| **Leertaste** | Pause und weiter, auf jeder Seite, solange nichts getippt ist |
| **,** und **/** | 15 Sekunden zurück, 30 Sekunden vor |
| **;** und **.** | lauter, leiser (auf anderen Seiten Fn + = und Fn + -) |
| **t** | Einschlaf-Timer: 15, 30, 45, 60 Minuten, am Ende der Folge, aus |
| **Esc** | andere Folgen ansehen, der Ton läuft weiter |
| **Del** | beenden; die Stelle wird gemerkt |

**Die 3 neuesten Folgen** jedes Abos holt das Terminal von selbst, sobald es zwei Minuten dunkel ist: am Ladekabel alle 6 Stunden, sonst einmal
am Tag ab 60 % Akku, nie über einen iPhone-Hotspot. Ältere, die so kamen, löscht es wieder. Selbst geladene und angefangene Folgen bleiben.
„Neueste Folgen jetzt laden“ startet es sofort, abschalten kannst du es auf SETUP.

**Kopfhörer:** Die 3,5-mm-Buchse geht, der Lautsprecher schaltet sich dann ab. USB-C-Kopfhörer gehen nicht, weil der USB-C-Anschluss des Geräts
keinen Strom abgibt. Bluetooth-Kopfhörer gehen nicht direkt, der Chip kann nur Bluetooth LE. Tasten am Kabel sind nicht angeschlossen.

Abos und Folgen löschst du mit zweimal **Del**. Nur MP3, der Ton ist mono. Die Suche ist auf Deutschland eingestellt, ein anderes Land
mit `terminal-land AT`.

### EINKAUF, SETUP und TASTEN

EINKAUF gibt es nur mit Mnemosyneum-Server. **Enter** hakt einen Artikel ab, Tippen und Enter schlägt einen neuen vor. Beides bestätigst du in der
iPhone-App. Bei Listen, die dein Mac selbst abgleicht, musst du das Abhaken erst auf dem Server erlauben
([Technik](technik.de.md#routen-auf-dem-server)).

<img src="bilder/setup.png" alt="Seite SETUP mit Optionen und ihrem Zustand" width="360">

SETUP zeigt jede Option mit ihrem Zustand. **;** und **.** wählen, **Enter** ändert:

| Zeile | Bedeutung |
|---|---|
| WLAN | öffnet die Netze: **Enter** ändern, **n** neu, **d** löschen, **p** bevorzugen, **Esc** zurück |
| Passwort | setzen, ändern oder (leer) ausschalten |
| Sperren, wenn es dunkel wird | aus: Sperre nur beim Start und mit Fn + L |
| Anheben macht hell | weckt das Display, wenn das Gerät vorher still lag |
| Ablegen macht dunkel | voreingestellt aus |
| Stromsparschlaf | Leichtschlaf im Dunkeln |
| Podcasts von selbst laden | die 3 neuesten Folgen je Abo |
| Gespeicherte Antworten | löscht Aufnahmen und Antworten auf der Karte |
| Akku, Version, Speicher | nur zum Ansehen |
| Neustart: ... | steht nur da, wenn das Gerät zuletzt abgestürzt ist, siehe [Fehlersuche](#12-fehlersuche) |

## 6. Eigene Dienste statt Server

Fragen gehen auch ohne Mnemosyneum. Nötig ist nur eine KI mit OpenAI-Schnittstelle, zum Beispiel Ollama zu Hause:

```
terminal-ki http://192.168.1.10:11434/v1
terminal-ki-modell MODELLNAME
terminal-erkennung http://192.168.1.10:8000/v1
terminal-erkennung-modell whisper-1
terminal-stimme http://192.168.1.10:8001/v1
terminal-stimme-modell tts-1
terminal-stimme-name alloy
```

Erkennung und Stimme sind freiwillig. Ausführlich:
[Mnemo-Terminal selbst bauen und anpassen](../../../docs/wiki/11-extra-projekte/mnemo-terminal-eigenes.md).

## 7. Alle Einstellungen

Als Zeile in `mnemo-setup.txt` oder per USB. `-` als Wert entfernt einen Eintrag.

| Zeile | Bedeutung |
|---|---|
| `terminal-wlan <Name>\|<Passwort>` | WLAN anlegen oder ändern |
| `terminal-server <https-Adresse>` | Mnemosyneum-Server |
| `terminal-schluessel <Schlüssel>` | Schlüssel für diesen Server |
| `terminal-zertifikat <Datei>` | eigenes Stammzertifikat (PEM, höchstens 3.900 Byte) |
| `terminal-relay`, `-relay-token`, `-relay-key` | Relais für unterwegs |
| `terminal-ki`, `-ki-schluessel`, `-ki-modell`, `-ki-anweisung` | eigene KI |
| `terminal-erkennung`, `-schluessel`, `-modell` | eigene Spracherkennung |
| `terminal-stimme`, `-schluessel`, `-modell`, `-name` | eigene Stimme |
| `terminal-sprache de` | gesprochene Sprache |
| `terminal-kalender`, `-kalender-schluessel`, `-kalender-namen` | Kalender direkt aus Home Assistant |
| `terminal-land DE` | Land der Podcast-Suche |
| `terminal-zeitzone <TZ>` | Voreinstellung `CET-1CEST,M3.5.0,M10.5.0/3` |
| `terminal-name <Text>` | Name auf dem Display, höchstens 24 Zeichen |
| `terminal-passwort <Text>` | Gerätepasswort, mindestens 4 Zeichen |
| `terminal-sperre start` oder `dunkel` | nur beim Start und mit Fn + L sperren, oder auch bei dunklem Display |
| `terminal-anheben an` oder `aus` | Anheben weckt das Display |
| `terminal-ablegen an` oder `aus` | Ablegen schaltet das Display aus |
| `terminal-podcasts-laden an` oder `aus` | die 3 neuesten Folgen je Abo von selbst laden |
| `terminal-schlaf an` oder `aus` | Leichtschlaf im Dunkeln |
| `terminal-info` | zeigt alles Eingestellte, ohne Schlüssel (nur USB) |
| `terminal-zuruecksetzen ja` | löscht alle Einstellungen (nur USB) |

Eine neue Adresse löscht den Schlüssel der alten, damit er nie an einen fremden Server geht.

## 8. Name, Logo und Startton

- **Name:** `terminal-name Jarvis`
- **Logo:** `/logo.png` auf der Karte, höchstens 40 KB. Es wird auf 120 x 100 Punkte verkleinert.
- **Startton:** `/startton.wav` auf der Karte, höchstens 10 Sekunden, WAV mit 16 Bit. Ohne die Datei startet es still.
  Ein fertiger liegt in [`sd-card/startton.wav`](../sd-card/startton.wav).

## 9. Akku und Strom sparen

- Nach 45 Sekunden wird das Display gedimmt, nach 90 Sekunden geht es aus.
- Im Dunkeln schaltet das Terminal WLAN, Bildschirm und Drehsensor ab und schläft zwischen kurzen Blicken auf Tasten und
  Bewegungssensor. An einem iPhone-Hotspot bleibt das WLAN 30 Minuten an, weil das iPhone ihn sonst versteckt.
- **Am meisten spart:** Helligkeit senken (**Fn + ,**), Podcasts vorher laden, Anheben ausschalten (SETUP).
- **Ablegen macht dunkel** (SETUP): Liegt das Gerät nach dem Hinlegen 1 bis 2,5 Sekunden ganz still, geht das Display aus. Eine Taste
  nach dem Hinlegen hält es an. Beim Laden und Hören auf der Podcast-Seite gilt das nicht. Stützt du es beim Lesen fest auf, kann es auch in der Hand dunkel werden.
- An einem Computer schläft es nicht, damit die USB-Verbindung bleibt.

**Akkusymbol:** gelb unter 25 %, rot unter 10 %, mit Blitz beim Laden. Prozent und Spannung stehen auf SETUP. Das Gerät hat keinen
Ladezähler, beides ist aus der Spannung geschätzt. An einem Netzteil kommt der Blitz erst nach einigen Minuten.

**Laden:** Der Schalter an der Seite muss auf **ON** stehen. Auf OFF ist der Akku getrennt, dann steht auf SETUP
„voll oder Schalter auf OFF“.

## 10. SD-Karte

| Pfad | Inhalt |
|---|---|
| `/notizen`, `/notizen/offen` | Notizen; `offen` = noch nicht übertragen |
| `/listen` | lokale Todo-Listen |
| `/podcasts` | Abos, Folgen und gemerkte Stellen |
| `/kalender.json`, `/icloud.json` | letzter Stand von Kalender und iCloud-Listen |
| `/absturz.txt` | nur nach einem Absturz: wobei, freier Speicher, Laufzeit; keine Inhalte |
| `/aufnahmen`, `/antworten` | Sprachfragen und Antworten, nur nicht private |
| `/logo.png`, `/startton.wav`, `/mnemo-setup.txt` | deine Dateien |

Eine Stunde Podcast braucht bei 128 kbit/s etwa 58 MB. Aufgeräumt wird nichts von selbst.

## 11. Sicherheit und Datenschutz

- **Die Karte ist nicht verschlüsselt.** Notizen, Listen und Kalender kann jeder lesen, der sie herausnimmt. Das Passwort
  schützt nur das Gerät.
- **Das Passwort** sperrt beim Start und mit Fn + L. Ein dunkles, aber laufendes Terminal kann sonst jeder öffnen. Wer das nicht will,
  schaltet auf SETUP „Sperren, wenn es dunkel wird“ ein.
- **Vergessen:** per USB `terminal-zuruecksetzen ja`. Das löscht auch Schlüssel und WLANs.
- **Das Terminal schlägt nur vor.** Einkauf, Notizen und iCloud-Listen ändert erst dein Ja in der iPhone-App.
- **Verloren?** Sperre den Schlüssel auf dem Server. Er lässt sich mit Werkzeug aus dem Gerät auslesen.
- **Podcasts** kommen direkt vom Anbieter. Er und seine Zählstellen sehen deine IP-Adresse, Apple sieht den Suchbegriff.
- **`http://`** überträgt alles unverschlüsselt, auch Schlüssel. Nutze es nur im eigenen Heimnetz.

## 12. Fehlersuche

| Anzeige oder Problem | Lösung |
|---|---|
| Kein WLAN | nur 2,4 GHz; Name und Passwort auf SETUP prüfen |
| „Der Server kennt den Kalender noch nicht“ | den Mnemosyneum-Server aktualisieren |
| „Der Server liefert keinen Kalender“ | unterwegs: auch der Relais-Dienst auf dem Server muss neu sein |
| „Gespeichert, der Server nimmt noch keine Notizen“ | die Notiz liegt auf der Karte und geht nach dem Aktualisieren raus |
| iCloud-Listen fehlen | in der iPhone-App unter Erinnerungen Listen auswählen |
| „Diesen Podcast gibt es nicht als MP3“ | das Format kann das Terminal nicht abspielen |
| „Karte antwortet nicht“ | das Laden geht nach einer Minute von selbst weiter; kommt es oft, eine andere SD-Karte nehmen |
| Gerät startet von selbst neu | auf SETUP ganz unten und in `/absturz.txt` auf der Karte steht, wobei; das bitte mitschicken |
| „Zu wenig Speicher“ | Neustart mit **Fn + R** |
| Wecker klingelt nicht | Schalter auf ON? Zeigt das Terminal die Uhrzeit? Steht der Wecker auf „an“? |
| Uhr geht falsch | kurz ins WLAN; außerhalb Mitteleuropas `terminal-zeitzone` setzen |
| Tasten reagieren im Dunkeln nicht | `terminal-schlaf aus`, dann bitte melden |
| Anheben weckt nicht | muss vorher still gelegen haben; SETUP, „Anheben macht hell“ |
| Knacken im Lautsprecher | **Fn + T**, danach die Zahl drücken, bei der es still war |
| Akku trotz Kabel leer | Schalter auf ON, Kabel neu einstecken |

## 13. Selbst bauen

```
git clone https://github.com/Mark3rr/mnemosyneum.git
cd mnemosyneum/apps/mnemo-terminal
pio run
```

Das Ergebnis ist `.pio/build/cardputer/firmware.bin`, `pio run -t upload` spielt es direkt auf. Es muss nichts eingetragen werden.
Wege zum Server, Relais und Protokoll stehen in der [Technik](technik.de.md).
