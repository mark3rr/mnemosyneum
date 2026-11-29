"""Mnemosyneum RAG core (ADR-0036, Sprint 011).

The single, shared implementation of embedding computation, Qdrant
indexing, and retrieval -- used identically by `mnemo rag`/`ask`/
`search` (as a plain import) and by the Open WebUI Filter function
(bind-mounted into the openwebui container, see
docs/architecture/RAG-RETRIEVAL.md). Kept dependency-free (stdlib +
`requests` only, both already available everywhere this module runs)
specifically so it can be imported unmodified in both contexts without
a parallel implementation drifting out of sync.

Architecture (docs/architecture/RAG-RETRIEVAL.md):
  query -> embed (Ollama /api/embed, all-minilm) -> Qdrant search
  (per-Sammlung collection) -> Knowledge Object lookup -> context

Chunking mirrors the Knowledge Pipeline Controller's own algorithm
exactly (workflows/Knowledge-Pipeline-Controller.json, prepareChunks)
so a Wissensobjekt's stored chunk metadata (id/sequence/token_count)
matches what this module re-derives from the source document at
embedding time -- chunk text itself is never stored in a Wissensobjekt
(ADR-0021: "Chunks are derived data"), so it must be reconstructed the
same way every time.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import requests

# Optionales externes Antwort-Modell (lokal bleibt Standard, Fallback in
# answer()/answer_stream()). Import defensiv: je nachdem, ob dieses Modul als
# Teil des rag-Pakets oder mit rag/ direkt auf sys.path geladen wird.
try:
    from rag import externes_llm
except Exception:  # noqa: BLE001 -- rag/ liegt direkt auf dem Pfad
    import externes_llm  # type: ignore

# --- Konfiguration: Pfade, Dienste, Modelle ----------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"

OLLAMA_URL = "http://ollama:11434" if Path("/.dockerenv").exists() else "http://localhost:11434"
QDRANT_URL = "http://qdrant:6333" if Path("/.dockerenv").exists() else "http://localhost:6333"
# ADR-0088: bge-m3 (multilingual, 1024 dims, long context) instead of the
# English-centric all-minilm (384 dims, ~256-token window) -- most of the
# knowledge base is German. Runs on the CPU (num_gpu 0): at 1.1 GB it does
# not fit next to qwen3:8b on the 6 GB GTX 1660, and a GPU embedder would
# make Ollama swap models on every chat turn. A query embeds in ~0.13 s on
# the Ryzen 5 5600G, bulk indexing at ~13 chunks/s.
EMBEDDING_MODEL = "bge-m3"
VECTOR_SIZE = 1024
EMBED_OPTIONS = {"num_gpu": 0, "num_thread": 4}  # ADR-0091: 4 von 12 Threads -- leiser, GPU ist ohnehin der Engpass
EMBED_BATCH = 32
UPSERT_BATCH = 256  # ADR-0089

SAMMLUNGEN = [
    "tech", "health", "recipes", "outdoor", "bikepacking",
    "cycling", "it", "homeautomation", "general",
]

# --- Privat-Filter (ADR-0106) ------------------------------------------------
# ADR-0106: Privat-Merker durchsetzen. Ein Wissensobjekt ist privat, wenn
# es den Tag "privat" traegt oder zu einem Thema mit diesem Tag gehoert
# (ADR-0082) -- ausser es traegt ausdruecklich den Tag "oeffentlich"
# (z. B. allgemeine Fachrecherche in einem privaten Thema). Ergebnis
# landet als Payload-Feld "privat" (bool) in jedem Qdrant-Punkt;
# search() schliesst private Punkte aus, solange der Aufrufer nicht
# ausdruecklich include_private=True setzt (nur fuer den Eigentuemer).
PRIVATE_TAG = "privat"
PUBLIC_TAG = "oeffentlich"
TOPICS_DIR = KNOWLEDGE_DIR / "topics"


def private_topic_ids() -> set[str]:
    """Themen mit Tag "privat". Leer, wenn knowledge/ nicht lesbar ist
    (z. B. im openwebui-Container, der nur sucht, nie indexiert)."""
    ids = set()
    for f in TOPICS_DIR.glob("*.json") if TOPICS_DIR.is_dir() else []:
        try:
            t = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if PRIVATE_TAG in (t.get("tags") or []):
            ids.add(t.get("id") or f.stem)
    return ids


def is_private(obj: dict, private_topics: Optional[set] = None) -> bool:
    """Die eine Regel, ob ein Wissensobjekt (oder eine Quelle) privat ist."""
    tags = obj.get("tags") or []
    if PRIVATE_TAG in tags:
        return True
    if PUBLIC_TAG in tags:
        return False
    if private_topics is None:
        private_topics = private_topic_ids()
    return bool(set(obj.get("topics") or []) & private_topics)


def _hit_is_private(payload: dict) -> bool:
    # Zweite Verteidigungslinie nach dem Qdrant-Filter: auch Punkte, die
    # (noch) kein "privat"-Feld haben, aber den Tag tragen, fallen raus.
    return bool(payload.get("privat")) or PRIVATE_TAG in (payload.get("tags") or [])


PRIVATE_FILTER = {"must_not": [
    {"key": "privat", "match": {"value": True}},
    {"key": "tags", "match": {"value": PRIVATE_TAG}},
]}


# --- Quelldokumente auflösen und in Chunks zerlegen --------------------------
def _docs_root() -> Path:
    # Inside the openwebui container docs/ is mounted at /docs (read-only,
    # compose/ki/ollama.yml); on the host (mnemo CLI) it's the repo's own
    # docs/ directory. Same resolution problem ADR-0020's Pipeline
    # Controller already solved for its own container context.
    if Path("/docs").is_dir():
        return Path("/docs")
    return REPO_ROOT / "docs"


def resolve_uri(uri: str) -> Optional[Path]:
    if uri.startswith("docs/"):
        return _docs_root() / uri[len("docs/"):]
    return None


def chunk_text(text: str) -> list[str]:
    """Mirrors prepareChunks() in Knowledge-Pipeline-Controller.json exactly."""
    if not text:
        return []
    paragraphs = re.split(r"\n{2,}", text)
    return [p.strip() for p in paragraphs if p.strip()]


# --- Suchtreffer und Qdrant-Collections --------------------------------------
@dataclass
class Hit:
    knowledge_object_id: str
    sammlung: str
    title: str
    summary: str
    chunk_id: str
    chunk_text: str
    source_uri: str
    topics: list = field(default_factory=list)
    score: float = 0.0
    sequence: int = 0


def ensure_collections(sammlungen: Optional[list[str]] = None) -> list[str]:
    """Idempotent: creates any of the nine fixed Qdrant collections that
    don't already exist, with the vector size/distance the embedding model needs.
    Safe to call repeatedly (Qdrant returns 200 either way for PUT on an
    already-conflicting name in recent versions, but check first anyway
    to keep the log honest about what changed)."""
    created = []
    existing = {c["name"] for c in requests.get(f"{QDRANT_URL}/collections").json()["result"]["collections"]}
    for name in (sammlungen or SAMMLUNGEN):
        if name in existing:
            # ADR-0088: a collection built for another embedding model
            # (different vector size) is useless -- every search would
            # fail. Recreate it empty; the caller (index_all) refills it.
            size = (requests.get(f"{QDRANT_URL}/collections/{name}").json()["result"]
                    ["config"]["params"]["vectors"]["size"])
            if size == VECTOR_SIZE:
                continue
            requests.delete(f"{QDRANT_URL}/collections/{name}").raise_for_status()
        r = requests.put(
            f"{QDRANT_URL}/collections/{name}",
            json={"vectors": {"size": VECTOR_SIZE, "distance": "Cosine"}},
        )
        r.raise_for_status()
        created.append(name)
    ensure_payload_indexes(sammlungen)
    return created


def ensure_payload_indexes(sammlungen: Optional[list[str]] = None) -> None:
    """ADR-0106: Indizes fuer den Privat-Filter (idempotent)."""
    for name in (sammlungen or SAMMLUNGEN):
        for field_name, schema in (("privat", "bool"), ("tags", "keyword")):
            try:
                requests.put(f"{QDRANT_URL}/collections/{name}/index",
                             json={"field_name": field_name, "field_schema": schema}, timeout=60)
            except requests.exceptions.RequestException:
                pass


# --- Embeddings über Ollama --------------------------------------------------
# all-minilm's own context window is small (~256 tokens); the paragraph
# chunker (chunk_text, mirroring the Pipeline Controller) has no upper
# size bound, so a long paragraph can exceed it -- found via a real 400
# "input length exceeds the context length" error while indexing the
# very first real Wissensobjekt, not assumed in advance. A fixed
# character-count truncation turned out not to be reliable either: a
# 739-character real chunk still failed at a 1000-char cutoff, since
# Markdown-heavy German text (bullets, backticks, umlauts) tokenizes at
# a worse ratio than the ~4-chars/token estimate the Pipeline
# Controller itself uses for token_count. Truncate defensively instead:
# start at a generous character count and halve on a 400 until it fits,
# rather than trusting one guessed constant.
# (Originally for all-minilm; bge-m3 takes far longer input, but the
# halving fallback stays as a safety net.)
_EMBED_MAX_CHARS = 6000


def _embed_one(text: str) -> list[float]:
    limit = _EMBED_MAX_CHARS
    while True:
        r = requests.post(
            f"{OLLAMA_URL}/api/embed",
            json={"model": EMBEDDING_MODEL, "input": [text[:limit]], "options": EMBED_OPTIONS},
            timeout=120,
        )
        if r.status_code == 400 and limit > 20:
            limit //= 2
            continue
        r.raise_for_status()
        return r.json()["embeddings"][0]


def embed(texts: list[str]) -> list[list[float]]:
    """Embeds each text via Ollama's /api/embed, one call per text so a
    single oversized chunk's adaptive truncation (see `_embed_one`)
    never blocks the rest of the batch. Empty input list -> empty
    output list (Ollama itself errors on an empty `input`).

    ADR-0088: batches of EMBED_BATCH texts per call (CPU embedding, ~2.5x
    faster than one call per text); a batch that fails falls back to the
    per-text path with adaptive truncation."""
    out: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = [t[:_EMBED_MAX_CHARS] for t in texts[i:i + EMBED_BATCH]]
        r = requests.post(
            f"{OLLAMA_URL}/api/embed",
            json={"model": EMBEDDING_MODEL, "input": batch, "options": EMBED_OPTIONS},
            timeout=300,
        )
        if r.ok and len(r.json().get("embeddings", [])) == len(batch):
            out.extend(r.json()["embeddings"])
        else:
            out.extend(_embed_one(t) for t in texts[i:i + EMBED_BATCH])
    return out


# --- Wissensobjekte indizieren -----------------------------------------------
def _point_id(chunk_id: str) -> str:
    # Qdrant point IDs must be an unsigned int or a UUID -- derive a
    # stable UUID from the chunk id so re-indexing the same chunk
    # always overwrites the same point rather than duplicating it.
    import uuid
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def discover_knowledge_objects(sammlung: Optional[str] = None):
    dirs = [KNOWLEDGE_DIR / sammlung] if sammlung else [KNOWLEDGE_DIR / s for s in SAMMLUNGEN]
    for d in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.json")):
            yield f


def _set_meta_payload(obj: dict, sammlung: str, privat: bool) -> bool:
    """ADR-0106: nur Metadaten (inkl. "privat") der vorhandenen Punkte
    eines Objekts setzen, ohne neu einzubetten. True bei Erfolg."""
    ids = [_point_id(c["id"]) for c in obj.get("chunks", [])]
    if not ids:
        return False
    try:
        r = requests.post(
            f"{QDRANT_URL}/collections/{sammlung}/points/payload",
            json={"points": ids, "payload": {
                "title": obj.get("title", ""), "summary": obj.get("summary", ""),
                "topics": obj.get("topics", []), "tags": obj.get("tags", []),
                "importance": obj.get("importance"), "privat": privat}},
            timeout=60,
        )
        r.raise_for_status()
        return True
    except requests.exceptions.RequestException:
        return False


def index_knowledge_object(path: Path, force: bool = False, private_topics: Optional[set] = None) -> dict:
    """Indexes one Wissensobjekt's chunks into its Sammlung's Qdrant
    collection. Re-derives chunk text from the original source document
    (verifying the source's current checksum still matches the checksum
    recorded at curation time -- a changed, un-recurated source is
    skipped rather than silently indexed against stale chunk metadata).
    Idempotent per chunk: skips a chunk whose point already exists with
    the same source checksum unless force=True.
    """
    obj = json.loads(path.read_text())
    if obj.get("status") == "superseded":
        return {"id": obj["id"], "status": "skipped_superseded"}

    sammlung = obj["sammlung"]
    privat = is_private(obj, private_topics)  # ADR-0106
    source_uri = obj.get("document_ref") or obj.get("source", {}).get("uri")
    expected_checksum = obj.get("source", {}).get("checksum")

    resolved = resolve_uri(source_uri) if source_uri else None
    if not resolved or not resolved.exists():
        _set_meta_payload(obj, sammlung, privat)  # ADR-0106: alte Punkte trotzdem richtig markieren
        return {"id": obj["id"], "status": "failed_source_unreadable", "uri": source_uri}

    raw = resolved.read_bytes()
    actual_checksum = hashlib.sha256(raw).hexdigest()
    if expected_checksum and actual_checksum != expected_checksum:
        # ADR-0106: Inhalt bleibt bis zur Neukuratierung stehen, aber
        # Privat-Status/Tags der vorhandenen Punkte muessen trotzdem stimmen.
        _set_meta_payload(obj, sammlung, privat)
        return {"id": obj["id"], "status": "skipped_source_changed"}

    text = raw.decode("utf-8")
    chunks = chunk_text(text)
    stored_chunks = obj.get("chunks", [])
    if len(chunks) != len(stored_chunks):
        _set_meta_payload(obj, sammlung, privat)  # ADR-0106
        return {
            "id": obj["id"], "status": "failed_chunk_mismatch",
            "derived": len(chunks), "stored": len(stored_chunks),
        }

    # ADR-0084: the docstring always promised "skips a chunk whose point
    # already exists with the same source checksum", but nothing checked --
    # every index run re-embedded EVERY Wissensobjekt. Harmless at ~90
    # objects, but with the batch-wise pipeline (ADR-0082) indexing after
    # every 20-source batch over 800+ chat objects it made each batch
    # slower (12 -> 33 min). Skip when all points exist with this source
    # checksum and the same tags + topics (a tag/topic change, e.g.
    # privat-sync.py or moving a chat to another topic, still
    # re-indexes). Points written before this change carry no checksum and
    # are re-indexed once.
    if not force and stored_chunks:
        ids = [_point_id(c["id"]) for c in stored_chunks]
        try:
            r = requests.post(
                f"{QDRANT_URL}/collections/{sammlung}/points",
                json={"ids": ids, "with_payload": ["source_checksum", "tags", "topics", "summary", "privat"], "with_vector": False},
                timeout=30,
            )
            r.raise_for_status()
            existing = r.json().get("result", [])
        except requests.exceptions.RequestException:
            existing = []
        same_vectors = len(existing) == len(ids) and all(
            (p.get("payload") or {}).get("source_checksum") == actual_checksum for p in existing)
        if same_vectors and all(
            (p.get("payload") or {}).get("tags") == obj.get("tags", [])
            and (p.get("payload") or {}).get("topics") == obj.get("topics", [])
            # ADR-0088: a re-curation can rewrite the summary in place
            # (same id) -- the RAG context shows it, so it must refresh.
            and (p.get("payload") or {}).get("summary") == obj.get("summary", "")
            and (p.get("payload") or {}).get("privat") is privat
            for p in existing
        ):
            return {"id": obj["id"], "status": "skipped_unchanged"}
        if same_vectors:
            # ADR-0106: nur Metadaten geaendert (Tags/Thema/Privat/Summary) --
            # Payload setzen statt alle Chunks neu einzubetten (ein langer
            # Chat braucht sonst bis zu 45 min CPU, ADR-0089).
            if _set_meta_payload(obj, sammlung, privat):
                return {"id": obj["id"], "status": "payload_updated", "chunks": 0, "sammlung": sammlung}
            # sonst Fallback: unten komplett neu indexieren

    # A network/Ollama failure here previously propagated uncaught out of
    # index_knowledge_object(), aborting index_all()'s entire loop over
    # every remaining Wissensobjekt -- found via real testing (Sprint 011,
    # Aufgabe 6, "fehlerhafte Embeddings"): pointing OLLAMA_URL at an
    # unreachable port raised a bare requests.exceptions.ConnectionError.
    # One object's embedding failure must not block every other object
    # from indexing.
    try:
        vectors = embed(chunks)
    except requests.exceptions.RequestException as exc:
        return {"id": obj["id"], "status": "failed_embedding", "error": str(exc)}

    points = []
    for chunk_meta, chunk_body, vector in zip(stored_chunks, chunks, vectors):
        points.append({
            "id": _point_id(chunk_meta["id"]),
            "vector": vector,
            "payload": {
                "knowledge_object_id": obj["id"],
                "sammlung": sammlung,
                "title": obj.get("title", ""),
                "summary": obj.get("summary", ""),
                "chunk_id": chunk_meta["id"],
                "sequence": chunk_meta["sequence"],
                "chunk_text": chunk_body,
                "source_uri": source_uri,
                "topics": obj.get("topics", []),
                # ADR-0082: Tags (u. a. "privat") mitschreiben, damit Suchen spaeter filtern koennen.
                "tags": obj.get("tags", []),
                "privat": privat,  # ADR-0106: Grundlage des Privat-Filters in search()
                "importance": obj.get("importance"),
                "source_checksum": actual_checksum,  # ADR-0084: Grundlage fuers Ueberspringen
            },
        })

    # ADR-0089: upsert in slices. One imported chat has 39,167 chunks
    # (2.7 MB of text); a single PUT with 39k x 1024-dim vectors is >100 MB
    # JSON, beyond Qdrant's request limit -- the write failed, nothing was
    # stored, and every following index run re-embedded the whole chat on
    # the CPU (~45 min, fans at full speed) only to fail again.
    for i in range(0, len(points), UPSERT_BATCH):
        try:
            r = requests.put(
                f"{QDRANT_URL}/collections/{sammlung}/points",
                json={"points": points[i:i + UPSERT_BATCH]},
                timeout=120,
            )
            r.raise_for_status()
        except requests.exceptions.RequestException as exc:
            return {"id": obj["id"], "status": "failed_qdrant_write", "error": str(exc)}

    return {"id": obj["id"], "status": "indexed", "chunks": len(points), "sammlung": sammlung}


def remove_superseded_points(sammlung: Optional[str] = None) -> list[dict]:
    """Deletes Qdrant points belonging to any Wissensobjekt whose own
    status is "superseded" -- found necessary via real testing (Sprint
    013): index_all() only ever adds/updates points for active objects,
    it never removed a former object's points when a re-curation
    superseded it. A stale point lingering in Qdrant forever means
    search() can keep surfacing a superseded object's content
    indefinitely alongside (or instead of) its current replacement,
    quietly undermining "core.answer() bleibt die zentrale Wahrheit."
    Safe to call repeatedly -- deleting an already-absent point is a
    no-op as far as this function's caller is concerned."""
    results = []
    for path in discover_knowledge_objects(sammlung):
        obj = json.loads(path.read_text())
        if obj.get("status") != "superseded":
            continue
        try:
            r = requests.post(
                f"{QDRANT_URL}/collections/{obj['sammlung']}/points/delete",
                json={"filter": {"must": [{"key": "knowledge_object_id", "match": {"value": obj["id"]}}]}},
                timeout=30,
            )
            r.raise_for_status()
            results.append({"id": obj["id"], "status": "removed"})
        except requests.exceptions.RequestException as exc:
            results.append({"id": obj["id"], "status": "failed_removal", "error": str(exc)})
    return results


