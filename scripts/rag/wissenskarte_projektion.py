#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- Projektion der semantischen Wissenskarte (ADR-0122)
# -----------------------------------------------------------------------------
# Was:   Liest die Embeddings (samt Payload) aller Qdrant-Sammlungen, bildet je
#        Wissensobjekt einen mittleren Vektor (Mittel ueber seine Chunk-Punkte),
#        reduziert diese Objekt-Vektoren auf 2D und schreibt eine kompakte
#        Karte nach generated/wissenskarte.json. Die Dashboard-Seite
#        (wissenskarte.html) laedt NUR dieses fertige JSON -- hier wird gerechnet,
#        die Seite rechnet nichts live.
#
# Wo/Wie laeuft es:
#        Leichtgewichtig und nachts: eingehaengt als Nachtschicht-Aufgabe
#        (scripts/nachtschicht/aufgaben/wissenskarte.py, ADR-0107) ODER per
#        systemd-Timer. Manuell:  python3 scripts/rag/wissenskarte_projektion.py
#        Abbruch zu jeder Zeit ist ungefaehrlich: geschrieben wird erst am Ende,
#        atomar (tmp + replace); ein Teil-Lauf hinterlaesst keine halbe Datei.
#
# Abhaengigkeiten:
#        - numpy (immer vorhanden) -> PCA-Fallback ohne weitere Pakete
#        - optional umap-learn bzw. scikit-learn fuer schoenere Projektionen
#        - rag.core: QDRANT_URL, SAMMLUNGEN, is_private (eine Quelle der Wahrheit)
#
# Entscheidung: ADR-0122 (semantische Wissenskarte als Dashboard-Kachel).
# Laufzeitdaten: generated/wissenskarte.json ist gitignored -- NICHT ins Paket.
# =============================================================================
from __future__ import annotations

# --- Abschnitt: Importe und Pfade --------------------------------------------
import json
import sys
import time
from pathlib import Path

import numpy as np
import requests

# rag.core liefert QDRANT_URL/SAMMLUNGEN/Privat-Regel. Je nachdem, ob dieses
# Skript als Teil des rag-Pakets oder mit rag/ direkt auf dem Pfad laeuft.
try:
    from rag import core
except Exception:  # noqa: BLE001 -- rag/ liegt direkt neben dieser Datei
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from rag import core

REPO_ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"
AUSGABE = REPO_ROOT / "generated" / "wissenskarte.json"

# Wie viele Punkte pro Scroll-Seite aus Qdrant geholt werden. 1000 haelt die
# einzelne Antwort klein genug (ca. 8 MB JSON bei 1024-dim-Vektoren) und kommt
# bei ~120k Punkten mit gut 120 Anfragen aus.
SCROLL_SEITE = 1000
# Kurzfassung fuers Hover/Panel -- die Seite soll klein bleiben, nicht die
# komplette Zusammenfassung tragen.
KURZ_MAX = 180
SCHEMA_VERSION = 1


