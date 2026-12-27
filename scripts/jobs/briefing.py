#!/usr/bin/env python3
# =============================================================================
# briefing.py -- the bundled daily "Fokus-Briefing" (ADR-0194)
# -----------------------------------------------------------------------------
# One short, scannable push once a day instead of many single notifications:
# everything that waits for the owner, gathered into a single message. A
# focus-friendly design choice (fewer interruptions, one clear place, the most
# important thing first); see ADR-0194 and developer-kit (CONTEXT.md).
#
# How it runs: the systemd timer mnemo-briefing.timer fires mnemo-briefing.service
# once a day (Persistent=true, so a briefing missed while the server slept is
# delivered on the next boot -- nothing is lost). The service runs this file.
#
# Opt-in / config-gated: does nothing without config/mnemo/zugaenge/briefing.json
#   {"enabled": true, "zeit": "08:00", "kanaele": ["push"]}
# (a secret-less local config, 0600, not in Git/the package). The installer
# enables the timer only when that file exists. Without it this exits cleanly.
#
# Delivery: the ways chosen on the notifications page (mitteilungen.py, ADR-0216). It is
# inert when nobody is subscribed, so an unconfigured push stack causes no error.
# Telegram can be added as a second channel later (the bridge from ADR-0187).
#
# Dependencies: the standard library and the sibling managers only.
# Run by the timer, or by hand:  python3 scripts/jobs/briefing.py
# =============================================================================
from __future__ import annotations

import json
import os
from pathlib import Path

import erinnerungen
import mitteilungen

REPO_ROOT = Path(__file__).resolve().parents[2]
KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "briefing.json"


# --- Config (opt-in) ---------------------------------------------------------
def konfig() -> dict | None:
    """The briefing config, or None when it is absent or switched off."""
    try:
        data = json.loads(KONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not data.get("enabled"):
        return None
    data.setdefault("kanaele", ["push"])
    return data


# --- Gather what waits -------------------------------------------------------
def _sicher(fn, standard):
    """Run a source defensively: a broken source must not sink the whole briefing."""
    try:
        return fn()
    except Exception:  # noqa: BLE001 -- one missing source is not a failure
        return standard


def zusammenstellen() -> dict:
    """Collect the open items into counts and a short, scannable text.

    Focus-friendly: the most important number first, then a few concrete titles,
    never a wall of text. Returns {titel, text, posten} so callers/tests can see
    both the message and the raw counts.
    """
    offen = _sicher(lambda: erinnerungen.offene_aenderungen("iphone"), [])
    listen = _sicher(erinnerungen.listen, {}) or {}
    # ADR-0178: current snapshots wrap rows and a timestamp in a dictionary.
    # Continue accepting a plain list from earlier adapters.
    offene_aufgaben = 0
    for eintraege in (listen.values() if isinstance(listen, dict) else []):
        if isinstance(eintraege, dict):
            eintraege = eintraege.get("eintraege")
        if isinstance(eintraege, list):
            offene_aufgaben += sum(1 for e in eintraege
                                   if not (isinstance(e, dict) and e.get("erledigt")))

    posten = {"vorschlaege": len(offen), "aufgaben": offene_aufgaben}

    # Build a short message. Lead with the one thing that needs a decision
    # (open proposals), then the open-tasks count. Keep it scannable.
    zeilen: list[str] = []
    if offen:
        n = len(offen)
        zeilen.append("📋 1 offener Vorschlag wartet auf dich" if n == 1
                      else f"📋 {n} offene Vorschläge warten auf dich")
        for e in offen[:3]:
            titel = str(e.get("titel") or e.get("liste") or "?")
            zeilen.append(f"• {titel}")
    if offene_aufgaben:
        zeilen.append(f"✅ {offene_aufgaben} offene Aufgabe{'' if offene_aufgaben == 1 else 'n'}")
    if not zeilen:
        zeilen.append("Nichts Offenes – freier Kopf. 🙂")

    titel = "Fokus-Briefing"
    text = "\n".join(zeilen)
    return {"titel": titel, "text": text, "posten": posten}


# --- Deliver -----------------------------------------------------------------
def senden() -> dict:
    """Send today's briefing on the configured channels. Inert without config."""
    cfg = konfig()
    if cfg is None:
        return {"gesendet": False, "grund": "nicht konfiguriert"}
    inhalt = zusammenstellen()
    ergebnis: dict = {"gesendet": True, "posten": inhalt["posten"], "kanaele": {}}
    if "push" in cfg.get("kanaele", []):
        # Tapping the push shows its full text (nachricht.html); one tag so a new briefing
        # replaces the previous one instead of stacking.
        ergebnis["kanaele"]["push"] = _sicher(
            lambda: mitteilungen.senden("fokus", inhalt["titel"], inhalt["text"], url="/nachricht", tag="fokus-briefing"),
            {"fehler": "push nicht verfügbar"})
    return ergebnis


def main() -> int:
    erg = senden()
    # One line for the service log; no secrets.
    print(json.dumps(erg, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