def index_all(sammlung: Optional[str] = None, force: bool = False) -> list[dict]:
    ensure_collections()
    results = []
    private_topics = private_topic_ids()  # einmal pro Lauf statt pro Objekt
    for path in discover_knowledge_objects(sammlung):
        results.append(index_knowledge_object(path, force=force, private_topics=private_topics))
    results.extend(remove_superseded_points(sammlung))
    return results


# --- Suche: Relevanzschwelle -------------------------------------------------
# Cosine similarity below this means "no signal at all" -- a coarse
# first-pass filter only, not a precision mechanism by itself. Real
# testing (Sprint 011, Aufgabe 6) found relevant queries scoring
# anywhere from 0.40 ("Welche TODOs sind offen?", a meta-question
# whose document is relevant but whose individual chunks are each
# about a different specific topic) up to 0.84 ("Was ist
# Mnemosyneum?"), while genuinely irrelevant real-sounding questions
# ("Was ist die Hauptstadt von Frankreich?", "Erklaere mir
# Quantenphysik") scored 0.43-0.54 -- HIGHER than the TODO question,
# because a small bi-encoder like all-minilm captures generic
# style/language overlap with this corpus's German technical text
# about as strongly as it captures real topical relevance. A single
# global threshold cannot cleanly separate these two cases -- an
# original, higher threshold (0.45) chosen from only two data points
# rejected the real TODO question while a threshold low enough to
# accept it (this value) also lets some off-topic-but-real questions
# through. The second, decisive line of defense is the LLM's own
# grounding instruction in cli.py's system prompt ("answer only from
# context, say so honestly if it doesn't answer the question") --
# confirmed directly: with weakly-relevant context injected for
# "Hauptstadt von Frankreich", qwen3:8b still correctly answered "kann
# anhand des Kontexts nicht beantwortet werden" rather than guessing.
# This threshold therefore only needs to catch true near-zero-signal
# cases (pure gibberish), not carry precision on its own.
MIN_RELEVANCE_SCORE = 0.50  # ADR-0098: kalibriert für bge-m3 (all-minilm: 0.35)


