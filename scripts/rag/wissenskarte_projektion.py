#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- projection of the semantic knowledge map (ADR-0122)
# -----------------------------------------------------------------------------
# What:  reads the embeddings (with payload) of all Qdrant collections, forms
#        one mean vector per knowledge object (average over its chunk points),
#        reduces these object vectors to 2D and writes a compact
#        map to generated/wissenskarte.json. The dashboard page
#        (wissenskarte.html) loads ONLY this finished JSON -- computing happens here,
#        the page computes nothing live.
#
# Where/how it runs:
#        Lightweight and at night: hooked in as a night shift task
#        (scripts/nachtschicht/aufgaben/wissenskarte.py, ADR-0107) OR via a
#        systemd timer. Manually:  python3 scripts/rag/wissenskarte_projektion.py
#        Aborting at any time is harmless: writing only happens at the end,
#        atomically (tmp + replace); a partial run leaves no half file.
#
# Dependencies:
#        - numpy (always present) -> PCA fallback without further packages
#        - optionally umap-learn or scikit-learn for nicer projections
#        - rag.core: QDRANT_URL, SAMMLUNGEN, is_private (single source of truth)
#
# Decision: ADR-0122 (semantic knowledge map as a dashboard tile).
# Runtime data: generated/wissenskarte.json is gitignored -- NOT in the package.
# =============================================================================
from __future__ import annotations

# --- Section: imports and paths ----------------------------------------------
import json
import sys
import time
from pathlib import Path

import numpy as np
import requests

# rag.core provides QDRANT_URL/SAMMLUNGEN/the private rule. Depending on whether this
# script runs as part of the rag package or with rag/ directly on the path.
try:
    from rag import core
except Exception:  # noqa: BLE001 -- rag/ lies directly next to this file
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from rag import core

REPO_ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"
AUSGABE = REPO_ROOT / "generated" / "wissenskarte.json"

# How many points are fetched from Qdrant per scroll page. 1000 keeps the
# single response small enough (about 8 MB JSON with 1024-dim vectors) and gets by
# with a good 120 requests for ~120k points.
SCROLL_SEITE = 1000
# Short summary for hover/panel -- the page should stay small, not
# carry the complete summary.
KURZ_MAX = 180
SCHEMA_VERSION = 1


# --- Section: read active knowledge objects and sources ----------------------
def _aktive_objekte() -> dict:
    """id -> metadata per ACTIVE knowledge object (status == "active").

    Only objects whose file exists and is active get onto the map --
    so superseded or deleted objects disappear, even
    if their Qdrant points still linger briefly (they are only removed by
    core.remove_superseded_points())."""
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
    """last_wissensobjekt_id -> {source_id, quelle_url}. The source is uniquely
    linked to the object via its field last_wissensobjekt_id
    (1:1, checked in practice). If a source is missing, the object still stays on
    the map -- only refreshing is then not possible."""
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


# --- Section: average vectors per object from Qdrant -------------------------
def _vektoren_sammeln(objekte: dict) -> tuple[list[str], np.ndarray, dict]:
    """Streams all points of all collections and forms the mean of its chunk
    vectors per knowledge object (one point per object on the map).

    Memory stays small: per object only a running vector sum + counter
    (~2000 objects x 1024 floats), not all ~120k chunk vectors at once.
    """
    summe: dict[str, np.ndarray] = {}
    zahl: dict[str, int] = {}
    punkt_id: dict[str, str] = {}  # one representative Qdrant point per object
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
                if oid not in objekte:       # skip superseded/unknown objects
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


# --- Section: dimensionality reduction to 2D ---------------------------------
def _auf_2d(matrix: np.ndarray) -> tuple[np.ndarray, str]:
    """Reduces the object vectors to 2D. Prefers UMAP (best local
    structure), then t-SNE (scikit-learn), finally PCA via numpy -- the latter
    needs no extra packages and is therefore always available. Returns:
    (coordinates Nx2, name of the method used)."""
    n = matrix.shape[0]
    if n < 3:
        # Too few points for a meaningful projection -- just fan them out.
        return np.column_stack([np.arange(n), np.zeros(n)]).astype(float), "trivial"

    try:
        import umap  # type: ignore
        reducer = umap.UMAP(n_components=2, metric="cosine", random_state=42)
        return reducer.fit_transform(matrix), "umap"
    except Exception:  # noqa: BLE001 -- not installed or runtime error -> next fallback
        pass

    try:
        from sklearn.manifold import TSNE  # type: ignore
        perplexity = max(5, min(30, (n - 1) // 3))
        tsne = TSNE(n_components=2, metric="cosine", init="pca",
                    perplexity=perplexity, random_state=42)
        return tsne.fit_transform(matrix), "tsne"
    except Exception:  # noqa: BLE001
        pass

    # PCA via the singular value decomposition of the centered data (numpy only).
    zentriert = matrix - matrix.mean(axis=0, keepdims=True)
    _u, _s, vt = np.linalg.svd(zentriert, full_matrices=False)
    return zentriert @ vt[:2].T, "pca"


def _normieren(koord: np.ndarray) -> np.ndarray:
    """Scale both axes independently to [0, 1] -- the page then simply scales the
    coordinates up to the canvas size, independent of the
    method."""
    out = koord.astype(float).copy()
    for achse in range(out.shape[1]):
        spalte = out[:, achse]
        lo, hi = float(spalte.min()), float(spalte.max())
        out[:, achse] = (spalte - lo) / (hi - lo) if hi > lo else 0.5
    return out


# --- Section: assemble and write the map -------------------------------------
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
    tmp.replace(AUSGABE)            # atomic -- the page never sees half a file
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
