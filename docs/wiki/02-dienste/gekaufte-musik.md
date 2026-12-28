# Gekaufte Musik auf den Server holen

Früher bei Apple gekaufte Lieder kannst du noch einmal laden. Dein Mac holt sie stückweise, der Server sortiert sie in
deine Sammlung ein. iTunes brauchst du nicht. Einen Teil der ältesten Käufe (vor 2009) gibt Apple allerdings nur mit
Kopierschutz heraus (Endung `.m4p`), die kann der Server nicht abspielen.

---

## Stand (2026-12-28)

**Geprüft:** der ganze Weg mit der Mac-App 1.3. Erstes Paket: 1.447 Käufe gelesen, 1.051 waren schon in der Sammlung, von
20 geladenen kamen 3 ohne und 17 mit Kopierschutz.

---

## Voraussetzungen

- Ein Mac mit der Mnemosyneum-App (siehe Seite **Mac-Agent** im Dashboard)
- In der App **Musik** auf dem Mac mit dem Apple Account angemeldet, mit dem du gekauft hast
- Navidrome auf dem Server

---

## Schritt-für-Schritt-Anleitung

1. Im Dashboard die Kachel **Projektwerkstatt** öffnen.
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

In der **Projektwerkstatt** zeigt ein Balken, wie viele Lieder geladen, schon vorhanden und noch offen sind.

---

## Häufige Fehler

| Anzeichen | Lösung |
|---|---|
| „Wartet auf eine neue Version der Mac-App“ | Mac-App aktualisieren |
| „bei Apple nicht mehr erhältlich“ | Apple bietet das Lied nicht mehr an |
| „gibt Apple nur mit Kopierschutz heraus“ | Das Lied spielt nur in Apples Programmen. Über Spotify hören, siehe [Music Assistant](music-assistant.md) |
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