# --- Namens-/Autorentreffer (Ergänzung zur reinen Bedeutungssuche) -----------
# Die Vektorsuche versteht Bedeutung, aber keine Eigennamen: "Was sagt Dr. Muster
# zu Thema X?" findet das Video vom Kanal "DoktorMuster" nicht, weil der Name nur im
# Dateikopf steht, nie im Transkript. Darum: Autor/Kanal/Seite aus den Köpfen der
# gespeicherten Quellen lesen und bei Namensgleichheit diese Quelle gezielt
# durchsuchen und vorne einreihen.
_AUTHOR_FIELDS = re.compile(r"^(?:- Von:|author:|sitename:|uploader:|- Autor:)\s*(.+?)\s*$", re.MULTILINE)
_NAME_STOP = {"doktor", "doctor", "prof", "professor", "foundation", "wikimedia", "inc",
              "gmbh", "verlag", "redaktion", "team", "official", "channel", "kanal", "media"}
_meta_cache: dict = {"ts": 0.0, "index": {}}


def _name_tokens(text: str) -> set[str]:
    text = re.sub(r"([a-zäöü])([A-ZÄÖÜ])", r"\1 \2", text)          # DoktorMuster -> Doktor Muster
    return {w for w in re.findall(r"[a-zäöüß]{4,}", text.lower()) if w not in _NAME_STOP}


