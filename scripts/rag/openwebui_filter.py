"""
title: Mnemosyneum Retrieval (RAG)
description: Grounds every answer in the Mnemosyneum knowledge base (Qdrant/Ollama) before the model sees the question -- automatic, no manual context pasting (ADR-0037, Sprint 011).
"""
import sys

sys.path.insert(0, "/app/backend/data")
import rag_core as core  # bind-mounted read-only, see compose/ki/ollama.yml

from typing import Optional

from pydantic import BaseModel, Field


class Filter:
    class Valves(BaseModel):
        top_k: int = Field(default=5, description="Anzahl Treffer aus der Wissensbasis")
        min_score: float = Field(default=0.50, description="Mindest-Relevanzwert (0-1), ADR-0098: bge-m3")
        # ADR-0106: nur diese Konten (E-Mail, kommagetrennt) bekommen private
        # Wissensobjekte als Kontext. Leer = niemand (fail-closed). Gesetzt von
        # scripts/openwebui_seed_config.py aus config/mnemo/privacy.json.
        owner_emails: str = Field(default="", description="E-Mails der Eigentuemer (private Wissensobjekte)")

    def __init__(self):
        self.valves = self.Valves()
        # Quellenblock je Chat zwischen inlet und outlet merken: er wird der
        # fertigen Antwort deterministisch angehängt, statt darauf zu hoffen,
        # dass das Modell ihn aus dem System-Prompt abschreibt.
        self._footers: dict[str, str] = {}

    @staticmethod
    def _chat_key(body: dict, user: Optional[dict]) -> str:
        meta = body.get("metadata") or {}
        return str(body.get("chat_id") or meta.get("chat_id") or (user or {}).get("id") or "default")

    def _may_see_private(self, user: Optional[dict]) -> bool:
        email = ((user or {}).get("email") or "").strip().lower()
        owners = {e.strip().lower() for e in self.valves.owner_emails.split(",") if e.strip()}
        return bool(email) and email in owners

    async def inlet(self, body: dict, __user__: Optional[dict] = None, __event_emitter__=None) -> dict:
        messages = body.get("messages", [])
        last_user_msg = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"), None
        )
        if not last_user_msg:
            return body

        # Sprint 019 (ADR-0055): this Filter is the one global, always-on
        # (is_global=1 in webui.db's function table) system-message
        # injection point for every Open WebUI chat turn, with or
        # without a RAG hit -- unlike a per-model "system" override, this
        # source file is the intended single source of truth for that
        # behaviour. Root cause: neither installed chat model had any
        # language instruction anywhere in the Open WebUI request path
        # before this, so a plain chat without a knowledge-base hit
        # relied entirely on a model's own, inconsistent default
        # language behaviour. NOTE: unlike core.py (bind-mounted
        # read-only into the container, compose/ki/ollama.yml), Open
        # WebUI Filters run only from the `function.content` database
        # column -- editing this file alone does NOT change the running
        # system. Run scripts/openwebui_seed_config.py to re-sync it.
        language_rule = (
            "Antworte grundsaetzlich auf Deutsch. Wenn die Frage eindeutig "
            "in einer anderen Sprache gestellt wurde, antworte stattdessen "
            "in dieser Sprache."
        )
        hits = core.search(last_user_msg, top_k=self.valves.top_k, min_score=self.valves.min_score,
                           include_private=self._may_see_private(__user__))  # ADR-0106
        if not hits:
            note = (
                "Es wurden keine relevanten Informationen in der Mnemosyneum-"
                "Wissensbasis gefunden. Antworte ehrlich, dass du dazu nichts "
                "in der Wissensbasis findest, statt zu raten. " + language_rule
            )
        else:
            # ADR-0086: cap the context so it fits qwen3:8b's num_ctx 8192 --
            # an untrimmed expansion of a long chat was silently truncated
            # away by Ollama.
            expanded = core.fit_context(core.expand_context(hits))
            note = (
                "Beantworte die folgende Frage bevorzugt anhand dieses Kontexts "
                "aus der Mnemosyneum-Wissensbasis. Wenn der Kontext die Frage "
                "nicht abdeckt, sage das ehrlich, statt zu raten. " + language_rule + "\n\n"
                + core.format_context(expanded)
                + "\n\nRegeln: Erfinde keine Namen, Vornamen, Zahlen oder Fakten, die nicht "
                "im Kontext stehen. Fragt der Nutzer nach einem Video, Podcast oder einer "
                "Person, fasse den Inhalt genau dieser Quelle aus dem Kontext zusammen. "
                "Schreibe am Ende KEINE eigene Quellenliste -- die Quellen werden "
                "automatisch unter deine Antwort gesetzt."
            )
            self._footers[self._chat_key(body, __user__)] = core.format_sources_footer(hits)
            # Quellen sofort als native Open-WebUI-Quellen (Chips unter der Antwort,
            # mit anklickbarem Original-Link) -- der Textblock aus outlet() wird
            # bei gestreamten Antworten erst nach dem Neuladen sichtbar.
            if __event_emitter__:
                seen = set()
                for h in hits:
                    if h.source_uri in seen:
                        continue
                    seen.add(h.source_uri)
                    url = core.origin_url(h.source_uri)
                    try:
                        await __event_emitter__({"type": "citation", "data": {
                            "source": {"name": h.title, "id": url or h.source_uri, **({"url": url} if url else {})},
                            "document": [(h.summary or h.chunk_text or "")[:600]],
                            "metadata": [{"source": url or h.source_uri, "name": h.title,
                                          **({"url": url} if url else {})}],
                        }})
                    except Exception:  # noqa: BLE001 -- Anzeige darf die Antwort nie verhindern
                        pass

        body["messages"] = [{"role": "system", "content": note}] + messages
        return body

    def outlet(self, body: dict, __user__: Optional[dict] = None) -> dict:
        footer = self._footers.pop(self._chat_key(body, __user__), "")
        if not footer:
            return body
        for m in reversed(body.get("messages", [])):
            if m.get("role") == "assistant":
                content = m.get("content") or ""
                # Vom Modell abgeschriebene Kontextliste ("[3] Titel (docs/...)") entfernen --
                # die Quellen stehen ohnehin im angehängten Block.
                import re as _re
                content = _re.sub(r"(?m)^\s*(?:[-*]\s*)?\[\d+\][^\n]*\n?", "", content)
                content = _re.sub(r"(?m)^[^\n]*\(docs/[^)\n]*\)[^\n]*\n?", "", content)
                content = _re.sub(r"(?m)^\s*(?:\*\*)?Quellen(?:\*\*)?:?\s*$\n?(?=\s*$)", "", content)
                m["content"] = content
                if "**Quellen:**" not in content:
                    m["content"] = content.rstrip() + footer
                break
        return body
