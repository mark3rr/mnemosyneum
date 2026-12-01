"""Night shift task: RAG quality check with a fixed question catalog (ADR-0107).

Asks the search the same questions every night (core.search, WITHOUT private
content -- the catalog only asks about public project documentation) and
measures whether the expected source is among the first 5 hits:
  trefferquote  share of questions with the expected source in the top 5
  mrr           mean reciprocal rank (1 = always rank 1)
  score         mean similarity of the best hit
Result per run as a line in generated/nachtschicht/rag-trend.jsonl. If
the hit rate drops more than 15 percentage points below the median of the last 5
runs, a push message is sent (e.g. after a broken index run).

Catalog: scripts/nachtschicht/rag_fragen.json -- {"frage", "erwartet": [sub-
strings of source_uri or title]}. Deliberately only questions about docs/wiki,
so it works the same in every installation.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import hilfen

from rag import core  # noqa: E402

KATALOG = Path(__file__).resolve().parents[1] / "rag_fragen.json"
TREND = hilfen.REPO / "generated" / "nachtschicht" / "rag-trend.jsonl"
WARN_ABFALL = 0.15

AUFGABE = {
    # *_en: English texts for the night shift page's language switch (ADR-0136)
    "titel_en": 'RAG quality check',
    "beschreibung_en": 'Fixed question catalog against the search: hit rate, rank and similarity as a trend.',
    "felder_en": {'top_k': 'hits per question'},
    "titel": "RAG-Qualitätsprüfung",
    "beschreibung": "Fester Fragenkatalog gegen die Suche: Trefferquote, Rang und Ähnlichkeit als Trend.",
    "aktiv": True,
    "budget_minuten": 15,
    "einstellungen": {"top_k": 5},
    "felder": {"top_k": "Treffer je Frage"},
}


def letzte_laeufe(n: int = 20) -> list[dict]:
    if not TREND.exists():
        return []
    zeilen = TREND.read_text().splitlines()[-n:]
    return [json.loads(z) for z in zeilen if z.strip()]


def ausfuehren(ctx) -> dict:
    fragen = json.loads(KATALOG.read_text())
    top_k = int(ctx.cfg.get("top_k", 5))
    t0 = time.time()
    raenge, scores, details = [], [], []
    for f in fragen:
        ctx.pruefen()
        treffer = core.search(f["frage"], top_k=top_k, include_private=False)
        rang = next((i + 1 for i, h in enumerate(treffer)
                     if any(e.lower() in (h.source_uri + " " + h.title).lower() for e in f["erwartet"])), 0)
        raenge.append(rang)
        scores.append(treffer[0].score if treffer else 0.0)
        details.append({"frage": f["frage"][:60], "rang": rang})
    eintrag = {
        "zeit": int(time.time()),
        "fragen": len(fragen),
        "trefferquote": round(sum(1 for r in raenge if r) / len(raenge), 3),
        "mrr": round(sum(1 / r for r in raenge if r) / len(raenge), 3),
        "score": round(statistics.mean(scores), 3),
        "dauer_s": round(time.time() - t0, 1),
        "verfehlt": [d["frage"] for d in details if not d["rang"]],
    }
    vorher = letzte_laeufe(5)
    if not ctx.probelauf:
        TREND.parent.mkdir(parents=True, exist_ok=True)
        with TREND.open("a") as fh:
            fh.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
    meldung = (f"Trefferquote {eintrag['trefferquote']:.0%}, MRR {eintrag['mrr']:.2f}, "
               f"Score {eintrag['score']:.2f} ({len(fragen)} Fragen)")
    if vorher:
        median = statistics.median(v["trefferquote"] for v in vorher)
        if eintrag["trefferquote"] < median - WARN_ABFALL:
            hilfen.push("RAG-Qualität gesunken", f"{eintrag['trefferquote']:.0%} statt üblich {median:.0%} -- Index prüfen",
                        tag="rag-pruefung")
            meldung += f" -- WARNUNG: Median vorher {median:.0%}"
    return {"fertig": True, "meldung": meldung}