def _author_index() -> dict[str, set[str]]:
    """source_uri -> Namens-Tokens von Autor/Kanal/Seite (5 Minuten zwischengespeichert)."""
    import time as _t
    if _t.time() - _meta_cache["ts"] < 300:
        return _meta_cache["index"]
    index: dict[str, set[str]] = {}
    base = _docs_root() / "externe-quellen"
    for f in base.rglob("*.md"):
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                head = "".join(fh.readline() for _ in range(25))
        except OSError:
            continue
        names = set()
        for m in _AUTHOR_FIELDS.finditer(head):
            names |= _name_tokens(m.group(1))
        if names:
            index["docs/" + str(f.relative_to(_docs_root()))] = names
    _meta_cache.update(ts=_t.time(), index=index)
    return index


def source_author(source_uri: str) -> Optional[str]:
    """Autor/Kanal einer gespeicherten Quelle (für die Zuordnung im Kontext)."""
    path = resolve_uri(source_uri) if source_uri else None
    if not path:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = "".join(fh.readline() for _ in range(25))
    except OSError:
        return None
    m = _AUTHOR_FIELDS.search(head)
    return m.group(1).strip() if m else None


def _author_matches(query: str, limit: int = 3) -> list[str]:
    q = _name_tokens(query)
    if not q:
        return []
    return [uri for uri, names in _author_index().items() if q & names][:limit]


# --- Stichwort-Verstärkung und Quellen-Streuung ------------------------------
_QUERY_STOP = set("""
was wer wie wo wann warum wieso weshalb welche welcher welches kannst kann koennen können
konntest du dir mir mich ich wir ihr sie er es uns euch der die das den dem des ein eine einen
einem einer und oder aber auch noch schon mal bitte etwas mehr viel alles über ueber zum zur
von vom mit bei für fuer auf aus nach ist sind war hat haben gibt sagt sagen sage erzähl erzählen
erzaehlen erklären erklaeren weißt weisst wissen findest finde zeig zeige thema themen dazu davon
mnemosyneum wissensbasis wissensdatenbank datenbank meinem meiner meine mein dein deine
""".split())


# Herkunftsart als Suchwörter: "Thema X aus YouTube" / "Podcast über ..." soll die
# eingelesenen Medien finden, auch wenn das Wort selbst nicht im Transkript steht.
_KIND_WORDS = {
    "medien": "video videos youtube podcast podcasts audio medien film vortrag",
    "recherche": "recherche webseite internet artikel",
    "llm-import": "chat chatgpt unterhaltung gespräch",
    "claude-sitzungen": "claude sitzung befund",
}


def _query_terms(query: str) -> set[str]:
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", query.lower()) if w not in _QUERY_STOP}


def _keyword_boost(query: str, hits: list[Hit], weight: float = 0.12) -> None:
    """Einfache Stichwort-Ergänzung zur Bedeutungssuche (Hybrid light): Treffer,
    deren Titel/Text die inhaltstragenden Wörter der Frage wirklich enthalten,
    rücken vor; Treffer ohne jedes dieser Wörter fallen leicht zurück. Hilft bei
    knappen/kleingeschriebenen Fragen ("was kannst du thema erzählen"), bei denen
    die Vektorsuche allein auch fachfremde Chats nach vorn spülte."""
    terms = _query_terms(query)
    if not terms:
        return
    for h in hits:
        text = (h.title + " " + (h.summary or "") + " " + h.chunk_text + " "
                + _KIND_WORDS.get(_source_kind(h.source_uri), "")).lower()
        share = sum(1 for w in terms if w in text) / len(terms)
        h.score = h.score + weight * share - (0.05 if share == 0 else 0.0)


