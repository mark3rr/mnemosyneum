<!--
  tidalcycles.md -- User doc "TidalCycles (Strudel)" (ADR-0202).
  Mirror of: docs/wiki/02-dienste/tidalcycles.md (checker check-uebersetzungen.py).
  Interface: /strudel/ (tile "TidalCycles"). Setup/internals: ADR-0202,
  scripts/install/strudel-einrichten.sh.
-->
# TidalCycles (Strudel)

**Live coding music in the browser.** You write short lines of code and hear
music right away – the same patterns as TidalCycles, but via **Strudel** (the
official browser version), **hosted locally on your server**. The sound is
produced on the device that opens the page (Mac, iPhone, iPad).

Open it from the **"TidalCycles" tile** or directly at `/strudel/`.

## Using it
- **▶ Play** (or **Ctrl/Cmd + Enter**) evaluates the code and starts.
- **■ Stop** (or **Ctrl/Cmd + .**) stops.
- **Examples …** at the top loads one of the example tracks into the editor –
  read it first, then press "Play".
- Synth sounds work offline; examples with drums (`s("bd …")`) load the sound
  samples on demand.

## Example tracks (tutorials)

**1 · First notes** – notes with a synth, a filter and tempo:
```
note("c e g b a g e c").sound("sawtooth").lpf(900).slow(2)
```

**2 · Beat** – drums with Euclidean rhythms; `stack()` layers tracks:
```
stack(
  s("bd(3,8)"),
  s("hh*8").gain(.5),
  s("~ sd ~ sd")
)
```

**3 · Bass + melody** – two layers; `<...>` plays the next note each cycle:
```
stack(
  note("c2 c2 g1 a1").sound("sawtooth").lpf(500),
  note("<c4 e4 g4 b4>").sound("triangle").gain(.6)
)
```

**4 · Scale & arpeggio** – numbers become notes via `.scale()`, the filter sweeps:
```
n("0 2 4 6 7 6 4 2").scale("C:minor").sound("sawtooth")
  .lpf(sine.range(300, 1800).slow(4))
```

**5 · Effects** – reverb, delay and a stereo mirror:
```
note("c e g b").sound("sawtooth").room(.6).delay(.4).jux(rev)
```

**6 · A small track** – everything together, with a little variation:
```
stack(
  s("bd(3,8), hh*8, ~ sd").gain(.9),
  note("c2 ~ g1 ~").sound("sawtooth").lpf(400),
  n("0 3 5 7".add("<0 2>")).scale("C:minor").sound("square").gain(.5)
    .sometimesBy(.3, x => x.fast(2))
)
```

**Style examples** in the menu as a starting point for your own tracks:
**Acid (303)**, **Hardtechno**, **Synthwave**, **House**, **Ambient** and
**Drum & Bass**. Plus three **complex, line-by-line commented** examples:
**Progressive track**, **Dub techno** and **Berlin School** — good for learning
layering, variation and effects. The editor wraps long lines (readable on a phone).

## Learn more
The Strudel documentation (patterns, sounds, effects) is extensive; the basic
building blocks are `note`/`n`, `sound`/`s`, `stack`, `.scale`, filters (`lpf`),
effects (`room`, `delay`) and the mini-notation inside the quotes (`"c e g"`,
`"<a b>"`, `"[a b] c"`, `"a*2"`, `"bd(3,8)"`).
