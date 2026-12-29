# Mnemo-Boy: a retro design for Recalbox handhelds

Pixels, glitches, an old television tube and a calm synthesizer piece, made for the 320 x 240 screen of a Retroflag GPi Case with
a Pi Zero W. Part of Mnemosyneum; the page **Games** of its dashboard installs it over Wi-Fi.
[Guide](../../docs/en/wiki/02-dienste/spiele.md) · 🇩🇪 [Deutsch](../../docs/wiki/02-dienste/spiele.md)

```
python3 bauen.py --alles ausgabe      # needs Pillow, numpy, rsvg-convert, ffmpeg; about a minute
```

The result has the folders of the Recalbox share: copy `themes`, `music` and `bootvideos` there, then choose the theme on the
device (START, interface settings, theme) and "custom" for the start films.

| File | Purpose |
|---|---|
| `zeichnungen.py` | the consoles as line drawings, and which system gets which one |
| `pixel.py` | palette, dithering, glitch, glow and glass of the tube |
| `bauen.py` | sprites, scenes, lettering and `theme.xml` for all systems in `systeme.json` |
| `musik.py` | "Mnemosyne 1984" and "Nachtlicht 1986", calculated; two, because Recalbox never repeats a file at once |
| `startfilm.py` | the start film; its sound is `../mnemo-terminal/sd-card/startton.wav` |
| `vorschau.py`, `demofilm.py` | show the theme without a device |

Everything here is drawn or calculated, no maker's logos, no recordings. Font: Press Start 2P (SIL Open Font License, `schrift/`).
Runs on a GPi Case with Pi Zero W and Recalbox 9.2.3.
