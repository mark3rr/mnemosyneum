#!/usr/bin/env python3
"""Generates the Alexa voice model (interactionModels/custom/de-DE.json, ADR-0114).

Why a generator: AMAZON.SearchQuery (free question) requires a carrier phrase
before the slot, and Alexa only delivers the text AFTER it. So that
the bridge can reassemble the complete question, there is one intent per question word
(Frage_was, Frage_wie, …). The list of question words
exists exactly once: TRAEGER in alexa/bruecke/alexa_bruecke.py -- it is
imported here, so both sides always stay the same.

Usage:   python3 alexa/skill-package/erzeugen.py [--aufrufname mnemo]
Writes interactionModels/custom/de-DE.json and a copy for the dashboard
(services/system/mnemo-tools/dashboard/alexa-sprachmodell.json, not in
Git). The page /alexa-sprachmodell.html in the dashboard explains the model and
copies it via button -- JSON itself has no comments, Amazon's editor
rejects any addition. Then paste it in the Alexa Developer Console under
Build -> Interaction Model -> JSON Editor, "Save" and "Build skill".
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "bruecke"))
# Only the list is needed -- the import pulls in rag/core, which is always present
# on the server.
from alexa_bruecke import TRAEGER  # noqa: E402

ZIEL = HIER / "interactionModels" / "custom" / "de-DE.json"
DASHBOARD_KOPIE = HIER.parents[1] / "services" / "system" / "mnemo-tools" / "dashboard" / "alexa-sprachmodell.json"


# First words the bridge doesn't prepend again (TRAEGER value ""):
# example sentences for Alexa per key.
OHNE_FRAGEWORT = {
    "frage": ["frage {frage}", "frag {frage}", "sag mir {frage}", "ich möchte wissen {frage}",
              "suche {frage}", "such nach {frage}"],
    # Articles: Alexa swallows "nach" in "frage Mnemo nach der …" (see the bridge)
    "artikel": ["der {frage}", "die {frage}", "das {frage}", "den {frage}", "dem {frage}"],
}


def frage_intents() -> list[dict]:
    intents = []
    for name, wort in TRAEGER.items():
        # With a question word exactly one example sentence ("was {frage}"), otherwise the table above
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
            # "weiter": fetches an answer that took longer than the Alexa time limit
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
    # ensure_ascii: umlauts as escapes (ä for ä) etc. -- when copying from the browser into the
    # Developer Console, UTF-8 was otherwise read as Latin-1 ("erzÃ¤hl", build error
    # "invalid characters", 2026-11-14). Alexa correctly interprets the escapes as ä.
    inhalt = json.dumps(modell(a.aufrufname), ensure_ascii=True, indent=2) + "\n"
    ZIEL.write_text(inhalt)
    if DASHBOARD_KOPIE.parent.is_dir():          # only on the server, where the dashboard lives
        DASHBOARD_KOPIE.write_text(inhalt)
        DASHBOARD_KOPIE.chmod(0o644)             # the proxy reads as a different user
    print(f"geschrieben: {ZIEL} ({len(TRAEGER)} Frage-Intents, Aufrufname '{a.aufrufname}')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
