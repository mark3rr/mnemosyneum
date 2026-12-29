#!/usr/bin/env python3
"""Calculates the background music of Mnemo-Boy: two calm pieces in the style of the eighties synthesizers.

Nothing is sampled or quoted, every note is computed here, so the music may be passed on freely.
Each ends where it begins: echo and reverb run over the end into the start, it loops without a gap.
    python3 musik.py <file.ogg> ["Nachtlicht 1986"]      also .wav or .mp3; takes about a minute
Needs numpy and ffmpeg. Everything is random with a fixed seed: the same file every time.
"""
import subprocess
import sys

import numpy as np

R = 32000                       # enough for the tiny speaker and for headphones
TAKTE = 48

# Two pieces, because Recalbox never plays the same file twice in a row: with a single one it was
# silent after the first time (2026-12-29). Two bars per chord: bass, then the notes of the pad
# (MIDI numbers). Order of the parts: A A A B A B. Melody: (bar, beat, length in beats, note).
STUECKE = {
    "Mnemosyne 1984": {
        "bpm": 80, "saat": 1984, "muster": (0, 2, 4, 1, 3, 4, 2, 1), "bum": (0, 2.5), "klatsch": (1, 3),
        "a": [(45, (57, 60, 64, 67, 71)), (41, (57, 60, 64, 67, 69)), (36, (55, 59, 62, 64, 67)), (43, (55, 59, 62, 66, 69))],      # Am9 Fmaj9 Cmaj9 G
        "b": [(38, (57, 60, 64, 65, 69)), (45, (55, 60, 64, 67, 71)), (41, (57, 60, 64, 65, 72)), (40, (55, 59, 62, 64, 67))],      # Dm9 Am7 Fmaj7 Em7
        "melodie": [(16, 0, 3, 76), (16, 3, 1, 74), (17, 0, 3, 71), (18, 0, 2, 72), (18, 2, 2, 69), (19, 1, 3, 67), (20, 0, 3, 74), (20, 3, 1, 72), (21, 0, 4, 71),
                    (22, 0, 1.5, 69), (22, 1.5, 2.5, 71), (23, 0, 4, 74), (24, 0, 3, 77), (24, 3, 1, 76), (25, 0, 4, 72), (26, 0, 3, 76), (26, 3, 1, 74), (27, 0, 4, 71),
                    (28, 0, 2, 72), (28, 2, 2, 74), (29, 0, 4, 76), (30, 0, 3, 79), (30, 3, 1, 78), (31, 0, 4, 76)],
    },
    "Nachtlicht 1986": {
        "bpm": 72, "saat": 1986, "muster": (0, 1, 2, 4, 3, 2, 4, 1), "bum": (0,), "klatsch": (2,),
        "a": [(38, (57, 60, 64, 65, 69)), (46, (57, 58, 62, 65, 69)), (41, (57, 60, 64, 67, 69)), (36, (55, 60, 62, 64, 67))],      # Dm9 Bbmaj7 Fmaj9 Cadd9
        "b": [(43, (58, 62, 65, 69, 70)), (45, (55, 60, 64, 67, 72)), (46, (58, 60, 62, 65, 69)), (45, (57, 62, 64, 67, 69))],      # Gm9 Am7 Bbadd9 A7sus4
        "melodie": [(16, 0, 2, 69), (16, 2, 2, 72), (17, 0, 4, 76), (18, 0, 3, 74), (18, 3, 1, 72), (19, 0, 4, 69), (20, 0, 2, 72), (20, 2, 2, 76), (21, 0, 4, 79),
                    (22, 0, 3, 76), (22, 3, 1, 74), (23, 0, 4, 72), (24, 0, 2, 74), (24, 2, 2, 77), (25, 0, 4, 82), (26, 0, 3, 79), (26, 3, 1, 76), (27, 0, 4, 72),
                    (28, 0, 2, 74), (28, 2, 2, 77), (29, 0, 4, 81), (30, 0, 3, 79), (30, 3, 1, 76), (31, 0, 4, 74)],
    },
}


def waehlen(name):
    """Sets tempo, chords and chance for one piece; the voices below read them."""
    global S, SCHLAG, TAKT, N, FOLGE, W
    S = STUECKE[name]
    SCHLAG = 60 / S["bpm"]
    TAKT = 4 * SCHLAG
    N = int(round(TAKTE * TAKT * R))
    FOLGE = S["a"] * 3 + S["b"] + S["a"] + S["b"]                                      # 24 chords = 48 bars
    W = np.random.default_rng(S["saat"])


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def legen(spur, zeit, ton):
    """Adds a sound at a time in seconds; what runs over the end continues at the beginning."""
    ab = int(zeit * R) % N
    for stueck in (ton[:N - ab], ton[N - ab:]):
        spur[ab:ab + len(stueck)] += stueck
        ab = 0


def huelle(n, an, aus):
    t = np.arange(n) / R
    return np.minimum(np.minimum(t / an, 1), np.clip((n / R - t) / aus, 0, 1))


