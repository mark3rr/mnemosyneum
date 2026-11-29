"""Nachtschicht-Aufgabe: Transkriptions-Eingang des EIGENTÜMERS (ADR-0107).

Eigene Aufnahmen (Sprachnotizen, Vorträge, Interviews) in einen Ordner legen --
nachts werden sie mit Whisper transkribiert und als Wissensquelle angelegt
(Markdown unter docs/externe-quellen/transkription/ + knowledge/sources/*.json),
danach läuft die Wissenspipeline. Die Originaldatei wandert nach "erledigt/"
(nie gelöscht -- es sind die eigenen Daten); bei Fehlern nach "fehler/".

Datenschutz: eigene Aufnahmen sind persönlich -> Standard "privat" (ADR-0106:
nur der Eigentümer findet sie in Suche/Chat). Abschaltbar je Einstellung.
Nicht verwechseln mit dem Testdienst: Aufnahmen DRITTER gehen nie hier hinein
(ADR-0108), nur eigene.

Ordner: Einstellung "ordner"; leer = <Archive>/documents/Transkription-Eingang,
wobei <Archive> aus /etc/mnemosyneum/install.conf (ARCHIVE=) gelesen wird.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

import hilfen

REPO = hilfen.REPO
ZIEL_MD = REPO / "docs" / "externe-quellen" / "transkription"
QUELLEN = REPO / "knowledge" / "sources"
ENDUNGEN = {".mp3", ".m4a", ".wav", ".ogg", ".oga", ".opus", ".flac", ".aac", ".mp4", ".m4v", ".mov", ".webm", ".mkv"}
RUHE_S = 120          # Datei muss so lange unverändert sein (Kopiervorgang abgeschlossen)

AUFGABE = {
    "titel": "Transkriptions-Eingang",
    "beschreibung": "Eigene Aufnahmen aus dem Eingangsordner mit Whisper transkribieren und als Wissensquelle anlegen.",
    "aktiv": True,
    "budget_minuten": 120,
    "einstellungen": {"ordner": "", "thema": "alltag-und-allgemeinwissen", "privat": True, "modell": "small"},
    "felder": {"ordner": "Eingangsordner (leer = Archive/documents/Transkription-Eingang)",
               "thema": "Thema (ID aus knowledge/topics)", "privat": "als privat markieren",
               "modell": "Whisper-Modell (base, small, medium)"},
}


def eingangsordner(cfg: dict) -> Path | None:
    if cfg.get("ordner"):
        return Path(cfg["ordner"])
    conf = Path("/etc/mnemosyneum/install.conf")
    if conf.exists():
        m = re.search(r'^ARCHIVE="?([^"\n]+)"?', conf.read_text(), re.M)
        if m and m.group(1):
            return Path(m.group(1)) / "documents" / "Transkription-Eingang"
    return None


def _quelle_anlegen(titel: str, text: str, info: dict, cfg: dict) -> str:
    ZIEL_MD.mkdir(parents=True, exist_ok=True)
    basis = slug = "transkript-" + hilfen.slug(titel, "aufnahme")
    n = 2
    while (ZIEL_MD / f"{slug}.md").exists() or (QUELLEN / f"{slug}.json").exists():
        slug, n = f"{basis}-{n}", n + 1
    md = ZIEL_MD / f"{slug}.md"
    md.write_text(f"# {titel}\n\n- Art: eigene Aufnahme (Transkriptions-Eingang)\n- Datei: {info['datei']}\n"
                  f"- Dauer: {info['dauer']}\n- Text: {info['methode']}\n\n## Transkript\n\n{text}\n")
    tags = ["transkription", "privat" if cfg.get("privat", True) else "oeffentlich"]
    quelle = {
        "id": slug, "name": titel[:200], "description": f"Eigene Aufnahme: {info['datei']}",
        "source_type": "markdown", "uri": str(md.relative_to(REPO)), "active": True,
        "topics": [cfg.get("thema") or "alltag-und-allgemeinwissen"], "tags": tags, "priority": "low",
        "update_interval": None, "schedule": None, "last_successful_run": None, "last_error": None,
        "last_wissensobjekt_id": None, "version": 1, "last_known_checksum": None, "owner": "nachtschicht",
        "config": {"encoding": "utf-8"}, "ingest": {"kind": "transkription", **{k: v for k, v in info.items() if k != "datei"}},
    }
    datei = QUELLEN / f"{slug}.json"
    datei.write_text(json.dumps(quelle, indent=2, ensure_ascii=False) + "\n")
    hilfen.dienstnutzer_besitz(md, datei)
    return slug


def _transkribieren(ctx, datei: Path, modell: str) -> tuple[str, dict]:
    from faster_whisper import WhisperModel
    sys_path = str(REPO / "scripts" / "jobs")
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    from wissen_worker import _paragraphs
    wm = WhisperModel(modell, device="cpu", compute_type="int8", cpu_threads=max(2, (os.cpu_count() or 4) // 2))
    segmente, info = wm.transcribe(str(datei), vad_filter=True, beam_size=1)
    teile = []
    for seg in segmente:
        ctx.pruefen()                  # Abbruch mitten im Transkript: Datei bleibt liegen, nächste Nacht neu
        teile.append((seg.start, seg.text.strip()))
    d = int(info.duration or 0)
    return _paragraphs(teile), {"dauer": f"{d // 60}:{d % 60:02d} min", "sprache": info.language,
                                "methode": f"Whisper {modell} ({info.language})"}


def ausfuehren(ctx) -> dict:
    ordner = eingangsordner(ctx.cfg)
    if ordner is None or not ordner.is_dir():
        return {"fertig": True, "meldung": "übersprungen: Eingangsordner nicht eingerichtet"}
    dateien = sorted(p for p in ordner.iterdir() if p.is_file() and p.suffix.lower() in ENDUNGEN
                     and time.time() - p.stat().st_mtime > RUHE_S)
    if not dateien:
        return {"fertig": True, "meldung": "Eingang leer"}
    neu, fehler = [], 0
    for datei in dateien:
        ctx.pruefen()
        ctx.fortschritt(f"Transkription {len(neu) + fehler + 1}/{len(dateien)}")
        try:
            text, info = _transkribieren(ctx, datei, ctx.cfg.get("modell", "small"))
        except Exception as exc:  # noqa: BLE001
            if type(exc).__name__ == "Abbruch":
                raise
            fehler += 1
            if not ctx.probelauf:
                (ordner / "fehler").mkdir(exist_ok=True)
                shutil.move(str(datei), ordner / "fehler" / datei.name)
            continue
        info["datei"] = datei.name
        if ctx.probelauf:
            ctx.log(f"Probelauf: {datei.name} -> {len(text)} Zeichen ({info['methode']})")
            neu.append(datei.name)
            continue
        neu.append(_quelle_anlegen(datei.stem.replace("_", " "), text or "(kein gesprochener Text erkannt)", info, ctx.cfg))
        (ordner / "erledigt").mkdir(exist_ok=True)
        shutil.move(str(datei), ordner / "erledigt" / datei.name)
    if neu and not ctx.probelauf:
        hilfen.pipeline_starten("transkription")
    return {"fertig": True, "meldung": f"{len(neu)} transkribiert" + (f", {fehler} Fehler" if fehler else "")
            + (" (Probelauf)" if ctx.probelauf else "")}
