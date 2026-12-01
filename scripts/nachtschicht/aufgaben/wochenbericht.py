"""Night shift task: weekly report (ADR-0107), default: Sundays.

Content:
  - Knowledge: new sources of the last 7 days (per topic; titles only of NON-
    private sources, private ones are only counted -- ADR-0106)
  - Health (only if data exists): activities, hours, kilometers,
    steps, resting heart rate, sleep -- this week against the week before
  - System: disks, failed units, containers, package build,
    night shift metrics (RAG trend, enrichment, test service)
Storage: generated/nachtschicht/berichte/wochenbericht-<YYYY-Www>.md (0600,
not versioned, NOT in the wiki -- contains health data). Readable on the
page /nachtschicht (with API key). Push: one line without health values.
Idempotent: one report per calendar week; a second run overwrites it,
the push message only goes out once.
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import time
from datetime import date, timedelta
from pathlib import Path

import hilfen
import zustand

from rag import core  # noqa: E402

REPO = hilfen.REPO
ORDNER = REPO / "generated" / "nachtschicht" / "berichte"

AUFGABE = {
    # *_en: English texts for the night shift page's language switch (ADR-0136)
    "titel_en": 'Weekly report',
    "beschreibung_en": "What's new in the knowledge, health trends (if data exists) and system state as a private report + push.",
    "felder_en": {'gesundheit': 'include the health part'},
    "titel": "Wochenbericht",
    "beschreibung": "Neues im Wissen, Gesundheitstrends (falls Daten) und Systemzustand als privater Bericht + Push.",
    "aktiv": True,
    "wochentage": [7],
    "budget_minuten": 10,
    "einstellungen": {"gesundheit": True},
    "felder": {"gesundheit": "Gesundheitsteil aufnehmen"},
}


# --- Building blocks -------------------------------------------------------------------
def wissen(seit: float) -> tuple[list[str], str]:
    private_themen = core.private_topic_ids()
    neu = []
    for f in (REPO / "knowledge" / "sources").glob("*.json"):
        if f.stat().st_mtime < seit:
            continue
        try:
            q = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        neu.append(q)
    privat = [q for q in neu if core.is_private(q, private_themen)]
    oeffentlich = [q for q in neu if q not in privat]
    je_thema: dict[str, int] = {}
    for q in neu:
        for t in q.get("topics") or ["ohne Thema"]:
            je_thema[t] = je_thema.get(t, 0) + 1
    zeilen = [f"- **{len(neu)} neue oder geänderte Quellen** ({len(privat)} privat)"]
    zeilen += [f"  - {t}: {n}" for t, n in sorted(je_thema.items(), key=lambda x: -x[1])[:8]]
    if oeffentlich:
        zeilen.append("- Beispiele:")
        zeilen += [f"  - {q.get('name', q.get('id'))[:90]}" for q in oeffentlich[:12]]
    return zeilen, f"{len(neu)} neue Quellen"


def gesundheit() -> list[str]:
    try:
        import health_manager as hm
        nutzer = hm.users()
    except Exception:  # noqa: BLE001
        return []
    zeilen = []
    heute = date.today()
    for uid in nutzer:
        with hm.as_user(uid):
            s = hm.summary(days=14)
        if not s.get("workouts") and not s.get("daily"):
            continue
        grenze = (heute - timedelta(days=6)).isoformat()

        def woche(rows, diese: bool):
            return [r for r in rows if (r["start"][:10] >= grenze) == diese]

        def mittel(metrik: str, diese: bool):
            werte = [v for d, v in s.get("daily", {}).get(metrik, []) if (d >= grenze) == diese and v is not None]
            return statistics.mean(werte) if werte else None

        w_neu, w_alt = woche(s.get("workouts", []), True), woche(s.get("workouts", []), False)

        def std(rows):
            return sum((r.get("duration_s") or 0) for r in rows) / 3600

        def km(rows):
            return sum((r.get("distance_m") or 0) for r in rows) / 1000

        zeilen.append(f"- Aktivitäten: {len(w_neu)} (Vorwoche {len(w_alt)}), {std(w_neu):.1f} h (Vorwoche {std(w_alt):.1f} h), "
                      f"{km(w_neu):.0f} km (Vorwoche {km(w_alt):.0f} km)")
        for metrik, name, fmt in (("steps", "Schritte/Tag", "{:.0f}"), ("resting_hr", "Ruhepuls", "{:.0f}"),
                                  ("sleep_h", "Schlaf (h)", "{:.1f}"), ("hrv_ms", "HRV (ms)", "{:.0f}")):
            neu, alt = mittel(metrik, True), mittel(metrik, False)
            if neu is not None:
                zeilen.append(f"- {name}: {fmt.format(neu)}" + (f" (Vorwoche {fmt.format(alt)})" if alt is not None else ""))
    return zeilen


def system() -> tuple[list[str], bool]:
    import system_stats
    zeilen, ok = [], True
    for name, pfad in system_stats.DISKS:
        try:
            u = shutil.disk_usage(pfad)
        except OSError:
            continue
        pct = 100 * u.used / u.total
        ok &= pct < 85
        zeilen.append(f"- Datenträger {name}: {pct:.0f} % belegt, {u.free / 1e12:.2f} TB frei")
    fehl = subprocess.run(["systemctl", "--failed", "--no-legend", "--plain"], capture_output=True, text=True).stdout.split("\n")
    fehl = [z.split()[0] for z in fehl if z.strip()]
    ok &= not fehl
    zeilen.append(f"- Fehlgeschlagene Dienste: {', '.join(fehl) if fehl else 'keine'}")
    c = system_stats._containers()
    ok &= c["healthy"] == c["total"]
    zeilen.append(f"- Container: {c['healthy']}/{c['total']} gesund")
    status = REPO / "generated" / "release" / "last-build.status"
    if status.exists():
        zeilen.append(f"- Installationspaket: {status.read_text().split()[0]}")
    return zeilen, ok


def nachtschicht_kennzahlen() -> list[str]:
    zeilen = []
    trend = REPO / "generated" / "nachtschicht" / "rag-trend.jsonl"
    if trend.exists():
        laeufe = [json.loads(z) for z in trend.read_text().splitlines()[-7:] if z.strip()]
        if laeufe:
            verlauf = " → ".join(f"{x['trefferquote']:.0%}" for x in laeufe)
            zeilen.append(f"- RAG-Prüfung: zuletzt {laeufe[-1]['trefferquote']:.0%} Trefferquote, Woche: {verlauf}")
    z = zustand.lesen()
    for aid, st in sorted(z.get("aufgaben", {}).items()):
        letzte = (st.get("letzte") or [{}])[0]
        if letzte:
            zeilen.append(f"- {aid}: {letzte.get('ergebnis')} – {letzte.get('meldung', '')[:100]}")
    return zeilen


# --- Report ------------------------------------------------------------------------------
def ausfuehren(ctx) -> dict:
    jahr, kw, _ = date.today().isocalendar()
    name = f"wochenbericht-{jahr}-W{kw:02d}.md"
    seit = time.time() - 7 * 86400
    w_zeilen, w_kurz = wissen(seit)
    ctx.pruefen()
    g_zeilen = gesundheit() if ctx.cfg.get("gesundheit", True) else []
    s_zeilen, sys_ok = system()
    teile = [f"# Wochenbericht KW {kw}/{jahr}", "", f"*Erstellt von der Nachtschicht am {time.strftime('%d.%m.%Y %H:%M')} – privat.*",
             "", "## Wissen", "", *w_zeilen, ""]
    if g_zeilen:
        teile += ["## Gesundheit", "", *g_zeilen, ""]
    teile += ["## System", "", *s_zeilen, "", "## Nachtschicht", "", *(nachtschicht_kennzahlen() or ["- noch keine Läufe"]), ""]
    text = "\n".join(teile)
    if ctx.probelauf:
        ctx.log("Probelauf -- Bericht:\n" + text)
        return {"fertig": True, "meldung": f"Probelauf: {len(text)} Zeichen"}
    ORDNER.mkdir(parents=True, exist_ok=True)
    datei = ORDNER / name
    schon_gemeldet = datei.exists()
    datei.write_text(text)
    os.chmod(datei, 0o600)
    if not schon_gemeldet:
        hilfen.push(f"Wochenbericht KW {kw}", f"{w_kurz} · System {'ok' if sys_ok else 'mit Hinweisen'} · Details in der App",
                    url="/nachtschicht#bericht", tag="wochenbericht")
    return {"fertig": True, "meldung": f"{name}: {w_kurz}, System {'ok' if sys_ok else 'mit Hinweisen'}"
            + (", mit Gesundheitsteil" if g_zeilen else "")}
