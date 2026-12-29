#!/usr/bin/env python3
"""A short film of Mnemo-Boy for people who do not have the device: start, choosing a system, the list.

Made from the finished theme with vorschau.py, so it shows the real pictures, but it is no recording.
    python3 demofilm.py <folder of bauen.py> <music> <film.mp4>
The page /spiele.html of the dashboard shows it (services/system/mnemo-tools/dashboard/spiele/mnemo-boy.mp4).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import pixel as p
import startfilm
import vorschau

REIHE = ["favorites", "gb", "gbc", "gba", "nes", "snes", "megadrive", "gamegear", "pcengine", "amiga600", "c64", "fbneo", "tic80"]
FREI = ["Tobu Tobu Girl", "Libbet", "uCity", "Adjustris", "Dangan GB", "Infinitron"]


def film(ordner, musik, ziel, mal=2):
    t = vorschau.Theme(ordner)
    ablauf = [(vorschau.systemwahl(t, REIHE, i, 3 + i * 7 % 23), .95) for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 0, 1)]
    angaben = ("Tangram Games", "Plattform", "1 Spieler")
    ablauf += [(vorschau.liste(t, "gb", FREI, i, angaben), .55) for i in (0, 1, 2, 3, 2, 1, 0)]
    with tempfile.TemporaryDirectory() as tmp:
        start = Path(tmp) / "start.mp4"
        startfilm.film(start, mal)
        liste = Path(tmp) / "liste.txt"
        zeilen = []
        for i, (b, dauer) in enumerate(ablauf):
            p.gross(b.convert("RGB"), mal).save(Path(tmp) / f"{i:03}.png")
            zeilen.append(f"file '{i:03}.png'\nduration {dauer}\n")
        liste.write_text("".join(zeilen) + f"file '{len(ablauf) - 1:03}.png'\n")
        rest = sum(d for _, d in ablauf)
        # The music starts where drums and melody are already running.
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(start), "-f", "concat", "-i", str(liste), "-ss", "45", "-t", str(rest), "-i", str(musik), "-filter_complex",
                        f"[1:v]fps={startfilm.BILDER},format=yuv420p,setsar=1[b];[0:v]setsar=1[a];[2:a]aresample=44100,afade=in:d=0.8,afade=out:st={rest - 2}:d=2[m];[0:a]aformat=channel_layouts=stereo[s];[a][s][b][m]concat=n=2:v=1:a=1[v][t]",
                        "-map", "[v]", "-map", "[t]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-map_metadata", "-1", "-movflags", "+faststart", str(ziel)], check=True)


if __name__ == "__main__":
    film(*sys.argv[1:4])
