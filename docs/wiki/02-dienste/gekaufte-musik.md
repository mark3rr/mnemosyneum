# Gekaufte Musik auf den Server holen

Früher bei Apple gekaufte Lieder sind oft kopiergeschützt (Endung `.m4p`) und spielen nur in Apples Programmen. Apple
gibt dieselben Lieder heute ohne Kopierschutz noch einmal heraus. Dein Mac lädt sie stückweise, der Server sortiert sie in
deine Sammlung ein. iTunes brauchst du nicht.

---

## Stand (2026-12-28)

**Geprüft:** die Serverseite mit Testdateien: Dubletten, Prüfung, Einsortieren, Fortschritt.

**Noch nicht geprüft:** das Laden am Mac. Es braucht eine neue Version der Mac-App.

---

## Voraussetzungen

- Ein Mac mit der Mnemosyneum-App (siehe Seite **Mac-Agent** im Dashboard)
- In der App **Musik** auf dem Mac mit dem Apple Account angemeldet, mit dem du gekauft hast
- Navidrome auf dem Server

---

## Schritt-für-Schritt-Anleitung

1. Im Dashboard die Kachel **Mac-Agent** öffnen.
2. Bei **Gekaufte Musik** auf **Eingeschaltet** tippen.
3. Beim ersten Mal fragt der Mac, ob Mnemosyneum die App **Musik** steuern darf. **Erlauben** wählen.

Danach läuft alles von selbst: immer 20 Lieder, fünf Minuten Pause, die nächsten 20. Ist der Mac zugeklappt, geht es beim
nächsten Aufwachen weiter. Am Ende bekommst du eine Mitteilung.

---

## Was der Server macht

- **Dubletten:** Was mit gleichem Titel, Künstler und gleicher Länge schon da ist, wird übersprungen. Ein Remix zählt als
  eigenes Lied.
- **Prüfung:** Jede Datei wird einmal komplett abgespielt. Kaputtes und Kopiergeschütztes kommt nicht in die Sammlung.
- **Ablage:** im Musikordner unter `Mnemosyneum-Import/<Künstler>/<Album>/`. Navidrome liest neue Lieder stündlich ein.
- **Gelöscht wird nichts**, weder auf dem Mac noch auf dem Server.

Lieder aus einem **Apple-Music-Abo** gehören dir nicht und lassen sich nicht übernehmen. Viele davon gibt es bei Spotify,
siehe [Music Assistant](music-assistant.md).

---

## Erfolgskontrolle

Auf der Seite **Mac-Agent** zeigt ein Balken, wie viele Lieder geladen, schon vorhanden und noch offen sind.

---

## Häufige Fehler

| Anzeichen | Lösung |
|---|---|
| „Wartet auf eine neue Version der Mac-App“ | Mac-App aktualisieren |
| „bei Apple nicht mehr erhältlich“ | Apple bietet das Lied nicht mehr an |
| „noch mit Kopierschutz“ | Auf dem Mac liegt noch die alte Datei. In der App Musik entfernen und neu laden, dann **Diese noch einmal versuchen** |
| Es geht nicht weiter | Mac aufklappen; in den Systemeinstellungen unter **Datenschutz & Sicherheit → Automation** muss **Musik** erlaubt sein |

---

## Rückgängig machen

**Eingeschaltet** ausschalten. Bereits geladene Lieder bleiben. Wer sie nicht möchte, löscht den Ordner
`Mnemosyneum-Import`.

---

## Weiterführende Artikel

- [Navidrome](navidrome.md)
- [Music Assistant](music-assistant.md)
- Architekturentscheidung: ADR-0224 in `docs/DECISIONS.md`