def _source_kind(uri: str) -> str:
    """Grobe Herkunft einer Quelle: medien, recherche, llm-import, claude-sitzungen, sonstige."""
    parts = uri.split("/")
    if "externe-quellen" in parts:
        i = parts.index("externe-quellen")
        if i + 2 < len(parts):
            return parts[i + 1]
        return "web"
    return "sonstige"


def _diversify(hits: list[Hit], top_k: int, per_source: int = 2, margin: float = 0.12) -> list[Hit]:
    """Vielfalt statt Wiederholung: höchstens `per_source` Abschnitte je Quelle, und
    jede Herkunftsart (Video/Podcast, Recherche, eigene Chats, ...) bekommt einen
    Platz, wenn ihr bester Treffer nah genug am Spitzenwert liegt. Vorher belegte
    eine einzige lange Webseite bei allgemeinen Fragen fast alle Plätze und z. B.
    ein gerade eingelesenes Video (Platz 27) kam nie in den Kontext."""
    if not hits:
        return hits
    count: dict[str, int] = {}
    pool = []
    for h in hits:                                  # hits ist absteigend sortiert
        if count.get(h.source_uri, 0) < per_source:
            count[h.source_uri] = count.get(h.source_uri, 0) + 1
            pool.append(h)
    best = pool[0].score
    chosen, kinds = [], set()
    for h in pool:                                  # bester Treffer je Herkunftsart
        k = _source_kind(h.source_uri)
        if k not in kinds and h.score >= best - margin and len(chosen) < top_k:
            kinds.add(k)
            chosen.append(h)
    taken_sources = {h.source_uri for h in chosen}
    for h in pool:                                  # erst neue Quellen auffüllen
        if len(chosen) >= top_k:
            break
        if h not in chosen and h.source_uri not in taken_sources:
            chosen.append(h); taken_sources.add(h.source_uri)
    for h in pool:                                  # dann zweite Abschnitte
        if len(chosen) >= top_k:
            break
        if h not in chosen:
            chosen.append(h)
    chosen.sort(key=lambda h: h.score, reverse=True)
    return chosen


# --- Suche: Hauptfunktion ----------------------------------------------------
def search(query: str, sammlung: Optional[str] = None, top_k: int = 5, min_score: float = MIN_RELEVANCE_SCORE,
           include_private: bool = False) -> list[Hit]:
    """Embeds `query` and searches either one Sammlung's collection or
    all nine, merging and re-sorting by score. Returns up to `top_k`
    Hits with full source attribution for transparent citation. Hits
    scoring below `min_score` are dropped -- a low-similarity result is
    still "a nearest point" in Qdrant's response, not evidence the
    Knowledge Base actually has a relevant answer, so returning it
    unfiltered would misrepresent "no match" as "found something".

    ADR-0106: private Wissensobjekte (Payload "privat"/Tag "privat")
    sind standardmaessig ausgeschlossen -- schon in Qdrant, damit top_k
    nicht mit unsichtbaren Treffern verbraucht wird. include_private=True
    nur fuer Aufrufer, die den Eigentuemer sicher identifiziert haben."""
    vectors = embed([query])
    if not vectors:
        return []
    qvector = vectors[0]

    targets = [sammlung] if sammlung else SAMMLUNGEN

    def _search_one(coll: str) -> list[Hit]:
        try:
            r = requests.post(
                f"{QDRANT_URL}/collections/{coll}/points/search",
                json={"vector": qvector, "limit": max(top_k * 6, 30), "with_payload": True,
                      **({} if include_private else {"filter": PRIVATE_FILTER})},
                timeout=30,
            )
            if r.status_code == 404:
                return []  # collection not created yet (no content in this Sammlung)
            r.raise_for_status()
        except requests.exceptions.RequestException:
            return []
        found = []
        for point in r.json().get("result", []):
            p = point["payload"]
            if not include_private and _hit_is_private(p):
                continue
            found.append(Hit(
                knowledge_object_id=p["knowledge_object_id"],
                sammlung=p["sammlung"],
                title=p["title"],
                summary=p["summary"],
                chunk_id=p["chunk_id"],
                chunk_text=p["chunk_text"],
                source_uri=p["source_uri"],
                topics=p.get("topics", []),
                score=point["score"],
                sequence=p.get("sequence", 0),
            ))
        return found

    # Sprint 020 (performance audit): each Sammlung is an independent
    # network round-trip to Qdrant with no shared state -- ran
    # sequentially before, one HTTP request waiting on the last, for up
    # to 9 collections per unscoped search. Real measurement on this
    # host found each round-trip a few ms (Qdrant itself is fast, not
    # the bottleneck), so this was never a user-visible latency problem
    # here -- but it's still needless serial waiting for genuinely
    # independent I/O, and matters more the moment either Qdrant latency
    # or the collection count grows. A thread pool is enough (I/O-bound,
    # not CPU-bound) without pulling in an async rewrite of the whole
    # module.
    hits: list[Hit] = []
    if len(targets) > 1:
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(targets)) as pool:
            for found in pool.map(_search_one, targets):
                hits.extend(found)
    else:
        hits.extend(_search_one(targets[0]))

    hits = [h for h in hits if h.score >= min_score]
    _keyword_boost(query, hits)
    hits.sort(key=lambda h: h.score, reverse=True)
    hits = _diversify(hits, top_k)

    # Namenstreffer (Autor/Kanal) gezielt in der jeweiligen Quelle suchen und
    # vorne einreihen -- je Quelle die 2 passendsten Abschnitte.
    named: list[Hit] = []
    for uri in _author_matches(query):
        flt = {"must": [{"key": "source_uri", "match": {"value": uri}}]}
        if not include_private:
            flt.update(PRIVATE_FILTER)
        for coll in targets:
            try:
                r = requests.post(f"{QDRANT_URL}/collections/{coll}/points/search",
                                  json={"vector": qvector, "limit": 2, "with_payload": True, "filter": flt},
                                  timeout=30)
                if r.status_code != 200:
                    continue
            except requests.exceptions.RequestException:
                continue
            for point in r.json().get("result", []):
                p = point["payload"]
                if not include_private and _hit_is_private(p):
                    continue
                named.append(Hit(knowledge_object_id=p["knowledge_object_id"], sammlung=p["sammlung"],
                                 title=p["title"], summary=p["summary"], chunk_id=p["chunk_id"],
                                 chunk_text=p["chunk_text"], source_uri=p["source_uri"],
                                 topics=p.get("topics", []), score=max(point["score"], min_score),
                                 sequence=p.get("sequence", 0)))
            if named and named[-1].source_uri == uri:
                break
    if named:
        # Ausdrücklich nach diesem Autor gefragt: dessen Abschnitte gehören nach oben.
        top = hits[0].score if hits else min_score
        for h in named:
            h.score = max(h.score, top)
        ids = {h.chunk_id for h in named}
        hits = named + [h for h in hits if h.chunk_id not in ids]
    return hits[:top_k]


