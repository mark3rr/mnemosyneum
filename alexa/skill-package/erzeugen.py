#!/usr/bin/env python3
"""Erzeugt das Alexa-Sprachmodell (interactionModels/custom/de-DE.json, ADR-0114).

Warum ein Generator: AMAZON.SearchQuery (freie Frage) verlangt vor dem
Platzhalter eine Trägerphrase, und Alexa liefert nur den Text DANACH. Damit
die Brücke die Frage vollständig zusammensetzen kann, gibt es je Fragewort
einen eigenen Intent (Frage_was, Frage_wie, …). Die Liste der Fragewörter
steht genau einmal: TRAEGER in alexa/bruecke/alexa_bruecke.py -- hier wird
sie importiert, beide Seiten bleiben so immer gleich.

Aufruf:  python3 alexa/skill-package/erzeugen.py [--aufrufname mnemo]
Schreibt interactionModels/custom/de-DE.json und eine Kopie fürs Dashboard
(services/system/mnemo-tools/dashboard/alexa-sprachmodell.json, nicht in
Git). Die Seite /alexa-sprachmodell.html im Dashboard erklärt das Modell und
kopiert es per Knopf -- JSON selbst kennt keine Kommentare, Amazons Editor
lehnt jeden Zusatz ab. Danach in der Alexa Developer Console unter
Build -> Interaction Model -> JSON Editor einfügen, "Save" und "Build skill".
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "bruecke"))
# Nur die Liste wird gebraucht -- der Import zieht rag/core mit, das ist auf dem
# Server immer vorhanden.
from alexa_bruecke import TRAEGER  # noqa: E402

ZIEL = HIER / "interactionModels" / "custom" / "de-DE.json"
DASHBOARD_KOPIE = HIER.parents[1] / "services" / "system" / "mnemo-tools" / "dashboard" / "alexa-sprachmodell.json"


# Anfangswörter, die die Brücke nicht wieder voranstellt (TRAEGER-Wert ""):
# je Schlüssel die Beispielsätze für Alexa.
OHNE_FRAGEWORT = {
    "frage": ["frage {frage}", "frag {frage}", "sag mir {frage}", "ich möchte wissen {frage}",
              "suche {frage}", "such nach {frage}"],
    # Artikel: Alexa schluckt "nach" in "frage Mnemo nach der …" (siehe Brücke)
    "artikel": ["der {frage}", "die {frage}", "das {frage}", "den {frage}", "dem {frage}"],
}


def frage_intents() -> list[dict]:
    intents = []
    for name, wort in TRAEGER.items():
        # Mit Fragewort genau ein Beispielsatz ("was {frage}"), sonst die Tabelle oben
        beispiele = [f"{wort} {{frage}}"] if wort else OHNE_FRAGEWORT[name]
        intents.append({"name": f"Frage_{name}", "slots": [{"name": "frage", "type": "AMAZON.SearchQuery"}],
                        "samples": beispiele})
    return intents


def modell(aufrufname: str) -> dict:
    return {"interactionModel": {"languageModel": {
        "invocationName": aufrufname,
        "intents": [
            {"name": "AMAZON.CancelIntent", "samples": []},
            {"name": "AMAZON.HelpIntent", "samples": []},
            {"name": "AMAZON.StopIntent", "samples": []},
            {"name": "AMAZON.NavigateHomeIntent", "samples": []},
            {"name": "AMAZON.YesIntent", "samples": []},
            {"name": "AMAZON.NoIntent", "samples": []},
            {"name": "AMAZON.FallbackIntent", "samples": []},
            # "weiter": holt eine Antwort ab, die länger als das Alexa-Zeitlimit brauchte
            {"name": "WeiterIntent", "slots": [], "samples": ["weiter", "und", "sag es mir", "erzähl", "los",
                                                              "fertig", "und jetzt", "ich höre"]},
            *frage_intents(),
        ],
        "types": [],
    }}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--aufrufname", default="mnemo", help="Aufrufname, z. B. 'mnemo' (kurz, leicht zu sprechen)")
    a = ap.parse_args()
    ZIEL.parent.mkdir(parents=True, exist_ok=True)
    # ensure_ascii: Umlaute als Ersatzzeichen (\u00e4 für ä) usw. -- beim Kopieren aus dem Browser in die
    # Developer Console wurde UTF-8 sonst als Latin-1 gelesen ("erzÃ¤hl", Build-Fehler
    # "invalid characters", 14.11.2026). Alexa wertet die Ersatzzeichen korrekt als ä aus.
    inhalt = json.dumps(modell(a.aufrufname), ensure_ascii=True, indent=2) + "\n"
    ZIEL.write_text(inhalt)
    if DASHBOARD_KOPIE.parent.is_dir():          # nur auf dem Server, wo das Dashboard liegt
        DASHBOARD_KOPIE.write_text(inhalt)
        DASHBOARD_KOPIE.chmod(0o644)             # der Proxy liest als anderer Benutzer
    print(f"geschrieben: {ZIEL} ({len(TRAEGER)} Frage-Intents, Aufrufname '{a.aufrufname}')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
