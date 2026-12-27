#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum
# -----------------------------------------------------------------------------
# File        : scripts/jobs/stimmen_manager.py
# Purpose     : Own voices from a recording (ADR-0212). OmniVoice clones a voice
#               from a reference recording: a folder
#               <stimmen>/<lang>/<name>/ with ref.wav + ref.txt (the transcript
#               of the recording). A cloned voice has a FIXED timbre, so answers
#               sound the same from sentence to sentence -- unlike the built-in
#               "described" voice (instruct.txt), which OmniVoice re-synthesises
#               each time and therefore drifts a little per sentence.
# Runs in     : the Job API (host, root -> may write the shared voice folder and
#               restart the OmniVoice container so it rescans).
# Storage     : services/smarthome/sprache/omnivoice/stimmen/<lang>/<name>/
#               (mounted into wyoming-omnivoice as /data/stimmen). Recordings are
#               the owner's own data; they live only on the server (not in Git --
#               the stimmen tree is gitignored -- and never on the web).
# Selection   : config/mnemo/stimme.json {"voice": <name>} is the ONE answer voice for
#               everything that speaks: ha_tts (terminal, Mac, dashboard), the chat's
#               speech bridge (rag/tts_server.py) and `mnemo voice` read it; the German
#               Assist pipelines (Home Assistant app, Voice PE) are set by _ueberall().
# Refinement  : OmniVoice does not learn from more material: it copies ONE short
#               reference (the maker recommends 3-10 s; above 20 s it gets worse).
#               So a voice improves by collecting several recordings ("takes")
#               and rating each; a better one is SUGGESTED, the owner listens and
#               switches. The takes stay in <name>/aufnahmen/ -- also as material
#               for a real training later.
# Decision    : ADR-0212.
# =============================================================================
from __future__ import annotations

import difflib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import pegel
from sprache import t

REPO = Path(__file__).resolve().parents[2]
STIMMEN = REPO / "services" / "smarthome" / "sprache" / "omnivoice" / "stimmen"
STANDARD_SPRACHE = "de_DE"                 # new cloned voices go here
CFG = REPO / "config" / "mnemo" / "stimme.json"   # the chosen answer voice
CONTAINER = "wyoming-omnivoice"
RESERVIERT = {"omnivoice"}                 # OmniVoice's built-in speaker name
_MAX_AUDIO = 8 * 1024 * 1024               # ~ up to a minute of WAV
_lock = threading.Lock()


class StimmeFehler(ValueError):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:32]
    return s


