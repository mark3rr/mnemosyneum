"""
title: Mnemosyneum Retrieval (RAG)
description: Grounds every answer in the Mnemosyneum knowledge base (Qdrant/Ollama) before the model sees the question -- automatic, no manual context pasting (ADR-0037, Sprint 011).
"""
import importlib.util
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, "/app/backend/data")
import rag_core as core  # bind-mounted read-only, see compose/ki/ollama.yml

from typing import Optional

from pydantic import BaseModel, Field

# --- Owner's health data (Apple Health + Strava, ADR-0099/0106) ---------------
# The measured values live in the private health database behind the Job API
# (page "Gesundheit"), not in the knowledge base -- RAG never saw them, so the
# chat "found none of my health data" (2026-12-01). For the owner only, a
# health-related question gets a compact summary from GET /v1/health/summary
# as extra context. Everything stays on the server (Ollama is local).
# Word boundaries on short stems: "rad" must not fire on "gerade", "lauf" not
# on "Ablauf". A false hit only costs one local API call and some context.
HEALTH_WORDS = re.compile(
    r"gesundheit|puls|herzfreq|\bherz|\bhrv\b|schlaf|schritte|training|trainier|erholung|"
    r"belastung|fitness|\bform\b|kalorie|\bkcal\b|ernährung|ernaehrung|protein|vo2|"
    r"sauerstoff|spo2|atemfreq|workout|\bsport|\brad\b|radfahr|radtour|gefahren|\blauf|"
    r"gelaufen|joggen|wander|strava|apple health|\bzonen?\b|\bctl\b|\batl\b|\btsb\b|"
    r"ermüd|ermued|\bmüde|\bmuede|gewicht|\bwatch\b",
    re.IGNORECASE)
# Daily values: key in the summary -> (label, digits). Order = order in the text.
HEALTH_DAILY = {
    "resting_hr": ("Ruhepuls (bpm)", 0), "hrv_ms": ("HRV (ms)", 0), "sleep_h": ("Schlaf (h)", 1),
    "steps": ("Schritte", 0), "active_kcal": ("Aktive kcal", 0), "exercise_min": ("Trainingsminuten", 0),
    "hr_avg": ("Puls Tagesmittel (bpm)", 0), "walking_hr": ("Gehpuls (bpm)", 0), "spo2": ("SpO2 (%)", 1),
    "resp_rate": ("Atemfrequenz (/min)", 1), "vo2max": ("VO2max", 1), "distance_km": ("Distanz (km)", 1),
    "intake_kcal": ("Aufgenommene kcal", 0), "protein_g": ("Protein (g)", 0),
}
# --- "Sag: …" and "Lies mir … vor" as on the Mnemo-Terminal (ADR-0215, ADR-0231) ---
# One rule for all ways in: the same file that the terminal and Home Assistant use, read through
# the repository mount of the container (compose/ki/ollama.yml). Missing = the chat works as before.
_WEICHE = Path("/daten/mnemo/services/smarthome/homeassistant/config/custom_components/mnemosyneum_conversation/weiche.py")


def _vorlesebitte(text: str) -> Optional[tuple]:
    try:
        spec = importlib.util.spec_from_file_location("mnemo_weiche", _WEICHE)
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        return modul.vorlesebitte(text)
    except Exception:  # noqa: BLE001 -- without the rule it is an ordinary question
        return None


# Presses the page's own "read aloud" button once the answer is there: same voice, same stop
# button, and the page has already unlocked sound with the tap on "send" (iPhone). Only in the
# tab the owner looks at, otherwise every open one would speak. It must return at once: the page
# waits for it and then puts back the message as it was before, that is, empty.
VORLESEN_JS = """
const id = %s;
if (window.__mnemoVorgelesen === id || document.visibilityState !== 'visible') return;
window.__mnemoVorgelesen = id;
let versuche = 600;
const warten = setInterval(() => {
  const knopf = document.getElementById('speak-button-' + id);
  if (!knopf && --versuche > 0) return;
  clearInterval(warten);
  if (knopf) setTimeout(() => document.getElementById('speak-button-' + id)?.click(), 250);
}, 150);
"""
# SVG graphics (ADR-0143, ADR-0152): logos and illustrations go through the tool
# "SVG-Grafik" (image model + vectorizer, scripts/rag/openwebui_svg_tool.py) --
# hand-written SVG code from the language model looked poor next to the picture
# (2026-12-06). Only simple icons, shapes and diagrams are still written as code;
# Open WebUI shows a live preview of svg code blocks.
SVG_WORDS = re.compile(r"\bsvg\b|vektor|\blogo\b|\bicon\b|piktogramm|\bgrafik\b|illustration|diagramm",
                       re.IGNORECASE)