# --- Abschnitt: aktive Wissensobjekte und Quellen einlesen -------------------
def _aktive_objekte() -> dict:
    """id -> Metadaten je AKTIVEM Wissensobjekt (status == "active").

    Nur Objekte, deren Datei existiert und aktiv ist, kommen auf die Karte --
    so verschwinden abgeloeste ("superseded") oder geloeschte Objekte, auch
    wenn ihre Qdrant-Punkte noch kurz nachhaengen (sie werden erst von
    core.remove_superseded_points() entfernt)."""
    objekte: dict[str, dict] = {}
    for sammlung in core.SAMMLUNGEN:
        d = KNOWLEDGE_DIR / sammlung
        if not d.is_dir():
            continue
        for f in d.glob("*.json"):
            try:
                o = json.loads(f.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            if o.get("status") and o.get("status") != "active":
                continue
            objekte[o["id"]] = {
                "titel": o.get("title", o["id"]),
                "thema": (o.get("topics") or [sammlung])[0],
                "wichtigkeit": o.get("importance") or "medium",
                "zusammenfassung_kurz": _kurz(o.get("summary", "")),
                "sammlung": sammlung,
                "privat": core.is_private(o),
            }
    return objekte


def _quellen_nach_objekt() -> dict:
    """last_wissensobjekt_id -> {source_id, quelle_url}. Die Quelle ist ueber
    ihr Feld last_wissensobjekt_id eindeutig mit dem Objekt verknuepft
    (1:1, real geprueft). Fehlt eine Quelle, bleibt das Objekt trotzdem auf
    der Karte -- nur Auffrischen ist dann nicht moeglich."""
    ergebnis: dict[str, dict] = {}
    if not SOURCES_DIR.is_dir():
        return ergebnis
    for f in SOURCES_DIR.glob("*.json"):
        try:
            s = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        oid = s.get("last_wissensobjekt_id")
        if not oid:
            continue
        ergebnis[oid] = {
            "source_id": s.get("id") or f.stem,
            "quelle_url": s.get("origin_url") or s.get("uri") or "",
        }
    return ergebnis


def _kurz(text: str) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= KURZ_MAX else text[: KURZ_MAX - 1].rstrip() + "…"


# --- Abschnitt: Vektoren je Objekt aus Qdrant mitteln ------------------------
def _vektoren_sammeln(objekte: dict) -> tuple[list[str], np.ndarray, dict]:
    """Streamt alle Punkte aller Sammlungen und bildet je Wissensobjekt den
    Mittelwert seiner Chunk-Vektoren (ein Punkt pro Objekt auf der Karte).

    Speicher bleibt klein: pro Objekt nur eine laufende Vektorsumme + Zaehler
    (~2000 Objekte x 1024 floats), nicht alle ~120k Chunk-Vektoren auf einmal.
    """
    summe: dict[str, np.ndarray] = {}
    zahl: dict[str, int] = {}
    punkt_id: dict[str, str] = {}  # ein repraesentativer Qdrant-Punkt je Objekt
    for sammlung in core.SAMMLUNGEN:
        naechste = None
        while True:
            koerper = {
                "limit": SCROLL_SEITE,
                "with_payload": ["knowledge_object_id"],
                "with_vector": True,
            }
            if naechste is not None:
                koerper["offset"] = naechste
            try:
                r = requests.post(
                    f"{core.QDRANT_URL}/collections/{sammlung}/points/scroll",
                    json=koerper, timeout=120,
                )
                r.raise_for_status()
            except requests.exceptions.RequestException as exc:
                sys.stderr.write(f"[wissenskarte] {sammlung}: Scroll fehlgeschlagen: {exc}\n")
                break
            ergebnis = r.json().get("result", {})
            for p in ergebnis.get("points", []):
                oid = (p.get("payload") or {}).get("knowledge_object_id")
                if oid not in objekte:       # abgeloeste/unbekannte Objekte ueberspringen
                    continue
                vec = p.get("vector")
                if not vec:
                    continue
                v = np.asarray(vec, dtype=np.float64)
                if oid in summe:
                    summe[oid] += v
                    zahl[oid] += 1
                else:
                    summe[oid] = v
                    zahl[oid] = 1
                    punkt_id[oid] = str(p.get("id"))
            naechste = ergebnis.get("next_page_offset")
            if naechste is None:
                break

    ids = sorted(summe.keys())
    if not ids:
        return [], np.empty((0, 0)), {}
    matrix = np.vstack([summe[i] / zahl[i] for i in ids])
    return ids, matrix, punkt_id


# --- Abschnitt: Dimensionsreduktion auf 2D -----------------------------------
def _auf_2d(matrix: np.ndarray) -> tuple[np.ndarray, str]:
    """Reduziert die Objekt-Vektoren auf 2D. Bevorzugt UMAP (beste lokale
    Struktur), dann t-SNE (scikit-learn), zuletzt PCA ueber numpy -- Letzteres
    braucht keine Zusatzpakete und ist damit immer verfuegbar. Rueckgabe:
    (koordinaten Nx2, name des verwendeten Verfahrens)."""
    n = matrix.shape[0]
    if n < 3:
        # Zu wenige Punkte fuer eine sinnvolle Projektion -- einfach auffaechern.
        return np.column_stack([np.arange(n), np.zeros(n)]).astype(float), "trivial"

    try:
        import umap  # type: ignore
        reducer = umap.UMAP(n_components=2, metric="cosine", random_state=42)
        return reducer.fit_transform(matrix), "umap"
    except Exception:  # noqa: BLE001 -- nicht installiert oder Laufzeitfehler -> naechster Fallback
        pass

    try:
        from sklearn.manifold import TSNE  # type: ignore
        perplexity = max(5, min(30, (n - 1) // 3))
        tsne = TSNE(n_components=2, metric="cosine", init="pca",
                    perplexity=perplexity, random_state=42)
        return tsne.fit_transform(matrix), "tsne"
    except Exception:  # noqa: BLE001
        pass

    # PCA ueber die Singulaerwertzerlegung der zentrierten Daten (numpy-only).
    zentriert = matrix - matrix.mean(axis=0, keepdims=True)
    _u, _s, vt = np.linalg.svd(zentriert, full_matrices=False)
    return zentriert @ vt[:2].T, "pca"


def _normieren(koord: np.ndarray) -> np.ndarray:
    """Beide Achsen unabhaengig auf [0, 1] skalieren -- die Seite rechnet die
    Koordinaten dann einfach auf die Canvas-Groesse hoch, unabhaengig vom
    Verfahren."""
    out = koord.astype(float).copy()
    for achse in range(out.shape[1]):
        spalte = out[:, achse]
        lo, hi = float(spalte.min()), float(spalte.max())
        out[:, achse] = (spalte - lo) / (hi - lo) if hi > lo else 0.5
    return out


# --- Abschnitt: Karte zusammensetzen und schreiben ---------------------------
def projektion_bauen() -> dict:
    objekte = _aktive_objekte()
    quellen = _quellen_nach_objekt()
    ids, matrix, punkt_id = _vektoren_sammeln(objekte)
    if not ids:
        raise RuntimeError("keine Vektoren in Qdrant gefunden -- ist der Index gebaut?")

    roh, methode = _auf_2d(matrix)
    koord = _normieren(roh)

    punkte = []
    themen: set[str] = set()
    for i, oid in enumerate(ids):
        meta = objekte[oid]
        q = quellen.get(oid, {})
        themen.add(meta["thema"])
        punkte.append({
            "id": oid,
            "x": round(float(koord[i, 0]), 4),
            "y": round(float(koord[i, 1]), 4),
            "thema": meta["thema"],
            "wichtigkeit": meta["wichtigkeit"],
            "titel": meta["titel"],
            "zusammenfassung_kurz": meta["zusammenfassung_kurz"],
            "quelle_url": q.get("quelle_url", ""),
            "wissensobjekt_id": oid,
            "source_id": q.get("source_id", ""),
            "privat": meta["privat"],
            "qdrant": {"collection": meta["sammlung"], "point_id": punkt_id.get(oid, "")},
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "erzeugt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "methode": methode,
        "anzahl": len(punkte),
        "themen": sorted(themen),
        "objekte": punkte,
    }


def schreiben(karte: dict) -> Path:
    AUSGABE.parent.mkdir(parents=True, exist_ok=True)
    tmp = AUSGABE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(karte, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(AUSGABE)            # atomar -- die Seite sieht nie eine halbe Datei
    return AUSGABE


def main() -> int:
    t0 = time.time()
    karte = projektion_bauen()
    pfad = schreiben(karte)
    dauer = time.time() - t0
    sys.stderr.write(
        f"[wissenskarte] {karte['anzahl']} Objekte, Verfahren {karte['methode']}, "
        f"{dauer:.1f}s -> {pfad.relative_to(REPO_ROOT)}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
