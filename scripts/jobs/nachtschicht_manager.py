"""Night shift and test service for the Job API (ADR-0107, ADR-0108).

Thin layer between the page /nachtschicht and the actual programs:
  status()          configuration, state, task descriptions, RAG trend,
                    test service overview (only counters, address of your own website)
  konfig_speichern() write config/mnemo/nachtschicht.json (validated)
  starten()         "start once now" as its own systemd unit (keeps running
                    even if the Job API restarts)
  stoppen()         end running work at the next checkpoint
  bericht()         last weekly report (private; only with API key)
  isolation()       scripts/dienst/dienst-isolation-check.py --json
The Job API runs as root and may therefore read the website configuration; of that,
only address, mode and folder go to the page -- never tokens/passwords.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from sprache import gespeichert_felder, t  # ADR-0149: messages German/English per request

REPO = Path(__file__).resolve().parents[2]
NACHT = REPO / "scripts" / "nachtschicht"
BERICHTE = REPO / "generated" / "nachtschicht" / "berichte"
DIENST_STATUS = Path("/var/lib/mnemo-dienst/status.json")
WEBSITE_KONFIG = REPO / "config" / "mnemo" / "service-webspace.json"

if str(NACHT) not in sys.path:
    sys.path.insert(0, str(NACHT))


class NachtschichtError(Exception):
    pass


def _module():
    """Nachtschicht-Module erst bei Bedarf laden (Job-API-Start bleibt schlank)."""
    import konfiguration
    import zustand
    from aufgaben import REGISTRY
    return konfiguration, zustand, REGISTRY


def _unit_aktiv(muster: str) -> bool:
    r = subprocess.run(["systemctl", "list-units", "--type=service", "--state=active,activating", "--no-legend",
                        "--plain", muster], capture_output=True, text=True, timeout=10)
    return bool(r.stdout.strip())


def testdienst() -> dict:
    info = {"eingerichtet": False}
    if WEBSITE_KONFIG.exists():
        try:
            k = json.loads(WEBSITE_KONFIG.read_text())
            info = {"eingerichtet": True, "adresse": k.get("public_url", ""),
                    "admin": (k.get("public_url") or "") + "admin", "zahlung": (k.get("zahlung") or {}).get("modus", "simulation")}
        except (OSError, ValueError):
            pass
    try:
        info["worker"] = json.loads(DIENST_STATUS.read_text())
    except (OSError, ValueError):
        info["worker"] = None
    info["unit_installiert"] = Path("/etc/systemd/system/mnemo-dienst-worker.service").exists()
    return info


WECKWORT_DIR = REPO / "generated" / "wakeword"


def hintergrund_training() -> dict | None:
    """State of a local long-runner (wake word training), if present.
    Only reads service state, log end and result folder -- doesn't interfere
    with the running training. Without the folder (e.g. fresh installation): None."""
    if not WECKWORT_DIR.exists():
        return None
    import re
    # Fixed order of the words (see run_all.sh) -> derive the current
    # word from it: the first one not yet finished. That's more robust than the log.
    # A single model: "Nemo" (German) also recognizes "Mnemo" (silent m).
    REIHENFOLGE = [("nemo", "Nemo")]
    ergebnis = WECKWORT_DIR / "ergebnis"
    fertig_ids = {p.stem for p in ergebnis.glob("*.tflite")} if ergebnis.exists() else set()
    fertig = [name for wid, name in REIHENFOLGE if wid in fertig_ids]
    laeuft = _unit_aktiv("mnemo-weckwort-training*")
    aktuell = next((name for wid, name in REIHENFOLGE if wid not in fertig_ids), None) if laeuft else None
    schritt = None
    log = WECKWORT_DIR / "training.log"
    if log.exists():
        try:
            with log.open("rb") as f:                     # only read the end (the log can be large)
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 500_000))
                schritte = re.findall(r"Step (\d+) \(nonstreaming\)", f.read().decode("utf-8", "replace"))
            schritt = int(schritte[-1]) if schritte else None
        except OSError:
            pass
    return {"titel": "Weckwort-Training (Nemo)", "laeuft": laeuft, "aktuell": aktuell,
            "fertig": fertig, "schritt": schritt, "schritte_gesamt": 10000, "geplant": len(REIHENFOLGE)}


def status() -> dict:
    konfiguration, zustand, registry = _module()
    z = zustand.lesen()
    if _unit_aktiv("mnemosyneum-nachtschicht*") or _unit_aktiv("mnemo-nachtschicht-jetzt-*"):
        z["laeuft_gerade"] = True
    trend_datei = REPO / "generated" / "nachtschicht" / "rag-trend.jsonl"
    trend = [json.loads(x) for x in trend_datei.read_text().splitlines()[-30:] if x.strip()] if trend_datei.exists() else []
    berichte = sorted(BERICHTE.glob("wochenbericht-*.md")) if BERICHTE.exists() else []
    return {
        "konfiguration": konfiguration.laden(),
        "zustand": gespeichert_felder(z, "grund"),   # reason written by the night shift (German), ADR-0149
        "aufgaben": {aid: {k: m.AUFGABE.get(k) for k in ("titel", "beschreibung", "felder",
                                                                      "titel_en", "beschreibung_en", "felder_en")} for aid, m in registry.items()},
        "rag_trend": trend,
        "berichte": [b.name for b in berichte[-8:]],
        "testdienst": testdienst(),
        "hintergrund_training": hintergrund_training(),
        "jetzt": time.time(),
    }


def konfig_speichern(body: dict) -> dict:
    konfiguration, _z, _r = _module()
    try:
        return konfiguration.speichern(body)
    except (ValueError, TypeError) as exc:
        raise NachtschichtError(str(exc)) from exc


def starten(aufgabe: str | None, ohne_bedingungen: bool) -> dict:
    _k, zustand, registry = _module()
    if aufgabe and aufgabe not in registry:
        raise NachtschichtError(t("unbekannte Aufgabe", "unknown task"))
    if _unit_aktiv("mnemosyneum-nachtschicht*") or _unit_aktiv("mnemo-nachtschicht-jetzt-*"):
        raise NachtschichtError(t("Die Nachtschicht läuft bereits", "the night shift is already running"))
    cmd = ["systemd-run", f"--unit=mnemo-nachtschicht-jetzt-{int(time.time())}", "--collect", "--nice=15",
           "-p", "IOSchedulingClass=idle", f"--working-directory={REPO}",
           "/usr/bin/python3", str(NACHT / "nachtschicht.py"), "jetzt"]
    if aufgabe:
        cmd += ["--aufgabe", aufgabe]
    if ohne_bedingungen:
        cmd.append("--ohne-bedingungen")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise NachtschichtError(t("Start fehlgeschlagen: ", "start failed: ") + r.stderr.strip()[:200])
    zustand.setzen(status="laeuft", aufgabe=aufgabe or "", grund="manuell gestartet", seit=time.time())
    was = registry[aufgabe].AUFGABE["titel"] if aufgabe else ""
    return {"message": t(f"Gestartet: {was}" if was else "Gestartet (alle aktiven Aufgaben)",
                         f"Started: {was}" if was else "Started (all active tasks)")}


def stoppen() -> dict:
    _k, zustand, _r = _module()
    zustand.ORDNER.mkdir(parents=True, exist_ok=True)
    zustand.STOP.touch()
    return {"message": t("Stopp angefordert -- die laufende Aufgabe endet beim nächsten Prüfpunkt", "stop requested -- the running task ends at the next checkpoint")}


def bericht(name: str | None = None) -> dict:
    berichte = sorted(BERICHTE.glob("wochenbericht-*.md")) if BERICHTE.exists() else []
    if name:
        berichte = [b for b in berichte if b.name == name]
    if not berichte:
        return {"name": None, "text": ""}
    return {"name": berichte[-1].name, "text": berichte[-1].read_text()}


def isolation() -> dict:
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "dienst" / "dienst-isolation-check.py"), "--json"],
                       capture_output=True, text=True, timeout=300)
    try:
        return json.loads(r.stdout)
    except ValueError as exc:
        raise NachtschichtError(t("Prüfung lieferte kein Ergebnis: ", "the check returned no result: ") + (r.stderr or r.stdout)[-200:]) from exc