SVG_RULE = ("Wenn ein Logo, eine Illustration oder Grafik als SVG/Vektor gewünscht ist: Rufe sofort das "
            "Werkzeug svg_erzeugen auf (konkrete Beschreibung: Motiv, Farben, Stil, ein gewünschter "
            "Schriftzug in Anführungszeichen) -- ohne Rückfragen, ohne eigenen SVG-Code, nicht das "
            "Bild-Werkzeug. Nur für einfache Icons, Formen oder Diagramme schreibst du selbst gültiges "
            "SVG (mit xmlns und viewBox, ohne externe Dateien) in genau einem Codeblock ```svg ... ```.")
# ADR-0167: a photo is attached -- changing it is edit_image's job. Without this
# hint the model drew a new picture from text (or reached for the SVG tool), and
# the result did not resemble the photo at all (2026-12-06).
FOTO_RULE = ("Der Nutzer hat ein Bild angehängt. Soll es verändert oder umgestaltet werden (Stil, Epoche, "
             "Hintergrund, Filter, etwas hinzufügen oder entfernen), rufe das Werkzeug edit_image mit "
             "diesem Bild auf -- nicht generate_image und nicht svg_erzeugen, denn die zeichnen ohne das Foto. "
             "Beschreibe im Prompt nur die gewünschte Änderung und dass Personen und Aufbau erhalten bleiben. "
             "Nachbesserung eines schon erzeugten Bildes (z. B. \"Gesicht ähnlicher\"): übergib in image_urls "
             "ZUERST das zuletzt erzeugte Bild und DANACH das Originalfoto des Nutzers, und schreibe z. B. "
             "\"Keep image 1 exactly as it is (style, clothes, background), but make the face match the person "
             "in image 2 exactly\". Schicke nie nur das Originalfoto mit \"wie im Original\" -- das liefert "
             "einfach das Original zurück.")


def _nur_text(inhalt) -> str:
    """Text of a message: the string itself, or the text parts of a multimodal list."""
    if isinstance(inhalt, str):
        return inhalt
    if isinstance(inhalt, list):
        return " ".join(t.get("text", "") for t in inhalt if isinstance(t, dict) and t.get("type") == "text").strip()
    return ""


# 2026-12-06: with "Generate an image" on by default (ADR-0151) the model answered
# "Biergarten-Logo als SVG" with the image tool (a pixel picture after a minute,
# the user cancelled). An explicit SVG/vector wish switches the image tool off for
# that one message (the filter runs before Open WebUI picks the tools).
SVG_EXPLICIT = re.compile(r"\bsvg\b|vektor", re.IGNORECASE)
HEALTH_MAX_WORKOUTS = 10   # the most recent sessions, enough for "last week" questions
HEALTH_RECENT_DAYS = 7     # daily values listed individually; older ones only as average


def _health_days(question: str) -> int:
    """Period from the wording: year > months > default 30 days."""
    q = question.lower()
    if "jahr" in q:
        return 365
    if "monat" in q or "quartal" in q:
        return 90
    return 30


def _fmt(v, digits: int) -> str:
    return f"{v:.{digits}f}" if digits else f"{round(v):d}"


