#!/usr/bin/env python3
"""Zweisprachigkeit prüfen: fehlen englische Fassungen oder sind sie veraltet? (ADR-0133)

Regel (AGENTS.md, "Alles zweisprachig"): Jeder veröffentlichte deutsche
Wiki-Artikel hat eine englische Fassung unter docs/en/wiki/<gleicher Pfad>.
Die deutsche Fassung ist die Referenz; ist sie laut Git neuer als die
englische, gilt die Übersetzung als veraltet.

Geprüft werden nur die Wiki-Ordner, die ins Installationspaket kommen
(gleiche Positivliste wie scripts/install/build-release.sh) -- private
Artikel (Sprintberichte, eigene Hardware) brauchen keine Übersetzung.

Aufruf:
  scripts/check-uebersetzungen.py          Übersicht, Exit 1 bei Lücken
  scripts/check-uebersetzungen.py --kurz   nur Zahlen (für mnemo doctor)
Abhängigkeiten: git, Standardbibliothek.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DE = REPO / "docs" / "wiki"
EN = REPO / "docs" / "en" / "wiki"
# Wie INCLUDE in build-release.sh: nur diese Ordner sind öffentlich
OEFFENTLICH = ("00-einstieg", "02-dienste", "03-wissenssystem", "04-betrieb", "06-mnemo", "07-sprache-ueberall")
# Einzeldateien, die nicht übersetzt werden müssen: Vorlage und Artikel, die
# build-release.sh ausschließt (EXCLUDE_RE dort)
AUSNAHMEN = {"VORLAGE.md", "webspace-design.md"}
PRIVAT_LISTE = REPO / "scripts" / "install" / "release-private.txt"


def privat(relpfad: str) -> bool:
    """Steht der Artikel auf der Liste privater Projekte (nicht im Paket)?"""
    import re
    if not PRIVAT_LISTE.exists():
        return False
    muster = [z.strip() for z in PRIVAT_LISTE.read_text().splitlines() if z.strip() and not z.startswith("#")]
    return any(re.search(m, relpfad) for m in muster)


def letzte_aenderung(pfad: Path) -> int:
    """Zeitpunkt des letzten Commits, der die Datei berührt (0 = unversioniert)."""
    r = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%ct", "--", str(pfad)],
                       capture_output=True, text=True)
    return int(r.stdout.strip() or 0)


def main(argv: list[str]) -> int:
    fehlend, veraltet, gesamt = [], [], 0
    dateien = [DE / "README.md"] + [f for o in OEFFENTLICH for f in sorted((DE / o).glob("*.md"))]
    for de in dateien:
        if de.name in AUSNAHMEN or privat(str(de.relative_to(REPO))):
            continue
        gesamt += 1
        en = EN / de.relative_to(DE)
        if not en.exists():
            fehlend.append(de.relative_to(REPO))
        elif letzte_aenderung(de) > letzte_aenderung(en):
            veraltet.append(de.relative_to(REPO))
    if "--kurz" in argv:
        print(f"{gesamt - len(fehlend) - len(veraltet)}/{gesamt} übersetzt, {len(fehlend)} fehlen, {len(veraltet)} veraltet")
    else:
        for f in fehlend:
            print(f"FEHLT     {f}")
        for f in veraltet:
            print(f"VERALTET  {f}  (deutsche Fassung neuer)")
        print(f"\n{gesamt - len(fehlend) - len(veraltet)} von {gesamt} Artikeln aktuell übersetzt.")
    return 1 if (fehlend or veraltet) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
