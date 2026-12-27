# Mac per Sprache fragen

🇬🇧 [English](../../en/wiki/02-dienste/mac-sprache.md) · 🇩🇪 **Deutsch**

Die Mac-App kann auf ein **Weckwort** hören: du sagst es, stellst deine Frage,
und die Antwort kommt aus der Wissensbasis — angezeigt und in der
Stimme von Voice Assist vorgelesen (die am Server gewählte, dieselbe wie im
Sprachassistenten; ist der Server nicht erreichbar, eine lokale Stimme). Ab App-Version 1.2 liest
der Mac lange Antworten stückweise vor: Der erste Satz kommt gleich, der Rest lädt währenddessen.
Alles läuft **lokal**: Weckwort und Frage werden direkt auf dem Mac erkannt,
nichts außer der Frage geht an deinen eigenen Server. Standardmäßig ist es **aus**.

> **Stand 21.12.2026:** Die App baut mit dieser Funktion; mit echter Stimme
> (Berechtigungsabfragen, Weckwort, Antwort) ist sie **noch nicht getestet**.

## Einschalten

1. In der Menüleiste (das Mnemosyneum-Symbol) **„Sprachaktivierung"** einschalten.
2. Beim ersten Mal fragt macOS nach **Mikrofon** und **Spracherkennung** — beides
   erlauben.
3. Die Statuszeile zeigt „hört auf „Nemo"". Sag das Weckwort, dann deine
   Frage. Nach einer kurzen Pause wird die Frage an die Wissensbasis gestellt.

Die Antwort läuft über denselben Weg wie der Chat im Fenster (Postfach
„Sprachmodell"); beim ersten Mal entsperrst du das Postfach per Touch ID.

## Hinweise

- **Lokal:** Die Erkennung läuft auf dem Gerät (ohne Cloud). Kann der Mac das
  nicht, meldet die App einen Fehler, statt auf fremde Server auszuweichen.
- **Aus heißt aus:** Ohne den Umschalter hört nichts zu; der Zustand bleibt über
  Neustarts erhalten.
- **Nur wenn du da bist:** Das Mikrofon lauscht nur bei **entsperrtem Bildschirm,
  aktiver Anmeldung und wachem Display**. Sperrst du den Mac oder geht der
  Bildschirm aus, pausiert es automatisch (Status „pausiert") und läuft beim
  Entsperren weiter.
- Das Weckwort ist „Nemo" (leicht zu erkennen; Varianten wie „Hey Nemo"
  werden ebenfalls erkannt). Sprich es kurz und deutlich.

Technik und Entscheidung: ADR-0192.
