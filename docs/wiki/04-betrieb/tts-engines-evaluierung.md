# TTS-Engines im Vergleich: Piper vs. Chatterbox Multilingual (Evaluierung)

Ein Testbericht, kein Produktivwechsel: Piper bleibt die einzige
tatsächlich genutzte Sprachausgabe. Dieser Artikel dokumentiert einen
isolierten Test von Chatterbox Multilingual als möglicher Alternative.

---

## Ziel

Nach diesem Artikel weißt du, was Chatterbox Multilingual ist, warum
es getestet wurde, wo die Testergebnisse liegen, und warum es
(Stand jetzt) **nicht** anstelle von Piper eingesetzt wird.

---

## Was wurde getestet, und warum?

[Piper](../02-dienste/open-webui.md) ist die einzige Sprachausgabe, die
Mnemosyneum tatsächlich benutzt (siehe
[Die Sprachausgabe-Stimme wechseln](tts-stimme-wechseln.md)). Um
einzuschätzen, ob eine andere, moderne Text-zu-Sprache-Engine mit
Sprachklonierung und mehr Sprachen einen Wechsel wert wäre, wurde
Chatterbox Multilingual (Resemble AI, 23 Sprachen, Stimmklonierung)
in einem vollständig getrennten Testaufbau ausprobiert (ADR-0054,
Sprint 018) — mit einem eigenen Server, eigenem Netzwerk, ohne jede
Berührung der Produktivkonfiguration.

## Ergebnis in Kürze

| Kriterium                          | Piper (Produktiv)       | Chatterbox Multilingual (Test) |
|-------------------------------------|--------------------------|----------------------------------|
| Antwortzeit pro Satz (Durchschnitt) | 1.24 Sekunden            | 36.17 Sekunden                   |
| Stabilität (10 Anfragen hintereinander) | 10/10 erfolgreich    | 10/10 erfolgreich                |
| Verständlichkeit (automatische Rückprüfung) | deutlich besser   | deutlich schlechter               |
| Läuft auf der Grafikkarte (GPU)?    | nein (nicht nötig)        | nein, in diesem Test bewusst nur CPU |
| Beeinflusst Ollama (die KI selbst)? | -                         | nein, GPU/VRAM blieb unberührt    |

Auf dem aktuellen Server (6 zugeteilte Prozessorkerne, keine
Grafikkarten-Nutzung für diesen Test) ist Chatterbox rund **29-mal
langsamer** als Piper und in der Stichprobe auch schlechter zu
verstehen. Für kurze, gesprochene Antworten im laufenden Gespräch
(wofür die Sprachausgabe heute genutzt wird) ist das ein klarer
Nachteil.

## Warum könnte Chatterbox trotzdem interessant sein?

Chatterbox unterstützt Stimmklonierung (eine neue Stimme aus einer
kurzen Audioaufnahme erzeugen) und deutlich mehr Sprachen als Piper.
Für Anwendungsfälle ohne Echtzeit-Anspruch (z. B. eine Aufnahme im
Voraus erzeugen, nicht während eines laufenden Gesprächs) und mit
Grafikkarten-Unterstützung könnte es schneller und besser klingen als
in diesem Test — das wurde in diesem Sprint aber nicht geprüft.

## Wo liegen die Rohdaten?

- Testsätze, Skripte, Messwerte, alle erzeugten Audiodateien:
  `generated/tts-benchmark-20260717/`
- Vollständige Begründung, Messwerte und technische Details:
  `docs/DECISIONS.md`, ADR-0054
- Der Testserver selbst (Compose-Datei, Konfiguration, Modell-Cache):
  `services/voice/chatterbox-sidecar/`,
  `compose/ki/chatterbox-tts-sidecar.yml`

## Was bedeutet das für mich als Nutzer?

Nichts ändert sich. Du hörst weiterhin Piper, genau wie in
[Die Sprachausgabe-Stimme wechseln](tts-stimme-wechseln.md)
beschrieben. Dieser Artikel ist reine Dokumentation eines
abgeschlossenen Tests, keine Anleitung zum Umschalten — es gibt (noch)
keinen Schalter dafür in Open WebUI.
