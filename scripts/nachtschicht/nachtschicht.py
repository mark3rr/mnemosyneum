#!/usr/bin/env python3
"""Nachtschicht -- Ruhezeiten des Servers sinnvoll nutzen (ADR-0107).

Ein systemd-Timer (mnemosyneum-nachtschicht.timer, alle 10 min) startet
"tick". Der Runner arbeitet nur im Zeitfenster (Standard 01:00-06:00) und nur,
wenn der Server wirklich frei ist (bedingungen.py). Dann führt er die
aktivierten Aufgaben in der konfigurierten Reihenfolge aus -- je Aufgabe mit
Zeitbudget pro Nacht, Wochentagen und sauberem Abbruch, sobald jemand den
Server braucht. Nicht fertig gewordene Aufgaben machen beim nächsten Tick
(derselben Nacht oder der nächsten) weiter: jede Aufgabe ist idempotent.

Aufruf:
  nachtschicht.py tick                         (Timer)
  nachtschicht.py jetzt [--aufgabe ID] [--ohne-bedingungen] [--probelauf]
                                               ("jetzt einmal starten" -- ohne Zeitfenster
                                                und Wochentag; Bedingungen gelten, außer
                                                mit --ohne-bedingungen)
  nachtschicht.py stopp                        (laufende Arbeit sauber beenden)
  nachtschicht.py status                       (Zustand als JSON)

Abhängigkeiten: nur Standardbibliothek + PyYAML; die Aufgaben nutzen
scripts/rag/core.py, scripts/jobs/push_notify.py, health_manager.py, faster-whisper.
Konfiguration: config/mnemo/nachtschicht.json (Seite /nachtschicht der Job API).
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
PRUEF_ABSTAND_S = 20            # teure Prüfungen (systemctl, Ollama, SQLite) höchstens alle 20 s


class Abbruch(Exception):
    """Aufgabe muss jetzt aufhören (Nutzer aktiv, Budget/Fenster zu Ende, Stopp)."""


# --- Zeitfenster -------------------------------------------------------------------
def _minuten(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def im_fenster(fenster: dict, jetzt: datetime | None = None) -> bool:
    jetzt = jetzt or datetime.now()
    t, start, ende = jetzt.hour * 60 + jetzt.minute, _minuten(fenster["start"]), _minuten(fenster["ende"])
    return start <= t < ende if start < ende else (t >= start or t < ende)   # über Mitternacht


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


# --- Kontext, den jede Aufgabe bekommt ------------------------------------------------
class Kontext:
    def __init__(self, aufgabe: dict, cfg: dict, deadline: float, ohne_bedingungen: bool, probelauf: bool):
        self.cfg = aufgabe              # Einstellungen dieser Aufgabe
        self.global_cfg = cfg
        self.deadline = deadline
        self.ohne_bedingungen = ohne_bedingungen
        self.probelauf = probelauf
        self._geprueft = 0.0

    def restzeit(self) -> float:
        return self.deadline - time.time()

    def pruefen(self) -> None:
        """Von Aufgaben regelmäßig aufzurufen; wirft Abbruch, wenn aufgehört werden muss."""
        if zustand.STOP.exists():
            raise Abbruch("angehalten (Stopp-Knopf)")
        if time.time() >= self.deadline:
            raise Abbruch("Zeitbudget bzw. Fenster zu Ende")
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


# --- Eine Aufgabe ausführen -----------------------------------------------------------
def aufgabe_ausfuehren(a: dict, cfg: dict, nacht: str, fenster_bis: float | None,
                       ohne_bedingungen: bool, probelauf: bool) -> str:
    """Liefert "ok", "abgebrochen" oder "fehler" (und protokolliert den Lauf)."""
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
    except Exception as exc:  # noqa: BLE001 -- eine kaputte Aufgabe darf die anderen nicht aufhalten
        traceback.print_exc()
        art, meldung, fertig = "fehler", f"{type(exc).__name__}: {exc}", True   # nicht in Schleife wiederholen
    zustand.lauf_eintragen(aid, start, art, meldung, nacht, fertig and not probelauf)
    ctx.log(f"Ende: {aid} -> {art} ({meldung[:120]})")
    return art


# --- Befehle ------------------------------------------------------------------------------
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
        return 0                                          # ein Lauf ist schon aktiv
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
            # Manuelle Läufe zählen nicht gegen das Nacht-Budget: eigener Schlüssel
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
