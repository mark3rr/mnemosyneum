# =============================================================================
# Mnemosyneum -- optional external, OpenAI-compatible answer model
# -----------------------------------------------------------------------------
# File  : scripts/rag/externes_llm.py
# Purpose: allows the Ask API's answers (knowledge chat AND Nemo) to be produced by an
#         external /v1/chat/completions service instead of the
#         local Ollama (OpenAI, OpenRouter, Mistral, Groq, Together,
#         local proxies ...). Generic: a base URL field + API key + model.
# Principle: LOCAL (Ollama) stays the default. Only if the config is active AND
#         enables the area, the external model is asked; if that fails, the
#         caller (core.py) falls back cleanly to local.
# Security: the API key is secret -- stored 0600 in config/mnemo/zugaenge/
#         externes-llm.json (not in Git/package), never logged and never returned to
#         the browser (job_api does the masking).
# Callers: scripts/rag/core.py (answer / answer_stream). The config is edited
#         via the dashboard tile 'Externes LLM' (job_api).
# =============================================================================
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, Optional

import requests

# Secret config: config/mnemo/zugaenge/ is completely gitignored (see
# .gitignore) -- so the key never leaves the system via Git/package.
KONFIG = Path(__file__).resolve().parents[2] / "config" / "mnemo" / "zugaenge" / "externes-llm.json"

# Defaults in case the file is missing/broken -> behavior = local.
_STD = {
    "aktiv": False, "base_url": "", "api_key": "", "modell": "",
    "nutzen_fuer": {"ask_api": True, "open_webui": True},
}


def lade() -> dict:
    """Konfig robust lesen (nie werfen) -- fehlt/kaputt => Standard (= lokal)."""
    try:
        d = json.loads(KONFIG.read_text())
    except Exception:
        return {**_STD, "nutzen_fuer": dict(_STD["nutzen_fuer"])}
    nf = d.get("nutzen_fuer") or {}
    return {
        "aktiv": bool(d.get("aktiv")),
        "base_url": (d.get("base_url") or "").strip(),
        "api_key": (d.get("api_key") or "").strip(),
        "modell": (d.get("modell") or "").strip(),
        "nutzen_fuer": {
            "ask_api": bool(nf.get("ask_api", True)),
            "open_webui": bool(nf.get("open_webui", True)),
        },
    }


def aktiv_fuer(bereich: str) -> bool:
    """True if an external model is fully configured and switched on
    for this area ('ask_api'/'open_webui')."""
    k = lade()
    return bool(k["aktiv"] and k["base_url"] and k["api_key"] and k["modell"]
               and k["nutzen_fuer"].get(bereich))


def _url(base: str) -> str:
    # By convention the base URL already contains the /v1 (as with OpenAI).
    return base.rstrip("/") + "/chat/completions"


def _nachrichten(system_prompt: str, frage: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": frage},
    ]


def chat(system_prompt: str, frage: str, max_tokens: Optional[int] = None) -> str:
    """Blocking answer from the external model. Raises on error (the caller
    catches it and falls back to local)."""
    k = lade()
    body: dict = {"model": k["modell"], "messages": _nachrichten(system_prompt, frage), "stream": False}
    if max_tokens:
        body["max_tokens"] = max_tokens
    r = requests.post(
        _url(k["base_url"]), json=body,
        headers={"Authorization": f"Bearer {k['api_key']}", "Content-Type": "application/json"},
        timeout=300,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def chat_stream(system_prompt: str, frage: str, max_tokens: Optional[int] = None) -> Iterator[str]:
    """Token stream from the external model (OpenAI SSE). The actual connection
    setup including raise_for_status happens on the first next() -- so the
    caller can detect an error BEFORE the first token and continue locally."""
    k = lade()
    body: dict = {"model": k["modell"], "messages": _nachrichten(system_prompt, frage), "stream": True}
    if max_tokens:
        body["max_tokens"] = max_tokens
    r = requests.post(
        _url(k["base_url"]), json=body,
        headers={"Authorization": f"Bearer {k['api_key']}", "Content-Type": "application/json"},
        timeout=300, stream=True,
    )
    r.raise_for_status()
    for line in r.iter_lines():
        if not line:
            continue
        s = line.decode("utf-8").strip() if isinstance(line, (bytes, bytearray)) else line.strip()
        if not s.startswith("data:"):
            continue
        rest = s[len("data:"):].strip()
        if rest == "[DONE]":
            break
        try:
            piece = json.loads(rest)
        except Exception:
            continue
        delta = (piece.get("choices") or [{}])[0].get("delta", {}).get("content")
        if delta:
            yield delta


def maskiere_key(key: str) -> str:
    """Key fuer die Anzeige maskieren -- nie den Klartext zeigen."""
    if not key:
        return ""
    return "••••" + key[-4:] if len(key) > 4 else "••••"
