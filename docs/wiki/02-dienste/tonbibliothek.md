# Tonbibliothek: Töne und Wörter sammeln

Schneide Geräusche, Zitate und einzelne Wörter aus Videos, Podcasts, Radiosendern und eigenen Dateien. Jeder Ton bekommt
Namen, Merkmale, Beschreibung und Quelle. Abspielen geht auf der Seite, auf einem Lautsprecher und per Sprache.

---

## Voraussetzungen

- Kachel **Tonbibliothek** im Dashboard und ein Verwalterschlüssel
- Für „Spiel …“ auf Lautsprechern: [Music Assistant](music-assistant.md)
- Für schnelle Texterkennung und Stimmen: der Baustein **tonbibliothek** (Modelle, bis 1,6 GB). Ohne ihn läuft die
  Erkennung langsamer auf dem Prozessor

---

## Schritt-für-Schritt-Anleitung

### Einen Ton schneiden

1. Einen Link in das Feld oben einfügen und **Los** tippen: YouTube und viele andere Seiten, ein Podcast (dann eine Folge
   wählen), ein Radiosender (dann die Dauer wählen) oder eine Tondatei. **Datei wählen** öffnet eine eigene.
2. Die Stelle wählen: die Griffe an der Tonkurve ziehen, oder beim Hören **Anfang hier** und **Ende hier** tippen. Bei
   Sprache steht darunter der Text. Ein Tipp auf einen Satz wählt ihn aus, danach auch einzelne Wörter.
3. Namen und Merkmale eingeben, **Speichern**. **Vorschlagen** füllt beides aus.

### Ein Wort aus vielen Podcasts sammeln

1. Statt eines Links ein Wort eingeben, zum Beispiel „Spion“.
2. Passende Folgen auswählen und **Sammeln** tippen. Jede Folge dauert etwa eine Minute.
3. Die Fundstellen landen in der Bibliothek, mit Satz, Podcast und, wenn erkennbar, dem Namen der sprechenden Person.
   Ohne **Direkt speichern** hörst du sie erst an und behältst, was dir gefällt.

### Per Sprache

| Du sagst | Es passiert |
|---|---|
| „Spiel den Ruf eines Raben“ | sucht den passenden Ton und spielt ihn auf dem gefragten Gerät |
| „Schneide Kaffee, gesprochen von Felix Lobrecht, aus der aktuellen Folge Gemischtes Hack“ | hört die Folge durch und speichert die beste Stelle |
| „Schneide den Satz mit Inflation aus den letzten fünf Folgen Lage der Nation“ | ganze Sätze aus mehreren Folgen |
| „Sammle das Wort Spion aus mehreren Podcasts“ | sammelt von verschiedenen Stimmen |

Wenn es fertig ist, kommt eine Mitteilung. Musik läuft nach einem Ton von selbst weiter.

---

## Wie gut klappt das?

Geprüft am 28.12.2026: „Spion“ aus sechs Podcasts, 24 Fundstellen von rund 15 Stimmen, alle 24 sauber geschnitten.

**Namen sind Vermutungen.** Das System vergleicht keine Stimmen mit bekannten Personen. Es nennt einen Namen nur, wenn die
Person in der Folge vorgestellt oder angesprochen wird, sonst steht dort nur die Rolle oder nichts.
Bei übersetzten Gästen kann unter dem Namen die Stimme der Übersetzung zu hören sein.

---

## Datenschutz und Urheberrecht

- Geöffnetes Material wird abgeschottet verarbeitet und **einen Tag nach der letzten Nutzung gelöscht**, Podcast-Folgen beim
  Sammeln sofort. Nachweis: `sudo python3 scripts/ton-check.py`.
- Die Bibliothek liegt auf dem eigenen Server im Ordner **Tonbibliothek**, nicht in der Wissensbasis und nicht in Git.
- Beim Sammeln geht nur das gesuchte Wort oder der Podcastname an die Verzeichnisse von Apple und fyyd.
- Fremde Aufnahmen sind meist geschützt. Die Sammlung ist für den privaten Gebrauch gedacht.

---

## Häufige Fehler

| Anzeichen | Lösung |
|---|---|
| „Dieser Link ist kopiergeschützt“ | Spotify und Apple geben keinen Ton heraus. Oft schlägt die Seite den frei zugänglichen Podcast vor |
| „… habe ich dort nicht gehört“ | Das Wort fällt in der Folge nicht. „aus den letzten fünf Folgen“ sucht weiter |
| „sagt dort nicht …, sondern …“ | Das Wort fällt, aber von jemand anderem. Die Stellen stehen auf der Seite |
| „Spiel …“ spielt Musik statt des Tons | „Ruf“, „Geräusch“ oder „Ton“ dazusagen, oder den Namen des Tons genau nennen |

---

## Rückgängig machen

Einen Ton antippen und **Löschen** wählen. Den ganzen Bestand entfernt das Löschen des Ordners **Tonbibliothek**.

---

## Weiterführende Artikel

- [Music Assistant](music-assistant.md)
- [Mitteilungen](mitteilungen.md)
- Architekturentscheidung: ADR-0225 in `docs/DECISIONS.md`
