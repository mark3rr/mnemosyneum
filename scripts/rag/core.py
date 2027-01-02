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
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import requests

# The Open WebUI container has this file alone (as rag_core.py) and the repository under /daten/mnemo.
sys.path += [str(Path(__file__).resolve().parents[1]), "/daten/mnemo/scripts"]
try:
    import mnemo_name  # ADR-0226: freely chosen name of this installation
except ImportError:                                # a nicer name must never cost the chat its knowledge (2026-12-30)
    class mnemo_name:  # type: ignore  # noqa: N801 -- stands in for the module
        anzeige = staticmethod(lambda: "Mnemosyneum")
        ersetzen = staticmethod(lambda text: text)

# Optional external answer model (local stays the default, fallback in
# answer()/answer_stream()). Defensive import: depending on whether this module is
# loaded as part of the rag package or with rag/ directly on sys.path.
# Inside the Open WebUI container only core.py itself is mounted (as
# rag_core.py), so neither import works there; that container never calls
# answer(), so a stub that reports "not active" is enough. Without this
# fallback the RAG filter could not import rag_core at all (since 2026-11-23).
try:
    from rag import externes_llm
except Exception:  # noqa: BLE001 -- rag/ is directly on the path
    try:
        import externes_llm  # type: ignore
    except ImportError:
        class externes_llm:  # type: ignore  # noqa: N801 -- stands in for the module
            @staticmethod
            def aktiv_fuer(_zweck: str) -> bool:
                return False

# --- Configuration: paths, services, models ----------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
KNOWLEDGE_DIR = REPO_ROOT / "knowledge"
SOURCES_DIR = KNOWLEDGE_DIR / "sources"



def ki_modelle_roh() -> dict:
    """ki-modelle.json as stored (incl. optional keys like "stimme"), {} if missing."""
    for kandidat in (REPO_ROOT / "config" / "mnemo" / "ki-modelle.json",
                     Path(__file__).with_name("ki-modelle.json")):
        try:
            return json.loads(kandidat.read_text())
        except (OSError, ValueError):
            continue
    return {}


def ki_modelle() -> dict:
    """Central model choice (config/mnemo/ki-modelle.json, see its .example).

    Looked up next to the repo (host) and next to this file (inside the
    Open WebUI container, where only core.py and that JSON are mounted).
    Falls back to the small defaults for 6 GB cards, so a missing or broken
    file never stops answering.
    """
    standard = {"chat": {"modell": "qwen3:8b", "num_ctx": 8192},
                "coder": {"modell": "qwen2.5-coder:7b", "num_ctx": 8192}}
    daten = ki_modelle_roh()
    return {k: {**standard[k], **daten.get(k, {})} for k in standard}


OLLAMA_URL = "http://ollama:11434" if Path("/.dockerenv").exists() else "http://localhost:11434"
QDRANT_URL = "http://qdrant:6333" if Path("/.dockerenv").exists() else "http://localhost:6333"
# ADR-0088: bge-m3 (multilingual, 1024 dims, long context) instead of the
# English-centric all-minilm (384 dims, ~256-token window) -- most of the
# knowledge base is German. Runs on the CPU (num_gpu 0): at 1.1 GB it does
# not fit next to qwen3:8b on a 6 GB GPU, and a GPU embedder would
# make Ollama swap models on every chat turn. A query embeds in ~0.13 s on
# a 6-core desktop CPU, bulk indexing at ~13 chunks/s.
EMBEDDING_MODEL = "bge-m3"
VECTOR_SIZE = 1024
EMBED_OPTIONS = {"num_gpu": 0, "num_thread": 4}  # ADR-0091: 4 of 12 threads -- quieter, the GPU is the bottleneck anyway
EMBED_BATCH = 32
UPSERT_BATCH = 256  # ADR-0089

SAMMLUNGEN = [
    "tech", "health", "recipes", "outdoor", "bikepacking",
    "cycling", "it", "homeautomation", "general",
]

# --- Private filter (ADR-0106) -----------------------------------------------
# ADR-0106: enforce the private marker. A knowledge object is private if
# it carries the tag "privat" or belongs to a topic with that tag
# (ADR-0082) -- unless it explicitly carries the tag "oeffentlich"
# (e.g. general research in a private topic). The result
# is stored as payload field "privat" (bool) in every Qdrant point;
# search() excludes private points unless the caller
# explicitly sets include_private=True (only for the owner).
PRIVATE_TAG = "privat"
PUBLIC_TAG = "oeffentlich"
TOPICS_DIR = KNOWLEDGE_DIR / "topics"


def private_topic_ids() -> set[str]:
    """Topics with tag "privat". Empty if knowledge/ is not readable
    (e.g. in the openwebui container, which only searches, never indexes)."""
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
    """The one rule whether a knowledge object (or a source) is private."""
    tags = obj.get("tags") or []
    if PRIVATE_TAG in tags:
        return True
    if PUBLIC_TAG in tags:
        return False
    if private_topics is None:
        private_topics = private_topic_ids()
    return bool(set(obj.get("topics") or []) & private_topics)


def _hit_is_private(payload: dict) -> bool:
    # Second line of defense after the Qdrant filter: points that
    # have no "privat" field (yet) but carry the tag are dropped too.
    return bool(payload.get("privat")) or PRIVATE_TAG in (payload.get("tags") or [])


# The opposite of PRIVATE_FILTER, for the owner's first-person pass.
PRIVATE_ONLY_FILTER = {"should": [
    {"key": "privat", "match": {"value": True}},
    {"key": "tags", "match": {"value": PRIVATE_TAG}},
]}
OWN_PASS_LIMIT = 30  # private sections per collection in that extra pass