def saege(freq, dauer, hell, phase=0.0, schweben=0.0):
    """A sawtooth from single partials; ``hell`` (Hz, number or curve) is where the filter closes."""
    n = int(dauer * R)
    t = np.arange(n) / R
    lauf = 2 * np.pi * freq * t + schweben * np.sin(2 * np.pi * .31 * t + phase) + phase
    ton = np.zeros(n)
    for k in range(1, int(min(40, 9000 / freq)) + 1):
        ton += np.sin(k * lauf) / k / (1 + (k * freq / hell) ** 4)
    return ton * .6


# --- Voices -------------------------------------------------------------------------------

def flaeche():
    """The pad: every note twice, slightly out of tune, left and right; the filter breathes."""
    l, r = np.zeros(N), np.zeros(N)
    for i, (_, akkord) in enumerate(FOLGE):
        dauer = 2 * TAKT + 1.4
        n = int(dauer * R)
        hell = 1100 + 1500 * np.sin(np.pi * np.arange(n) / n) ** 2 * (1.5 if 8 <= i < 16 else 1)
        form = huelle(n, .9, 1.4) * .19
        for note in akkord:
            for spur, stimm in ((l, .9965), (r, 1.0035)):
                legen(spur, i * 2 * TAKT, saege(hz(note) * stimm, dauer, hell, W.uniform(0, 6.28), .5)[:n] * form)
    return np.stack([l, r])


def bass():
    s = np.zeros(N)
    for i, (grund, _) in enumerate(FOLGE):
        if i < 4 or 16 <= i < 18 or i >= 22:                          # silent at the start, in the break, at the end
            continue
        for achtel in range(16):
            if achtel % 8 in (0, 3, 6):
                dauer = SCHLAG * (1.4 if achtel % 8 != 6 else .9)
                n = int(dauer * R)
                hell = 180 + 700 * np.exp(-np.arange(n) / R * 7)
                legen(s, i * 2 * TAKT + achtel * SCHLAG / 2, saege(hz(grund - 12 if grund > 40 else grund), dauer, hell) * huelle(n, .006, .08) * .24)
    return s


def arpeggio():
    """Running sixteenths; they fade in out of nothing and wander from side to side."""
    l, r = np.zeros(N), np.zeros(N)
    muster = S["muster"]
    for i, (_, akkord) in enumerate(FOLGE):
        for k in range(32):
            zeit = i * 2 * TAKT + k * SCHLAG / 4
            lage = zeit / (TAKTE * TAKT)
            laut = np.interp(lage, (0, .16, .33, .66, .70, .80, 1), (.30, .80, 1, 1, .45, .95, .30)) * (1 if k % 4 == 0 else .72)
            hell = np.interp(lage, (0, .2, .5, .7, .85, 1), (1200, 2400, 4200, 1600, 3600, 1200))
            note = akkord[muster[k % 8]] + (12 if k % 16 >= 8 else 0)
            n = int(.32 * R)
            ton = saege(hz(note + 12), .32, hell) * np.exp(-np.arange(n) / R * 13) * huelle(n, .003, .05) * .34 * laut
            seite = .5 + .38 * np.sin(2 * np.pi * lage * 24)
            legen(l, zeit, ton * np.sqrt(1 - seite))
            legen(r, zeit, ton * np.sqrt(seite))
    return np.stack([l, r])


def melodie():
    """A soft bell-like voice with vibrato that comes late, as played by hand."""
    s = np.zeros(N)
    for takt, schlag, laenge, note in S["melodie"] + [(t + 16, a, b, n) for t, a, b, n in S["melodie"] if 20 <= t < 24]:
        dauer = laenge * SCHLAG + .5
        n = int(dauer * R)
        t = np.arange(n) / R
        beben = np.cumsum(np.sin(2 * np.pi * 5.2 * t) * np.clip(t - .35, 0, 1) * .006) * 2 * np.pi * hz(note) / R
        lauf = 2 * np.pi * hz(note) * t + beben
        ton = np.sin(lauf + .9 * np.exp(-t * 4) * np.sin(2 * lauf)) + .28 * np.sin(2 * lauf) + .12 * np.sin(3 * lauf) * np.exp(-t * 3)
        legen(s, takt * TAKT + schlag * SCHLAG + W.uniform(-.012, .012), ton * huelle(n, .03, .5) * np.exp(-t * .55) * .27)
    return s


def schlagzeug():
    """A soft drum machine: bass drum, snare with a long room, ticking hi-hat."""
    trocken, hall = np.zeros(N), np.zeros(N)
    t = np.arange(int(.4 * R)) / R
    bum = np.sin(2 * np.pi * (46 * t + 26 * (1 - np.exp(-t * 26)) / 6)) * np.exp(-t * 11) * .30
    rausch = W.normal(size=len(t))
    hoch = np.diff(rausch, prepend=0)
    klatsch = (rausch * .30 + np.sin(2 * np.pi * 182 * t) * .5) * np.exp(-t * 17) * .17
    zisch = np.diff(hoch, prepend=0) * np.exp(-t * 85) * .03
    for takt in range(TAKTE):
        if takt < 12 or 32 <= takt < 36 or takt >= 44:
            continue
        z = takt * TAKT
        for schlag in S["bum"]:
            legen(trocken, z + schlag * SCHLAG, bum * (1 if schlag == 0 else .7))
        for schlag in S["klatsch"]:
            legen(trocken, z + schlag * SCHLAG, klatsch)
            legen(hall, z + schlag * SCHLAG, klatsch)
        for k in range(8):
            legen(trocken, z + k * SCHLAG / 2, zisch * (1 if k % 2 else .6))
    return trocken, hall