def _health_context(d: dict) -> str:
    """Condense the health summary into a short German text for the model."""
    lines = [f"Zeitraum: {d.get('since')} bis {d.get('end')}."]
    daily = d.get("daily") or {}
    for key, (label, digits) in HEALTH_DAILY.items():
        series = [(day, v) for day, v in daily.get(key) or [] if isinstance(v, (int, float))]
        if not series:
            continue
        avg = sum(v for _, v in series) / len(series)
        recent = ", ".join(f"{day[8:10]}.{day[5:7]}. {_fmt(v, digits)}" for day, v in series[-HEALTH_RECENT_DAYS:])
        lines.append(f"- {label}: Schnitt {_fmt(avg, digits)} ({len(series)} Tage); zuletzt: {recent}")
    training = d.get("training") or {}
    rec = training.get("recovery") or {}
    if rec:
        lines.append(f"Trainingszustand: {rec.get('state')} (Fitness CTL {rec.get('ctl')}, Ermüdung ATL "
                     f"{rec.get('atl')}, Form TSB {rec.get('tsb')}). Hinweis: {rec.get('advice')}")
    tot = training.get("totals") or {}
    if tot:
        lines.append(f"Training gesamt: {tot.get('count')} Einheiten, {tot.get('hours')} h, {tot.get('km')} km, "
                     f"{tot.get('elev')} Hm, Puls Ø {tot.get('avg_hr')}, max {tot.get('max_hr')}.")
    for s in training.get("sports") or []:
        lines.append(f"- {s.get('group')}: {s.get('count')}x, {s.get('hours')} h, {s.get('km')} km")
    workouts = sorted(d.get("workouts") or [], key=lambda w: w.get("start") or "", reverse=True)
    if workouts:
        lines.append("Letzte Einheiten:")
    for w in workouts[:HEALTH_MAX_WORKOUTS]:
        parts = [str(w.get("start") or "")[:16], w.get("sport") or "", f"„{w.get('name')}“" if w.get("name") else ""]
        if w.get("duration_s"):
            parts.append(f"{round(w['duration_s'] / 60)} min")
        if w.get("distance_m"):
            parts.append(f"{w['distance_m'] / 1000:.1f} km")
        if w.get("avg_hr"):
            parts.append(f"Puls Ø {round(w['avg_hr'])}/max {round(w.get('max_hr') or 0)}")
        if w.get("energy_kcal"):
            parts.append(f"{round(w['energy_kcal'])} kcal")
        lines.append("- " + " · ".join(p for p in parts if p))
    return "\n".join(lines)