# --- Kontext für das Modell aufbauen -----------------------------------------
def _all_chunks_for_source(source_uri: str) -> list[str]:
    resolved = resolve_uri(source_uri)
    if not resolved or not resolved.exists():
        return []
    return chunk_text(resolved.read_text(encoding="utf-8"))


def expand_context(hits: list[Hit], window: int = 2, full_if_chunks_lte: int = 30,
                    top_n_to_expand: int = 1) -> list[Hit]:
    """Broadens the best-scoring hit(s) chunk_text with neighboring
    chunks from the same source document -- found necessary via real
    testing (Sprint 011, Aufgabe 6, "Welche TODOs sind offen?"):
    search() correctly identified docs/TODO.md as the relevant document
    (top hit), but the single best-scoring chunk was just its bare
    "# TODO" heading -- even top_k=15 across every Sammlung never
    surfaced an actual checklist item, since each one is topically
    specific (Broadlink, Node.js, ...) and none individually resembles
    a generic "which TODOs are open" query well. The document-level
    match was right; the single-chunk granularity wasn't enough content
    for the LLM to work with. For a small document (<= full_if_chunks_lte
    chunks, e.g. TODO.md's 21), include everything; for a large one
    (e.g. DECISIONS.md's 587), include only a window around the matched
    chunk. Only the top `top_n_to_expand` distinct source documents are
    expanded (default 1) -- expanding every hit in a top_k=5 result
    ballooned context past what qwen3:8b could answer within a normal
    request timeout in real testing (5 hits fully expanded -> ~42,000
    characters -> a 180s Ollama call timed out); the remaining hits are
    still included, just as their original single matched chunk."""
    by_score = sorted(hits, key=lambda h: h.score, reverse=True)
    expand_uris: set[str] = set()
    for h in by_score:
        if len(expand_uris) >= top_n_to_expand:
            break
        expand_uris.add(h.source_uri)

    expanded: list[Hit] = []
    seen = set()
    # Sprint 020 (performance audit): when several of the top-k hits
    # share a source document (common -- a long Wissensobjekt often
    # contributes multiple hits), this used to re-read and re-chunk that
    # same file from disk once per hit instead of once per unique
    # source. Memoized per call since expand_uris is fixed for the
    # duration of this one expand_context() invocation.
    chunks_by_source: dict[str, list[str]] = {}
    for h in hits:
        if h.source_uri not in expand_uris:
            expanded.append(h)
            continue
        if h.source_uri not in chunks_by_source:
            chunks_by_source[h.source_uri] = _all_chunks_for_source(h.source_uri)
        all_chunks = chunks_by_source[h.source_uri]
        if not all_chunks:
            expanded.append(h)
            continue
        if len(all_chunks) <= full_if_chunks_lte:
            indices = range(len(all_chunks))
        else:
            indices = range(max(0, h.sequence - window), min(len(all_chunks), h.sequence + window + 1))
        for i in indices:
            key = (h.source_uri, i)
            if key in seen:
                continue
            seen.add(key)
            expanded.append(Hit(
                knowledge_object_id=h.knowledge_object_id, sammlung=h.sammlung,
                title=h.title, summary=h.summary, chunk_id=f"{h.knowledge_object_id}-chunk-{i}",
                chunk_text=all_chunks[i], source_uri=h.source_uri, topics=h.topics,
                score=h.score if i == h.sequence else 0.0, sequence=i,
            ))
    return expanded


# ADR-0086: what qwen3:8b can actually see. Open WebUI runs it with
# num_ctx 8192 (the most that fits the GTX 1660 fully, with q8 KV cache);
# German Markdown tokenizes at roughly 3 chars/token, so ~15,000 chars of
# context (~5,000 tokens) leave room for instructions, chat history and
# the answer. Before this, expand_context() could hand over a whole long
# imported chat (real: 35,000 chars for "Trans balkan race") -- Ollama
# silently truncated the prompt and the model answered from general
# knowledge as if nothing had been found.
MAX_CONTEXT_CHARS = 15000
# Same num_ctx as Open WebUI's qwen3:8b row (scripts/openwebui_seed_config.py):
# a different value per caller would make Ollama reload the model each time.
ANSWER_NUM_CTX = 8192
MAX_CHUNK_CHARS = 2500


def fit_context(hits: list[Hit], max_chars: int = MAX_CONTEXT_CHARS,
                max_chunk_chars: int = MAX_CHUNK_CHARS) -> list[Hit]:
    """Trims an expand_context() result to a character budget: matched
    chunks (score > 0) first, best score first, then neighbouring chunks;
    each chunk capped at max_chunk_chars. Original order is preserved so
    neighbouring chunks still read in sequence."""
    order = {id(h): i for i, h in enumerate(hits)}
    ranked = sorted(hits, key=lambda h: (h.score <= 0, -h.score, order[id(h)]))
    kept, used = [], 0
    for h in ranked:
        text = h.chunk_text[:max_chunk_chars]
        remaining = max_chars - used
        if len(text) > remaining:
            if h.score > 0 and remaining > 300:
                text = text[:remaining]
            else:
                continue
        kept.append((order[id(h)], Hit(**{**h.__dict__, "chunk_text": text})))
        used += len(text)
    return [h for _, h in sorted(kept, key=lambda t: t[0])]


def format_context(hits: list[Hit]) -> str:
    """Renders retrieved hits as a citation-friendly context block for
    injection into an LLM prompt -- each chunk is clearly attributed to
    its Wissensobjekt and source, satisfying Aufgabe 1's "Quellen
    transparent machen" at the point of use, not as an afterthought."""
    # ADR-0086: one block per source document (title, path, the curated
    # summary, then the excerpts in document order) instead of one block
    # per chunk. Imported chats split into many tiny paragraphs; the old
    # per-chunk rendering repeated a ~150-char source line before every
    # 20-char fragment ("---", "## Frage", frontmatter) and never passed the
    # Wissensobjekt summary -- real: qwen3:8b answered "Trans balkan race"
    # from general knowledge although the right chats were retrieved.
    if not hits:
        return ""
    groups: dict[str, list[Hit]] = {}
    for h in hits:
        groups.setdefault(h.source_uri, []).append(h)
    parts = ["Kontext aus der Mnemosyneum-Wissensbasis (jeweils mit Quelle):\n"]
    for i, (uri, hs) in enumerate(groups.items(), 1):
        first = hs[0]
        excerpts = [
            h.chunk_text.strip() for h in sorted(hs, key=lambda x: x.sequence)
            if not _is_noise_chunk(h.chunk_text)
        ]
        author = source_author(uri)
        block = f"[{i}] Quelle: {first.title}" + (f" -- von {author}" if author else "") + f" ({uri})"
        if first.summary:
            block += f"\nZusammenfassung: {first.summary.strip()}"
        if excerpts:
            block += "\nAuszüge:\n" + "\n".join(excerpts)
        parts.append(block + "\n")
    return "\n".join(parts)


