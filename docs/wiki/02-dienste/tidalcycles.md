<!--
  tidalcycles.md -- Benutzerdoku „TidalCycles (Strudel)" (ADR-0202).
  Spiegel: docs/en/wiki/02-dienste/tidalcycles.md (check-uebersetzungen.py).
  Oberfläche: /strudel/ (Kachel „TidalCycles"). Technik/Einrichtung: ADR-0202,
  scripts/install/strudel-einrichten.sh.
-->
# TidalCycles (Strudel)

**Live-Coding Musik im Browser.** Du schreibst kurze Code-Zeilen und hörst
sofort Musik – dieselben Muster wie bei TidalCycles, aber über **Strudel**
(die offizielle Browser-Version), **lokal auf deinem Server**. Der Klang
entsteht auf dem Gerät, das die Seite öffnet (Mac, iPhone, iPad).

Öffnen über die **Kachel „TidalCycles"** oder direkt `/strudel/`.

## Bedienen
- **▶ Spielen** (oder **Strg/Cmd + Enter**) wertet den Code aus und startet.
- **■ Stopp** (oder **Strg/Cmd + .**) hält an.
- **Beispiele …** oben lädt einen der Beispiel-Tracks in den Editor – erst
  lesen, dann „Spielen".
- Synth-Klänge laufen offline; Beispiele mit Schlagzeug (`s("bd …")`) laden die
  Klangproben bei Bedarf nach.

## Beispiel-Tracks (Tutorials)

**1 · Erste Töne** – Noten mit einem Synth, Filter und Tempo:
```
note("c e g b a g e c").sound("sawtooth").lpf(900).slow(2)
```

**2 · Beat** – Schlagzeug mit Euklid-Rhythmen; `stack()` legt Spuren übereinander:
```
stack(
  s("bd(3,8)"),
  s("hh*8").gain(.5),
  s("~ sd ~ sd")
)
```

**3 · Bass + Melodie** – zwei Schichten; `<...>` spielt pro Takt den nächsten Ton:
```
stack(
  note("c2 c2 g1 a1").sound("sawtooth").lpf(500),
  note("<c4 e4 g4 b4>").sound("triangle").gain(.6)
)
```

**4 · Tonleiter & Arpeggio** – Zahlen werden über `.scale()` zu Tönen, der Filter wandert:
```
n("0 2 4 6 7 6 4 2").scale("C:minor").sound("sawtooth")
  .lpf(sine.range(300, 1800).slow(4))
```

**5 · Effekte** – Hall, Echo und Stereo-Spiegelung:
```
note("c e g b").sound("sawtooth").room(.6).delay(.4).jux(rev)
```

**6 · Kleiner Track** – alles zusammen, mit kleiner Variation:
```
stack(
  s("bd(3,8), hh*8, ~ sd").gain(.9),
  note("c2 ~ g1 ~").sound("sawtooth").lpf(400),
  n("0 3 5 7".add("<0 2>")).scale("C:minor").sound("square").gain(.5)
    .sometimesBy(.3, x => x.fast(2))
)
```

**Stil-Beispiele** im Menü als Startpunkt für eigene Tracks: **Acid (303)**,
**Hardtechno**, **Synthwave**, **House**, **Ambient** und **Drum & Bass**.
Dazu drei **komplexe, Zeile für Zeile kommentierte** Beispiele: **Progressiver
Track**, **Dub Techno** und **Berlin School** — gut, um Schichtung, Variation und
Effekte zu verstehen. Lange Zeilen bricht der Editor um (auch am Handy lesbar).

## Mehr lernen
Die Strudel-Dokumentation (Muster, Klänge, Effekte) ist umfangreich; die
Grundbausteine sind `note`/`n`, `sound`/`s`, `stack`, `.scale`, Filter (`lpf`),
Effekte (`room`, `delay`) und die Mini-Notation in den Anführungszeichen
(`"c e g"`, `"<a b>"`, `"[a b] c"`, `"a*2"`, `"bd(3,8)"`).
