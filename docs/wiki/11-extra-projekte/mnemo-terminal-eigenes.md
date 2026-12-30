# Mnemo-Terminal selbst bauen und anpassen: eigener Server, eigene Dienste, Name, Logo und Ton

🇬🇧 [English](../../en/wiki/11-extra-projekte/mnemo-terminal-eigenes.md) · 🇩🇪 **Deutsch**

So machst du aus einem M5Stack Cardputer ADV dein eigenes Terminal: mit deinem Mnemosyneum-Server oder ganz ohne ihn,
nur mit einer KI, einer Spracherkennung und einer Stimme deiner Wahl. Ab Firmware 1.0.63 musst du dafür keinen Code
ändern.

---

## Ziel

Dein Terminal ist im WLAN, beantwortet Fragen über die Dienste, die du ausgesucht hast, und zeigt deinen Namen, dein
Logo und deinen Startton.

---

## Voraussetzungen

- Ein **M5Stack Cardputer ADV** und eine **microSD-Karte** (FAT32).
- Ein Computer mit **Python** und [PlatformIO](https://platformio.org/install/cli), nur wenn du die Firmware selbst bauen willst.
- Ein **WLAN mit 2,4 GHz**. 5 GHz kann das Gerät nicht.
- Eine der beiden Möglichkeiten:

| | A: Mnemosyneum-Server | B: Getrennte Dienste |
|---|---|---|
| Du brauchst | deinen Server und einen Schlüssel für das Terminal | eine KI mit OpenAI-Schnittstelle |
| Fragen tippen | ja | ja |
| Fragen sprechen | ja | ja, mit einer Spracherkennung |
| Antwort vorlesen | ja | ja, mit einer Stimme |
| Wecker, Timer, lokale Listen, Notizen auf der Karte, Podcasts | ja | ja, auch ganz ohne Dienste |
| Kalender | ja | ja, direkt aus Home Assistant |
| Server-Status, Einkaufsliste, Meldungen, iCloud-Listen | ja | nein |
| Unterwegs | über das Relais | ja, wenn die Dienste im Internet erreichbar sind |

---

## Schritt-für-Schritt-Anleitung

### 1. Firmware laden oder bauen

**Fertig laden (ab 1.1.0):** Im [Ordner firmware](https://github.com/Mark3rr/mnemosyneum/tree/main/apps/mnemo-terminal/firmware) liegt eine Datei für den M5Launcher und eine mit `-usb` im Namen
zum Aufspielen per USB. Es stecken keine Adressen, Schlüssel oder Namen darin.

**Oder selbst bauen:**

```
git clone https://github.com/Mark3rr/mnemosyneum.git
cd mnemosyneum/apps/mnemo-terminal
pio run
```

Die fertige Datei ist `.pio/build/cardputer/firmware.bin`. Deine Adressen und Schlüssel sind nicht darin.

### 2. Firmware aufspielen

**Mit dem M5Launcher** (die SD-Karte kann mehrere Programme enthalten): `firmware.bin` auf die Karte kopieren und im
Launcher auswählen.

**Direkt per USB mit der fertigen Datei** (ersetzt alles auf dem Gerät, auch den Launcher):
`esptool --chip esp32s3 write-flash 0x0 mnemo-terminal-1.2.1-usb.bin`

**Direkt per USB beim Selbstbauen** (ersetzt das Programm auf dem Gerät): das Terminal anschließen und `pio run -t upload` ausführen.

### 3. Einrichtungsdatei schreiben

1. Die Vorlage `sd-card/mnemo-setup.example.txt` in einem einfachen Texteditor öffnen.
2. Vor den Zeilen, die du brauchst, das `#` entfernen und deine Werte eintragen.
3. Als **`mnemo-setup.txt`** im obersten Ordner der SD-Karte speichern.

Beim nächsten Start übernimmt das Terminal die Werte, überschreibt die Datei und löscht sie, denn sie kann Schlüssel
enthalten. Lege dir vorher eine Kopie an einem sicheren Ort ab, wenn du sie noch einmal brauchst.

### 4a. Mit Mnemosyneum-Server

```
terminal-wlan MeinNetz|mein-wlan-passwort
terminal-server https://mein-server.local:1443
terminal-zertifikat ca.pem
terminal-schluessel DER-SCHLÜSSEL-VOM-SERVER
```

- `ca.pem` ist das Stammzertifikat deines Servers. Lege die Datei mit auf die Karte. Das Terminal merkt sich den
  Inhalt, danach kannst du sie löschen.
- Die Adresse muss genauso heißen wie im Zertifikat des Servers. Eine IP-Adresse geht deshalb meist nicht.
- Für unterwegs kommen drei Zeilen dazu, siehe [Mnemo-Terminal](mnemo-terminal.md).

### 4b. Mit getrennten Diensten

Jeder Dienst hat eine eigene Adresse, einen eigenen Schlüssel und ein eigenes Modell. Du kannst sie frei mischen, zum
Beispiel die KI aus dem Internet und die Spracherkennung zu Hause.

```
terminal-wlan MeinNetz|mein-wlan-passwort
terminal-ki https://api.example.com/v1
terminal-ki-schluessel MEIN-SCHLÜSSEL
terminal-ki-modell MODELLNAME
terminal-erkennung http://192.168.1.10:8000/v1
terminal-erkennung-modell whisper-1
terminal-sprache de
terminal-stimme http://192.168.1.10:8001/v1
terminal-stimme-modell tts-1
terminal-stimme-name alloy
```

| Dienst | Aufgerufene Funktion | Was er können muss |
|---|---|---|
| KI | `<Adresse>/chat/completions` | OpenAI-Schnittstelle für Chats |
| Erkennung | `<Adresse>/audio/transcriptions` | eine WAV-Datei annehmen, `{"text": "..."}` antworten |
| Stimme | `<Adresse>/audio/speech` | mit `response_format: wav` antworten, 16 Bit |

- **Nur die KI ist nötig.** Ohne Erkennung tippst du deine Fragen, ohne Stimme liest du die Antworten.
- **Die Adresse endet vor der Funktion**, meist mit `/v1`.
- **KI zu Hause:** Ollama bietet die Schnittstelle unter `http://<IP des Rechners>:11434/v1` an. Es muss dafür auch
  im Heimnetz erreichbar sein und nicht nur auf dem eigenen Rechner.
- **Modellnamen und Stimmen** stehen in der Anleitung des jeweiligen Dienstes.
- **Eigene Anweisung für die KI:** `terminal-ki-anweisung Antworte immer in einem Satz.`

### 5. Name, Logo und Ton

| Was | Wie | Zurück zum Original |
|---|---|---|
| Name | `terminal-name Jarvis`, höchstens 24 Zeichen | `terminal-name -` |
| Logo | `/logo.png` auf der Karte, höchstens 40 KB | Datei löschen |
| Startton | `/startton.wav` auf der Karte, höchstens 10 Sekunden | Datei aus `sd-card/` wieder aufspielen |

- **Logo:** Es wird auf 120 x 100 Punkte und 256 Farben verkleinert. Einfache Formen mit kräftigen Farben auf
  durchsichtigem oder schwarzem Grund sehen am besten aus. Hinter dem Text erscheint es dunkler.
- **Ton:** WAV mit 16 Bit und 8 bis 48 kHz. So wandelst du eine andere Datei um:
  `ffmpeg -i ton.mp3 -ac 1 -ar 16000 -c:a pcm_s16le startton.wav`
- **Ohne Ton:** die Datei löschen oder die Lautstärke mit **Fn + -** auf 0 stellen.
- Mit eigenem Namen steht auf der Seite TASTEN „basiert auf Mnemosyneum“.

### 6. Später etwas ändern

Schreibe eine neue `mnemo-setup.txt` nur mit den Zeilen, die sich ändern. Oder nimm USB: eine serielle Konsole mit
115200 Baud öffnen, zum Beispiel `pio device monitor`, und dieselben Zeilen senden. `terminal-info` zeigt dort alle
Einstellungen, ohne Schlüssel und Passwörter. `-` als Wert entfernt einen Eintrag, zum Beispiel `terminal-ki -`.

Ab Firmware 1.0.64 löscht eine neue Adresse den Schlüssel der alten, damit er nie an einen anderen Server geht. Trage
ihn danach neu ein.

---

## Erfolgskontrolle

- **SETUP** zeigt bei WLAN den Netznamen und bei „Dienste“ das Wort „eigene“ oder bei „Schlüssel“ das Wort „gesetzt“.
- **STATUS** zeigt mit getrennten Diensten einen hellen Punkt vor KI, Erkennung und Stimme, wenn sie eingestellt sind.
  Ob sie antworten, siehst du erst bei einer Frage.
- Auf **FRAGEN** „Hallo“ tippen und Enter drücken: Die Antwort erscheint.
- **Esc** halten, sprechen, loslassen: Erst steht deine Frage da, dann die Antwort, dann hörst du sie.

---

## Typische Fehler

| Anzeige | Bedeutung | Lösung |
|---|---|---|
| `KI: nicht erreichbar` | falsche Adresse, Dienst aus oder Zertifikat unbekannt | Adresse am Computer im selben WLAN prüfen; bei eigenem Zertifikat `terminal-zertifikat` setzen |
| `KI: Schlüssel fehlt oder ist falsch` | der Dienst hat abgelehnt | Schlüssel neu eintragen |
| `KI: Adresse oder Modell gibt es dort nicht` | oft fehlt `/v1`, oder der Modellname stimmt nicht | beides mit der Anleitung des Dienstes vergleichen |
| `Keine Spracherkennung eingestellt` | `terminal-erkennung` fehlt | eintragen oder Fragen tippen |
| `Nichts verstanden` | die Erkennung hat keinen Text geliefert | näher sprechen, `terminal-sprache` prüfen |
| `Stimme: Fehler ...` | die Stimme hat nicht geantwortet | der Text bleibt lesbar; Adresse, Modell und Stimmenname prüfen |
| `Ton: Format` | die Stimme liefert kein passendes WAV | einen Dienst nehmen, der WAV mit 16 Bit kann |
| `logo.png nicht lesbar` oder `höchstens 40 KB` | Datei beschädigt oder zu groß | als kleines PNG neu speichern |
| Die Einrichtungsdatei liegt noch auf der Karte | falscher Name oder Ordner, oder das Terminal ist gesperrt | `mnemo-setup.txt` in den obersten Ordner; bei Passwort zuerst entsperren |

**Datenschutz:** Mit getrennten Diensten gehen Frage, Aufnahme und Antwort an genau die Anbieter, die du einträgst.
`http://` überträgt alles unverschlüsselt, auch den Schlüssel. Nutze es nur im eigenen Heimnetz. Die Schlüssel liegen
im Speicher des Geräts und lassen sich dort mit Werkzeug auslesen. Nimm für das Terminal darum eigene Schlüssel, die
du einzeln sperren kannst.

**Stand (Dezember 2026):** Getrennte Dienste, eigener Name und eigenes Logo sind im Simulator geprüft, noch nicht mit
echten Diensten und nicht am Gerät. Der Startton von der Karte ist am Gerät bestätigt.

---

## Rückgängig machen

- **Einzelnes entfernen:** die Zeile mit `-` als Wert, zum Beispiel `terminal-name -`.
- **Alles löschen:** per USB `terminal-zuruecksetzen ja`. Das entfernt Schlüssel, Dienste, Passwort, Name und WLANs.
- **Logo und Ton:** die Dateien von der SD-Karte löschen.

---

## Weiterführende Artikel

- [Handbuch zum Mnemo-Terminal](https://github.com/Mark3rr/mnemosyneum/blob/main/apps/mnemo-terminal/docs/handbuch.de.md): alle Seiten, Tasten und Einstellungen
- [Mnemo-Terminal](mnemo-terminal.md): Wege von unterwegs, Relais und Technik
- [Mnemo-Terminal bedienen](mnemo-terminal-bedienung.md): alle Tasten am Cardputer ADV
