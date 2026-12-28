# Mnemo-Terminal (M5 Cardputer ADV)

Firmware für den Cardputer ADV: Status, Fragen per Sprache oder Tastatur, Einkaufsliste, Einrichtung.
English version: [README.md](README.md)

## Als eigenes Gerät einrichten, ohne den Code zu ändern

Alles hier kommt per USB oder mit der Datei `/mnemo-setup.txt` auf der SD-Karte ins Gerät. Eine Vorlage mit
Erklärungen ist [sd-card/mnemo-setup.example.txt](sd-card/mnemo-setup.example.txt). Schritt für Schritt:
[Anleitung](../../docs/wiki/11-extra-projekte/mnemo-terminal-eigenes.md).

| Zeile | Bedeutung |
|---|---|
| `terminal-wlan <Name>\|<Passwort>` | ein WLAN anlegen oder ändern (bis zu 8) |
| `terminal-server https://<Name>:<Port>` | dein Mnemosyneum-Server, zusammen mit `terminal-schluessel` |
| `terminal-zertifikat <Datei auf der Karte>` | Stammzertifikat deines Servers oder Heimdienstes (PEM, höchstens 3.900 Byte) |
| `terminal-ki <Adresse>`, `-schluessel`, `-modell` | eine eigene KI mit OpenAI-Schnittstelle (`/chat/completions`) |
| `terminal-ki-anweisung <Text>` | die Anweisung, die die KI bei jeder Frage bekommt |
| `terminal-erkennung <Adresse>`, `-schluessel`, `-modell` | Spracherkennung (`/audio/transcriptions`) |
| `terminal-sprache de` | gesprochene Sprache, hilft der Erkennung |
| `terminal-stimme <Adresse>`, `-schluessel`, `-modell`, `-name` | die Stimme (`/audio/speech`, Antwort als WAV) |
| `terminal-name <Text>` | Name auf dem Display, höchstens 24 Zeichen |
| `terminal-info` | zeigt, was eingestellt ist, ohne Schlüssel (nur USB) |

- Eine neue Adresse löscht den Schlüssel der alten, damit er nie woanders hingeht. Trage den Schlüssel danach ein.
- `-` als Wert entfernt einen Eintrag. Zeilen mit `#` am Anfang sind Notizen.
- Sobald eine KI eingestellt ist, gehen Fragen dorthin und nicht an einen Mnemosyneum-Server. Erkennung und Stimme
  sind freiwillig.
- **Logo:** `/logo.png` auf der Karte, höchstens 40 KB. Es wird auf 120 x 100 Punkte und 256 Farben gebracht;
  Schwarz und Durchsichtiges bleiben schwarz.
- **Ton:** `/startton.wav`, siehe unten.
- **Adressen** enden vor der Funktion, meist mit `/v1`. `http://` geht zu Hause, dann sind Frage, Schlüssel und
  Aufnahme aber unverschlüsselt unterwegs.
- Getrennte Dienste sind nur im Simulator geprüft, noch nicht mit echten.

## Startton

Während das Logo zu sehen ist, spielt das Gerät `/startton.wav` von der SD-Karte (WAV, 16 Bit, 8 bis 48 kHz, oder
IMA ADPCM, höchstens 10 Sekunden). Für einen anderen Ton die Datei ersetzen, für keinen löschen. Er ist so laut wie
eingestellt (Fn + - und =), bei Lautstärke 0 bleibt er stumm, und jede Taste beendet ihn.

Ein fertiger liegt bereit: [sd-card/startton.wav](sd-card/startton.wav) mit Diskettenlaufwerk, Heimcomputer-Chip und
Modem, alles berechnet von `sd-card/startton.py` (Python, ohne Zusatzpakete), keine Aufnahme. Kopiere ihn in den
obersten Ordner der Karte.

## Wege zum Server

1. **Zuhause** (`<server>:1443`) im Heim-WLAN.
2. **Unterwegs, direkt** (`<name>.myfritz.net:13443`) über die Portfreigabe am Router.
3. **Relais** (Webspace), wenn beide Wege nicht erreichbar sind, zum Beispiel im Hotspot des Handys.
   Das Relais braucht keine Portfreigabe. Über den Webspace läuft nur Chiffrat.

Nach dem Verbinden mit dem WLAN prüft das Gerät im Hintergrund, ob der Heimserver erreichbar ist. Wenn nicht, geht alles über
das Relais. Der Weg 2 wird nur ohne eingerichtetes Relais benutzt.
Sprachfragen (bis 60 s Audio) nutzen dasselbe Ausweichen: die Aufnahme geht als eine verschlüsselte Anfrage streamend an das Relais, die Antwort kommt direkt in der Antwort zurück.