# --- Room, tape and damage -------------------------------------------------------------------

def falten(spur, antwort):
    """Circular convolution: the tail of the last note sounds into the first bar."""
    return np.fft.irfft(np.fft.rfft(spur, N) * np.fft.rfft(antwort, N), N)


def echo(spur, zeit, rueck):
    aus, stufe = np.zeros((2, N)), rueck
    for i in range(1, 7):
        aus[i % 2] += np.roll(spur, int(i * zeit * R)) * stufe
        stufe *= rueck
    return aus


def hallraum(dauer=3.2):
    t = np.arange(int(dauer * R)) / R
    raum = []
    for _ in range(2):
        r = W.normal(size=len(t)) * np.exp(-t * 2.1) * np.minimum(t / .02, 1)
        r = np.convolve(r, np.ones(5) / 5, "same")                    # dark, like a plate
        raum.append(r / np.sqrt((r ** 2).sum()))
    return raum


def bandlauf(stereo):
    """An old cassette: the speed drifts a little. Whole periods, so the loop stays closed."""
    t = np.arange(N) / N
    x = np.arange(N) + 26 * np.sin(2 * np.pi * 60 * t) + 5 * np.sin(2 * np.pi * 611 * t)
    return np.stack([np.interp(x, np.arange(N), s, period=N) for s in stereo])


def aussetzer(stereo):
    """The memory stumbles: here and there a sixteenth repeats, or the sound falls into coarse steps."""
    aus = stereo.copy()
    kurz, rand = int(SCHLAG / 4 * R), int(.004 * R)

    def naht(ab, laenge):
        """Without this soft edge every seam would crack."""
        aus[:, ab - rand:ab] *= np.linspace(1, 0, rand)
        aus[:, ab + laenge:ab + laenge + rand] *= np.linspace(0, 1, rand)

    for takt, schlag, mal, teil in ((7, 3, 4, 1), (15, 3, 6, 2), (23, 3, 4, 1), (31, 2, 8, 2), (35, 3, 4, 1), (43, 3, 6, 2)):
        ab, laenge = int((takt * TAKT + schlag * SCHLAG) * R), kurz // teil
        stueck = stereo[:, ab:ab + laenge] * huelle(laenge, .002, .004)
        for i in range(mal):
            aus[:, ab + i * laenge:ab + (i + 1) * laenge] = stueck * (.95 ** i)
        naht(ab, mal * laenge)
    for takt in (11, 27, 39):
        ab, laenge = int((takt * TAKT + 3.5 * SCHLAG) * R), int(SCHLAG / 2 * R)
        grob = np.repeat(aus[:, ab:ab + laenge:9], 9, 1)[:, :laenge]
        aus[:, ab:ab + laenge] = np.round(grob * 9) / 9 * huelle(laenge, .004, .004)
        naht(ab, laenge)
    return aus


def stueck():
    pad, tief, lauf, sang = flaeche(), bass(), arpeggio(), melodie()
    trommel, trommelhall = schlagzeug()
    # The pad ducks under the bass drum, the pulse of that time.
    takt = np.arange(N) / R % (2 * SCHLAG)
    pad *= 1 - .22 * np.exp(-takt * 5)
    raus = pad * .85 + lauf + np.stack([tief + trommel + sang * .8] * 2)
    raus += echo(sang, .75 * SCHLAG, .42) + echo(lauf.mean(0), .75 * SCHLAG, .38) * .8
    raum = hallraum()
    nass = pad.mean(0) * .5 + lauf.mean(0) * .6 + sang * .8 + trommelhall * .9
    raus += np.stack([falten(nass, r) for r in raum]) * .5
    rausch = np.stack([np.convolve(W.normal(size=N), np.ones(4) / 4, "same") for _ in range(2)]) * .0035
    raus = bandlauf(aussetzer(raus)) + rausch
    raus = np.tanh(raus / np.percentile(np.abs(raus), 99.7) * .95)                    # warm limit like a tape
    return raus / np.abs(raus).max() * .8


if __name__ == "__main__":
    ziel, name = sys.argv[1], (sys.argv[2:] or list(STUECKE))[0]
    waehlen(name)
    ton = (stueck().T * 32767).astype("<i2").tobytes()
    codec = {"ogg": ["-c:a", "libvorbis", "-q:a", "4"], "mp3": ["-c:a", "libmp3lame", "-b:a", "160k"]}.get(ziel.rsplit(".", 1)[-1], [])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(R), "-ac", "2", "-i", "-", "-map_metadata", "-1",
                    "-metadata", f"title={name}", "-metadata", "artist=Mnemosyneum", *codec, ziel], input=ton, check=True)
    print(f"{N / R:.1f} s -> {ziel}")