PRIVATE_FILTER = {"must_not": [
    {"key": "privat", "match": {"value": True}},
    {"key": "tags", "match": {"value": PRIVATE_TAG}},
]}


# --- Resolve source documents and split them into chunks ---------------------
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


# --- Search hits and Qdrant collections --------------------------------------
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
    private: bool = False  # ADR-0106: from the payload, for the first-person boost
    tags: list = field(default_factory=list)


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


# --- Embeddings via Ollama ---------------------------------------------------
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
            json={"model": EMBEDDING_MODEL, "keep_alive": EMBED_KEEP_ALIVE, "input": [text[:limit]], "options": EMBED_OPTIONS},
            timeout=120,
        )
        if r.status_code == 400 and limit > 20:
            limit //= 2
            continue
        r.raise_for_status()
        return r.json()["embeddings"][0]


# The embedding model (bge-m3, ~1.1 GB, CPU) is needed for every question.
# Ollama unloads it after 5 minutes by default, and reloading it took 7.6 s of
# a 9 s chat answer (2026-12-02). Kept loaded; it only costs RAM, no GPU.
EMBED_KEEP_ALIVE = "24h"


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
            json={"model": EMBEDDING_MODEL, "keep_alive": EMBED_KEEP_ALIVE, "input": batch, "options": EMBED_OPTIONS},
            timeout=300,
        )
        if r.ok and len(r.json().get("embeddings", [])) == len(batch):
            out.extend(r.json()["embeddings"])
        else:
            out.extend(_embed_one(t) for t in texts[i:i + EMBED_BATCH])
    return out


# --- Indexing knowledge objects ----------------------------------------------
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
    """ADR-0106: only set the metadata (incl. "privat") of an object's existing
    points, without re-embedding. True on success."""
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
        _set_meta_payload(obj, sammlung, privat)  # ADR-0106: still mark old points correctly
        return {"id": obj["id"], "status": "failed_source_unreadable", "uri": source_uri}

    raw = resolved.read_bytes()
    actual_checksum = hashlib.sha256(raw).hexdigest()
    if expected_checksum and actual_checksum != expected_checksum:
        # ADR-0106: the content stays until re-curation, but the
        # private status/tags of the existing points must still be right.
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
            # ADR-0106: only metadata changed (tags/topic/private/summary) --
            # set the payload instead of re-embedding all chunks (a long
            # chat otherwise needs up to 45 min of CPU, ADR-0089).
            if _set_meta_payload(obj, sammlung, privat):
                return {"id": obj["id"], "status": "payload_updated", "chunks": 0, "sammlung": sammlung}
            # otherwise fallback: fully re-index below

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
                # ADR-0082: store tags (e.g. "privat") so searches can filter later.
                "tags": obj.get("tags", []),
                "privat": privat,  # ADR-0106: basis of the private filter in search()
                "importance": obj.get("importance"),
                "source_checksum": actual_checksum,  # ADR-0084: basis for skipping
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
    private_topics = private_topic_ids()  # once per run instead of per object
    for path in discover_knowledge_objects(sammlung):
        results.append(index_knowledge_object(path, force=force, private_topics=private_topics))
    results.extend(remove_superseded_points(sammlung))
    return results


# --- Search: relevance threshold ---------------------------------------------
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
MIN_RELEVANCE_SCORE = 0.50  # ADR-0098: calibrated for bge-m3 (all-minilm: 0.35)


# --- Name/author hits (complement to pure semantic search) -------------------
# Vector search understands meaning, but not proper names: "Was sagt Dr. Muster
# zu Thema X?" doesn't find the video from the channel "DoktorMuster", because the name
# is only in the file header, never in the transcript. Hence: read author/channel/site from
# the headers of stored sources and, on a name match, search that source
# specifically and put it first.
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
    """Author/channel of a stored source (for attribution in the context)."""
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


# --- Keyword boost and source diversity --------------------------------------
_QUERY_STOP = set("""
was wer wie wo wann warum wieso weshalb welche welcher welches kannst kann koennen können
konntest du dir mir mich ich wir ihr sie er es uns euch der die das den dem des ein eine einen
einem einer und oder aber auch noch schon mal bitte etwas mehr viel alles über ueber zum zur
von vom mit bei für fuer auf aus nach ist sind war hat haben gibt sagt sagen sage erzähl erzählen
erzaehlen erklären erklaeren weißt weisst wissen findest finde zeig zeige thema themen dazu davon
mnemosyneum wissensbasis wissensdatenbank datenbank meinem meiner meine mein dein deine
""".split())


# Origin type as search words: "Thema X aus YouTube" / "Podcast über ..." should find
# the ingested media, even if the word itself isn't in the transcript.
_KIND_WORDS = {
    "medien": "video videos youtube podcast podcasts audio medien film vortrag",
    "recherche": "recherche webseite internet artikel",
    "llm-import": "chat chatgpt unterhaltung gespräch",
    "claude-sitzungen": "claude sitzung befund",
}


def _query_terms(query: str) -> set[str]:
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", query.lower()) if w not in _QUERY_STOP}


# First-person questions from the owner ("Was steht in meinem Befund?", "Habe
# ich ...?") are about the owner's own documents. Without a boost dozens of
# general research articles on the same topic outranked the private findings
# report (2026-12-01: a short "Habe ich ...?" question did not find it at all).
_FIRST_PERSON = re.compile(r"\b(ich|mich|mir|mein|meine|meinem|meinen|meiner|meines)\b", re.IGNORECASE)
FIRST_PERSON_BOOST = 0.12  # lifts a private hit past general articles of similar similarity
# Medical findings (tag "befund") are the authoritative answer to "Habe ich
# ...?" -- a private chat about the same topic must not outrank them.
FINDINGS_TAG, FINDINGS_BOOST = "befund", 0.06