## Relais

- Jede Relais-Anfrage ist ein Job: `POST <base>/<name>` mit `{"c": "<blob>"}` liefert `{"id": "..."}`.
  Die Antwort wird etwa alle 1,5 s über `GET <base>/antwort/<id>` abgefragt. Status `offen` heißt warten,
  `fertig` trägt die Antwort in `c`.
- Namen: `frage` (Klartext = Fragetext), `einkaufen` (Klartext `{}` zum Lesen,
  `{"titel": "..."}` für einen Vorschlag), `status` (Klartext `{}`, Antwort = Status-JSON).
- Sprache: `POST <base>/sprache` mit der Aufnahme als Klartext, WAV mit IMA ADPCM, 16 kHz (eine Anfrage, gestreamt, keine Kopie im RAM).
  Die Antwort ist `{"frage", "antwort", "wav"}` (WAV als Base64). Sie läuft über die SD-Karte, die Größe ist also nicht durch den RAM begrenzt.
- Verschlüsselung: AES-256-GCM. `blob = base64(nonce[12] || ciphertext || tag[16])`. Der Schlüssel hat 32 Byte.
- Berechtigung: Header `Authorization: Bearer <token>`.
- Grenze: die verschlüsselte Anfrage ist höchstens 16 KB groß.

## Einrichtung (Schlüssel nie in Git)

Es gibt zwei Wege, je Wert eine Zeile:

- **USB:** Gerät anschließen, serielle Konsole mit 115200 Baud öffnen und die Zeilen senden.
- **SD-Karte:** die Zeilen als `/mnemo-setup.txt` auf die Karte legen. Das Gerät liest die Datei beim
  Start (mit Passwort: nach dem Entsperren), überschreibt sie und löscht sie.

```
terminal-schluessel <schlüssel des Servers>
terminal-relay https://<webspace>/api/terminal
terminal-relay-token <token>
terminal-relay-key <base64 von 32 Byte>
terminal-passwort <mindestens 4 Zeichen>
```

Mit `-` als Wert wird der Eintrag wieder entfernt. Die Werte liegen im NVS (Namespace `mnemo`).
Die Relais-Werte stammen aus der Server-Konfiguration (`config/mnemo/service-webspace.json` auf dem
Server), nicht aus diesem Repository.

## Passwort

Das Passwort ist freiwillig. Ist eins gesetzt, sperrt sich das Gerät beim Start, nach 3 Minuten ohne
Eingabe (Bildschirm dunkel) und mit **Fn + L**. Gesperrt zeigt es nichts an, nimmt nichts auf und fragt
den Server nichts.

- **Setzen, ändern, ausschalten:** Seite SETUP, Zeile „Passwort“, Taste **s**. Erst das bisherige Passwort,
  dann das neue. Ein leeres neues Passwort schaltet die Sperre aus. **Fn + L** ohne Passwort fragt gleich
  nach einem neuen.
- **Falsche Eingaben:** ab dem dritten Versuch wartet das Gerät 10 s, dann immer länger (höchstens 5 min).
  Das gilt auch nach einem Neustart.
- **Vergessen:** per USB `terminal-zuruecksetzen ja`. Das löscht Passwort, Schlüssel und WLANs.

Gespeichert wird nur ein Hash. Die Sperre hält Neugierige ab. Sie schützt nicht vor jemandem, der den
Speicherchip ausliest oder die SD-Karte entnimmt (dort liegen Aufnahmen und Antworten unverschlüsselt,
sofern der Server sie als nicht privat kennzeichnet: `X-Privat: 0` oder `"privat": false`). Alles andere wird nach
dem Vorlesen gelöscht, Reste beim nächsten Start. Gelöscht heißt nicht überschrieben: Mit Spezialprogrammen lässt
sich Gelöschtes teils wiederherstellen. Auf SETUP löscht die Taste **x** nach Rückfrage alles Gespeicherte.
Bei Verlust deshalb die Schlüssel des Geräts auf dem Server sperren.

## Tasten

Die Seite TASTEN zeigt alle Tastenkombinationen. **Tab** blättert zur nächsten Seite, **Fn + Tab** zurück.

