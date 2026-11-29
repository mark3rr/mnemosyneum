"""LLM-Chat-Importer fuer die Wissensdatenbank (Ergaenzung zu job_api.py).

Liest den Daten-Export eines LLM-as-a-Service-Anbieters (ZIP), normalisiert
die Unterhaltungen in ein gemeinsames Format und schreibt jede Unterhaltung
als Markdown-Wissensquelle -- exakt derselbe Weg wie "Wissen per URL"
(docs/externe-quellen/ + knowledge/sources/), nur mit vielen Quellen auf
einmal. Die eigentliche Kuratierung (Zusammenfassung, Chunks, Index) macht
danach wie immer die Knowledge Pipeline.

Unterstuetzte Exporte (automatisch erkannt):

- OpenAI / ChatGPT: conversations.json (oder conversations-NNN.json),
  Baumstruktur unter "mapping". Projekte erkennt man an einer
  gizmo_id/conversation_template_id mit Praefix "g-p-"; der Export
  enthaelt deren *Namen* nicht -- die werden in der Vorschau vergeben
  (die KI schlaegt einen Namen anhand der Chat-Titel vor).
- Anthropic / Claude: conversations.json ("chat_messages") und
  projects.json (Projekte inkl. Name, Beschreibung, Projektdokumente).

Neue Anbieter = eine weitere _parse_<anbieter>()-Funktion + Eintrag in
_detect(); der Rest (Vorschau, Zuordnung, Schreiben) ist anbieterneutral.

Die ZIP-Datei wird nie auf die Platte entpackt -- es werden nur die
benoetigten JSON-Dateien direkt aus dem Archiv gelesen.
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

PROVIDER_LABELS = {"openai": "ChatGPT", "claude": "Claude"}
UNGROUPED = "_ohne_projekt"
OLLAMA_URL = "http://localhost:11434"
SUGGEST_MODEL = "qwen3:8b"


# --- Hilfen ------------------------------------------------------------------
def slugify(text: str, fallback: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:60].rstrip("-") or fallback


def _iso(ts) -> str | None:
    """Unix-Zeitstempel (OpenAI) oder ISO-String (Claude) -> ISO-String."""
    if ts is None or ts == "":
        return None
    if isinstance(ts, (int, float)):
        return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(ts)


def _find_members(zf: zipfile.ZipFile, pattern: str) -> list[str]:
    rx = re.compile(pattern)
    return sorted(n for n in zf.namelist() if rx.search(n.rsplit("/", 1)[-1]) and not n.startswith("__MACOSX"))


def _load_json_members(zf: zipfile.ZipFile, names: list[str]):
    out = []
    for n in names:
        with zf.open(n) as f:
            data = json.load(f)
        if isinstance(data, list):
            out.extend(data)
        else:
            out.append(data)
    return out


# --- OpenAI ------------------------------------------------------------------
def _openai_text(message: dict) -> str:
    content = message.get("content") or {}
    ctype = content.get("content_type")
    if ctype in ("text", "multimodal_text"):
        parts = []
        for p in content.get("parts") or []:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict):
                if p.get("content_type") == "image_asset_pointer":
                    parts.append("[Bild]")
                elif p.get("content_type") == "audio_transcription":
                    parts.append(p.get("text", ""))
                elif isinstance(p.get("text"), str):
                    parts.append(p["text"])
        return "\n\n".join(x for x in parts if x and x.strip())
    if ctype == "code":
        txt = content.get("text") or ""
        return f"```\n{txt}\n```" if txt.strip() else ""
    # thoughts, reasoning_recap, execution_output, tether_* usw.: interne
    # Zwischenschritte, kein Gespraechsinhalt -- bewusst weggelassen.
    return ""


def _parse_openai(raw: list[dict]) -> tuple[list[dict], dict]:
    conversations, projects = [], {}
    for c in raw:
        mapping = c.get("mapping") or {}
        # Den tatsaechlich angezeigten Gespraechsverlauf rekonstruieren:
        # vom current_node ueber "parent" zur Wurzel (verworfene Antwort-
        # Varianten/Zweige werden so automatisch ausgelassen).
        node_id = c.get("current_node")
        chain = []
        seen = set()
        while node_id and node_id in mapping and node_id not in seen:
            seen.add(node_id)
            chain.append(mapping[node_id])
            node_id = mapping[node_id].get("parent")
        if not chain:  # Fallback: alle Knoten nach Zeit
            chain = sorted(mapping.values(), key=lambda n: ((n.get("message") or {}).get("create_time") or 0), reverse=True)
        messages = []
        for node in reversed(chain):
            m = node.get("message")
            if not m:
                continue
            role = (m.get("author") or {}).get("role")
            if role not in ("user", "assistant"):
                continue
            if (m.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
                continue
            text = _openai_text(m).strip()
            if text:
                messages.append({"role": role, "text": text, "time": _iso(m.get("create_time"))})

        project_key = None
        for k in ("conversation_template_id", "gizmo_id"):
            v = c.get(k)
            if isinstance(v, str) and v.startswith("g-"):
                project_key = v
                break
        if project_key and project_key not in projects:
            kind = "Projekt" if project_key.startswith("g-p-") else "Custom GPT"
            projects[project_key] = {"key": project_key, "name": "", "kind": kind, "description": "", "docs": []}

        conversations.append({
            "id": c.get("conversation_id") or c.get("id"),
            "title": (c.get("title") or "").strip() or "Ohne Titel",
            "created": _iso(c.get("create_time")),
            "updated": _iso(c.get("update_time")),
            "project_key": project_key,
            "messages": messages,
        })
    return conversations, projects


# --- Claude ------------------------------------------------------------------
def _claude_text(msg: dict) -> str:
    parts = []
    for block in msg.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
            parts.append(block["text"])
    text = "\n\n".join(parts) if parts else (msg.get("text") or "")
    for att in msg.get("attachments") or []:
        name = att.get("file_name") or "Anhang"
        extracted = (att.get("extracted_content") or "").strip()
        if extracted:
            text += f"\n\n**Anhang: {name}**\n\n{extracted}"
    return text


def _parse_claude(raw: list[dict], raw_projects: list[dict]) -> tuple[list[dict], dict]:
    projects = {}
    for p in raw_projects:
        key = p.get("uuid")
        if not key:
            continue
        docs = [{"filename": d.get("filename") or "dokument", "content": d.get("content") or ""}
                for d in (p.get("docs") or []) if (d.get("content") or "").strip()]
        projects[key] = {"key": key, "name": p.get("name") or "", "kind": "Projekt",
                         "description": p.get("description") or "", "docs": docs}
    conversations = []
    for c in raw:
        project_key = c.get("project_uuid") or (c.get("project") or {}).get("uuid")
        if project_key and project_key not in projects:
            projects[project_key] = {"key": project_key, "name": "", "kind": "Projekt", "description": "", "docs": []}
        messages = []
        for m in c.get("chat_messages") or []:
            role = {"human": "user", "assistant": "assistant"}.get(m.get("sender"))
            text = _claude_text(m).strip()
            if role and text:
                messages.append({"role": role, "text": text, "time": _iso(m.get("created_at"))})
        conversations.append({
            "id": c.get("uuid"),
            "title": (c.get("name") or "").strip() or "Ohne Titel",
            "created": _iso(c.get("created_at")),
            "updated": _iso(c.get("updated_at")),
            "project_key": project_key,
            "messages": messages,
        })
    return conversations, projects


# --- Erkennung ---------------------------------------------------------------
def parse_export(zip_path: Path) -> dict:
    """ZIP lesen -> {"provider", "conversations", "projects"}. Wirft ValueError."""
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise ValueError("Die Datei ist kein gültiges ZIP-Archiv.") from exc
    with zf:
        conv_names = _find_members(zf, r"^conversations(-\d+)?\.json$")
        if not conv_names:
            raise ValueError("Keine conversations.json im ZIP gefunden -- ist das ein Datenexport von ChatGPT oder Claude?")
        raw = _load_json_members(zf, conv_names)
        sample = next((c for c in raw if isinstance(c, dict)), {})
        if "mapping" in sample:
            provider = "openai"
            conversations, projects = _parse_openai(raw)
        elif "chat_messages" in sample:
            provider = "claude"
            raw_projects = _load_json_members(zf, _find_members(zf, r"^projects\.json$"))
            conversations, projects = _parse_claude(raw, raw_projects)
        else:
            raise ValueError("Unbekanntes Exportformat (weder ChatGPT- noch Claude-Struktur erkannt).")
    conversations = [c for c in conversations if c["id"]]
    return {"provider": provider, "conversations": conversations, "projects": projects}


def summarize_groups(parsed: dict, min_messages: int = 2) -> list[dict]:
    """Gruppen (Projekte + 'Ohne Projekt') fuer die Vorschau."""
    groups: dict[str, dict] = {}
    for key, p in parsed["projects"].items():
        groups[key] = {**{k: v for k, v in p.items() if k != "docs"}, "doc_count": len(p.get("docs", [])),
                       "conversations": 0, "short": 0, "titles": []}
    groups[UNGROUPED] = {"key": UNGROUPED, "name": "Ohne Projekt", "kind": "Sammelgruppe", "description": "",
                         "doc_count": 0, "conversations": 0, "short": 0, "titles": []}
    for c in parsed["conversations"]:
        g = groups[c["project_key"] or UNGROUPED]
        if len(c["messages"]) < min_messages:
            g["short"] += 1
            continue
        g["conversations"] += 1
        if len(g["titles"]) < 30:
            g["titles"].append(c["title"])
    return [g for g in groups.values() if g["conversations"] or g["doc_count"] or g["short"]]


# --- KI-Vorschlaege ----------------------------------------------------------
def _ollama_json(prompt: str, schema: dict, timeout: int = 180) -> dict | None:
    body = json.dumps({
        "model": SUGGEST_MODEL, "stream": False, "think": False, "format": schema,
        "options": {"temperature": 0.2},
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(json.loads(r.read())["message"]["content"])
    except Exception:  # noqa: BLE001 -- Vorschlag ist optional, nie fatal
        return None


def _topic_list_text(topics: list[dict]) -> str:
    # ADR-0106: private Themen sichtbar markieren, damit das Modell sie bei
    # persoenlichen Inhalten bevorzugt (statt z. B. "technology" fuer
    # einen Chat ueber eine eigene Diagnose).
    return "\n".join(
        f"- {t['id']}: {t['name']}{' [PRIVAT]' if 'privat' in (t.get('tags') or []) else ''}"
        f" -- {t.get('description', '')[:160]}" for t in topics)


# ADR-0106: Gesundheitsthemen landeten per KI-Zuordnung in IT/Sport/Alltag
# (Stichprobe: neun persoenliche Gesundheits-Chats unter "technology",
# "Alltag" und "Ausdauersport"). Regel fuer den Prompt + ein
# Schluesselwort-Netz, das im Zweifel zum privaten Gesundheitsthema
# zieht -- eine Fehlzuordnung dorthin ist harmlos (nur privat), eine
# Fehlzuordnung von dort weg gibt persoenliche Inhalte frei.
PRIVACY_RULE = (
    "Persönliche Gesundheit -- Körper, Psyche, Diagnosen (z. B. ADHS), Befunde, Arztbesuche, "
    "Medikamente, Hormone, Substanzen/Drogen, Krankheit -- gehört IMMER zum mit [PRIVAT] "
    "markierten Gesundheitsthema, auch wenn IT, Arbeit, Sport oder Alltag mitspielen."
)
HEALTH_TOPIC_ID = "gesundheit"
HEALTH_PATTERN = re.compile(
    r"(?<![\w-])(adhs|adhd|befund|diagnos|arzt|ärzt|psychiat|psycholog|psychotherap|therapeut|"
    r"medikament|tablette|dosierung|nebenwirkung|symptom|krankheit|erkrank|allergi|infekt|"
    r"testosteron|cortisol|hormon|blutwert|blutdruck|cannabis|kiffen|muscimol|peptid|"
    r"methylphenidat|ritalin|elvanse|karpaltunnel|hexenschuss)",
    re.IGNORECASE,
)


def health_override(text: str, topics: list[dict]) -> str | None:
    """Gesundheitsthema-id, wenn `text` eindeutig Gesundheitsbegriffe enthaelt
    und das Thema existiert und privat ist -- sonst None."""
    t = next((t for t in topics if t["id"] == HEALTH_TOPIC_ID), None)
    if t and "privat" in (t.get("tags") or []) and HEALTH_PATTERN.search(text or ""):
        return HEALTH_TOPIC_ID
    return None


def suggest_for_group(group: dict, topics: list[dict]) -> dict:
    """Thema (vorhanden oder neu) + ggf. Projektname fuer eine Gruppe vorschlagen."""
    ids = [t["id"] for t in topics]
    schema = {
        "type": "object",
        "properties": {
            "project_name": {"type": "string"},
            "topic_id": {"type": "string", "enum": ids + ["NEU"]},
            "new_topic_name": {"type": "string"},
            "new_topic_description": {"type": "string"},
        },
        "required": ["project_name", "topic_id", "new_topic_name", "new_topic_description"],
    }
    titles = "\n".join(f"- {t}" for t in group["titles"][:30])
    prompt = (
        "Du ordnest ein Projekt aus einem KI-Chat-Export einer persönlichen Wissensdatenbank zu.\n\n"
        f"Projektname laut Export: {group.get('name') or '(unbekannt)'}\n"
        f"Projektbeschreibung: {group.get('description') or '(keine)'}\n"
        f"Titel der Unterhaltungen in diesem Projekt:\n{titles or '(keine)'}\n\n"
        f"Vorhandene Themen (id: Name -- Beschreibung):\n{_topic_list_text(topics)}\n\n"
        "Aufgaben:\n"
        "1. project_name: Wenn der Projektname unbekannt ist, gib einen kurzen, treffenden deutschen Namen an "
        "(2-4 Wörter), sonst übernimm ihn.\n"
        "2. topic_id: Wähle die id des vorhandenen Themas, das inhaltlich klar passt. Passt keines wirklich, "
        "antworte mit NEU. Ordne nichts gezwungen zu. " + PRIVACY_RULE + "\n"
        "3. Bei NEU: new_topic_name (kurz, deutsch, allgemein genug für ähnliche künftige Inhalte, z. B. "
        "'Elektronik' statt 'ESP32-Lötprojekt März') und new_topic_description (ein Satz). Sonst beide leer.\n"
        "Antworte nur mit JSON."
    )
    res = _ollama_json(prompt, schema)
    if not res:
        return {"project_name": group.get("name") or "", "topic_id": None, "new_topic": None, "ok": False}
    new_topic = None
    topic_id = res.get("topic_id")
    if topic_id == "NEU" or topic_id not in ids:
        topic_id = None
        if res.get("new_topic_name"):
            new_topic = {"name": res["new_topic_name"].strip(), "description": res.get("new_topic_description", "").strip()}
    return {"project_name": (group.get("name") or res.get("project_name") or "").strip(),
            "topic_id": topic_id, "new_topic": new_topic, "ok": True}


def classify_conversation(conv: dict, topics: list[dict]) -> str | None:
    """Fuer 'Ohne Projekt' im Modus 'auto': bestes vorhandenes Thema oder None."""
    ids = [t["id"] for t in topics]
    schema = {"type": "object", "properties": {"topic_id": {"type": "string", "enum": ids + ["KEINES"]}},
              "required": ["topic_id"]}
    first_user = next((m["text"] for m in conv["messages"] if m["role"] == "user"), "")[:800]
    prompt = (
        "Ordne diese KI-Unterhaltung genau einem Thema einer persönlichen Wissensdatenbank zu.\n\n"
        f"Titel: {conv['title']}\nErste Frage: {first_user}\n\n"
        f"Themen:\n{_topic_list_text(topics)}\n\n"
        "Antworte mit der id des klar passenden Themas, oder KEINES, wenn keines wirklich passt. "
        + PRIVACY_RULE + " Nur JSON."
    )
    res = _ollama_json(prompt, schema, timeout=120)
    tid = (res or {}).get("topic_id")
    tid = tid if tid in ids else None
    # ADR-0106: Schluesselwort-Netz -- Titel/erste Frage mit eindeutigen
    # Gesundheitsbegriffen nie in ein oeffentliches Thema.
    override = health_override(f"{conv['title']}\n{first_user}", topics)
    return override or tid


# --- Schreiben ---------------------------------------------------------------
def conversation_markdown(conv: dict, provider: str, project_name: str | None) -> str:
    label = PROVIDER_LABELS.get(provider, provider)
    date = (conv.get("created") or "")[:10]
    meta = " · ".join(x for x in (label, f"Projekt: {project_name}" if project_name else "", date) if x)
    lines = [
        "---",
        f"title: {json.dumps(conv['title'], ensure_ascii=False)}",
        f"provider: {provider}",
        f"conversation_id: {conv['id']}",
        f"project: {json.dumps(project_name or '', ensure_ascii=False)}",
        f"created: {conv.get('created') or ''}",
        f"updated: {conv.get('updated') or ''}",
        "---",
        "",
        f"# {conv['title']}",
        "",
        f"_{meta}_",
        "",
    ]
    for m in conv["messages"]:
        who = "Frage" if m["role"] == "user" else f"Antwort ({label})"
        lines += [f"## {who}", "", m["text"].strip(), ""]
    return "\n".join(lines)


def project_doc_markdown(doc: dict, provider: str, project_name: str) -> str:
    return (f"# {doc['filename']}\n\n_{PROVIDER_LABELS.get(provider, provider)} · Projektdokument aus "
            f"\"{project_name}\"_\n\n{doc['content'].strip()}\n")


def existing_import_index(sources_dir: Path) -> dict[str, Path]:
    """(provider:conversation_id) -> Quelldatei, fuer doppelte/erneute Importe."""
    index = {}
    for f in sources_dir.glob("*.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        imp = (d.get("config") or {}).get("llm_import")
        if imp and imp.get("provider") and imp.get("item_id"):
            index[f"{imp['provider']}:{imp['item_id']}"] = f
    return index


def build_source(source_id: str, name: str, description: str, uri: str, topic_id: str,
                 tags: list[str], llm_import: dict, now: str) -> dict:
    return {
        "id": source_id, "name": name[:200], "description": description, "source_type": "markdown",
        "uri": uri, "active": True, "topics": [topic_id], "tags": tags, "priority": "low",
        # Importierte Chats aendern sich nicht von selbst -- Aktualisierung
        # nur durch einen erneuten Import (dann greift die Pruefsumme).
        "update_interval": None, "schedule": None, "last_successful_run": None, "last_error": None,
        "last_wissensobjekt_id": None, "version": 1, "last_known_checksum": None, "owner": "admin",
        "config": {"encoding": "utf-8", "llm_import": llm_import},
    }
