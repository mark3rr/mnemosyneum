# Spiele und Mnemo-Boy

Deine Spielesammlung auf dem eigenen Server, geordnet nach Konsolen. Dazu über 1.000 freie Spiele zum Stöbern, und der
**Mnemo-Boy**: ein Handheld mit Recalbox, der seine Spiele per WLAN bekommt und auf Wunsch wie Mnemosyneum aussieht.

---

## Stand (29.12.2026)

**Geprüft:** Sammlung, freie Spiele und Suche im Browser, auch am Handy. Am echten Handheld (Retroflag GPi Case, Pi Zero W,
Recalbox 9.2.3): Spiele übertragen, Design aufspielen, das Menü und die Erkennung der Tasten.

**Noch nicht am Gerät geprüft:** Spielstände sichern, das alte Design zurückholen, das Spielen der freien Spiele und wie laut
die Musik ist.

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
- **Eigene Spiele:** **Spiele hinzufügen**, oder Dateien in das Fenster ziehen. Die Konsole erkennt Mnemosyneum an der Endung,
  bei ZIP-Dateien am Inhalt.

Eine Suche nach Kaufspielen gibt es bewusst nicht. Kopien davon aus dem Netz sind nicht erlaubt, auch wenn man das Modul
besitzt. Füge nur Spiele hinzu, die du selbst sichern darfst oder die frei sind.

### Auf den Mnemo-Boy

1. Handheld einschalten und mit dem WLAN verbinden.
2. Reiter **Mnemo-Boy** öffnen. Er zeigt, was auf dem Gerät liegt.
3. **Fehlende Spiele übertragen** antippen, oder in der Bibliothek ein einzelnes Spiel öffnen und **Auf den Mnemo-Boy** wählen.
4. Am Gerät **START** drücken und die Spieleliste aktualisieren.

**Holen** bringt ein Spiel vom Gerät in die Bibliothek, **Spielstände sichern** legt alle Spielstände auf dem Server ab, je Tag
in einen Ordner.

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
| Super Nintendo oder Game Boy Advance ruckelt | der Pi Zero W ist dafür teils zu langsam |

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