def _first_person_boost(query: str, hits: list[Hit]) -> None:
    """Private hits score higher when the owner asks about themselves."""
    if not _FIRST_PERSON.search(query):
        return
    for h in hits:
        if h.private:
            h.score += FIRST_PERSON_BOOST + (FINDINGS_BOOST if FINDINGS_TAG in h.tags else 0)


def _keyword_boost(query: str, hits: list[Hit], weight: float = 0.12) -> None:
    """Simple keyword complement to semantic search (hybrid light): hits
    whose title/text really contain the question's content words
    move up; hits without any of these words drop back slightly. Helps with
    terse/lower-case questions ("was kannst du thema erzählen"), where
    vector search alone also flushed unrelated chats to the top."""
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
    """Diversity instead of repetition: at most `per_source` sections per source, and
    every origin type (video/podcast, research, own chats, ...) gets a
    slot if its best hit is close enough to the top score. Before, a single
    long web page took almost all slots for general questions and e.g.
    a freshly ingested video (rank 27) never made it into the context."""
    if not hits:
        return hits
    count: dict[str, int] = {}
    pool = []
    for h in hits:                                  # hits is sorted descending
        if count.get(h.source_uri, 0) < per_source:
            count[h.source_uri] = count.get(h.source_uri, 0) + 1
            pool.append(h)
    best = pool[0].score
    chosen, kinds = [], set()
    for h in pool:                                  # best hit per origin type
        k = _source_kind(h.source_uri)
        if k not in kinds and h.score >= best - margin and len(chosen) < top_k:
            kinds.add(k)
            chosen.append(h)
    taken_sources = {h.source_uri for h in chosen}
    for h in pool:                                  # fill in new sources first
        if len(chosen) >= top_k:
            break
        if h not in chosen and h.source_uri not in taken_sources:
            chosen.append(h); taken_sources.add(h.source_uri)
    for h in pool:                                  # then second sections
        if len(chosen) >= top_k:
            break
        if h not in chosen:
            chosen.append(h)
    chosen.sort(key=lambda h: h.score, reverse=True)
    return chosen


# --- Search: main function ---------------------------------------------------
def search(query: str, sammlung: Optional[str] = None, top_k: int = 5, min_score: float = MIN_RELEVANCE_SCORE,
           include_private: bool = False) -> list[Hit]:
    """Embeds `query` and searches either one Sammlung's collection or
    all nine, merging and re-sorting by score. Returns up to `top_k`
    Hits with full source attribution for transparent citation. Hits
    scoring below `min_score` are dropped -- a low-similarity result is
    still "a nearest point" in Qdrant's response, not evidence the
    Knowledge Base actually has a relevant answer, so returning it
    unfiltered would misrepresent "no match" as "found something".

    ADR-0106: private knowledge objects (payload "privat"/tag "privat")
    are excluded by default -- already in Qdrant, so top_k
    is not used up by invisible hits. include_private=True
    only for callers that have securely identified the owner."""
    vectors = embed([query])
    if not vectors:
        return []
    qvector = vectors[0]

    targets = [sammlung] if sammlung else SAMMLUNGEN
    # Owner asks about themselves: also search the private documents on their
    # own. Otherwise the per-collection preselection (limit below) is filled
    # with general articles and a private findings report never gets the
    # chance to be boosted (2026-12-01: short "Habe ich ...?" questions).
    own_pass = include_private and bool(_FIRST_PERSON.search(query))

    def _points(coll: str, flt: Optional[dict], limit: int) -> list[dict]:
        try:
            r = requests.post(
                f"{QDRANT_URL}/collections/{coll}/points/search",
                json={"vector": qvector, "limit": limit, "with_payload": True, **({"filter": flt} if flt else {})},
                timeout=30,
            )
            if r.status_code == 404:
                return []  # collection not created yet (no content in this Sammlung)
            r.raise_for_status()
        except requests.exceptions.RequestException:
            return []
        return r.json().get("result", [])

    def _search_one(coll: str) -> list[Hit]:
        points = _points(coll, None if include_private else PRIVATE_FILTER, max(top_k * 6, 30))
        if own_pass:
            seen = {pt["id"] for pt in points}
            points += [pt for pt in _points(coll, PRIVATE_ONLY_FILTER, OWN_PASS_LIMIT) if pt["id"] not in seen]
        found = []
        for point in points:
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
                private=_hit_is_private(p),
                tags=p.get("tags") or [],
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
    if include_private:  # only the owner ever gets private hits at all
        _first_person_boost(query, hits)
    hits.sort(key=lambda h: h.score, reverse=True)
    hits = _diversify(hits, top_k)

    # Search name hits (author/channel) specifically in that source and
    # put them first -- the 2 best-matching sections per source.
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
        # Explicitly asked about this author: their sections belong at the top.
        top = hits[0].score if hits else min_score
        for h in named:
            h.score = max(h.score, top)
        ids = {h.chunk_id for h in named}
        hits = named + [h for h in hits if h.chunk_id not in ids]
    return hits[:top_k]


# --- Building the context for the model --------------------------------------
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


# ADR-0086: what the chat model can actually see. Open WebUI runs it with
# the central num_ctx (ki-modelle.json; 8192 on a 6 GB card); German
# Markdown tokenizes at roughly 3 chars/token, so about 60 % of the window
# (15,000 chars at 8192 tokens) leaves room for instructions, chat history
# and the answer. Before this, expand_context() could hand over a whole long
# imported chat (real: 35,000 chars for "Trans balkan race") -- Ollama
# silently truncated the prompt and the model answered from general
# knowledge as if nothing had been found.
# Same num_ctx as Open WebUI's row for the chat model (scripts/openwebui_seed_config.py):
# a different value per caller would make Ollama reload the model each time.
ANSWER_NUM_CTX = int(ki_modelle()["chat"]["num_ctx"])
MAX_CONTEXT_CHARS = ANSWER_NUM_CTX * 15000 // 8192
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


