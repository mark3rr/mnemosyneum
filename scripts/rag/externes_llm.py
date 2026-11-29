# =============================================================================
# Mnemosyneum -- Optionales externes, OpenAI-kompatibles Antwort-Modell
# -----------------------------------------------------------------------------
# Datei : scripts/rag/externes_llm.py
# Zweck : Erlaubt, die Antworten der Ask-API (Wissens-Chat UND Nemo) statt vom
#         lokalen Ollama von einem externen /v1/chat/completions-Dienst
#         erzeugen zu lassen (OpenAI, OpenRouter, Mistral, Groq, Together,
#         lokale Proxys ...). Generisch: ein Base-URL-Feld + API-Key + Modell.
# Grundsatz: LOKAL (Ollama) bleibt Standard. Nur wenn die Konfig aktiv ist UND
#         den Bereich freigibt, wird extern gefragt; scheitert das, faellt der
#         Aufrufer (core.py) sauber auf lokal zurueck.
# Sicherheit: Der API-Key ist geheim -- liegt 0600 in config/mnemo/zugaenge/
#         externes-llm.json (nicht im Git/Paket), wird nie geloggt und nie an
#         den Browser zurueckgegeben (Maskierung uebernimmt die job_api).
# Aufrufer: scripts/rag/core.py (answer / answer_stream). Bearbeitet wird die
#         Konfig ueber die Dashboard-Kachel 'Externes LLM' (job_api).
# =============================================================================
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, Optional

import requests

# Secret-Konfig: config/mnemo/zugaenge/ ist komplett gitignored (siehe
# .gitignore) -- der Key verlaesst das System also nie ueber Git/Paket.
KONFIG = Path(__file__).resolve().parents[2] / "config" / "mnemo" / "zugaenge" / "externes-llm.json"

# Standardwerte, falls die Datei fehlt/kaputt ist -> Verhalten = lokal.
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
    """True, wenn fuer diesen Bereich ('ask_api'/'open_webui') ein externes
    Modell vollstaendig konfiguriert und eingeschaltet ist."""
    k = lade()
    return bool(k["aktiv"] and k["base_url"] and k["api_key"] and k["modell"]
               and k["nutzen_fuer"].get(bereich))


def _url(base: str) -> str:
    # Base-URL enthaelt per Konvention schon das /v1 (wie bei OpenAI).
    return base.rstrip("/") + "/chat/completions"


def _nachrichten(system_prompt: str, frage: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": frage},
    ]


def chat(system_prompt: str, frage: str, max_tokens: Optional[int] = None) -> str:
    """Blockierende Antwort vom externen Modell. Wirft bei Fehler (der Aufrufer
    faengt und faellt auf lokal zurueck)."""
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
    """Token-Strom vom externen Modell (OpenAI-SSE). Der eigentliche Verbindungs-
    aufbau samt raise_for_status laeuft beim ersten next() -- so kann der
    Aufrufer einen Fehler VOR dem ersten Token erkennen und lokal weitermachen."""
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