- **Lautstärke:** **Fn + -** leiser, **Fn + =** lauter, Stufe 0 bis 10 (0 = Ton aus). Geht auch beim Vorlesen.
- **Helligkeit:** **Fn + ,** dunkler, **Fn + /** heller, Stufe 1 bis 10.

Beides bleibt nach einem Neustart und geht auch gesperrt. Der Alarm eines Timers ist immer voll laut.

## Meldungen

Etwa alle 2 Minuten fragt das Gerät nach offenen Vorschlägen und Warnungen des Servers. Neues meldet es mit
einem leisen Ton und einer Zeile unten, die Zahl oben rechts zeigt alle. **Fn + M** öffnet die Liste.
Darin entfernt eine **Zahl** den Eintrag, **Del** alle. Das gilt nur für dieses Gerät, ein Vorschlag bleibt offen.
Bestätigt wird nur in der iPhone-App. Gesperrt oder dunkel fragt es nicht, Verpasstes kommt danach.

## Hotspot des iPhones

Ein iPhone versteckt seinen Hotspot, kurz nachdem das letzte Gerät weg ist. Am iPhone-Hotspot lässt das Gerät das
WLAN deshalb nach dem Dunkelwerden noch 30 Minuten an und verbindet sich in dieser Zeit selbst neu. Das kostet Akku.
In anderen Netzen geht das WLAN mit dem Bildschirm aus. Danach, oder falls das iPhone den Hotspot trotzdem versteckt
hat, einmal „Persönlicher Hotspot“ in den iPhone-Einstellungen öffnen.

## Timer und Wecker

Schickt der Server mit den Meldungen Timer („Timer 8 Minuten“, „Weck mich um 7“), zählt das Gerät selbst mit und
klingelt laut, auch dunkel, gesperrt und ohne Netz. Eine beliebige Taste beendet den Alarm, sonst hört er nach
2 Minuten auf. In der letzten Stunde steht die Restzeit oben statt der Uhr, Fn + M zeigt alle Timer. Einen Timer,
der woanders gestellt wurde, kennt es erst nach der nächsten Abfrage, also nicht, solange es dunkel oder gesperrt
ist. Nach einem Neustart holt es die Timer neu. Ausgeschaltet klingelt es nicht. Während es auf eine Antwort
wartet, klingelt es erst danach.

## Status

**Fn + .** zeigt auf STATUS weitere Werte: Grafikkarten, KI-Modelle, Festplatten, Netz und mehr.

## Vorlesen

Antworten auf Sprachfragen werden vorgelesen, der Text steht dabei schon auf dem Bildschirm.

- **Getippt:** Beginnt die Frage mit „Lies“, „Sag“ oder „Sprich“ oder enthält sie „vorlesen“, wird die Antwort
  ebenfalls vorgelesen. Das braucht die SD-Karte und einen Server, der getippte Vorlese-Bitten kennt.
- **Früher Beginn (zu Hause):** Der Text erscheint, sobald er fertig ist, und die Stimme beginnt mit dem ersten
  Satz, während der Server den Rest noch spricht. Das braucht einen Server, der `fluss=1` kennt. Sonst und über
  das Relais kommt der Ton wie bisher in einem Stück.
- **Stoppen:** eine beliebige Taste drücken. Der Text bleibt stehen.
- **Mitlesen:** Fn + . blättert weiter, Fn + ; zurück. Die Stimme liest dabei weiter.

## Knacken im Lautsprecher

Der Verstärker im Gerät ist immer an. Schaltet der Tonchip zwischen Mikrofon und Lautsprecher um, kann das
als Knacken zu hören sein. Welche Schaltweise still ist, hört man nur am Gerät:

1. **Fn + T** drücken. Es folgen vier Schaltarten, Art 1 mit einem Ton, Art 2 mit zwei und so weiter. Nach
   jeder Art kommt eine halbe Sekunde Stille, dann wird geschaltet.
2. Die Zahl drücken, bei der es nicht knackt. Das Gerät merkt sie sich. Enter ändert nichts.

Voreingestellt ist Art 1. Art 4 schaltet wie bis Version 1.0.45.

## Bauen

Es muss nichts eingetragen werden: Adressen, Schlüssel und Namen kommen erst auf dem Gerät dazu, siehe oben. Wer
Adresse und Stammzertifikat seines Servers lieber fest einbaut, kopiert `src/site.example.h` nach `src/site.h` und
füllt sie aus.

```
~/.platformio/penv/bin/pio run
```

Der SD-Ordner `sd-inhalt/` enthält fertige Firmware-Abbilder für den Launcher.