# --- Noise filter and source references --------------------------------------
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
    """Original link of a source (video, podcast, web page), from the header of the
    stored Markdown file: "- Quelle: <url>" (knowledge hub, ADR-0102) or
    front matter "url: <url>" (knowledge via URL). None if there is none (e.g.
    imported chats, own notes)."""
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
    """Source block below an answer: original link (clickable) where available,
    plus the stored copy in the Mnemosyneum."""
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


# --- Live data: date/time and weather ----------------------------------------
# The chat only knew the knowledge base. Asked about today's weather in the
# home town (2026-12-02), the model made up "22-23 Grad, sonnig" -- in
# December. Weather questions now get real data from Open-Meteo (no key, no
# account; only a place name or coordinates leave the server), and every
# turn gets the current date and time, so "heute"/"morgen" mean something.
WEATHER_WORDS = re.compile(
    r"wetter|temperatur|\bgrad\b|regen|regnet|schnee|schneit|sonnig|sonne scheint|\bwind|"
    r"gewitter|frost|glätte|glaette|vorhersage|\bkalt\b|\bwarm\b|bewölkt|bewoelkt|weather",
    re.IGNORECASE)
# "in/im/für/bei <Ort>": the first capitalised word after one of these.
PLACE_RE = re.compile(r"\b(?:in|im|für|fuer|bei|nach)\s+([A-ZÄÖÜ][\wäöüß-]+(?:\s+(?:am|an der|im)\s+[A-ZÄÖÜ][\wäöüß-]+)?)")
NOT_A_PLACE = {"Moment", "Grad", "Wetter", "Zukunft", "Ordnung", "Deutschland"}
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 7  # covers "am Wochenende" on every weekday
LOCAL_TZ = ZoneInfo("Europe/Berlin")
WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
# WMO weather codes (Open-Meteo) -> German words.
WMO = {0: "klar", 1: "überwiegend klar", 2: "teils bewölkt", 3: "bedeckt", 45: "Nebel", 48: "Reifnebel",
       51: "leichter Niesel", 53: "Niesel", 55: "starker Niesel", 56: "gefrierender Niesel", 57: "gefrierender Niesel",
       61: "leichter Regen", 63: "Regen", 65: "starker Regen", 66: "gefrierender Regen", 67: "gefrierender Regen",
       71: "leichter Schneefall", 73: "Schneefall", 75: "starker Schneefall", 77: "Schneegriesel",
       80: "leichte Schauer", 81: "Schauer", 82: "heftige Schauer", 85: "Schneeschauer", 86: "starke Schneeschauer",
       95: "Gewitter", 96: "Gewitter mit Hagel", 99: "Gewitter mit Hagel"}


def now_line() -> str:
    # The containers run in UTC -- fixed zone, otherwise "heute" would be
    # off by an hour (two in summer) around midnight.
    now = datetime.now(LOCAL_TZ)
    return f"Aktuelles Datum und Uhrzeit: {WEEKDAYS[now.weekday()]}, {now:%d.%m.%Y, %H:%M} Uhr."


def _live_get_json(url: str, params: dict) -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mnemosyneum (self-hosted home server)"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)


def _weather_place(question: str) -> Optional[str]:
    for m in PLACE_RE.finditer(question):
        if m.group(1) not in NOT_A_PLACE:
            return m.group(1)
    return None


