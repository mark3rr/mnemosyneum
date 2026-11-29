"""Nachtschicht-Aufgabe: lange Quellen mit Abschnitts-Zusammenfassungen aufwerten (ADR-0107).

Problem (docs/TODO.md "Riesen-Chat verwässert die Suche"): Ein importierter
Chat mit ~39 000 Absätzen macht über ein Drittel des Index aus. Jeder Absatz
ist ein eigener Chunk -- einzeln oft nichtssagend ("ok, danke", Codezeilen),
in Summe aber so zahlreich, dass er bei fachfremden Fragen oben auftaucht.

Lösung hier: Für jedes aktive Wissensobjekt ab N Absätzen wird der Text in
Abschnitte zu je ~40 Absätzen geteilt; das lokale Modell schreibt je Abschnitt
3-6 sachliche Sätze. Diese Zusammenfassungen kommen als ZUSÄTZLICHE Punkte in
dieselbe Qdrant-Sammlung (Payload "art": "abschnitts_zusammenfassung",
gleiche knowledge_object_id) -- dicht an Begriffen, gut auffindbar, und
expand_context() holt beim Treffer den Originaltext dazu. Die Original-Chunks
bleiben unverändert.

Regeln:
  - Privat (ADR-0106): jeder Punkt bekommt "privat" nach core.is_private(obj);
    bei jedem Lauf wird der Merker aller schon aufgewerteten Objekte neu
    gesetzt (Tags/Thema können sich ändern). Privat bleibt also privat.
  - Idempotent: Punkt-IDs sind aus Objekt-ID + Abschnittsnummer abgeleitet;
    Fortschritt je Objekt in generated/nachtschicht/aufwerten/<id>.json
    (nur Nummern + Prüfsumme, keine Texte). Ändert sich die Quelle (andere
    Prüfsumme), beginnt das Objekt von vorn; ersetzte Objekte entfernt
    core.remove_superseded_points() samt dieser Punkte.
  - Abbruchfest: nach jedem Abschnitt gespeichert, ctx.pruefen() vor jedem.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import hilfen

from rag import core  # noqa: E402  (hilfen ergänzt sys.path)

REPO = hilfen.REPO
FORTSCHRITT = REPO / "generated" / "nachtschicht" / "aufwerten"
ART = "abschnitts_zusammenfassung"
MAX_ZEICHEN = 7000           # Abschnittstext für das Modell (≈ 2 000 Token, passt in num_ctx 8192)

AUFGABE = {
    "titel": "Wissen aufwerten",
    "beschreibung": "Lange Chats/Quellen in Abschnitte teilen und je Abschnitt eine Zusammenfassung als zusätzlichen Such-Chunk anlegen.",
    "aktiv": True,
    "budget_minuten": 150,
    "einstellungen": {"min_absaetze": 300, "absaetze_pro_abschnitt": 40, "modell": "qwen3:8b"},
    "felder": {"min_absaetze": "ab wie vielen Absätzen (Chunks)", "absaetze_pro_abschnitt": "Absätze je Abschnitt",
               "modell": "Ollama-Modell"},
}

PROMPT = ("Fasse den folgenden Abschnitt eines längeren Dokuments für eine Suchmaschine zusammen. "
          "Schreibe 3 bis 6 sachliche Sätze auf Deutsch: Worum geht es, welche konkreten Begriffe, Geräte, "
          "Namen, Zahlen oder Ergebnisse kommen vor? Keine Einleitung, keine Bewertung, keine Aufzählungszeichen.\n\n"
          "Dokument: {titel}\nAbschnitt {nr} von {gesamt}\n\n---\n{text}\n---")


# --- Kandidaten und Abschnitte --------------------------------------------------------
def kandidaten(min_absaetze: int) -> list[tuple[int, Path]]:
    liste = []
    for pfad in core.discover_knowledge_objects():
        try:
            obj = json.loads(pfad.read_text())
        except (OSError, ValueError):
            continue
        n = len(obj.get("chunks", []))
        # "generiert": maschinell geschriebene Objekte (z. B. Sicherheitslage,
        # ADR-0111) ändern sich laufend -- Zusammenfassungen wären sofort veraltet
        if "generiert" in obj.get("tags", []):
            continue
        if obj.get("status") != "superseded" and n >= min_absaetze:
            liste.append((n, pfad))
    return sorted(liste, reverse=True)                # größte zuerst: dort wirkt es am meisten


def abschnitte(chunks: list[str], je: int) -> list[tuple[int, int]]:
    """Abschnitte als (erster, letzter+1) Chunk-Index: höchstens je Absätze bzw. MAX_ZEICHEN."""
    grenzen, start, laenge = [], 0, 0
    for i, c in enumerate(chunks):
        if i > start and (i - start >= je or laenge + len(c) > MAX_ZEICHEN):
            grenzen.append((start, i))
            start, laenge = i, 0
        laenge += len(c)
    if start < len(chunks):
        grenzen.append((start, len(chunks)))
    return grenzen


# --- Qdrant ---------------------------------------------------------------------------
def _qdrant(methode: str, pfad: str, daten: dict) -> dict:
    import requests
    r = requests.request(methode, f"{core.QDRANT_URL}{pfad}", json=daten, timeout=120)
    r.raise_for_status()
    return r.json()


def _filter(obj_id: str) -> dict:
    return {"must": [{"key": "knowledge_object_id", "match": {"value": obj_id}}, {"key": "art", "match": {"value": ART}}]}


def anzahl_punkte(sammlung: str, obj_id: str) -> int:
    return int(_qdrant("POST", f"/collections/{sammlung}/points/count", {"filter": _filter(obj_id), "exact": True})
               .get("result", {}).get("count", 0))


def privat_angleichen(private_themen: set) -> int:
    """Privat-Merker aller aufgewerteten Objekte nach der aktuellen Regel setzen."""
    n = 0
    for f in FORTSCHRITT.glob("*.json"):
        st = json.loads(f.read_text())
        pfad = Path(st.get("pfad", ""))
        if not pfad.exists():
            continue
        obj = json.loads(pfad.read_text())
        privat = core.is_private(obj, private_themen)
        _qdrant("POST", f"/collections/{obj['sammlung']}/points/payload",
                {"filter": _filter(obj["id"]), "payload": {"privat": privat, "tags": obj.get("tags", []),
                                                           "topics": obj.get("topics", [])}})
        n += 1
    return n


# --- Ein Objekt ------------------------------------------------------------------------
def objekt_aufwerten(ctx, pfad: Path, private_themen: set) -> tuple[int, bool]:
    """Liefert (neue Abschnitte, Objekt fertig)."""
    obj = json.loads(pfad.read_text())
    quelle = core.resolve_uri(obj.get("document_ref") or obj.get("source", {}).get("uri") or "")
    if not quelle or not quelle.exists():
        return 0, True
    roh = quelle.read_bytes()
    pruefsumme = hashlib.sha256(roh).hexdigest()
    chunks = core.chunk_text(roh.decode("utf-8", "replace"))
    gespeichert = obj.get("chunks", [])
    if len(chunks) != len(gespeichert):
        return 0, True                                 # Quelle neu, aber noch nicht neu kuratiert -> später
    grenzen = abschnitte(chunks, int(ctx.cfg.get("absaetze_pro_abschnitt", 40)))
    datei = FORTSCHRITT / f"{obj['id'][:150]}.json"
    st = json.loads(datei.read_text()) if datei.exists() else {}
    if st.get("pruefsumme") != pruefsumme or st.get("gesamt") != len(grenzen):
        st = {"pruefsumme": pruefsumme, "gesamt": len(grenzen), "fertig": [], "pfad": str(pfad)}
    elif len(st["fertig"]) == len(grenzen):
        # Gegenprobe: liegen die Punkte wirklich in Qdrant (z. B. nach Neuaufbau des Index)?
        if anzahl_punkte(obj["sammlung"], obj["id"]) >= len(grenzen):
            return 0, True
        st["fertig"] = []
    privat = core.is_private(obj, private_themen)
    erledigt = set(st["fertig"])
    neu = 0
    for nr, (a, b) in enumerate(grenzen):
        if nr in erledigt:
            continue
        ctx.pruefen()
        ctx.fortschritt(f"{obj.get('title', obj['id'])[:50]}: Abschnitt {nr + 1}/{len(grenzen)}")
        text = "\n\n".join(chunks[a:b])[:MAX_ZEICHEN]
        zusammenfassung = hilfen.ollama(ctx.cfg.get("modell", "qwen3:8b"),
                                        PROMPT.format(titel=obj.get("title", ""), nr=nr + 1, gesamt=len(grenzen), text=text))
        if len(zusammenfassung) < 40:
            continue                                   # leere/kaputte Antwort: nächster Lauf versucht es erneut
        inhalt = f"[Abschnittszusammenfassung {nr + 1}/{len(grenzen)}, Absätze {a + 1}–{b}] {zusammenfassung}"
        chunk_id = f"{obj['id']}#abschnitt-{nr + 1:04d}"
        vektor = core.embed([inhalt])[0]
        _qdrant("PUT", f"/collections/{obj['sammlung']}/points", {"points": [{
            "id": core._point_id(chunk_id), "vector": vektor,
            "payload": {"knowledge_object_id": obj["id"], "sammlung": obj["sammlung"], "title": obj.get("title", ""),
                        "summary": obj.get("summary", ""), "chunk_id": chunk_id,
                        "sequence": gespeichert[a].get("sequence", a), "chunk_text": inhalt,
                        "source_uri": obj.get("document_ref") or obj.get("source", {}).get("uri"),
                        "topics": obj.get("topics", []), "tags": obj.get("tags", []), "privat": privat,
                        "importance": obj.get("importance"), "source_checksum": pruefsumme, "art": ART}}]})
        st["fertig"].append(nr)
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(json.dumps(st))
        neu += 1
        if ctx.probelauf and neu >= 2:
            return neu, False                          # Probelauf: zwei Abschnitte genügen als Nachweis
    return neu, len(st["fertig"]) >= len(grenzen)


def ausfuehren(ctx) -> dict:
    t0 = time.time()
    FORTSCHRITT.mkdir(parents=True, exist_ok=True)
    private_themen = core.private_topic_ids()
    core.ensure_payload_indexes()
    try:                                               # Index auf "art" für schnelle Zählungen/Filter
        for s in core.SAMMLUNGEN:
            _qdrant("PUT", f"/collections/{s}/index", {"field_name": "art", "field_schema": "keyword"})
    except Exception:  # noqa: BLE001 -- Sammlung fehlt o. ä.: Zählung geht auch ohne Index
        pass
    angeglichen = privat_angleichen(private_themen)
    gesamt_neu, offen = 0, 0
    for _n, pfad in kandidaten(int(ctx.cfg.get("min_absaetze", 300))):
        neu, fertig = objekt_aufwerten(ctx, pfad, private_themen)
        gesamt_neu += neu
        offen += 0 if fertig else 1
        if ctx.probelauf and neu:
            break
    return {"fertig": offen == 0, "meldung": f"{gesamt_neu} Abschnitte zusammengefasst in {time.time() - t0:.0f}s, "
            f"{offen} Objekte noch offen, Privat-Merker bei {angeglichen} Objekten abgeglichen"}