def _reload() -> None:
    """Make OmniVoice rescan the voice folder. It reloads on restart; voice
    changes are rare (an admin action), so a restart is the reliable way."""
    ff = shutil.which("docker")
    if ff:
        try:
            subprocess.run([ff, "restart", CONTAINER], capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            pass
    # Home Assistant caches spoken sentences by text and voice NAME; without this,
    # known answers would keep the old sound.
    try:
        import ha_tts
        ha_tts.cache_leeren()
    except Exception:  # noqa: BLE001 -- only old cached sentences remain
        pass


TEMPI = (1.0, 1.1, 1.2, 1.35)               # offered speaking rates


def _einstellung() -> dict:
    """{"voice": answer voice, "tempo": speaking rate} -- both optional."""
    try:
        d = json.loads(CFG.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _einstellen(**neu) -> None:
    """Change single settings, keep the others."""
    CFG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CFG.with_suffix(".tmp")
    tmp.write_text(json.dumps({**_einstellung(), **neu}, ensure_ascii=False))
    os.replace(tmp, CFG)


def _ueberall(name: str) -> bool:
    """Carry the choice over to Home Assistant. False if that did not work -- the other
    ways read the setting themselves and speak in the new voice anyway."""
    try:
        import ha_tts
        ha_tts.ha_stimme_setzen(name)
        return True
    except Exception as exc:  # noqa: BLE001 -- HA may be restarting; the page says so
        print(f"[stimmen] Home Assistant: {exc}", file=sys.stderr)
        return False


def gewaehlt() -> str:
    return str(_einstellung().get("voice") or "")


def tempo_setzen(tempo) -> dict:
    """How fast every answer is spoken (ha_tts.tempo reads it)."""
    if tempo not in TEMPI:
        raise StimmeFehler(t("Unbekanntes Tempo.", "Unknown speed."))
    _einstellen(tempo=tempo)
    return {"tempo": tempo}


# =============================================================================
# Takes: several recordings per voice, the best one becomes the reference
# =============================================================================
RATE = 24000               # OmniVoice's own sample rate; 16 kHz would sound duller
MAX_AUFNAHMEN = 30         # per voice
MAX_SEKUNDEN = 30          # anything longer is cut off (and useless as a reference)
SEK_GUT = (3.0, 10.0)      # recommended length of a reference
SEK_GRENZE = 20.0          # beyond this OmniVoice warns of worse cloning
RAUSCH_DB = (15.0, 40.0)   # speech above background noise: useless .. clean
PEGEL_LEISE = -35.0        # quieter recordings lose detail; the owner gets a hint
VORSCHLAG_AB = 5           # points a take must be better before it is suggested
TEXT_MINDEST = 0.75        # below this, text and recording do not belong together


def _ordner(name: str) -> Path:
    """The folder of an existing cloned voice."""
    slug = _slug(name)
    for lang_dir in (sorted(p for p in STIMMEN.iterdir() if p.is_dir()) if STIMMEN.is_dir() else []):
        if slug and (lang_dir / slug / "ref.wav").is_file():
            return lang_dir / slug
    raise StimmeFehler(t("Stimme nicht gefunden.", "Voice not found."), 404)


def _woerter(text: str) -> list[str]:
    return re.findall(r"\w+", (text or "").lower())


def messen(wav: Path, text: str, gehoert: str | None) -> dict:
    """Rate one take from 0 to 100 as a cloning reference, with a hint in words.

    Measured is only what is known to matter for a reference: a suitable length,
    little background noise, no clipping, enough level (measure BEFORE levelling)
    and a transcript that matches. How much
    it RESEMBLES the person is not measured -- that is for the owner's ear.
    `gehoert` is what speech recognition understood (None = not available).
    """
    import numpy as np   # only needed here; the Job API must also start without it
    with wave.open(str(wav)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        rate = w.getframerate()
    n = rate // 50                                     # 20 ms frames
    if len(x) < n * 25:
        return {"punkte": 0, "sekunden": round(len(x) / rate, 1), "hinweis": "kurz"}
    db = pegel.rahmen_dbfs(x, rate)
    leise, laut = np.percentile(db, 10), np.percentile(db, 90)
    abstand = float(laut - leise)
    sekunden = float((db > laut - 25).sum() / 50)      # speech only, pauses do not count
    uebersteuert = float((np.abs(x) > 0.99).mean()) > 0.0005
    treffer = 1.0 if gehoert is None else difflib.SequenceMatcher(
        None, _woerter(text), _woerter(gehoert)).ratio()

    if sekunden < SEK_GUT[0]:
        laenge = sekunden / SEK_GUT[0]
    else:
        laenge = 1 - min(1.0, max(0.0, sekunden - SEK_GUT[1]) / (SEK_GRENZE - SEK_GUT[1]))
    rauschen = min(1.0, max(0.0, (abstand - RAUSCH_DB[0]) / (RAUSCH_DB[1] - RAUSCH_DB[0])))
    punkte = (40 * laenge + 40 * rauschen + 20 * treffer) * (0.5 if uebersteuert else 1)
    if rate < RATE:                                    # recordings from before 2026-12-27 (16 kHz)
        punkte *= 0.9                                  # an equally good new one sounds clearer
    zu_leise = laut < PEGEL_LEISE
    if zu_leise:
        punkte *= 0.6

    # The one thing worth changing next time, the most serious first.
    hinweis = ""
    if treffer < TEXT_MINDEST:
        punkte, hinweis = 0, "text"
    elif uebersteuert:
        hinweis = "laut"
    elif zu_leise:
        hinweis = "leise"
    elif laenge < 0.7:
        hinweis = "kurz" if sekunden < SEK_GUT[0] else "lang"
    elif rauschen < 0.5:
        hinweis = "rauschen"
    return {"punkte": round(punkte), "sekunden": round(sekunden, 1), "hinweis": hinweis}


def _aufnahmen(d: Path) -> list[dict]:
    """All takes of a voice, oldest first."""
    takes = []
    for f in (d / "aufnahmen").glob("*.json"):
        try:
            takes.append({**json.loads(f.read_text()), "id": f.stem})
        except (OSError, ValueError):
            continue
    return sorted(takes, key=lambda a: a.get("zeit", 0))


def _wahl(d: Path) -> dict:
    """{"aktiv": id of the take in use, or ""}"""
    try:
        w = json.loads((d / "wahl.json").read_text())
    except (OSError, ValueError):
        w = {}
    return {"aktiv": str(w.get("aktiv") or "")}


def _verwenden(d: Path, kennung: str) -> bool:
    """Make one take the reference. True when it changed (OmniVoice must reload then)."""
    if kennung == _wahl(d)["aktiv"]:
        return False
    take = next(a for a in _aufnahmen(d) if a["id"] == kennung)
    shutil.copyfile(d / "aufnahmen" / f"{kennung}.wav", d / "ref.wav")
    (d / "ref.txt").write_text(take["text"], encoding="utf-8")
    (d / "ref.rvq").unlink(missing_ok=True)            # OmniVoice's cache of the old reference
    (d / "wahl.json").write_text(json.dumps({"aktiv": kennung}))
    return True


def _vorschlag(d: Path) -> str:
    """A clearly better rated take worth listening to, or "". It is never used without
    the owner: the rating knows noise and length, not whether the voice sounds real."""
    takes = {a["id"]: a.get("punkte", 0) for a in _aufnahmen(d)}
    aktiv = _wahl(d)["aktiv"]
    beste = max(takes, key=takes.get, default="")
    return beste if beste != aktiv and takes.get(beste, 0) >= takes.get(aktiv, 0) + VORSCHLAG_AB else ""


def einzeln(name: str) -> dict:
    """One voice with its takes, for the page."""
    d = _ordner(name)
    with _lock:
        _alte_referenz_uebernehmen(d)
    wahl = _wahl(d)
    return {"name": d.name, **wahl, "vorschlag": _vorschlag(d),
            "aufnahmen": [{k: a.get(k) for k in ("id", "text", "zeit", "punkte", "sekunden", "hinweis")}
                          for a in _aufnahmen(d)]}


def liste() -> dict:
    """All voices on disk: name, kind (clone/instruct), number of takes, which one is chosen."""
    gew = gewaehlt()
    stimmen = []
    if STIMMEN.is_dir():
        for lang_dir in sorted(p for p in STIMMEN.iterdir() if p.is_dir()):
            for d in sorted(p for p in lang_dir.iterdir() if p.is_dir()):
                if (d / "ref.wav").is_file() and (d / "ref.txt").is_file():
                    art = "klon"
                elif (d / "instruct.txt").is_file():
                    art = "beschrieben"
                else:
                    continue
                stimmen.append({"name": d.name, "sprache": lang_dir.name, "art": art,
                                "aufnahmen": len(_aufnahmen(d)), "gewaehlt": d.name == gew})
    return {"stimmen": stimmen, "gewaehlt": gew, "tempo": _einstellung().get("tempo") or 1.0}


def aufnehmen(name: str, text: str, audio: bytes, hoeren=None) -> dict:
    """Add a recording: the first one creates the voice, every further one refines
    it. `text` is what is spoken in it. `hoeren(pcm_16k) -> str` is the speech
    recognition used to check the text (optional; it may fail)."""
    slug = _slug(name)
    if not slug or slug in RESERVIERT:
        raise StimmeFehler(t("Bitte einen Namen angeben (Buchstaben/Ziffern).",
                             "Please give a name (letters/digits)."))
    if any(s["name"] == slug and s["art"] != "klon" for s in liste()["stimmen"]):
        raise StimmeFehler(t("Diesen Namen trägt schon eine eingebaute Stimme.",
                             "A built-in voice already has this name."), 409)
    text = (text or "").strip()[:500]
    if len(text) < 3:
        raise StimmeFehler(t("Bitte den gesprochenen Text der Aufnahme eingeben.",
                             "Please enter the text spoken in the recording."))
    if not audio or len(audio) > _MAX_AUDIO:
        raise StimmeFehler(t("Aufnahme fehlt oder ist zu groß.", "Recording missing or too large."))
    ff = shutil.which("ffmpeg")
    if not ff:
        raise StimmeFehler(t("Audioumwandlung nicht verfügbar.", "Audio conversion unavailable."), 503)

    with tempfile.TemporaryDirectory() as tmp:
        quelle, wav, pcm = (Path(tmp) / n for n in ("quelle", "a.wav", "a.pcm"))
        quelle.write_bytes(audio)
        basis = [ff, "-hide_banner", "-loglevel", "error", "-y", "-i", str(quelle), "-t", str(MAX_SEKUNDEN), "-ac", "1"]
        p = subprocess.run([*basis, "-ar", str(RATE), "-c:a", "pcm_s16le", str(wav),
                            "-t", str(MAX_SEKUNDEN), "-ac", "1", "-ar", "16000", "-f", "s16le", str(pcm)],
                           capture_output=True, timeout=60)
        if p.returncode != 0 or not wav.is_file():
            raise StimmeFehler(t("Aufnahme nicht lesbar.", "Recording not readable."))
        gehoert = None
        if hoeren:
            try:
                gehoert = hoeren(pcm.read_bytes())
            except Exception:  # noqa: BLE001 -- without recognition the text is simply not checked
                gehoert = None
        messung = messen(wav, text, gehoert)
        pegel.wav_angleichen(wav)
        if messung["hinweis"] == "text":
            raise StimmeFehler(t("Text und Aufnahme passen nicht zusammen. Bitte genau den angezeigten Satz sprechen.",
                                 "Text and recording do not match. Please say exactly the sentence shown."), 422)
        with _lock:
            d = STIMMEN / STANDARD_SPRACHE / slug
            try:
                d = _ordner(slug)
            except StimmeFehler:
                pass                                    # new voice
            if len(_aufnahmen(d)) >= MAX_AUFNAHMEN:
                raise StimmeFehler(t("Diese Stimme hat schon genug Aufnahmen. Bitte erst eine löschen.",
                                     "This voice already has enough recordings. Please delete one first."), 409)
            _alte_referenz_uebernehmen(d)
            (d / "aufnahmen").mkdir(parents=True, exist_ok=True)
            kennung = secrets.token_hex(4)
            shutil.copyfile(wav, d / "aufnahmen" / f"{kennung}.wav")
            (d / "aufnahmen" / f"{kennung}.json").write_text(
                json.dumps({"text": text, "zeit": time.time(), **messung}, ensure_ascii=False))
            neu = not _wahl(d)["aktiv"] and _verwenden(d, kennung)   # only the first one, never a switch
    if neu:
        _reload()
    return {"name": slug, "id": kennung, **messung, "verwendet": _wahl(d)["aktiv"] == kennung,
            "besser": _vorschlag(d) == kennung}


def _alte_referenz_uebernehmen(d: Path) -> None:
    """A voice from before the takes existed: keep its reference as the first take."""
    if _aufnahmen(d) or not (d / "ref.wav").is_file():
        return
    (d / "aufnahmen").mkdir(exist_ok=True)
    kennung = secrets.token_hex(4)
    shutil.copyfile(d / "ref.wav", d / "aufnahmen" / f"{kennung}.wav")
    text = (d / "ref.txt").read_text(encoding="utf-8")
    (d / "aufnahmen" / f"{kennung}.json").write_text(json.dumps(
        {"text": text, "zeit": (d / "ref.wav").stat().st_mtime, **messen(d / "ref.wav", text, None)}, ensure_ascii=False))
    (d / "wahl.json").write_text(json.dumps({"aktiv": kennung}))


def festlegen(name: str, kennung: str) -> dict:
    """The owner picks the take to use, by ear."""
    with _lock:
        d = _ordner(name)
        if not any(a["id"] == kennung for a in _aufnahmen(d)):
            raise StimmeFehler(t("Aufnahme nicht gefunden.", "Recording not found."), 404)
        neu = _verwenden(d, kennung)
    if neu:
        _reload()
    return einzeln(name)


def aufnahme_loeschen(name: str, kennung: str) -> dict:
    with _lock:
        d = _ordner(name)
        takes = [a["id"] for a in _aufnahmen(d)]
        if kennung not in takes:
            raise StimmeFehler(t("Aufnahme nicht gefunden.", "Recording not found."), 404)
        if len(takes) == 1:
            raise StimmeFehler(t("Das ist die einzige Aufnahme. Bitte stattdessen die Stimme löschen.",
                                 "This is the only recording. Please delete the voice instead."), 409)
        for endung in ("json", "wav"):
            (d / "aufnahmen" / f"{kennung}.{endung}").unlink(missing_ok=True)
        rest = _aufnahmen(d)
        neu = (_wahl(d)["aktiv"] == kennung
               and _verwenden(d, max(rest, key=lambda a: a.get("punkte", 0))["id"]))
    if neu:
        _reload()
    return einzeln(name)


def loeschen(name: str) -> dict:
    slug = _slug(name)
    if not slug or slug in RESERVIERT:
        raise StimmeFehler(t("Diese Stimme kann nicht gelöscht werden.", "This voice cannot be deleted."))
    entfernt = False
    with _lock:
        for lang_dir in (p for p in STIMMEN.iterdir() if p.is_dir()) if STIMMEN.is_dir() else []:
            d = lang_dir / slug
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                entfernt = True
        if gewaehlt() == slug:               # chosen voice gone -> back to default
            _einstellen(voice="")
            _ueberall("")
    if entfernt:
        _reload()
    return {"geloescht": entfernt, "name": slug}


def waehlen(name: str) -> dict:
    """Pick the answer voice (what the terminal/voice/Mac speaks). Empty name
    resets to the Assist pipeline default."""
    slug = _slug(name)
    if slug and not any(s["name"] == slug for s in liste()["stimmen"]):
        raise StimmeFehler(t("Stimme nicht gefunden.", "Voice not found."), 404)
    _einstellen(voice=slug)
    return {"gewaehlt": slug, "home_assistant": _ueberall(slug)}
