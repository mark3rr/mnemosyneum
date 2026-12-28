#!/usr/bin/env python3
"""Sound library worker (ADR-0225): the only part that touches foreign media files.

Run by ton_manager.py inside a systemd sandbox as the unprivileged user of the transcript
service: python3 -I ton_worker.py oeffnen|schneiden|stimmen <work folder>. No access to the
knowledge base, the configuration, the storage disks or the home network.

  oeffnen     auftrag.json {url | datei, sekunden} -> original.*, ton.m4a (for the browser),
              form.json (waveform), angaben.json (what the page says about it)
  schneiden   schnitt.json {von, bis, laut} -> schnitt.mp3
  stimmen     voice prints of single places, to tell the speakers of one recording apart
What is said is written down by ton_text.py.
Progress is in stand.json, errors as short codes. Nothing about the content
goes to the log. The manager deletes the folder after a day.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

MAX_SEKUNDEN = 4 * 3600            # a long podcast; longer ones would fill the work folder
MAX_GROESSE = "700M"
MAX_BYTES = 700 * 1024 * 1024
FORM_KURZ, FORM_LANG = 50, 10      # waveform points per second: for cutting precisely / for hours of audio
FORM_GRENZE = 20 * 60
RATE = 8000                        # samples per second for the waveform, enough to see every sound
BLENDE = 0.015                     # seconds of fade at both ends, so a cut does not click
# ffmpeg may follow a stream to these only; a crafted playlist cannot open local files.
NETZ = ["-protocol_whitelist", "http,https,tcp,tls,crypto,hls,httpproxy"]
LOKAL = ["-protocol_whitelist", "file,pipe"]


class Fehler(Exception):
    """A short code; ton_manager.FEHLERTEXT has the words in both languages."""


class Arbeit:
    def __init__(self, ordner: Path):
        self.ordner = ordner
        self.stand = {"phase": "laden"}

    def melden(self, **neu) -> None:
        self.stand.update(neu)
        self.schreiben("stand.json", self.stand)

    def schreiben(self, name: str, inhalt) -> None:
        tmp = self.ordner / (name + ".tmp")
        tmp.write_text(json.dumps(inhalt, ensure_ascii=False))
        tmp.replace(self.ordner / name)

    def gestoppt(self) -> bool:
        return (self.ordner / "stopp").exists()

    # --- Getting the sound --------------------------------------------------------
    def oeffnen(self) -> None:
        auftrag = json.loads((self.ordner / "auftrag.json").read_text())
        self.melden(phase="laden")
        if auftrag.get("sekunden"):
            original = self._mitschneiden(auftrag["url"], int(auftrag["sekunden"]))
        elif auftrag.get("url"):
            original = self._laden(auftrag["url"])
        else:
            original = self.ordner / "original.datei"
        dauer = self._fuer_den_browser(original, bool(auftrag.get("nur_hoeren")))
        self._tonkurve(dauer)
        self.melden(phase="bereit", dauer=dauer)

    def _direkt_laden(self, url: str) -> Path | None:
        """The address is the file itself. Some hosts turn yt-dlp away but not a plain request."""
        anfrage = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Mnemosyneum)"})
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as r:
                laenge = int(r.headers.get("Content-Length") or 0)
                if not (r.headers.get("Content-Type") or "").lower().startswith(("audio/", "video/", "application/ogg")) or not 0 < laenge <= MAX_BYTES:
                    return None
                ziel = self.ordner / "original.datei"
                with ziel.open("wb") as datei:
                    shutil.copyfileobj(r, datei, 1024 * 1024)
                return ziel
        except (OSError, ValueError):
            return None

    def _laden(self, url: str) -> Path:
        if direkt := self._direkt_laden(url):
            return direkt
        r = subprocess.run(["yt-dlp", "-f", "bestaudio/best", "--no-playlist", "--no-cache-dir", "--no-warnings", "--no-progress",
                            "--max-filesize", MAX_GROESSE, "--match-filter", f"!is_live & duration<=?{MAX_SEKUNDEN}",
                            "--write-info-json", "-o", str(self.ordner / "original.%(ext)s"), "--", url],
                           capture_output=True, text=True, timeout=3600)
        angaben = self.ordner / "original.info.json"
        if angaben.exists():
            m = json.loads(angaben.read_text())
            self.schreiben("angaben.json", {"titel": m.get("title"), "von": m.get("uploader") or m.get("channel") or m.get("artist"),
                                            "datum": m.get("upload_date"), "lizenz": m.get("license"), "seite": m.get("webpage_url")})
            angaben.unlink()
        dateien = [p for p in self.ordner.glob("original.*") if p.suffix not in (".part", ".ytdl")]
        if not dateien:
            if "DRM" in r.stderr:
                raise Fehler("drm")
            raise Fehler("nicht_ladbar")
        return dateien[0]

    def _mitschneiden(self, url: str, sekunden: int) -> Path:
        """Record a live stream until the time is up or somebody presses stop."""
        quelle = url
        r = subprocess.run(["yt-dlp", "-g", "-f", "bestaudio/best", "--no-playlist", "--no-cache-dir", "--no-warnings", "--", url],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and r.stdout.strip():
            quelle = r.stdout.split()[0]
        ziel = self.ordner / "original.mka"             # stays readable however the recording ends
        beginn = time.time()
        with subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", *NETZ, "-i", quelle, "-t", str(sekunden), "-vn", "-map", "0:a:0",
                               "-c:a", "copy", "-y", str(ziel)], stderr=subprocess.DEVNULL) as proc:
            while proc.poll() is None:
                self.melden(phase="aufnahme", sekunden=min(round(time.time() - beginn), sekunden), ziel=sekunden)
                if self.gestoppt():
                    proc.send_signal(signal.SIGINT)
                    proc.wait(timeout=20)
                    break
                time.sleep(1)
        if not ziel.exists() or ziel.stat().st_size < 2000:
            raise Fehler("stream")
        return ziel

    # --- Preparing it for the page ----------------------------------------------------
    def _fuer_den_browser(self, original: Path, nur_hoeren: bool) -> float:
        """One format every browser plays and can jump in. nur_hoeren: only the recognition
        listens, then small is enough; two and a half hours took three minutes otherwise."""
        guete = ["-b:a", "48k", "-ac", "1", "-ar", "16000"] if nur_hoeren else ["-b:a", "128k", "-ac", "2", "-ar", "44100"]
        ton = self.ordner / "ton.m4a"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *LOKAL, "-i", str(original), "-t", str(MAX_SEKUNDEN), "-vn", "-map", "0:a:0",
                        "-c:a", "aac", *guete, "-movflags", "+faststart", "-y", str(ton)],
                       capture_output=True, timeout=3600)
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ton)],
                           capture_output=True, text=True, timeout=60)
        try:
            dauer = float(r.stdout)
        except ValueError:
            dauer = 0.0
        if dauer < 0.1:
            raise Fehler("kein_ton")
        return round(dauer, 2)

    def _tonkurve(self, dauer: float) -> None:
        import numpy as np
        je_sekunde = FORM_KURZ if dauer <= FORM_GRENZE else FORM_LANG
        breite = RATE // je_sekunde
        punkte = []
        with subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", *LOKAL, "-i", str(self.ordner / "ton.m4a"), "-ac", "1", "-ar", str(RATE),
                               "-f", "s16le", "-"], stdout=subprocess.PIPE) as proc:
            while stueck := proc.stdout.read(breite * 2 * 1000):
                werte = np.abs(np.frombuffer(stueck[:len(stueck) // 2 * 2], np.int16).astype(np.int32))
                werte = np.pad(werte, (0, -len(werte) % breite))
                punkte.append(werte.reshape(-1, breite).max(axis=1))
        alle = np.concatenate(punkte) if punkte else np.zeros(1)
        laut = max(float(alle.max()), 1.0)              # quiet recordings fill the height as well
        self.schreiben("form.json", {"je_sekunde": je_sekunde, "spitzen": (alle / laut * 100).round().astype(int).tolist()})

    # --- Who speaks (for collecting a word from many voices) -------------------------------
    def stimmen(self) -> None:
        """stimmen_auftrag.json [[von, bis], ...] -> stimmen.json, one voice print per place.
        Only for telling voices of this recording apart; the prints are deleted with the folder."""
        import numpy as np
        import onnxruntime
        stellen = json.loads((self.ordner / "stimmen_auftrag.json").read_text())
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *LOKAL, "-i", str(self.ordner / "ton.m4a"), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                           capture_output=True, timeout=600)
        ton = np.frombuffer(r.stdout, np.int16).astype(np.float32)
        modell = onnxruntime.InferenceSession(os.environ["TON_STIMMMODELL"], providers=["CPUExecutionProvider"])
        abdruecke = []
        for von, bis in stellen:
            stueck = ton[int(von * 16000):int(min(bis, von + 12) * 16000)]
            if len(stueck) < 8000:                       # half a second says nothing about a voice
                abdruecke.append(None)
                continue
            v = modell.run(None, {"feats": _klangbild(stueck)[None]})[0][0]
            abdruecke.append((v / np.linalg.norm(v)).round(4).tolist())
        self.schreiben("stimmen.json", abdruecke)

    # --- Cutting ----------------------------------------------------------------------------
    def schneiden(self) -> None:
        s = json.loads((self.ordner / "schnitt.json").read_text())
        original = next(p for p in self.ordner.glob("original.*"))
        laenge = s["bis"] - s["von"]
        blende = min(BLENDE, laenge / 4)
        filter_ = [f"afade=t=in:d={blende:.3f}", f"afade=t=out:st={laenge - blende:.3f}:d={blende:.3f}"]
        if s["laut"]:                                    # the same loudness for every sound of the library
            filter_.insert(0, "loudnorm=I=-16:TP=-1.5:LRA=11")
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *LOKAL, "-ss", f"{s['von']:.3f}", "-t", f"{laenge:.3f}", "-i", str(original),
                            "-vn", "-map", "0:a:0", "-af", ",".join(filter_), "-ar", "44100", "-map_metadata", "-1",
                            "-c:a", "libmp3lame", "-q:a", "2", "-y", str(self.ordner / "schnitt.mp3")], capture_output=True, timeout=600)
        if r.returncode:
            raise Fehler("schnitt")


# --- Sound picture for the voice model ------------------------------------------------------------
def _klangbild(ton):
    """80 mel bands every 10 ms, exactly as the voice model was trained (Kaldi's fbank)."""
    import numpy as np
    fenster = np.lib.stride_tricks.sliding_window_view(ton, 400)[::160].astype(np.float64)
    fenster = fenster - fenster.mean(axis=1, keepdims=True)
    fenster = np.concatenate([fenster[:, :1] * 0.03, fenster[:, 1:] - 0.97 * fenster[:, :-1]], axis=1)
    fenster *= (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    leistung = np.abs(np.fft.rfft(fenster, 512)) ** 2

    def mel(f):
        return 1127.0 * np.log(1.0 + f / 700.0)
    ecken = np.linspace(mel(20.0), mel(8000.0), 82)
    lage = mel(np.arange(257) * 16000 / 512)[None]
    links, mitte, rechts = ecken[:-2, None], ecken[1:-1, None], ecken[2:, None]
    baender = np.clip(np.minimum((lage - links) / (mitte - links), (rechts - lage) / (rechts - mitte)), 0, None)
    bild = np.log(np.maximum(leistung @ baender.T, 1.1920929e-07))
    return (bild - bild.mean(axis=0)).astype(np.float32)


def main() -> int:
    modus, ordner = sys.argv[1], Path(sys.argv[2])
    a = Arbeit(ordner)
    try:
        {"oeffnen": a.oeffnen, "schneiden": a.schneiden, "stimmen": a.stimmen}[modus]()
        return 0
    except Fehler as e:
        meldung = str(e)
    except subprocess.TimeoutExpired:
        meldung = "zeit"
    except Exception:  # noqa: BLE001 -- details could name the content
        meldung = "unbekannt"
    if modus == "oeffnen":
        a.melden(phase="fehler", fehler=meldung)
    return 1


if __name__ == "__main__":
    sys.exit(main())
