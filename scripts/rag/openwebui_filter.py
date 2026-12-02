"""
title: Mnemosyneum Retrieval (RAG)
description: Grounds every answer in the Mnemosyneum knowledge base (Qdrant/Ollama) before the model sees the question -- automatic, no manual context pasting (ADR-0037, Sprint 011).
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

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
HEALTH_MAX_WORKOUTS = 10   # the most recent sessions, enough for "last week" questions
HEALTH_RECENT_DAYS = 7     # daily values listed individually; older ones only as average


# --- Live data: date/time and weather ----------------------------------------
# The chat only knew the knowledge base. Asked "Wie ist das Wetter heute in
# Bodenheim?" (2026-12-02) the model made up "22-23 Grad, sonnig" -- in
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


def _now_line() -> str:
    # The Open WebUI container runs in UTC -- fixed zone, otherwise "heute"
    # would be off by an hour (two in summer) around midnight.
    now = datetime.now(LOCAL_TZ)
    return f"Aktuelles Datum und Uhrzeit: {WEEKDAYS[now.weekday()]}, {now:%d.%m.%Y, %H:%M} Uhr."


def _get_json(url: str, params: dict) -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mnemosyneum (self-hosted home server)"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)


def _place(question: str) -> Optional[str]:
    for m in PLACE_RE.finditer(question):
        if m.group(1) not in NOT_A_PLACE:
            return m.group(1)
    return None


def _weather_context(name: str, lat: float, lon: float) -> str:
    d = _get_json(FORECAST_URL, {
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
        # Weather without a place in the question = at home. Set by the seed
        # from Home Assistant's home location; empty = ask for a place.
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

    def _weather_note(self, question: str) -> str:
        """Weather question -> real forecast for the named place or home, else ""."""
        if not (self.valves.weather_enabled and WEATHER_WORDS.search(question)):
            return ""
        try:
            place = _place(question)
            if place:
                hits = _get_json(GEOCODE_URL, {"name": place, "count": 1, "language": "de"}).get("results") or []
                if not hits:
                    return f"Für den Ort „{place}“ wurden keine Wetterdaten gefunden. Sag das ehrlich."
                g = hits[0]
                name = ", ".join(x for x in (g.get("name"), g.get("admin1")) if x)
                ctx = _weather_context(name, g["latitude"], g["longitude"])
            elif self.valves.home_lat or self.valves.home_lon:
                ctx = _weather_context(self.valves.home_name or "Zuhause", self.valves.home_lat, self.valves.home_lon)
            else:
                return ""
        except Exception as exc:  # noqa: BLE001 -- no weather data: say so instead of guessing
            print(f"[mnemosyneum_rag] Wetter nicht abrufbar: {exc}", file=sys.stderr)
            return "Die Wetterdaten sind gerade nicht abrufbar. Sag das ehrlich und rate keine Werte."
        return ("Echte, aktuelle Wetterdaten. Beantworte Wetterfragen nur damit, nenne Werte daraus "
                "und erfinde keine:\n" + ctx)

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
        weather = self._weather_note(last_user_msg)
        # A weather question is no knowledge question: matching documents
        # (e.g. about ventilation) would only add wrong "sources".
        hits = [] if weather else core.search(last_user_msg, top_k=self.valves.top_k, min_score=self.valves.min_score,
                                              include_private=self._may_see_private(__user__))  # ADR-0106
        health = self._health_note(last_user_msg, __user__)
        live = "\n\n".join(x for x in (_now_line(), weather, health) if x)
        if not hits and (health or weather):
            # Live data answers the question even without a knowledge hit.
            note = live + "\n\n" + language_rule
        elif not hits:
            note = (
                "Es wurden keine relevanten Informationen in der Mnemosyneum-"
                "Wissensbasis gefunden. Antworte ehrlich, dass du dazu nichts "
                "in der Wissensbasis findest, statt zu raten. Für aktuelle Daten wie "
                "Wetter, Nachrichten oder Preise hast du keinen Zugang -- sag das, statt "
                "Werte zu erfinden. " + language_rule + "\n\n" + _now_line()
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