def _weather_context(name: str, lat: float, lon: float) -> str:
    d = _live_get_json(FORECAST_URL, {
        "latitude": lat, "longitude": lon, "timezone": "Europe/Berlin", "forecast_days": FORECAST_DAYS,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,precipitation",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                 "precipitation_sum,wind_speed_10m_max,sunrise,sunset"})
    c = d.get("current") or {}
    lines = [f"Wetter für {name} (Open-Meteo, Stand {str(c.get('time', ''))[11:16]} Uhr): "
             f"{WMO.get(c.get('weather_code'), 'unbekannt')}, {c.get('temperature_2m')} °C "
             f"(gefühlt {c.get('apparent_temperature')} °C), Luftfeuchte {c.get('relative_humidity_2m')} %, "
             f"Wind {c.get('wind_speed_10m')} km/h, Niederschlag {c.get('precipitation')} mm."]
    day = d.get("daily") or {}
    for i, date in enumerate(day.get("time") or []):
        wd = WEEKDAYS[datetime.strptime(date, "%Y-%m-%d").weekday()]
        lines.append(f"- {wd} {date[8:10]}.{date[5:7]}.: {WMO.get(day['weather_code'][i], 'unbekannt')}, "
                     f"{day['temperature_2m_min'][i]} bis {day['temperature_2m_max'][i]} °C, "
                     f"Regenwahrscheinlichkeit {day['precipitation_probability_max'][i]} %, "
                     f"{day['precipitation_sum'][i]} mm, Wind bis {day['wind_speed_10m_max'][i]} km/h, "
                     f"Sonne {day['sunrise'][i][11:16]}-{day['sunset'][i][11:16]}")
    return "\n".join(lines)


# Home Assistant's home location = "weather without a place". Readable on the
# host only; in the Open WebUI container the filter passes it in (valves).
_HA_CORE_CONFIG = REPO_ROOT / "services" / "smarthome" / "homeassistant" / "config" / ".storage" / "core.config"
TIME_WORDS = re.compile(r"uhrzeit|wie spät|wie spaet|welcher tag|welches datum|\bdatum\b|wochentag", re.IGNORECASE)


def home_location() -> Optional[tuple]:
    """(name, lat, lon) of the home from Home Assistant, or None."""
    try:
        d = json.loads(_HA_CORE_CONFIG.read_text())["data"]
        name = (d.get("location_name") or "").strip()
        return ("Zuhause" if name.lower() in ("", "home") else name, float(d["latitude"]), float(d["longitude"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def weather_note(question: str, home: Optional[tuple] = None) -> str:
    """Weather question -> real forecast for the named place or home, else "".
    `home` = (name, lat, lon); default: Home Assistant's home location."""
    if not WEATHER_WORDS.search(question):
        return ""
    try:
        place = _weather_place(question)
        if place:
            found = _live_get_json(GEOCODE_URL, {"name": place, "count": 1, "language": "de"}).get("results") or []
            if not found:
                return f"Für den Ort „{place}“ wurden keine Wetterdaten gefunden. Sag das ehrlich."
            g = found[0]
            ctx = _weather_context(", ".join(x for x in (g.get("name"), g.get("admin1")) if x), g["latitude"], g["longitude"])
        else:
            home = home or home_location()
            if not home:
                return ""
            ctx = _weather_context(*home)
    except Exception as exc:  # noqa: BLE001 -- no weather data: say so instead of guessing
        logging.warning("Wetter nicht abrufbar: %s", exc)
        return "Die Wetterdaten sind gerade nicht abrufbar. Sag das ehrlich und rate keine Werte."
    return ("Echte, aktuelle Wetterdaten. Beantworte Wetterfragen nur damit, nenne Werte daraus "
            "und erfinde keine:\n" + ctx)


def live_context(question: str, home: Optional[tuple] = None) -> tuple[str, bool]:
    """(text, answered): date/time always, plus weather for weather questions.
    answered=True means the live data answers the question by itself (weather,
    date/time) -- the knowledge search is skipped then, its hits would only be
    noise (e.g. a document about ventilation as "source" for the weather)."""
    weather = weather_note(question, home)
    return "\n\n".join(x for x in (now_line(), weather) if x), bool(weather) or bool(TIME_WORDS.search(question))


# --- Generating the answer (Ollama chat) -------------------------------------
ANSWER_MODEL = ki_modelle()["chat"]["modell"]  # central choice, see ki_modelle()

NO_MATCH_ANSWER = (
    "Ich habe dazu nichts in der Mnemosyneum-Wissensbasis gefunden. "
    "Diese Frage kann ich nicht aus dem eigenen Wissen beantworten."
)
# ADR-0157 (language packs): the fixed "nothing found" answer in the language of
# the voice pipeline; languages not listed get English.
NO_MATCH_ANSWERS = {
    "de": NO_MATCH_ANSWER,
    "en": "I found nothing about this in the Mnemosyneum knowledge base, so I can't answer it from my own knowledge.",
    "fr": "Je n'ai rien trouvé à ce sujet dans la base de connaissances de Mnemosyneum.",
    "es": "No he encontrado nada sobre esto en la base de conocimientos de Mnemosyneum.",
    "it": "Non ho trovato nulla su questo nella base di conoscenza di Mnemosyneum.",
    "nl": "Ik heb hierover niets gevonden in de kennisbank van Mnemosyneum.",
    "pl": "Nie znalazłem nic na ten temat w bazie wiedzy Mnemosyneum.",
    "pt": "Não encontrei nada sobre isso na base de conhecimento do Mnemosyneum.",
    "tr": "Mnemosyneum bilgi tabanında bununla ilgili bir şey bulamadım.",
}


def no_match_answer(sprache: Optional[str] = None) -> str:
    code = (sprache or "de").split("-")[0].split("_")[0].lower()
    return mnemo_name.ersetzen(NO_MATCH_ANSWERS.get(code, NO_MATCH_ANSWERS["en"]))


def _sprachvorgabe(sprache: Optional[str]) -> str:
    """Extra prompt line when a voice pipeline fixes the language (e.g. "fr")."""
    code = (sprache or "").split("-")[0].split("_")[0].lower()
    return "" if code in ("", "de") else (
        f"\nWICHTIG: Antworte ausschließlich in der Sprache mit dem Sprachcode \"{code}\" -- "
        "auch wenn Kontext oder Datum auf Deutsch dastehen.")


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
    "Antworte in der Sprache, in der die Frage gestellt ist (auch bei kurzen "
    "Fragen); nur im Zweifel auf Deutsch. Sprich den Nutzer immer mit „du“ "
    "an bzw. in der jeweiligen Sprache vertraut, nie förmlich."
)
# Why this wording:
#  - "auch bei kurzen Fragen": an earlier "eindeutig" made the model answer
#    short French questions in German (ADR-0157).
#  - informal "du": the owner's wish (2026-12-05), for every model and path.


# ADR-0115: short answers for voice devices (Alexa bridge, Assist/satellites).
# ONE place for the speed knobs, so not every voice path maintains its own
# values: less knowledge in the prompt and brief answers. The RULE keeps them
# brief; max_tokens is only a safety net. At 130 it cut spoken answers off in the
# middle of a sentence (2026-12-27); about 6 s of generation is fine on the current
# GPUs. No keep_alive here: "15m" undid the permanent setting of ADR-0208.
KURZ = {"top_k": 3, "max_context_chars": 2500, "max_tokens": 450}
_KURZ_REGEL = (" Antworte knapp, meist in höchstens drei Sätzen. Verlangt die Frage eine Anleitung, "
               "eine Aufzählung oder eine Erklärung, gib sie vollständig, aber in höchstens zehn Sätzen.")

# End of a sentence -- not the dot of "z. B." or of a number ("1.", "26.").
_SATZENDE = re.compile(r"(?<!\b\w)(?<!\d)[.!?…][\"“”»)]*(?=\s|$)")


def _bis_satzende(text: str) -> str:
    """Text up to its last complete sentence; unchanged if it has none."""
    enden = [m.end() for m in _SATZENDE.finditer(text)]
    return text[:enden[-1]] if enden else text


def _antworttext(antwort: dict) -> str:
    """Ollama's answer; if it ran into the length limit, without the half sentence."""
    text = (antwort.get("message") or {}).get("content") or ""
    return _bis_satzende(text) if antwort.get("done_reason") == "length" else text


def _ganze_saetze(stuecke):
    """Pass on a stream of (text, cut_off) pieces sentence by sentence, so that a half
    sentence at the length limit is never spoken. A text without any sentence end is
    passed on as it is."""
    rest, gesendet, abgeschnitten = "", False, False
    for text, abgeschnitten in stuecke:
        rest += text
        fertig = _bis_satzende(rest)
        if _SATZENDE.search(rest) and len(fertig) < len(rest):   # followed by more: really complete
            gesendet = True
            yield fertig
            rest = rest[len(fertig):]
    if rest and abgeschnitten and (gesendet or _SATZENDE.search(rest)):
        rest = _bis_satzende(rest) if _SATZENDE.search(rest) else ""
    if rest.strip():
        yield rest


def _system_prompt(context: str, spoken: bool, kurz: bool = False) -> str:
    name = mnemo_name.anzeige()      # what the assistant calls itself (ADR-0226)
    if kurz:
        return _system_prompt(context, spoken).replace("\n\n" + context, _KURZ_REGEL + "\n\n" + context, 1)
    if spoken:
        return (
            f"Du bist der {name}-Wissensassistent in einem Sprachdialog. "
            "Beantworte die Frage AUSSCHLIESSLICH anhand des folgenden Kontexts "
            "aus der eigenen Wissensbasis, kurz und in gesprochener Sprache "
            "(keine Markdown-Formatierung, keine Aufzaehlungszeichen -- das wird "
            "vorgelesen). Wenn der Kontext die Frage nicht beantwortet, sage das "
            "ehrlich. " + _LANGUAGE_RULE + "\n\n" + context
        )
    return (
        f"Du bist der {name}-Wissensassistent. Beantworte die Frage "
        "AUSSCHLIESSLICH anhand des folgenden Kontexts aus der eigenen "
        "Wissensbasis. Wenn der Kontext die Frage nicht beantwortet, sage "
        "das ehrlich, statt zu raten. " + _LANGUAGE_RULE + " Antworte kurz und "
        "praezise.\n\n" + context
    )


# --- Web fallback (ADR-0210): answer from the web when the knowledge base has
# nothing. The owner asked the assistant to search the web if it finds nothing
# in its own context (2026-12-26). Guard rails:
#   - ONLY the question goes to the search engine, never any knowledge-base text.
#   - NO web for private/health/financial questions -- their mere wording must
#     not leave the house; those keep the honest "nothing found" answer.
#   - The answer is grounded strictly in the web snippets and marked as coming
#     from the web, so it is never mistaken for stored knowledge.
# SearXNG is local (own container); it does reach out to external engines, hence
# the topic guard above. Reachable as searxng:8080 in the ai-network (openwebui
# container) and 127.0.0.1:8888 on the host (Ask API, CLI).
SEARXNG_URL = "http://searxng:8080" if Path("/.dockerenv").exists() else "http://127.0.0.1:8888"

# Below this best-hit score the knowledge base has nothing CONFIDENT -- a
# marginal, off-topic hit (which the model would otherwise answer from its own
# training, ungrounded) counts as "nothing in the context" and triggers the web
# fallback. A bit above MIN_RELEVANCE_SCORE (0.50) so a genuine match still wins.
WEB_FALLBACK_MIN_HIT = 0.55

# Topics whose mere wording must not be sent to an external search engine.
# (No specific diagnosis terms spelled out here -- they must not live in the
# shipped source; the generic mental-health words below cover those questions,
# and such questions usually hit the owner's own private knowledge anyway.)
_WEB_TABU = (
    "gesund", "krank", "arzt", "ärzt", "aerzt", "diagnos", "symptom", "medikament",
    "therapie", "psych", "depress", "schmerz", "blutdruck", "diabetes",
    "schwanger", "krankheit", "behandlung", "health", "medic", "doctor", "disease",
    "therapy", "passwort", "password", "iban", "kontostand", "gehalt", "steuer",
    "vermögen", "vermoegen", "schulden",
)


# Extra private terms live OUTSIDE the shipped source (never in Git/package):
# a runtime file, so concrete condition/finance words can be blocked without
# spelling them out in the public code.
_WEB_TABU_DATEI = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "web-tabu.txt"
_web_tabu_cache: Optional[tuple] = None          # (state of the file, words)
_DATENSCHUTZ_DATEI = REPO_ROOT / "config" / "mnemo" / "datenschutz.json"


def _web_tabu_begriffe() -> tuple:
    """Built-in words plus the owner's (page "Datenschutz"); read again when the file changed."""
    global _web_tabu_cache
    try:
        stand = _WEB_TABU_DATEI.stat().st_mtime_ns
    except OSError:
        stand = 0
    if _web_tabu_cache is None or _web_tabu_cache[0] != stand:
        begriffe = set(_WEB_TABU)
        try:
            for zeile in _WEB_TABU_DATEI.read_text(encoding="utf-8").splitlines():
                zeile = zeile.strip().lower()
                if zeile and not zeile.startswith("#"):
                    begriffe.add(zeile)
        except OSError:
            pass
        _web_tabu_cache = (stand, tuple(begriffe))
    return _web_tabu_cache[1]


def websuche_erlaubt() -> bool:
    """The owner's switch on the page "Datenschutz" (ADR-0221); on unless switched off."""
    try:
        return json.loads(_DATENSCHUTZ_DATEI.read_text(encoding="utf-8")).get("websuche", True) is not False
    except (OSError, ValueError, AttributeError):
        return True


def _frage_web_tabu(question: str) -> bool:
    q = question.lower()
    return any(w in q for w in _web_tabu_begriffe())


def _frage_ist_privat_llm(question: str) -> bool:
    """Fail-closed LLM gate before any web search: True (= private, keep off the
    web) for health/finance/personal questions AND whenever the model is unsure
    or unreachable. Catches conditions that no keyword list spells out."""
    system = ("Entscheide, ob die folgende Frage ein privates/persönliches Thema "
              "betrifft: Gesundheit, Krankheit, Symptome, Medikamente, Psyche, "
              "Finanzen, Konto, Beziehungen oder Ähnliches. Antworte mit GENAU "
              "einem Wort: ja oder nein.")
    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={"model": ANSWER_MODEL,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": question}],
                  "think": False, "stream": False,
                  # The same context size as every other call: 2048 made Ollama reload the
                  # model here and again for the answer, 7 s per question (2026-12-28).
                  "options": {"num_ctx": ANSWER_NUM_CTX, "num_predict": 3}},
            timeout=20)
        r.raise_for_status()
        wort = (r.json()["message"]["content"] or "").strip().lower()
    except Exception:  # noqa: BLE001
        return True   # model unreachable -> do not risk a web search
    if wort.startswith("nein"):
        return False
    return True       # "ja" or anything unclear -> fail closed (no web)


def _web_suche(question: str, n: int = 5, timeout: int = 15) -> list[dict]:
    """SearXNG results for the bare question (no knowledge-base text)."""
    try:
        r = requests.get(SEARXNG_URL + "/search",
                         params={"q": question, "format": "json", "language": "de"},
                         timeout=timeout)
        r.raise_for_status()
        treffer, gesehen = [], set()
        for t in (r.json().get("results") or []):
            url = str(t.get("url") or "")
            p = urllib.parse.urlsplit(url)
            if p.scheme not in ("http", "https") or not p.netloc or (p.netloc, p.path) in gesehen:
                continue
            gesehen.add((p.netloc, p.path))
            treffer.append({"title": str(t.get("title") or "").strip(), "url": url,
                            "content": str(t.get("content") or "").strip().replace("\n", " ")[:300]})
            if len(treffer) >= n:
                break
        return treffer
    except Exception:  # noqa: BLE001 -- no web answer is a valid outcome, never raise
        return []


def _web_fallback(question: str, spoken: bool = False, kurz: bool = False,
                  sprache: Optional[str] = None) -> Optional[str]:
    """A short, web-grounded answer when the knowledge base had none, or None
    (then the caller keeps the honest no-match answer). See the guard rails above."""
    if not websuche_erlaubt() or _frage_web_tabu(question) or _frage_ist_privat_llm(question):
        return None
    treffer = _web_suche(question)
    if not treffer:
        return None
    quellen = "\n\n".join(f"[{i + 1}] {t['title']}\n{t['content']}" for i, t in enumerate(treffer))
    stil = "Antworte in gesprochener Sprache ohne Aufzählungen oder Markdown. " if spoken else ""
    laenge = _KURZ_REGEL.strip() + " " if kurz else "Fasse dich kurz. "
    system = (
        "Du beantwortest die Frage AUSSCHLIESSLICH anhand der folgenden "
        "Web-Suchergebnisse. Nutze nur, was dort steht, und erfinde nichts. "
        f"{laenge}{stil}{_LANGUAGE_RULE}{_sprachvorgabe(sprache)}\n\n"
        f"Web-Suchergebnisse:\n{quellen}")
    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={"model": ANSWER_MODEL,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": question}],
                  "think": False, "stream": False,
                  "options": {"num_ctx": ANSWER_NUM_CTX,
                              "num_predict": KURZ["max_tokens"] if kurz else 400}},
            timeout=60)
        r.raise_for_status()
        txt = _antworttext(r.json()).strip()
    except Exception:  # noqa: BLE001
        return None
    if not txt:
        return None
    hinweis = (" (aus dem Web)" if spoken
               else "\n\n_(Aus einer Web-Suche, nicht aus deiner Wissensbasis.)_")
    return txt + hinweis


def _frage_aufloesen(question: str, verlauf: Optional[list]) -> str:
    """ADR-0210: rewrite a follow-up into a standalone question, resolving
    back-references ("ein Rezept dafür" -> "ein Rezept für Pfannkuchen") from the
    recent conversation BEFORE anything is searched. So retrieval, the web query
    and the private-topic guard all act on the real, resolved question. `verlauf`
    is a list of recent user turns (strings) or (question, answer) pairs. Returns
    the original question on any failure -- the feature never breaks answering."""
    if not verlauf:
        return question
    fragen = [v[0] if isinstance(v, (list, tuple)) else str(v) for v in verlauf]
    gespraech = "\n".join(f"- {f}" for f in fragen if f)
    if not gespraech:
        return question
    system = ("Formuliere die AKTUELLE Frage als eigenständige, vollständige Frage "
              "um und löse Rückbezüge wie „dafür/dazu/das/es“ aus dem bisherigen "
              "Gespräch auf. Antworte mit NUR der umformulierten Frage, ohne "
              "Anführungszeichen, ohne Erklärung.")
    user = f"Bisherige Fragen:\n{gespraech}\n\nAktuelle Frage: {question}"
    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={"model": ANSWER_MODEL,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}],
                  "think": False, "stream": False,
                  "options": {"num_ctx": ANSWER_NUM_CTX, "num_predict": 80}},
            timeout=30)
        r.raise_for_status()
        neu = (r.json()["message"]["content"] or "").strip().strip('"').strip()
        return neu or question
    except Exception:  # noqa: BLE001
        return question