# --- Rauschfilter und Quellenangaben -----------------------------------------
def _is_noise_chunk(text: str) -> bool:
    """Structural fragments without content: separators, bare
    Frage/Antwort headings and the YAML frontmatter of imported chats."""
    t = text.strip()
    if len(t) < 4 or t == "---" or t.startswith("---\ntitle:"):
        return True
    return bool(re.fullmatch(r"#+\s*(Frage|Antwort.*)|_ChatGPT[^\n]*_|_Claude[^\n]*_", t))


_ORIGIN_RE = re.compile(r"^(?:- Quelle:|url:)\s*(https?://\S+)\s*$", re.MULTILINE)
_origin_cache: dict[str, tuple[float, Optional[str]]] = {}


def origin_url(source_uri: str) -> Optional[str]:
    """Original-Link einer Quelle (Video, Podcast, Webseite), aus dem Kopf der
    gespeicherten Markdown-Datei: "- Quelle: <url>" (Wissen-Hub, ADR-0102) oder
    Frontmatter "url: <url>" (Wissen per URL). None, wenn es keinen gibt (z. B.
    importierte Chats, eigene Notizen)."""
    path = resolve_uri(source_uri) if source_uri else None
    if not path:
        return None
    try:
        mtime = path.stat().st_mtime
        cached = _origin_cache.get(source_uri)
        if cached and cached[0] == mtime:
            return cached[1]
        with open(path, encoding="utf-8", errors="replace") as f:
            head = "".join(f.readline() for _ in range(25))
    except OSError:
        return None
    m = _ORIGIN_RE.search(head)
    url = m.group(1) if m else None
    _origin_cache[source_uri] = (mtime, url)
    return url


def format_sources_footer(hits: list[Hit]) -> str:
    """Quellenblock unter einer Antwort: Original-Link (anklickbar), wo vorhanden,
    plus die gespeicherte Kopie im Mnemosyneum."""
    if not hits:
        return ""
    seen, lines = set(), []
    for h in hits:
        if h.source_uri in seen:
            continue
        seen.add(h.source_uri)
        url = origin_url(h.source_uri)
        if url:
            lines.append(f"- {h.title} — [Original]({url}) · Kopie: `{h.source_uri}`")
        else:
            lines.append(f"- {h.title} — Kopie: `{h.source_uri}`")
    return "\n\n---\n**Quellen:**\n" + "\n".join(lines)


# --- Antwort erzeugen (Ollama-Chat) ------------------------------------------
ANSWER_MODEL = "qwen3:8b"

NO_MATCH_ANSWER = (
    "Ich habe dazu nichts in der Mnemosyneum-Wissensbasis gefunden. "
    "Diese Frage kann ich nicht aus dem eigenen Wissen beantworten."
)


# Sprint 019 (ADR-0055) root cause: the spoken-mode prompt below used to
# have no language instruction at all, unlike the text-mode one -- found
# via a real reproduction (qwen3:8b's <think> block defaults to English
# even for a German question) and by noticing this exact asymmetry while
# tracing every system-prompt call site. Both variants now state the
# same rule explicitly and identically, since this one function is
# shared by every spoken caller (mnemo voice, the Home Assistant
# conversation agent -- and through it, Alexa -- and the HTTP Ask API's
# spoken=True path) as well as every text caller (mnemo ask, the Open
# WebUI Filter's fallback, the HTTP Ask API's spoken=False path).
_LANGUAGE_RULE = (
    "Antworte grundsaetzlich auf Deutsch. Wenn die Frage eindeutig in "
    "einer anderen Sprache gestellt wurde, antworte stattdessen in "
    "dieser Sprache."
)


# ADR-0115: Kurzantworten für Sprachgeräte (Alexa-Brücke, Assist/Satelliten).
# EINE Stelle für die Tempo-Stellschrauben, damit nicht jeder Sprachweg eigene
# Werte pflegt: weniger Wissen im Prompt (Einlesen kostet auf der GTX 1660 den
# Großteil der Zeit, ADR-0114), höchstens drei Sätze, Modell bleibt geladen.
KURZ = {"top_k": 3, "max_context_chars": 2500, "max_tokens": 130, "keep_alive": "15m"}
_KURZ_REGEL = " Antworte in höchstens drei Sätzen."


def _system_prompt(context: str, spoken: bool, kurz: bool = False) -> str:
    if kurz:
        return _system_prompt(context, spoken).replace("\n\n" + context, _KURZ_REGEL + "\n\n" + context, 1)
    if spoken:
        return (
            "Du bist der Mnemosyneum-Wissensassistent in einem Sprachdialog. "
            "Beantworte die Frage AUSSCHLIESSLICH anhand des folgenden Kontexts "
            "aus der eigenen Wissensbasis, kurz und in gesprochener Sprache "
            "(keine Markdown-Formatierung, keine Aufzaehlungszeichen -- das wird "
            "vorgelesen). Wenn der Kontext die Frage nicht beantwortet, sage das "
            "ehrlich. " + _LANGUAGE_RULE + "\n\n" + context
        )
    return (
        "Du bist der Mnemosyneum-Wissensassistent. Beantworte die Frage "
        "AUSSCHLIESSLICH anhand des folgenden Kontexts aus der eigenen "
        "Wissensbasis. Wenn der Kontext die Frage nicht beantwortet, sage "
        "das ehrlich, statt zu raten. " + _LANGUAGE_RULE + " Antworte kurz und "
        "praezise.\n\n" + context
    )