class Filter:
    class Valves(BaseModel):
        top_k: int = Field(default=5, description="Anzahl Treffer aus der Wissensbasis")
        min_score: float = Field(default=0.50, description="Mindest-Relevanzwert (0-1), ADR-0098: bge-m3")
        # ADR-0106: nur diese Konten (E-Mail, kommagetrennt) bekommen private
        # Wissensobjekte als Kontext. Leer = niemand (fail-closed). Gesetzt von
        # scripts/openwebui_seed_config.py aus config/mnemo/privacy.json.
        owner_emails: str = Field(default="", description="E-Mails der Eigentuemer (private Wissensobjekte)")
        # Owner's measured health data via the Job API. Empty key = off. Set by
        # scripts/openwebui_seed_config.py from privacy.json ("health_client")
        # and config/mnemo/job-api-clients.json -- never stored in git.
        health_api_url: str = Field(default="http://host.docker.internal:5070/v1/health/summary",
                                    description="Gesundheits-Zusammenfassung der Job API")
        health_api_key: str = Field(default="", description="Job-API-Schluessel des Eigentuemers (leer = aus)")
        ask_api_url: str = Field(default="http://host.docker.internal:5060/v1/ask",
                                 description="Ask-API zum Vorlesen von Rezepten, Einkaufsliste und Artikeln")
        ask_api_key: str = Field(default="", description="Ask-API-Schluessel des Chats (leer = nur nachsprechen)")
        # Weather without a place in the question = at home. Set by the seed
        # from Home Assistant's home location; empty = ask for a place.
        web_enabled: bool = Field(default=True, description="Web-Suche (SearXNG), wenn die Wissensbasis nichts hat -- ADR-0210; private/Gesundheitsfragen ausgenommen")
        weather_enabled: bool = Field(default=True, description="Wetterfragen mit Open-Meteo beantworten")
        home_name: str = Field(default="", description="Name des Heimatorts (Wetter)")
        home_lat: float = Field(default=0.0, description="Breitengrad Zuhause")
        home_lon: float = Field(default=0.0, description="Laengengrad Zuhause")

    def __init__(self):
        self.valves = self.Valves()
        # Remember the source block per chat between inlet and outlet: it is
        # appended deterministically to the finished answer, instead of hoping
        # that the model copies it from the system prompt.
        self._footers: dict[str, str] = {}
        # Message id -> text that is the answer word for word (stream() below).
        self._woertlich: dict[str, str] = {}

    @staticmethod
    def _chat_key(body: dict, user: Optional[dict]) -> str:
        meta = body.get("metadata") or {}
        return str(body.get("chat_id") or meta.get("chat_id") or (user or {}).get("id") or "default")

    def _may_see_private(self, user: Optional[dict]) -> bool:
        email = ((user or {}).get("email") or "").strip().lower()
        owners = {e.strip().lower() for e in self.valves.owner_emails.split(",") if e.strip()}
        return bool(email) and email in owners

    def _health_note(self, question: str, user: Optional[dict]) -> str:
        """Owner + health-related question -> context block, else ""."""
        if not (self.valves.health_api_key and self._may_see_private(user) and HEALTH_WORDS.search(question)):
            return ""
        url = f"{self.valves.health_api_url}?{urllib.parse.urlencode({'days': _health_days(question)})}"
        try:
            req = urllib.request.Request(url, headers={"X-Mnemo-Api-Key": self.valves.health_api_key})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.load(resp)
        except Exception as exc:  # noqa: BLE001 -- without health data the chat still answers
            print(f"[mnemosyneum_rag] Gesundheitsdaten nicht abrufbar: {exc}", file=sys.stderr)
            return ""
        return ("Deine eigenen Gesundheits- und Trainingsdaten (privat, aus Apple Health und Strava, "
                "nur für dich sichtbar). Nutze sie für Fragen zu Puls, Schlaf, Training, Erholung "
                "usw.; nenne konkrete Werte und Daten daraus und erfinde keine:\n" + _health_context(data))

    def _home(self) -> Optional[tuple]:
        """Home location from the valves (the container can't read HA's config)."""
        if self.valves.home_lat or self.valves.home_lon:
            return (self.valves.home_name or "Zuhause", self.valves.home_lat, self.valves.home_lon)
        return None

    # --- Word for word (ADR-0231) -------------------------------------------------
    def _vorzulesen(self, frage: str, messages: list, user: Optional[dict]) -> Optional[str]:
        """The exact text to speak, or None for an ordinary question."""
        bitte = _vorlesebitte(frage)
        if not bitte:
            return None
        art, inhalt = bitte
        if art == "text":
            return inhalt
        if art == "letzte":
            letzte = next((_nur_text(m.get("content")) for m in reversed(messages) if m.get("role") == "assistant"), "")
            return letzte.split("**Quellen:**")[0].strip(" \n-") or "Es gibt noch keine Antwort, die ich wiederholen kann."
        # Recipes, the shopping list, articles: the Ask API reads them out, for the owner only.
        if not (self.valves.ask_api_key and self._may_see_private(user)):
            return None
        try:
            req = urllib.request.Request(self.valves.ask_api_url, data=json.dumps({"question": frage}).encode(),
                                         headers={"X-Mnemo-Api-Key": self.valves.ask_api_key, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return str(json.load(resp).get("answer") or "").strip() or None
        except Exception as exc:  # noqa: BLE001 -- then the chat answers as usual
            print(f"[mnemosyneum_rag] Vorlesen nicht möglich: {exc}", file=sys.stderr)
            return None

    async def _woertlich_antworten(self, body: dict, text: str, user: Optional[dict], message_id: str, emitter) -> dict:
        """The model would rephrase, translate or refuse. It only gets one token to make the page
        open an answer; stream() puts the text in its place."""
        if len(self._woertlich) > 50:                         # answers that were stopped before they began
            self._woertlich.clear()
        self._woertlich[message_id] = text
        sprachmodus = bool((body.get("features") or {}).get("voice"))     # the call view speaks by itself
        immer = bool((((user or {}).get("settings") or {}).get("ui") or {}).get("responseAutoPlayback"))
        if emitter and not sprachmodus and not immer:
            try:
                await emitter({"type": "execute", "data": {"code": VORLESEN_JS % json.dumps(message_id)}})
            except Exception:  # noqa: BLE001 -- the text still appears
                pass
        body["messages"] = [{"role": "user", "content": "Antworte nur mit: ok"}]
        body["max_tokens"] = 1
        body["think"] = False
        body["features"] = {}
        for feld in ("tools", "tool_ids", "files"):
            body.pop(feld, None)
        return body

    def stream(self, event: dict, __message_id__: Optional[str] = None) -> dict:
        """Puts the text in place of whatever the model says."""
        text = self._woertlich.get(__message_id__ or "")
        if text is None:
            return event
        for c in event.get("choices") or []:
            ende, delta = bool(c.get("finish_reason")), c.get("delta") or {}
            delta.pop("reasoning_content", None)
            if ende or delta.get("content"):
                delta["content"], text = text, ""
            c["delta"] = delta
            if ende:
                c["finish_reason"] = "stop"
                self._woertlich.pop(__message_id__, None)
            else:
                self._woertlich[__message_id__] = text
        return event

    async def inlet(self, body: dict, __user__: Optional[dict] = None, __event_emitter__=None,
                    __message_id__: Optional[str] = None) -> dict:
        messages = body.get("messages", [])
        letzte = next((m.get("content") for m in reversed(messages) if m.get("role") == "user"), None)
        # With an attached picture the content is a LIST of parts ({"type": "text"},
        # {"type": "image_url"}), not a string. The pattern checks below then failed
        # with "expected string or bytes-like object, got 'list'" and the whole chat
        # turn broke (2026-12-06, photo + "im 80er-Jahre-Stil").
        # Any picture in the chat counts: a follow-up ("Gesicht ähnlicher") has no
        # new upload, but still refers to the photo and the last result.
        mit_bild = any(isinstance(m.get("content"), list) and any(
            isinstance(t, dict) and t.get("type") == "image_url" for t in m["content"]) for m in messages)
        last_user_msg = _nur_text(letzte)
        if not last_user_msg:
            return body
        # Before everything else: a word in the text ("Wetter", "Puls") must not look like a question.
        # Without a streamed answer stream() would never run, so then it stays an ordinary question.
        if __message_id__ and body.get("stream") and not mit_bild:
            text = self._vorzulesen(last_user_msg, messages, __user__)
            if text:
                return await self._woertlich_antworten(body, text, __user__, __message_id__, __event_emitter__)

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
        # Duzen: Wunsch des Nutzers (2026-12-05) -- this filter runs for every
        # Open WebUI model (chat, Mnemo-Coder), so one place covers all of them.
        language_rule = (
            # ADR-0157: language of the question, also for short questions
            "Antworte in der Sprache, in der die Frage gestellt ist (auch bei "
            "kurzen Fragen); nur im Zweifel auf Deutsch. Sprich den Nutzer immer "
            "mit „du“ an bzw. in der jeweiligen Sprache vertraut, nie förmlich. "
            # ADR-0194: fokusfreundlich -- Kernaussage zuerst, knapp, keine Textwände.
            "Antworte fokusfreundlich: beginne mit der Kernaussage in 1–2 Sätzen, "
            "dann nur die nötigen Details; nutze kurze Absätze oder Listen statt "
            "Textwänden und lass Wiederholungen und Füllfloskeln weg. Bei Aufgaben, "
            "die ein vollständiges Ergebnis brauchen (Code, Texte, Grafiken), liefere "
            "dieses vollständig, aber ohne überflüssiges Drumherum."
        )
        # Date/time and weather come from the shared core (also used by the Ask
        # API for Assist/Alexa); weather/date questions skip the knowledge search,
        # matching documents would only add wrong "sources".
        live, answered = (core.live_context(last_user_msg, self._home()) if self.valves.weather_enabled
                          else (core.now_line(), False))
        # A graphic wish needs no knowledge: "Logo als SVG ..." got unrelated notes as sources.
        hits = [] if answered or SVG_EXPLICIT.search(last_user_msg) else core.search(last_user_msg, top_k=self.valves.top_k, min_score=self.valves.min_score,
                                               include_private=self._may_see_private(__user__))  # ADR-0106
        health = self._health_note(last_user_msg, __user__)
        live = "\n\n".join(x for x in (live, health, SVG_RULE if SVG_WORDS.search(last_user_msg) else "",
                                        FOTO_RULE if mit_bild else "") if x)
        if SVG_EXPLICIT.search(last_user_msg) and isinstance(body.get("features"), dict):
            body["features"]["image_generation"] = False
        if not hits and (health or answered):
            # Live data answers the question even without a knowledge hit.
            note = live + "\n\n" + language_rule
        elif not hits:
            # ADR-0210: nothing in the knowledge base -> web search (same guarded
            # path as the terminal/voice). Private/health/finance questions never
            # reach the web (core._frage_web_tabu + the fail-closed LLM gate); only
            # the question itself is searched, never knowledge-base text.
            web_treffer = None
            if self.valves.web_enabled and not core._frage_web_tabu(last_user_msg) \
                    and not core._frage_ist_privat_llm(last_user_msg):
                try:
                    web_treffer = core._web_suche(last_user_msg)
                except Exception:  # noqa: BLE001 -- no web answer is fine
                    web_treffer = None
            if web_treffer:
                quellen = "\n\n".join(f"[{i + 1}] {w['title']}\n{w['content']}\n{w['url']}"
                                      for i, w in enumerate(web_treffer))
                note = (
                    "Zur Frage steht nichts in der Mnemosyneum-Wissensbasis. Beantworte "
                    "sie anhand der folgenden Web-Suchergebnisse und weise kurz darauf "
                    "hin, dass die Antwort aus einer Web-Suche stammt (nicht aus der "
                    "Wissensbasis). Nutze nur, was dort steht, und erfinde nichts. "
                    + language_rule + "\n\nWeb-Suchergebnisse:\n" + quellen + "\n\n" + live
                )
            else:
                note = (
                    # 2026-12-05: before, this said "say you found nothing" for EVERY
                    # question without a hit -- also for general tasks (code, texts,
                    # SVG graphics), which the models then refused for no reason.
                    "In der Mnemosyneum-Wissensbasis wurde dazu nichts gefunden. Braucht "
                    "die Frage Wissen über den Nutzer, seine Daten oder das Mnemosyneum, "
                    "sag ehrlich, dass du dazu nichts in der Wissensbasis findest, statt zu "
                    "raten. Allgemeine Aufgaben (Code schreiben, Texte formulieren, Grafiken "
                    "als SVG, Erklärungen) erledigst du ganz normal. Für aktuelle Daten wie "
                    "Nachrichten oder Preise hast du keinen Zugang -- sag das, statt Werte "
                    "zu erfinden. " + language_rule + "\n\n" + live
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
            note = live + "\n\n" + note
            self._footers[self._chat_key(body, __user__)] = core.format_sources_footer(hits)
            # Sources immediately as native Open WebUI sources (chips under the answer,
            # with clickable original link) -- the text block from outlet() only
            # becomes visible after reloading for streamed answers.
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
                if not isinstance(content, str):   # multimodal answer: leave it as it is
                    break
                # Remove a context list copied by the model ("[3] Titel (docs/...)") --
                # the sources are in the appended block anyway.
                import re as _re
                content = _re.sub(r"(?m)^\s*(?:[-*]\s*)?\[\d+\][^\n]*\n?", "", content)
                content = _re.sub(r"(?m)^[^\n]*\(docs/[^)\n]*\)[^\n]*\n?", "", content)
                content = _re.sub(r"(?m)^\s*(?:\*\*)?Quellen(?:\*\*)?:?\s*$\n?(?=\s*$)", "", content)
                m["content"] = content
                if "**Quellen:**" not in content:
                    m["content"] = content.rstrip() + footer
                break
        return body