def answer(question: str, top_k: int = 5, spoken: bool = False, sammlung: Optional[str] = None,
           include_private: bool = False, max_context_chars: Optional[int] = None,
           max_tokens: Optional[int] = None, model: Optional[str] = None,
           keep_alive: Optional[str] = None, kurz: bool = False,
           verlauf: Optional[list] = None) -> dict:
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

    ADR-0114 (Alexa): optional speed knobs for voice assistants
    with a hard time limit (Alexa waits ~8 s) -- `max_context_chars` trims
    the knowledge passed along (less prompt = faster first answer),
    `max_tokens` limits the answer length, `model`/`keep_alive` allow
    a faster or warm-kept model. Without them everything works as
    before -- the other callers don't change.
    """
    if kurz:   # ADR-0115: shared setting for voice devices (see KURZ)
        top_k = min(top_k, KURZ["top_k"])
        max_context_chars = max_context_chars or KURZ["max_context_chars"]
        max_tokens = max_tokens or KURZ["max_tokens"]
    question = _frage_aufloesen(question, verlauf)  # ADR-0210: resolve follow-ups first
    live, answered = live_context(question)  # date/time, weather (Open-Meteo)
    hits = [] if answered else search(question, sammlung=sammlung, top_k=top_k, include_private=include_private)  # ADR-0106
    # ADR-0210: no CONFIDENT knowledge -> try the web (guarded) before answering
    # from a marginal hit or giving up. If the web has nothing, keep the normal
    # path (answer from the weak hits, or the honest no-match).
    if not answered and (not hits or hits[0].score < WEB_FALLBACK_MIN_HIT):
        web = _web_fallback(question, spoken=spoken, kurz=kurz)
        if web:
            return {"answer": web, "hits": []}
    if not hits and not answered:
        return {"answer": mnemo_name.ersetzen(NO_MATCH_ANSWER), "hits": []}

    expanded = expand_context(hits) if hits else []
    context = live + ("\n\n" + format_context(fit_context(expanded, max_chars=max_context_chars) if max_context_chars
                                                 else fit_context(expanded)) if hits else "")  # ADR-0086
    system_prompt = _system_prompt(context, spoken, kurz)
    options = {"num_ctx": ANSWER_NUM_CTX}
    if max_tokens:
        options["num_predict"] = max_tokens

    # Optional: external model (only if switched on + enabled). On
    # any error continue locally -- the existing function is guaranteed to stay.
    # Private knowledge (ADR-0106) never leaves the server, whatever is switched on.
    if externes_llm.aktiv_fuer("ask_api") and not any(h.private for h in hits):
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
    return {"answer": _antworttext(r.json()), "hits": hits}


def answer_stream(question: str, top_k: int = 5, spoken: bool = False, sammlung: Optional[str] = None,
                  include_private: bool = False, kurz: bool = False, sprache: Optional[str] = None):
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
    # ADR-0115: short answer for voice devices -- same values as answer(kurz=True)
    if kurz:
        top_k = min(top_k, KURZ["top_k"])
    live, answered = live_context(question)  # same live data as answer()
    hits = [] if answered else search(question, sammlung=sammlung, top_k=top_k, include_private=include_private)  # ADR-0106
    # ADR-0210: web fallback (guarded) when there is no CONFIDENT knowledge hit.
    if not answered and (not hits or hits[0].score < WEB_FALLBACK_MIN_HIT):
        web = _web_fallback(question, spoken=spoken, kurz=kurz, sprache=sprache)
        if web:
            yield {"type": "chunk", "text": web}
            yield {"type": "done", "answer": web, "hits": []}
            return
        if not hits:
            yield {"type": "no_match"}
            yield {"type": "done", "answer": no_match_answer(sprache), "hits": []}
            return
        # else: fall through and answer from the weak hits below

    expanded = expand_context(hits) if hits else []
    context = live + ("\n\n" + format_context(fit_context(expanded, max_chars=KURZ["max_context_chars"]) if kurz
                                                 else fit_context(expanded)) if hits else "")  # ADR-0086
    system_prompt = _system_prompt(context, spoken, kurz) + _sprachvorgabe(sprache)   # ADR-0157
    options = {"num_ctx": ANSWER_NUM_CTX, **({"num_predict": KURZ["max_tokens"]} if kurz else {})}

    # Optional: stream the external model. The connection is established on
    # the first next() -- if it fails (network/key/HTTP) BEFORE the first token,
    # fall back to local Ollama; the local function stays intact.
    if externes_llm.aktiv_fuer("ask_api") and not any(h.private for h in hits):   # as in answer()
        _gen = externes_llm.chat_stream(system_prompt, question,
                                        max_tokens=(KURZ["max_tokens"] if kurz else None))
        try:
            _first = next(_gen, None)   # triggers the external request here
        except Exception as exc:        # noqa: BLE001 -- error before the first token -> local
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
        },
        timeout=300,
        stream=True,
    )
    r.raise_for_status()

    def stuecke():
        for line in r.iter_lines():
            if not line:
                continue
            piece = json.loads(line)
            yield piece.get("message", {}).get("content", ""), piece.get("done_reason") == "length"
            if piece.get("done"):
                break

    full_text = []
    for text in (_ganze_saetze(stuecke()) if kurz else (t for t, _ in stuecke() if t)):
        full_text.append(text)
        yield {"type": "chunk", "text": text}
    yield {"type": "done", "answer": "".join(full_text), "hits": hits}
