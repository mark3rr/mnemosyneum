# Spiele und Mnemo-Boy

Deine Spielesammlung auf dem eigenen Server, geordnet nach Konsolen. Dazu über 1.000 freie Spiele zum Stöbern, und der
**Mnemo-Boy**: ein Handheld mit Recalbox, der seine Spiele per WLAN bekommt und auf Wunsch wie Mnemosyneum aussieht.

---

## Stand (29.12.2026)

**Geprüft:** Sammlung, freie Spiele und Suche im Browser, auch am Handy. Am echten Handheld (Retroflag GPi Case, Pi Zero W,
Recalbox 9.2.3): Spiele übertragen, Design aufspielen, das Menü und die Erkennung der Tasten.

**DOS-Klassiker:** Cosmo’s Cosmic Adventure und Holiday Lemmings 1994 starten auf dem Gerät. Cosmo erreicht etwa 80 Prozent
des vollen Tempos.

**Noch nicht am Gerät geprüft:** die Tastenbelegung der DOS-Spiele, Spielstände sichern und das alte Design zurückholen.

---

## Voraussetzungen

- Kachel **Spiele** im Dashboard und ein Verwalterschlüssel
- Für den Handheld: Recalbox ab 9.2 im selben WLAN, dazu der Baustein **spiele** im Installer

---

## Schritt-für-Schritt-Anleitung

### Spiele sammeln

- **Freie Spiele:** Reiter **Freie Spiele**, suchen oder links eine Konsole wählen, Spiel antippen, **In die Bibliothek**. Die
  Spiele stammen aus dem [Homebrew Hub](https://hh.gbdev.io) und werden von ihren Entwicklern kostenlos veröffentlicht. Es
  gibt sie für Game Boy, Game Boy Color, Game Boy Advance und NES.
- **DOS-Klassiker:** im selben Reiter, über 370 Spiele von [RGB Classic Games](https://www.classicdosgames.com), die
  weitergegeben werden dürfen. „Shareware“ heißt: Der erste Teil ist frei. „Freeware“ ist das ganze Spiel. Von Lemmings gibt es
  so zum Beispiel die Demo und die Weihnachtsausgaben.
- **Wünsche:** Schreib einfach, was du willst, auch ungenau: „cosmos cosmic adventure“ oder „sowas wie Super Mario“. Das lokale
  Sprachmodell sucht aus der Liste Passendes heraus. Es läuft auf deinem Server. Was du eintippst, geht außerdem als Suchbegriff an den
  Homebrew Hub, außer du wählst links **DOS-Klassiker**.
- **Eigene Spiele:** **Spiele hinzufügen**, oder Dateien in das Fenster ziehen. Die Konsole erkennt Mnemosyneum an der Endung,
  bei ZIP-Dateien am Inhalt.

Eine Suche nach Kaufspielen gibt es bewusst nicht. Kopien davon aus dem Netz sind nicht erlaubt, auch wenn man das Modul
besitzt. Füge nur Spiele hinzu, die du selbst sichern darfst oder die frei sind.

### Auf den Mnemo-Boy

Am schnellsten: bei einem freien Spiel **Laden und aufspielen** antippen. Ist der Handheld aus, wartet das Spiel und kommt von
selbst, sobald er an ist. Danach das Gerät einmal aus- und einschalten, dann steht es mit Bild und Beschreibung in der Liste.

Für die ganze Bibliothek:

1. Handheld einschalten und mit dem WLAN verbinden.
2. Reiter **Mnemo-Boy** öffnen. Er zeigt, was auf dem Gerät liegt.
3. **Fehlende Spiele übertragen** antippen, oder in der Bibliothek ein einzelnes Spiel öffnen und **Auf den Mnemo-Boy** wählen.
4. Am Gerät **START** drücken und die Spieleliste aktualisieren.

**Holen** bringt ein Spiel vom Gerät in die Bibliothek, **Spielstände sichern** legt alle Spielstände auf dem Server ab, je Tag
in einen Ordner.

### Tasten für DOS-Spiele

DOS-Spiele kennen eine Tastatur, der Handheld hat Knöpfe. Das lokale Modell liest die Anleitung des Spiels und schlägt eine
Belegung vor. Steht darin nichts, gilt die übliche: A = Strg, B = Alt, X = Leertaste, Y und START = Enter, SELECT = Esc, L = Y,
R = N. Lemmings wird mit dem Steuerkreuz als Maus gespielt; START wählt am Anfang die Grafik.

Ändern: Spiel in der Bibliothek öffnen, **Tasten**, auswählen, **Tasten speichern**, dann **Auf den Mnemo-Boy**.

### Das Mnemo-Design

Im selben Reiter spielt **Mnemo-Design aufspielen** drei Dinge auf: ein Menü in Pixelgrafik mit Glitch und Bildröhre, einen
Startfilm mit dem Startton von Mnemo-Terminal und Mnemo-Voice, und zwei ruhige Synthie-Stücke als Hintergrundmusik. Das dauert
etwa zwei Minuten, danach das Gerät einmal aus- und einschalten.

Bilder und Musik sind berechnet und dürfen weitergegeben werden. Die Quellen liegen in `apps/mnemo-boy`.

---

## Erfolgskontrolle

Der Reiter **Mnemo-Boy** zeigt nach dem Übertragen deine Spiele und den freien Platz.

---

## Häufige Fehler

| Anzeichen | Lösung |
|---|---|
| „Der Mnemo-Boy ist nicht da“ | einschalten, WLAN prüfen; mit **Adresse ändern** die IP-Adresse eintragen (Recalbox zeigt sie unter START → Netzwerk) |
| Übertragen, aber nicht in der Liste | am Gerät START → Spieleliste aktualisieren, oder neu starten |
| „… kann der Mnemo-Boy nichts anfangen“ | die Dateiendung gehört zu keiner Konsole der Liste |
| GPi Case: Bild ist da, aber keine Taste und kein Ton | Steckt ein Ladekabel im Micro-USB-Anschluss des Pi? Abziehen. Daran hängen auch die Tasten, viele Ladegeräte blockieren sie. Strom nur über Batterien oder die runde Buchse am Gehäuse |
| Super Nintendo, Game Boy Advance oder ein DOS-Spiel ruckelt | der Pi Zero W ist dafür teils zu langsam, besonders bei DOS-Spielen ab 1994 |
| In einem DOS-Spiel macht ein Knopf das Falsche | Tasten ändern, siehe oben |

**Sicherheit:** Recalbox gibt seinen Ordner im Heimnetz ohne Passwort frei. Wer im selben WLAN ist, kann ihn lesen und ändern.

---

## Rückgängig machen

- **Altes Design** im Reiter **Mnemo-Boy** wählt wieder, was vorher eingestellt war. Die Dateien bleiben auf dem Gerät. Die
  Einstellungen von vorher liegen zusätzlich als Kopie auf dem Server (`Spiele/.spielstaende/recalbox.conf`).
- **Löschen** in der Bibliothek entfernt nur die Datei auf dem Server, **Entfernen** nur die auf dem Gerät.

---

## Weiterführende Artikel

- [Tonbibliothek](tonbibliothek.md)
- [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md)
