#!/usr/bin/env python3
"""Night shift -- make good use of the server's idle times (ADR-0107).

A systemd timer (mnemosyneum-nachtschicht.timer, every 10 min) starts
"tick". The runner only works within the time window (default 01:00-06:00) and only
when the server is really free (bedingungen.py). Then it runs the
enabled tasks in the configured order -- each task with
a time budget per night, weekdays and clean abort as soon as someone needs the
server. Unfinished tasks continue at the next tick
(the same night or the next): every task is idempotent.

Usage:
  nachtschicht.py tick                         (timer)
  nachtschicht.py jetzt [--aufgabe ID] [--ohne-bedingungen] [--probelauf]
                                               ("start once now" -- without time window
                                                and weekday; conditions apply, except
                                                with --ohne-bedingungen)
  nachtschicht.py stopp                        (end running work cleanly)
  nachtschicht.py status                       (state as JSON)

Dependencies: only the standard library + PyYAML; the tasks use
scripts/rag/core.py, scripts/jobs/push_notify.py, health_manager.py, faster-whisper.
Configuration: config/mnemo/nachtschicht.json (page /nachtschicht of the Job API).
"""
from __future__ import annotations

import argparse
import fcntl
import json
import sys
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

import bedingungen  # noqa: E402
import konfiguration  # noqa: E402
import zustand  # noqa: E402
from aufgaben import REGISTRY  # noqa: E402

SPERRE = zustand.ORDNER / ".runner.lock"
PRUEF_ABSTAND_S = 20            # expensive checks (systemctl, Ollama, SQLite) at most every 20 s


class Abbruch(Exception):
    """The task must stop now (user active, budget/window over, stop)."""