def answer(question: str, top_k: int = 5, spoken: bool = False, sammlung: Optional[str] = None,
           include_private: bool = False, max_context_chars: Optional[int] = None,
           max_tokens: Optional[int] = None, model: Optional[str] = None,
           keep_alive: Optional[str] = None, kurz: bool = False) -> dict:
    """The one grounded-answer implementation, used by every entry
    point that turns a question into an LLM answer: `mnemo ask`
    (cli.py), the Open WebUI Filter (openwebui_filter.py), the voice
    dialog (voice.py), the HTTP Ask API (api_server.py, ADR-0042), and
    the Home Assistant conversation agent (ADR-0043) alike. Before
    Sprint 012, `cli.py` and `voice.py` each had their own near-
    duplicate copy of this exact search -> expand -> prompt -> Ollama
    call sequence -- consolidated here per Aufgabe 7's explicit "keine
    Parallelimplementierungen" mandate, the same principle ADR-0036
    already applied to embedding/search itself.

    `spoken=True` asks for spoken-style prose (no Markdown/bullets,
    since voice.py's output gets read aloud by Piper) instead of
    normal chat-formatted text -- the only prompt difference between
    call sites; the retrieval/grounding logic itself never differs.

    Returns {"answer": str, "hits": list[Hit]} -- callers needing a
    sources footer or context block build it themselves from `hits`
    via `format_sources_footer`/`format_context`, keeping this
    function's contract independent of how each caller renders it
    (Markdown footer for text, nothing for speech, etc.).

    See `answer_stream()` for the token-streaming counterpart (Sprint
    013, ADR-0045, Prioritaet 2) -- both share `_system_prompt()`, so
    the actual grounding/prompt logic never differs between blocking
    and streaming callers.

    ADR-0114 (Alexa): optionale Tempo-Stellschrauben für Sprachassistenten
    mit hartem Zeitlimit (Alexa wartet ~8 s) -- `max_context_chars` kürzt
    das mitgegebene Wissen (weniger Prompt = schnellere erste Antwort),
    `max_tokens` begrenzt die Antwortlänge, `model`/`keep_alive` erlauben
    ein schnelleres bzw. warm gehaltenes Modell. Ohne Angabe gilt alles wie
    bisher -- die übrigen Aufrufer ändern sich nicht.
    """
    if kurz:   # ADR-0115: gemeinsame Einstellung für Sprachgeräte (siehe KURZ)
        top_k = min(top_k, KURZ["top_k"])
        max_context_chars = max_context_chars or KURZ["max_context_chars"]
        max_tokens = max_tokens or KURZ["max_tokens"]
        keep_alive = keep_alive or KURZ["keep_alive"]
    hits = search(question, sammlung=sammlung, top_k=top_k, include_private=include_private)  # ADR-0106
    if not hits:
        return {"answer": NO_MATCH_ANSWER, "hits": []}

    expanded = expand_context(hits)
    context = format_context(fit_context(expanded, max_chars=max_context_chars) if max_context_chars
                             else fit_context(expanded))  # ADR-0086
    system_prompt = _system_prompt(context, spoken, kurz)
    options = {"num_ctx": ANSWER_NUM_CTX}
    if max_tokens:
        options["num_predict"] = max_tokens

    # Optional: externes Modell (nur wenn eingeschaltet + freigegeben). Bei
    # jedem Fehler lokal weiter -- die bestehende Funktion bleibt garantiert.
    if externes_llm.aktiv_fuer("ask_api"):
        try:
            return {"answer": externes_llm.chat(system_prompt, question, max_tokens=max_tokens), "hits": hits}
        except Exception as exc:  # noqa: BLE001
            logging.warning("Externes LLM nicht erreichbar, nutze lokal: %s", exc)

    r = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": model or ANSWER_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question},
            ],
            "think": False,
            "stream": False,
            "options": options,
            **({"keep_alive": keep_alive} if keep_alive else {}),
        },
        timeout=300,
    )
    r.raise_for_status()
    return {"answer": r.json()["message"]["content"], "hits": hits}


def answer_stream(question: str, top_k: int = 5, spoken: bool = False, sammlung: Optional[str] = None,
                  include_private: bool = False, kurz: bool = False):
    """Generator counterpart to answer() (Sprint 013, ADR-0045,
    Prioritaet 2): retrieval and grounding are identical (same
    search()/expand_context()/_system_prompt() calls) -- the only
    difference is the Ollama call itself uses `stream: true` and this
    function yields each token chunk as it arrives, instead of waiting
    for and returning one complete string. Retrieval/embedding/Qdrant
    are not themselves streamed (they are already sub-second, per
    docs/architecture/SPRINT-012-TEST-RESULTS.md's measurements) --
    only LLM generation, which real testing found responsible for
    85-90% of total answer latency, benefits from streaming.

    Yields dicts, terminated by exactly one of:
      {"type": "no_match"}                              -- no hits found, nothing else follows
      {"type": "chunk", "text": "..."}                    -- one token/fragment of the answer, may repeat
      {"type": "done", "answer": "...", "hits": [Hit,...]} -- final event, always last, full answer + sources
    """
    # ADR-0115: Kurzantwort für Sprachgeräte -- dieselben Werte wie answer(kurz=True)
    if kurz:
        top_k = min(top_k, KURZ["top_k"])
    hits = search(question, sammlung=sammlung, top_k=top_k, include_private=include_private)  # ADR-0106
    if not hits:
        yield {"type": "no_match"}
        yield {"type": "done", "answer": NO_MATCH_ANSWER, "hits": []}
        return

    expanded = expand_context(hits)
    context = format_context(fit_context(expanded, max_chars=KURZ["max_context_chars"]) if kurz
                             else fit_context(expanded))  # ADR-0086
    system_prompt = _system_prompt(context, spoken, kurz)
    options = {"num_ctx": ANSWER_NUM_CTX, **({"num_predict": KURZ["max_tokens"]} if kurz else {})}

    # Optional: externes Modell streamen. Der Verbindungsaufbau laeuft beim
    # ersten next() -- faellt er (Netz/Key/HTTP) VOR dem ersten Token aus, wird
    # auf das lokale Ollama zurueckgefallen; die lokale Funktion bleibt intakt.
    if externes_llm.aktiv_fuer("ask_api"):
        _gen = externes_llm.chat_stream(system_prompt, question,
                                        max_tokens=(KURZ["max_tokens"] if kurz else None))
        try:
            _first = next(_gen, None)   # loest hier die externe Anfrage aus
        except Exception as exc:        # noqa: BLE001 -- Fehler vor dem ersten Token -> lokal
            logging.warning("Externes LLM nicht erreichbar, nutze lokal: %s", exc)
            _gen = None
        if _gen is not None:
            extern_text = []
            if _first:
                extern_text.append(_first)
                yield {"type": "chunk", "text": _first}
            for token in _gen:
                extern_text.append(token)
                yield {"type": "chunk", "text": token}
            yield {"type": "done", "answer": "".join(extern_text), "hits": hits}
            return

    r = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": ANSWER_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question},
            ],
            "think": False,
            "stream": True,
            "options": options,
            **({"keep_alive": KURZ["keep_alive"]} if kurz else {}),
        },
        timeout=300,
        stream=True,
    )
    r.raise_for_status()
    full_text = []
    for line in r.iter_lines():
        if not line:
            continue
        piece = json.loads(line)
        token = piece.get("message", {}).get("content", "")
        if token:
            full_text.append(token)
            yield {"type": "chunk", "text": token}
        if piece.get("done"):
            break
    yield {"type": "done", "answer": "".join(full_text), "hits": hits}