# --- Time window -------------------------------------------------------------------
def _minuten(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def im_fenster(fenster: dict, jetzt: datetime | None = None) -> bool:
    jetzt = jetzt or datetime.now()
    t, start, ende = jetzt.hour * 60 + jetzt.minute, _minuten(fenster["start"]), _minuten(fenster["ende"])
    return start <= t < ende if start < ende else (t >= start or t < ende)   # across midnight


def fenster_ende(fenster: dict, jetzt: datetime | None = None) -> datetime:
    jetzt = jetzt or datetime.now()
    e = _minuten(fenster["ende"])
    ende = jetzt.replace(hour=e // 60, minute=e % 60, second=0, microsecond=0)
    return ende if ende > jetzt else ende + timedelta(days=1)


def naechster_start(fenster: dict, jetzt: datetime | None = None) -> datetime:
    jetzt = jetzt or datetime.now()
    s = _minuten(fenster["start"])
    start = jetzt.replace(hour=s // 60, minute=s % 60, second=0, microsecond=0)
    return start if start > jetzt else start + timedelta(days=1)


def nacht_schluessel(fenster: dict, jetzt: datetime | None = None) -> str:
    """Datum, an dem das aktuelle Fenster begann (z. B. 23:00-05:00: um 02:00 = gestern)."""
    jetzt = jetzt or datetime.now()
    start, t = _minuten(fenster["start"]), jetzt.hour * 60 + jetzt.minute
    if _minuten(fenster["ende"]) < start and t < start:
        jetzt -= timedelta(days=1)
    return jetzt.date().isoformat()


# --- Context every task gets ----------------------------------------------------------
class Kontext:
    def __init__(self, aufgabe: dict, cfg: dict, deadline: float, ohne_bedingungen: bool, probelauf: bool):
        self.cfg = aufgabe              # settings of this task
        self.global_cfg = cfg
        self.deadline = deadline
        self.ohne_bedingungen = ohne_bedingungen
        self.probelauf = probelauf
        self._geprueft = 0.0

    def restzeit(self) -> float:
        return self.deadline - time.time()

    def pruefen(self) -> None:
        """Called regularly by tasks; raises Abbruch when they must stop."""
        if zustand.STOP.exists():
            raise Abbruch("angehalten (Stopp-Knopf)")
        if time.time() >= self.deadline:
            raise Abbruch("Zeitbudget bzw. Fenster zu Ende")
        # ADR-0208: a live voice/terminal question must free the GPU as soon as the
        # current section ends -- so the owner's first question never waits out a
        # whole night-shift batch. Reading the activity file's mtime is cheap, so
        # this check is NOT behind the 20 s throttle that guards the expensive
        # systemctl/Ollama/SQLite checks below.
        if not self.ohne_bedingungen:
            grenze = float(self.global_cfg["pausen"].get("nutzer_inaktiv_minuten", 20))
            vor_ask = bedingungen.ask_aktiv_vor_minuten()
            if grenze > 0 and vor_ask is not None and vor_ask < grenze:
                raise Abbruch(f"pausiert: Sprach-/Terminal-Anfrage aktiv (vor {vor_ask:.0f} min)")
        if self.ohne_bedingungen or time.time() - self._geprueft < PRUEF_ABSTAND_S:
            return
        self._geprueft = time.time()
        grund = bedingungen.blockiert(self.global_cfg["pausen"], zustand.lesen().get("eigene_modelle", {}),
                                      beim_start=False)
        if grund:
            raise Abbruch(f"pausiert: {grund}")

    def fortschritt(self, text: str) -> None:
        zustand.setzen(meldung=text[:200])

    @staticmethod
    def log(text: str) -> None:
        print(f"[nachtschicht] {text}", flush=True)


# --- Running one task -----------------------------------------------------------------
def aufgabe_ausfuehren(a: dict, cfg: dict, nacht: str, fenster_bis: float | None,
                       ohne_bedingungen: bool, probelauf: bool) -> str:
    """Returns "ok", "abgebrochen" or "fehler" (and logs the run)."""
    aid = a["id"]
    vorher = zustand.aufgabe(zustand.lesen(), aid)
    verbraucht = vorher.get("verbraucht_s", 0) if vorher.get("nacht") == nacht else 0
    budget_ende = time.time() + max(60, a["budget_minuten"] * 60 - verbraucht)
    deadline = min(budget_ende, fenster_bis) if fenster_bis else budget_ende
    ctx = Kontext(a, cfg, deadline, ohne_bedingungen, probelauf)
    start = time.time()
    zustand.setzen(status="laeuft", aufgabe=aid, grund="", meldung="", seit=start)
    ctx.log(f"Start: {aid}")
    try:
        ergebnis = REGISTRY[aid].ausfuehren(ctx) or {}
        art, meldung, fertig = "ok", str(ergebnis.get("meldung", "")), bool(ergebnis.get("fertig", True))
    except Abbruch as ab:
        art, meldung, fertig = "abgebrochen", str(ab), False
    except Exception as exc:  # noqa: BLE001 -- one broken task must not hold up the others
        traceback.print_exc()
        art, meldung, fertig = "fehler", f"{type(exc).__name__}: {exc}", True   # don't repeat in a loop
    zustand.lauf_eintragen(aid, start, art, meldung, nacht, fertig and not probelauf)
    ctx.log(f"Ende: {aid} -> {art} ({meldung[:120]})")
    return art


# --- Commands -----------------------------------------------------------------------------
def _sperre():
    zustand.ORDNER.mkdir(parents=True, exist_ok=True)
    f = open(SPERRE, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def tick() -> int:
    cfg = konfiguration.laden()
    fenster = cfg["fenster"]
    if not cfg["aktiv"]:
        zustand.setzen(status="aus", aufgabe="", grund="ausgeschaltet")
        return 0
    if not im_fenster(fenster):
        zustand.setzen(status="wartet", aufgabe="", grund="außerhalb des Zeitfensters",
                       naechstes_fenster=naechster_start(fenster).timestamp())
        return 0
    sperre = _sperre()
    if sperre is None:
        return 0                                          # a run is already active
    with sperre:
        zustand.STOP.unlink(missing_ok=True)
        nacht = nacht_schluessel(fenster)
        heute = datetime.now().isoweekday()
        fenster_bis = fenster_ende(fenster).timestamp()
        for a in cfg["aufgaben"]:
            st = zustand.aufgabe(zustand.lesen(), a["id"])
            heute_schon = st.get("nacht") == nacht
            if not a["aktiv"] or heute not in a["wochentage"]:
                continue
            if heute_schon and (st.get("fertig") or st.get("verbraucht_s", 0) >= a["budget_minuten"] * 60):
                continue
            grund = bedingungen.blockiert(cfg["pausen"], zustand.lesen().get("eigene_modelle", {}), beim_start=True)
            if grund:
                zustand.setzen(status="pausiert", aufgabe="", grund=grund)
                return 0
            if aufgabe_ausfuehren(a, cfg, nacht, fenster_bis, False, False) == "abgebrochen":
                z = zustand.lesen()
                letzte = (zustand.aufgabe(z, a["id"]).get("letzte") or [{}])[0].get("meldung", "")
                zustand.setzen(status="pausiert" if "pausiert" in letzte else "wartet", aufgabe="", grund=letzte)
                return 0
        zustand.setzen(status="fertig", aufgabe="", grund="alle Aufgaben dieser Nacht erledigt",
                       naechstes_fenster=naechster_start(fenster).timestamp())
    return 0


def jetzt(nur: str | None, ohne_bedingungen: bool, probelauf: bool) -> int:
    """'Jetzt einmal starten': ohne Zeitfenster/Wochentag/"heute schon erledigt"."""
    cfg = konfiguration.laden()
    sperre = _sperre()
    if sperre is None:
        print("Nachtschicht läuft bereits.")
        return 1
    with sperre:
        zustand.STOP.unlink(missing_ok=True)
        nacht = nacht_schluessel(cfg["fenster"])
        for a in cfg["aufgaben"]:
            if nur and a["id"] != nur:
                continue
            if not nur and not a["aktiv"]:
                continue
            if not ohne_bedingungen:
                grund = bedingungen.blockiert(cfg["pausen"], zustand.lesen().get("eigene_modelle", {}), beim_start=True)
                if grund:
                    zustand.setzen(status="pausiert", aufgabe="", grund=grund)
                    print(f"Nicht gestartet: {grund}")
                    return 2
            # Manual runs don't count against the night budget: own key
            if aufgabe_ausfuehren(a, cfg, "manuell-" + nacht, None, ohne_bedingungen, probelauf) == "abgebrochen":
                break
        status = "wartet" if not im_fenster(cfg["fenster"]) else "fertig"
        zustand.setzen(status=status, aufgabe="", grund="manueller Lauf beendet",
                       naechstes_fenster=naechster_start(cfg["fenster"]).timestamp())
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Nachtschicht (ADR-0107)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tick")
    j = sub.add_parser("jetzt")
    j.add_argument("--aufgabe", choices=list(REGISTRY))
    j.add_argument("--ohne-bedingungen", action="store_true")
    j.add_argument("--probelauf", action="store_true", help="Aufgaben schreiben nichts Dauerhaftes (wo unterstützt)")
    sub.add_parser("stopp")
    sub.add_parser("status")
    a = ap.parse_args()
    if a.cmd == "tick":
        return tick()
    if a.cmd == "jetzt":
        return jetzt(a.aufgabe, a.ohne_bedingungen, a.probelauf)
    if a.cmd == "stopp":
        zustand.ORDNER.mkdir(parents=True, exist_ok=True)
        zustand.STOP.touch()
        print("Stopp angefordert -- die laufende Aufgabe endet beim nächsten Prüfpunkt.")
        return 0
    print(json.dumps({"konfiguration": konfiguration.laden(), "zustand": zustand.lesen()}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
