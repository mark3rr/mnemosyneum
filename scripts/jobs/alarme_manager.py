#!/usr/bin/env python3
"""Alarm agent for Mnemosyneum (ADR-0123).

A *generic*, extensible watcher service: it monitors conditions and
notifies all app subscriptions via Web Push (ADR-0105) as soon as a condition
is met. The first watcher type was ``preis`` -- a price alarm that fetches a
search/product page, reads the lowest plausible price and compares it with a
threshold.

Role in the system
    - This module is the domain layer (configuration, price lookup,
      evaluation, dedupe/cooldown, push, free text -> watcher).
    - ``alarme_pruefen.py`` is the clock (systemd timer, every 3 h) and calls
      ``pruefe_alle()``.
    - ``job_api.py`` serves the tile page ``/alarme`` and offers the
      writing endpoints (administrators only), which call the functions here.

Files
    config/mnemo/alarme.json          runtime configuration (NOT in Git;
                                      created from alarme.example.json)
    config/mnemo/alarme.example.json  tracked template (with GPU price alarm)
    generated/alarme/state.json       runtime state (NOT in Git): last
                                      price, last check, last notified.
                                      Deliberately separate from the configuration,
                                      as with the night shift (ADR-0107): so
                                      the timer never writes into the config the
                                      user edits via the tile.

Privacy / network
    - Fetches use a *generic* user agent with the suffix
      "Mnemosyneum-Preiswecker"; NEVER an email address or other personal
      data in headers/URLs. No accounts, no logins.
    - Only ``http(s)`` fetches of public pages; the allowed shops are
      fixed in code (whitelist), so a rule (even one created from free text)
      can never become an arbitrary request/URL.

Dependencies: only the Python standard library (urllib, re) plus the
neighbouring module ``push_notify`` -- deliberately no new packages
(AGENTS.md: new dependencies only with clear benefit).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

# push_notify lives in the same directory (scripts/jobs/) -- sends to all subscriptions.
import ha_tts  # ADR-0212: the one answer voice
import klartext  # ADR-0160: plain-language names in push messages
import push_notify

from sprache import t  # ADR-0149: messages German/English per request

# --- Paths and constants -----------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
KONFIG_DATEI = REPO_ROOT / "config" / "mnemo" / "alarme.json"
VORLAGE_DATEI = REPO_ROOT / "config" / "mnemo" / "alarme.example.json"
STATE_DATEI = REPO_ROOT / "generated" / "alarme" / "state.json"
# Secret config of the optional external LLM (same file as the tile
# "Externes LLM"); used for free-text interpretation and the AI cross-check
# when active.
EXTLLM_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "externes-llm.json"
# Voice announcement via Home Assistant (channel "voice"): connection and
# target data (HA URL, token, service variant, target entity). Lives in
# config/mnemo/zugaenge/ (0600, gitignored); template: alarme-stimme.example.json.
VOICE_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "alarme-stimme.json"

# Generic browser user agent that clearly states its purpose. A plain
# "Python-urllib" UA is rejected by Amazon with 503; a realistic
# browser UA gets through. The suffix honestly shows who is fetching --
# without any personal data (ADR-0123, privacy).
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/125.0 Safari/537.36 Mnemosyneum-Preiswecker")

# Supported watcher types (whitelist). Each type is a small plugin:
# a check function + a parameter validator + default/minimum interval
# (see TYP_REGISTRY below). New types are added only there;
# validation admits only these types and their fields.
TYPEN = ("preis", "dienst_offline", "ressource", "systemd_fehler", "drucker")
# Allowed price sources (whitelist) -> fixed search URL builders. A rule
# must never become an arbitrary URL; only these shops can be fetched.
PREIS_QUELLEN = ("amazon", "geizhals")
# Allowed hosts for every fetched URL or URL opened via push (whitelist).
# Applies both to a configured product URL and to the link opened when
# tapping the notification -- never a foreign target.
ERLAUBTE_HOSTS = ("amazon.de", "geizhals.de", "geizhals.eu")
# Allowed notification channels (action "then ..."). Open for later
# channels (email/log); currently push and voice announcement via Home Assistant.
KANAELE = ("push", "voice")
# Allowed metrics of the resource watcher.
RESSOURCEN = ("cpu", "ram", "gpu", "platte")

# Validation limits (against nonsense and typos). Intervals are now in
# SECONDS -- the alarm agent runs resident (long-running service), local conditions
# almost in real time, price fetches strictly throttled (shops' bot blocking/ToS).
INTERVALL_MIN_SEK = 5             # absolute lower limit
INTERVALL_MAX_SEK = 7 * 24 * 3600  # upper limit (one week)
PREIS_MIN_INTERVALL_SEK = 1800   # price alarm NEVER more often than every 30 min
SCHWELLE_MAX = 10_000_000        # upper plausibility limit for threshold/price
# After notifying, only notify again after this time if the condition
# stays met -- against repeating the same message.
COOLDOWN_STUNDEN = 24
# Service loop tick: how often to check which watchers are due.
DIENST_TAKT_SEK = 5

_lock = threading.Lock()


# --- Small helpers -----------------------------------------------------------
def _jetzt_iso() -> str:
    """Aktuelle Zeit als ISO-8601 (lokale Zeitzone)."""
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def _lies_json(pfad: Path, standard):
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return standard


def _schreib_json(pfad: Path, daten, modus: int = 0o600) -> None:
    """Atomar schreiben (tmp + rename), damit nie eine halbe Datei entsteht."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(pfad.suffix + ".tmp")
    tmp.write_text(json.dumps(daten, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, modus)
    tmp.replace(pfad)


# --- Configuration: load, validate, save -------------------------------------
def konfig_laden() -> dict:
    """Konfiguration laden; fehlt sie, die Vorlage als Grundlage nehmen."""
    k = _lies_json(KONFIG_DATEI, None)
    if k is None:
        k = _lies_json(VORLAGE_DATEI, {"waechter": []})
    if not isinstance(k, dict):
        k = {"waechter": []}
    k.setdefault("waechter", [])
    return k


class AlarmError(ValueError):
    """Fachlicher Fehler (ungueltige Eingabe) -- die Job API macht daraus 400."""


def _host_erlaubt(url: str) -> bool:
    """True if the URL's host is in the shop whitelist (exactly or
    as a subdomain). Basis for every fetched URL and every URL opened via
    push -- so no rule turns into a fetch/link to a foreign target."""
    host = urlparse(url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in ERLAUBTE_HOSTS)


def _tipp_url_ok(url: str) -> bool:
    """May this URL be opened when tapping the notification?
    Only http/https and only allowed hosts (same whitelist as fetching)."""
    return bool(url) and url.startswith(("http://", "https://")) and _host_erlaubt(url)


def _zahl(wert, name: str) -> float:
    """Read a number robustly from JSON input (also "600" or "599,90")."""
    if isinstance(wert, bool):  # bool is an int subclass in Python -> exclude it
        raise AlarmError(t(f"{name}: Zahl erwartet", f"{name}: number expected"))
    if isinstance(wert, (int, float)):
        return float(wert)
    if isinstance(wert, str):
        s = wert.strip().replace(" ", "").replace("€", "").replace("EUR", "")
        s = s.replace(".", "").replace(",", ".") if "," in s else s
        try:
            return float(s)
        except ValueError:
            pass
    raise AlarmError(t(f"{name}: keine gueltige Zahl ({wert!r})", f"{name}: not a valid number ({wert!r})"))


# Defaults and minimums per type. intervall/min_intervall in seconds.
# "braucht_schwelle": whether a threshold is mandatory. A new type registers
# here and in TYP_REGISTRY (check function) -- nothing else.
_TYP_DEFAULTS = {
    "preis":          {"intervall": 10800, "min_intervall": PREIS_MIN_INTERVALL_SEK, "entprellung": 1, "braucht_schwelle": True},
    "dienst_offline": {"intervall": 30,    "min_intervall": 10, "entprellung": 1, "braucht_schwelle": False},
    "ressource":      {"intervall": 30,    "min_intervall": 10, "entprellung": 3, "braucht_schwelle": True},
    "systemd_fehler": {"intervall": 60,    "min_intervall": 30, "entprellung": 1, "braucht_schwelle": False},
    "drucker":        {"intervall": 30,    "min_intervall": 10, "entprellung": 1, "braucht_schwelle": False},
}
# Types whose condition describes a finished EVENT (e.g. "print done"): notify
# exactly once per occurrence -- no daily repeat via COOLDOWN_STUNDEN while the
# printer just sits there finished. Re-armed when the condition goes away
# (next print starts).
_EINMALIG_JE_EREIGNIS = {"drucker"}


def validiere_waechter(roh: dict) -> dict:
    """Strictly check a watcher against the whitelist and normalize it.

    This is the only place that decides what a valid watcher
    is -- whether it comes from the form, the template or the LLM's
    free-text interpretation. Only known types and fields, numbers
    plausible. Unknown fields are dropped (not taken over), so
    nothing unexpected gets into the config.
    """
    if not isinstance(roh, dict):
        raise AlarmError(t("Waechter muss ein Objekt sein", "watcher must be an object"))

    typ = str(roh.get("typ") or "").strip().lower()
    if typ not in TYPEN:
        raise AlarmError(t(f"unbekannter Typ {typ!r} (unterstuetzt: {', '.join(TYPEN)})", f"unknown type {typ!r} (supported: {', '.join(TYPEN)})"))

    wid = str(roh.get("id") or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", wid):
        # Without a valid id, derive one from the title (lower case, -, _).
        basis = re.sub(r"[^a-z0-9]+", "-", str(roh.get("titel") or typ).lower()).strip("-")
        wid = (basis or typ)[:48] or typ

    titel = str(roh.get("titel") or "").strip()[:120]
    if not titel:
        raise AlarmError(t("Titel fehlt", "title missing"))

    # Per type: (default interval, minimum interval, default debounce,
    # braucht_schwelle). Local conditions short (~30 s = almost real time),
    # price strictly throttled (>= 30 min). See TYP_REGISTRY for the check logic.
    vorgabe = _TYP_DEFAULTS[typ]

    # Interval now in seconds; accept old configs with "intervall_min".
    if roh.get("intervall_sek") is not None:
        intervall = int(_zahl(roh.get("intervall_sek"), "Intervall"))
    elif roh.get("intervall_min") is not None:
        intervall = int(_zahl(roh.get("intervall_min"), "Intervall") * 60)
    else:
        intervall = vorgabe["intervall"]
    intervall = max(max(INTERVALL_MIN_SEK, vorgabe["min_intervall"]),
                    min(INTERVALL_MAX_SEK, intervall))

    # Threshold only for types that need one (price, resource).
    schwelle = 0.0
    if vorgabe["braucht_schwelle"]:
        schwelle = _zahl(roh.get("schwelle"), "Schwelle")
        obergrenze = 100 if typ == "ressource" else SCHWELLE_MAX
        if not (0 < schwelle <= obergrenze):
            raise AlarmError(t(f"Schwelle muss eine Zahl zwischen 0 und {obergrenze} sein", f"threshold must be a number between 0 and {obergrenze}"))

    # Notification channels (action): push and/or voice; default push.
    kanaele = [k for k in (roh.get("kanaele") or _kanaele_aus_aktion(roh.get("aktion"))) if k in KANAELE]
    if not kanaele:
        kanaele = ["push"]

    # Debounce: only notify after N consecutive violations
    # (against flapping, especially for resources).
    entprellung = int(_zahl(roh.get("entprellung", vorgabe["entprellung"]), "Entprellung"))
    entprellung = max(1, min(20, entprellung))

    parameter = _validiere_parameter(typ, roh.get("parameter") or {})

    # The AI cross-check only makes sense for search prices; default: on for search,
    # off for a fixed product URL (that is already exact).
    produkt_url = typ == "preis" and _ist_produktseite(parameter.get("url", ""))
    ki_default = typ == "preis" and not produkt_url
    ki = bool(roh.get("ki_gegenpruefung", ki_default)) if typ == "preis" else False

    return {
        "id": wid,
        "typ": typ,
        "titel": titel,
        "aktiv": bool(roh.get("aktiv", True)),
        "intervall_sek": intervall,
        "schwelle": round(schwelle, 2),
        "entprellung": entprellung,
        "kanaele": kanaele,
        "ki_gegenpruefung": ki,
        # On tapping the push notification, jump to the offer/product page
        # instead of opening the app (per alarm, opt-in, price only).
        "bei_tipp_link_oeffnen": bool(roh.get("bei_tipp_link_oeffnen", False)),
        "parameter": parameter,
    }


def _kanaele_aus_aktion(aktion) -> list[str]:
    """Backward compatible: derive the channel list from the old field
    ``aktion`` (formerly only {"typ":"push"} existed)."""
    if isinstance(aktion, dict) and aktion.get("typ") in KANAELE:
        return [aktion["typ"]]
    return []


def _validiere_parameter(typ: str, p: dict) -> dict:
    """Check type-specific parameters -- take over allowed fields only.
    Each type has exactly one branch here; new types = another branch."""
    if not isinstance(p, dict):
        raise AlarmError(t("parameter muss ein Objekt sein", "parameter must be an object"))

    if typ == "preis":
        suchbegriff = str(p.get("suchbegriff") or "").strip()[:120]
        url = str(p.get("url") or "").strip()
        if url:
            # A directly given product URL may only point to an allowed
            # shop (whitelist) -- never an arbitrary target.
            if not (url.startswith("https://") and _host_erlaubt(url)):
                raise AlarmError(t("URL nur als https auf amazon.de oder geizhals.de erlaubt", "URL only allowed as https on amazon.de or geizhals.de"))
        if not suchbegriff and not url:
            raise AlarmError(t("Preis-Waechter braucht einen Suchbegriff oder eine URL", "a price watcher needs a search term or a URL"))
        quellen = [q for q in (p.get("quellen") or ["amazon", "geizhals"])
                   if q in PREIS_QUELLEN]
        if not quellen:
            raise AlarmError(t(f"quellen: nur {', '.join(PREIS_QUELLEN)} erlaubt", f"quellen: only {', '.join(PREIS_QUELLEN)} allowed"))
        preis_min = _zahl(p.get("preis_min", 1), "preis_min")
        preis_max = _zahl(p.get("preis_max", SCHWELLE_MAX), "preis_max")
        if preis_min < 0 or preis_max <= preis_min:
            raise AlarmError(t("preis_min/preis_max unplausibel", "preis_min/preis_max implausible"))
        roh_tokens = p.get("titel_muss_enthalten")
        if isinstance(roh_tokens, str):
            roh_tokens = roh_tokens.split()
        if roh_tokens:
            tokens = [str(t).strip().lower()[:40] for t in roh_tokens if str(t).strip()][:10]
        else:
            tokens = _default_tokens(suchbegriff)
        return {"suchbegriff": suchbegriff, "url": url, "quellen": quellen,
                "preis_min": round(preis_min, 2), "preis_max": round(preis_max, 2),
                "titel_muss_enthalten": tokens, "waehrung": "EUR"}

    if typ == "dienst_offline":
        # Only a (Docker) service name -- no arbitrary commands possible.
        dienst = str(p.get("dienst") or "").strip()[:64]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", dienst):
            raise AlarmError(t("dienst_offline: Feld 'dienst' = ein Container-/Dienstname", "dienst_offline: field 'dienst' = a container/service name"))
        return {"dienst": dienst}

    if typ == "ressource":
        messwert = str(p.get("messwert") or "").strip().lower()
        if messwert not in RESSOURCEN:
            raise AlarmError(t(f"ressource: messwert muss {', '.join(RESSOURCEN)} sein", f"ressource: messwert must be {', '.join(RESSOURCEN)}"))
        ziel = str(p.get("ziel") or "").strip()[:64]  # only for 'platte' (label/path)
        return {"messwert": messwert, "ziel": ziel}

    if typ == "systemd_fehler":
        # Optional ignore list of known, harmless units.
        ign = p.get("ignoriere") or []
        if isinstance(ign, str):
            ign = ign.split()
        ignoriere = [str(u).strip()[:80] for u in ign if str(u).strip()][:30]
        return {"ignoriere": ignoriere}

    if typ == "drucker":
        # 3D printer via Home Assistant's OctoPrint integration (ADR-0137). Only an
        # entity prefix (e.g. "werkstatt_octoprint") -- the check builds the fixed
        # entity IDs itself, so no arbitrary HA entity or URL can be addressed.
        praefix = str(p.get("praefix") or "").strip().lower()[:64]
        if not re.fullmatch(r"[a-z0-9_]{1,64}", praefix):
            raise AlarmError(t("drucker: Feld 'praefix' = Entitaets-Praefix aus Home Assistant, z. B. werkstatt_octoprint", "drucker: field 'praefix' = entity prefix from Home Assistant, e.g. werkstatt_octoprint"))
        ereignis = str(p.get("ereignis") or "fertig").strip().lower()
        if ereignis not in DRUCKER_EREIGNISSE:
            ereignisse = ", ".join(f"'{e}'" for e in DRUCKER_EREIGNISSE)
            raise AlarmError(t(f"drucker: ereignis muss {ereignisse} sein", f"drucker: ereignis must be {ereignisse}"))
        return {"praefix": praefix, "ereignis": ereignis}

    raise AlarmError(f"keine Parameter-Regeln fuer Typ {typ}")  # pragma: no cover


def waechter_speichern(liste) -> dict:
    """Save the complete validated watcher list (replaces the config).
    Duplicate ids are rejected (unambiguous mapping in the state)."""
    if not isinstance(liste, list):
        raise AlarmError(t("waechter muss eine Liste sein", "waechter must be a list"))
    geprueft, ids = [], set()
    for roh in liste:
        w = validiere_waechter(roh)
        if w["id"] in ids:
            raise AlarmError(t(f"doppelte id: {w['id']}", f"duplicate id: {w['id']}"))
        ids.add(w["id"])
        geprueft.append(w)
    with _lock:
        _schreib_json(KONFIG_DATEI, {"waechter": geprueft})
    return {"waechter": geprueft}


# --- State (runtime values, separate from the config) ------------------------
def _state_laden() -> dict:
    s = _lies_json(STATE_DATEI, {})
    if not isinstance(s, dict):
        s = {}
    s.setdefault("waechter", {})
    return s


def _state_speichern(state: dict) -> None:
    state["updated"] = _jetzt_iso()
    _schreib_json(STATE_DATEI, state, 0o644)


# --- Price lookup ------------------------------------------------------------
# German prices: "1.799,00" -> 1799.00; "659,90" -> 659.90. Thousands dot
# optional, cents with comma. Deliberately narrow, so not every number on
# the page (item numbers, quantities) is read as a price.
_PREIS_RE = re.compile(r"(\d{1,3}(?:\.\d{3})*|\d+),(\d{2})")


def _preis_aus_text(text: str) -> float | None:
    g = _PREIS_RE.search(text)
    if not g:
        return None
    return float(g.group(1).replace(".", "") + "." + g.group(2))


def _abrufen(url: str, timeout: int = 25) -> tuple[int, str]:
    """Load a page with a generic browser UA. Returns (HTTP status, text).
    Never raise -- an unreachable shop is "not readable",
    not a program error and certainly not an alarm."""
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            roh = r.read(3_000_000)  # cap against huge pages
            return r.status, roh.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001 -- timeout, DNS, TLS ... all "not readable"
        return 0, f"__fehler__:{e}"


# --- Title matching (against wrong search hits) ------------------------------
def _default_tokens(suchbegriff: str) -> list[str]:
    """Derive mandatory tokens from the search term (e.g. "RTX 5060 Ti 16GB" ->
    ["rtx", "5060", "ti", "16gb"]). A bare number directly before a
    memory unit is merged ("16" + "gb" -> "16gb"), so the
    window matches "16 GB"/"16GB"/"16G" cleanly. Very generic words are
    dropped because they don't distinguish anything."""
    worte = re.findall(r"[a-z0-9]+", (suchbegriff or "").lower())
    tokens: list[str] = []
    i = 0
    while i < len(worte):
        w = worte[i]
        if w.isdigit() and i + 1 < len(worte) and worte[i + 1] in ("gb", "tb", "mb", "g"):
            tokens.append(w + "gb")  # normalize the unit to "gb"
            i += 2
            continue
        tokens.append(w)
        i += 1
    tokens = [t for t in tokens if t not in ("grafikkarte", "gpu", "karte", "der", "die", "das")]
    return tokens[:10]


def _token_pattern(token: str) -> re.Pattern:
    """Turn a mandatory token into a robust search pattern.
      - "16gb"/"16g" -> 16, then optional space and g with optional b
        (matches "16 GB", "16GB", "16G"); next character no digit/letter.
      - plain number ("5060") -> exactly this number, not part of a larger one.
      - short word ("ti") -> with word boundary, so it isn't found in "Titan",
        "Multi" or the like.
      - otherwise word boundaries around the token."""
    m = re.fullmatch(r"(\d+)\s*g[b]?", token)
    if m:
        # 16 -> "16", optional space, "g", optional "b", then word boundary:
        # matches "16 GB", "16GB", "16G", but not "16 Gaming".
        return re.compile(rf"(?<!\d){m.group(1)}\s*gb?\b", re.IGNORECASE)
    if token.isdigit():
        return re.compile(rf"(?<!\d){token}(?!\d)", re.IGNORECASE)
    if token.isalpha() and len(token) <= 3:
        return re.compile(rf"(?<![a-z]){re.escape(token)}(?![a-z])", re.IGNORECASE)
    return re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)


def _titel_passt(titel: str, tokens: list[str]) -> bool:
    """True if the product title contains ALL mandatory tokens. Without tokens
    (e.g. a plain product page) everything matches."""
    if not tokens:
        return True
    return all(_token_pattern(t).search(titel or "") for t in tokens)


def _text(html_fragment: str) -> str:
    """HTML fragment to plain text: drop tags, resolve entities, collapse
    whitespace -- for title extraction."""
    import html as _html
    t = re.sub(r"<[^>]+>", " ", html_fragment)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


# --- Amazon: search hits (title + price per card) ----------------------------
def _amazon_titel(card: str) -> str:
    """Produkttitel aus einer Amazon-Trefferkarte lesen (mehrere Varianten)."""
    m = re.search(r"<h2\b[^>]*>(.*?)</h2>", card, re.DOTALL)
    if m:
        t = _text(m.group(1))
        if len(t) >= 6:
            return t
    m = re.search(r'<h2\b[^>]*aria-label="([^"]+)"', card)
    if m:
        return _text(m.group(1))
    m = re.search(r'a-size-(?:medium|base-plus)[^>]*>([^<]{8,200})</span>', card)
    return _text(m.group(1)) if m else ""


def _erster_preis(card: str) -> float | None:
    """Ersten (aktuellen) Preis einer Karte lesen -- a-offscreen, sonst whole/fraction."""
    m = re.search(r'a-offscreen">\s*([0-9.]+,[0-9]{2})', card)
    if m:
        return _preis_aus_text(m.group(1))
    m = re.search(r'a-price-whole">\s*([0-9.]+)[^<]*</span><span[^>]*a-price-fraction">\s*([0-9]{2})', card)
    if m:
        try:
            return float(m.group(1).replace(".", "") + "." + m.group(2))
        except ValueError:
            return None
    return None


def _amazon_suchtreffer(html: str) -> list[dict]:
    """Split an Amazon search page into hits {titel, preis, link}.
    Each hit card is recognizable by its ``data-asin``; the section up to
    the next ASIN contains this item's title and price."""
    treffer: list[dict] = []
    marks = list(re.finditer(r'data-asin="([A-Z0-9]{10})"', html))
    gesehen: set[str] = set()
    for i, m in enumerate(marks):
        asin = m.group(1)
        if asin in gesehen:
            continue
        card = html[m.start():(marks[i + 1].start() if i + 1 < len(marks) else len(html))]
        titel, preis = _amazon_titel(card), _erster_preis(card)
        if titel and preis is not None:
            gesehen.add(asin)
            treffer.append({"titel": titel, "preis": preis,
                            "link": f"https://www.amazon.de/dp/{asin}"})
    return treffer


def _amazon_produktpreise(html: str) -> list[float]:
    """Prices of an Amazon product page (no title filter needed -- the page
    already IS the right product). a-offscreen covers buy box/offer."""
    return [p for p in (_preis_aus_text(x) for x in
                        re.findall(r'a-offscreen">\s*([0-9.]+,[0-9]{2})', html)) if p]


# --- Geizhals: hits (best effort; currently mostly HTTP 403) ------------------
def _geizhals_suchtreffer(html: str) -> list[dict]:
    """Split a Geizhals listing into hits {titel, preis, link}.
    Without a stable, publicly fetchable markup guarantee (Geizhals currently
    returns 403 to servers) deliberately defensive: the text shortly BEFORE each price
    serves as title context for mandatory-token matching. If nothing is found, it stays
    at "no hit" -- better to report nothing than something wrong."""
    treffer: list[dict] = []
    for m in re.finditer(r'(?:gh_price[^>]*>|"price"\s*:\s*")[^0-9]*([0-9.]+,[0-9]{2})', html):
        p = _preis_aus_text(m.group(1))
        if p is None:
            continue
        kontext = _text(html[max(0, m.start() - 800):m.start()])
        treffer.append({"titel": kontext[-200:], "preis": p, "link": None})
    return treffer


def _geizhals_produktpreise(html: str) -> list[float]:
    """Preise einer Geizhals-Produktseite (kein Titel-Filter)."""
    preise = [p for p in (_preis_aus_text(x) for x in
                          re.findall(r'(?:€|&euro;|EUR)\s*([0-9.]+,[0-9]{2})|([0-9.]+,[0-9]{2})\s*(?:€|&euro;|EUR)', html)) if p]
    return preise


def _bot_blockade(html: str) -> bool:
    """Heuristic: a 200 page that is really a captcha/block page."""
    t = html.lower()
    return any(s in t for s in ("captcha", "automated access", "zur bestätigung",
                                "roboter", "api-services-support", "enter the characters"))


def _ist_produktseite(url: str) -> bool:
    """Does the URL point exactly at a product (instead of a search)?
    Then no title filter is needed -- the page IS the product."""
    u = (url or "").lower()
    if not u:
        return False
    # Search pages are recognizable by s?k= (Amazon) or ?fs= (Geizhals).
    if "?k=" in u or "/s?" in u or "?fs=" in u or "fs=" in u:
        return False
    return "/dp/" in u or "/gp/" in u or bool(re.search(r"geizhals\.(de|eu)/a\d", u))


def _quelle_pruefen(quelle: str, parameter: dict) -> dict:
    """Fetch one source and determine the lowest *strictly matching* price.

    Two ways:
      - Fixed product URL (exact): price directly from the product page, without
        title filter (the page already is the right product).
      - Search (fuzzy): hits are strictly filtered by mandatory tokens in the
        product title; the lowest plausible price is taken only among the
        matching ones. None matches -> "not readable" (NO alarm).

    Honesty over false alarms: on block/captcha, HTTP error or without a strictly
    matching hit, the source counts as "not readable" (``ok: False``).
    """
    suchbegriff = parameter.get("suchbegriff", "")
    url = parameter.get("url", "")
    preis_min = float(parameter.get("preis_min", 1))
    preis_max = float(parameter.get("preis_max", SCHWELLE_MAX))
    tokens = parameter.get("titel_muss_enthalten") or _default_tokens(suchbegriff)
    produktseite = _ist_produktseite(url)

    if quelle == "amazon":
        ziel = url or f"https://www.amazon.de/s?k={quote_plus(suchbegriff)}"
    elif quelle == "geizhals":
        ziel = url or f"https://geizhals.de/?fs={quote_plus(suchbegriff)}&hloc=de"
    else:  # pragma: no cover -- excluded by the whitelist
        return {"quelle": quelle, "ok": False, "grund": "unbekannte Quelle"}

    status, html = _abrufen(ziel)
    if status != 200 or not html or html.startswith("__fehler__:"):
        grund = f"HTTP {status}" if status else "nicht erreichbar"
        return {"quelle": quelle, "ok": False, "grund": grund, "url": ziel}
    if _bot_blockade(html):
        return {"quelle": quelle, "ok": False, "grund": "Block/Captcha (nicht lesbar)", "url": ziel}

    # --- Product page: exact, no title filter ---
    if produktseite:
        preise = (_amazon_produktpreise(html) if quelle == "amazon" else _geizhals_produktpreise(html))
        plausible = [p for p in preise if preis_min <= p <= preis_max]
        if not plausible:
            grund = "kein Preis im Plausibilitaetsfenster" if preise else "kein Preis gefunden"
            return {"quelle": quelle, "ok": False, "grund": grund, "url": ziel, "modus": "produkt-url"}
        return {"quelle": quelle, "ok": True, "preis": round(min(plausible), 2),
                "treffer": len(plausible), "url": ziel, "angebot_url": ziel,
                "modus": "produkt-url"}

    # --- Search: filter strictly by product title ---
    alle = (_amazon_suchtreffer(html) if quelle == "amazon" else _geizhals_suchtreffer(html))
    passend = [t for t in alle
               if preis_min <= t["preis"] <= preis_max and _titel_passt(t["titel"], tokens)]
    if not passend:
        if not alle:
            grund = "keine Treffer gelesen"
        else:
            im_fenster = [t for t in alle if preis_min <= t["preis"] <= preis_max]
            grund = ("kein streng passender Treffer (Titel-Filter)" if im_fenster
                     else "kein Preis im Plausibilitaetsfenster")
        return {"quelle": quelle, "ok": False, "grund": grund, "url": ziel,
                "gefunden": len(alle)}
    bester = min(passend, key=lambda t: t["preis"])
    return {"quelle": quelle, "ok": True, "preis": round(bester["preis"], 2),
            "treffer": len(passend), "url": ziel, "angebot_url": bester.get("link"),
            "titel": bester["titel"], "modus": "suche"}


def preis_ermitteln(parameter: dict) -> dict:
    """The lowest strictly matching price across all configured sources.

    Returns:
      {"lesbar": bool, "preis": float|None, "quelle": str|None, "link": str|None,
       "detail": [...]}
    """
    detail = [_quelle_pruefen(q, parameter)
              for q in parameter.get("quellen", ["amazon", "geizhals"])]
    lesbare = [d for d in detail if d.get("ok")]
    if not lesbare:
        return {"lesbar": False, "preis": None, "quelle": None, "link": None, "detail": detail}
    beste = min(lesbare, key=lambda d: d["preis"])
    # Best link to the winning offer: concrete hit link, otherwise the
    # fetched search/product URL of the winning source.
    link = beste.get("angebot_url") or beste.get("url")
    return {"lesbar": True, "preis": beste["preis"], "quelle": beste["quelle"],
            "link": link, "detail": detail}


# --- Local checks (dienst_offline, ressource, systemd_fehler) ----------------
# Every check function returns the same format, so evaluation, debounce
# and notification work the same for all types:
#   {"lesbar": bool, "verletzt": bool, "wert": ..., "text": "<message text>"}
# "lesbar" False = measurement not possible -> NEVER notify (no
# false alarm). A new type = such a function + entry in TYP_REGISTRY
# + branch in _validiere_parameter + entry in TYPEN/_TYP_DEFAULTS.
HA_URL = "http://127.0.0.1:8123"
HA_TOKEN_DATEI = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"
_cpu_vorher = None  # (total, idle) of the last CPU measurement


def _lauf(cmd: list[str], timeout: int = 8) -> tuple[int | None, str]:
    """Run a fixed command without a shell; (None, "") if not possible."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return None, ""


def _pruefe_dienst_offline(w: dict) -> dict:
    """Laeuft der benannte Container bzw. systemd-Dienst?"""
    name = w["parameter"]["dienst"]
    rc, out = _lauf(["docker", "inspect", "-f", "{{.State.Running}}", name])
    klarname, folge = klartext.dienst(name)   # ADR-0160: plain name + what it means
    if rc == 0:
        laeuft = out == "true"
        return {"lesbar": True, "verletzt": not laeuft,
                "wert": "läuft" if laeuft else "gestoppt", "titel": f"Ausgefallen: {klarname}",
                "text": " ".join(x for x in (folge, f"Der Container „{name}“ ist gestoppt.") if x)}
    # No container with this name -> check as a systemd service.
    rc, out = _lauf(["systemctl", "show", "-p", "LoadState", "-p", "ActiveState", "--value", name])
    if rc is None or not out:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    zeilen = out.splitlines() + ["", ""]
    geladen, aktiv = zeilen[0].strip(), zeilen[1].strip()
    if geladen == "not-found":
        return {"lesbar": True, "verletzt": True, "wert": "nicht gefunden",
                "text": f"Dienst „{name}“ nicht gefunden (weder Container noch systemd-Dienst)"}
    ok = aktiv in ("active", "activating", "reloading")
    return {"lesbar": True, "verletzt": not ok, "wert": aktiv, "titel": f"Ausgefallen: {klarname}",
            "text": " ".join(x for x in (folge, f"Der Dienst „{name}“ läuft nicht (Zustand: {aktiv}).") if x)}


def _cpu_prozent() -> float | None:
    """CPU load since the last measurement (long-running service) or over 0.5 s."""
    global _cpu_vorher

    def lese() -> tuple[int, int]:
        werte = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
        return sum(werte), werte[3] + (werte[4] if len(werte) > 4 else 0)

    try:
        jetzt = lese()
        if _cpu_vorher is None:
            time.sleep(0.5)
            vor, jetzt = jetzt, lese()
        else:
            vor = _cpu_vorher
        _cpu_vorher = jetzt
    except (OSError, ValueError, IndexError):
        return None
    gesamt, leer = jetzt[0] - vor[0], jetzt[1] - vor[1]
    return round(100 * (1 - leer / gesamt), 1) if gesamt > 0 else None


def _ram_prozent() -> float | None:
    try:
        info = {z.split(":")[0]: int(z.split()[1]) for z in Path("/proc/meminfo").read_text().splitlines() if ":" in z}
        return round(100 * (1 - info["MemAvailable"] / info["MemTotal"]), 1)
    except (OSError, KeyError, ValueError, ZeroDivisionError):
        return None


def _gpu_prozent() -> float | None:
    """Highest utilisation over all GPUs (nvidia-smi prints one line per card)."""
    rc, out = _lauf(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"])
    try:
        return max(float(x) for x in out.splitlines()) if rc == 0 and out else None
    except ValueError:
        return None


def _platte_prozent(pfad: str) -> float | None:
    try:
        u = shutil.disk_usage(pfad or "/")
        return round(100 * u.used / u.total, 1)
    except (OSError, ZeroDivisionError):
        return None


def _pruefe_ressource(w: dict) -> dict:
    """CPU/RAM/GPU/disk in percent against the threshold (alert when above)."""
    p = w["parameter"]
    messwert = p["messwert"]
    wert = {"cpu": _cpu_prozent, "ram": _ram_prozent, "gpu": _gpu_prozent,
            "platte": lambda: _platte_prozent(p.get("ziel", ""))}[messwert]()
    if wert is None:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    name = {"cpu": "CPU", "ram": "Arbeitsspeicher", "gpu": "GPU",
            "platte": f"Platte {p.get('ziel') or '/'}"}[messwert]
    return {"lesbar": True, "verletzt": wert >= w["schwelle"], "wert": wert,
            "text": f"{name} bei {wert:.0f} % (Schwelle {w['schwelle']:.0f} %)"}


def _pruefe_systemd_fehler(w: dict) -> dict:
    """Gibt es fehlgeschlagene systemd-Units (ausser den ignorierten)?"""
    rc, out = _lauf(["systemctl", "--failed", "--no-legend", "--plain"])
    if rc is None:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    ignoriere = set(w["parameter"].get("ignoriere") or [])
    units = [z.split()[0] for z in out.splitlines() if z.strip()]
    units = [u for u in units if u not in ignoriere]
    if not units:
        return {"lesbar": True, "verletzt": False, "wert": 0, "text": ""}
    # ADR-0160: plain words (what is affected, what it means) instead of unit names
    titel, text = klartext.ausgefallene_dienste(units)
    return {"lesbar": True, "verletzt": True, "wert": len(units), "titel": titel, "text": text}


def _ki_bestaetigt(w: dict, angebotstitel: str, preis: float) -> bool:
    """AI cross-check of a search hit (third safeguard after title
    filter and plausibility window). The model only answers yes/no --
    it controls no URL and no action. Fail-safe: on uncertainty,
    error or unreachable model the answer is "no" (better to miss an offer
    than raise a false alarm)."""
    system = ("Du pruefst einen Preisalarm-Treffer und antwortest NUR mit JSON "
              '{"passt": true|false, "grund": "<kurz>"}. passt=true nur, wenn der '
              "Angebotstitel eindeutig genau das gesuchte Produkt selbst ist (kein "
              "Zubehoer, kein Bundle, keine andere Variante oder Speichergroesse) "
              "und der Preis dafuer nicht offensichtlich unplausibel ist.")
    gesucht = w["parameter"].get("suchbegriff") or w["titel"]
    nutzer = f"Gesucht: {gesucht}\nAngebotstitel: {angebotstitel[:300]}\nPreis: {preis:.2f} EUR"
    try:
        return _llm_frage(system, nutzer).get("passt") is True
    except Exception as exc:  # noqa: BLE001 -- any failure counts as "not confirmed"
        sys.stderr.write(f"[alarme] KI-Gegenpruefung nicht moeglich: {str(exc)[:120]}\n")
        return False


def _pruefe_preis(w: dict) -> dict:
    """Preis lesen (Titel-Filter + Plausibilitaet), optional KI-Gegenpruefung."""
    erg = preis_ermitteln(w["parameter"])
    res = {"lesbar": erg["lesbar"], "verletzt": False, "wert": erg["preis"], "text": "",
           "quelle": erg["quelle"], "link": erg.get("link"), "detail": erg["detail"], "ki": None}
    if not erg["lesbar"] or erg["preis"] is None:
        return res
    quelle_schoen = {"amazon": "Amazon", "geizhals": "Geizhals"}.get(erg["quelle"], erg["quelle"])
    res["text"] = f"{w['titel']} für {erg['preis']:.2f} € — {quelle_schoen}"
    res["verletzt"] = erg["preis"] <= w["schwelle"]
    if res["verletzt"] and w.get("ki_gegenpruefung"):
        gewinner = next((d for d in erg["detail"] if d.get("ok") and d.get("preis") == erg["preis"]), {})
        # Only search hits are ambiguous; a product page is exact.
        if gewinner.get("modus") == "suche" and gewinner.get("titel"):
            bestaetigt = _ki_bestaetigt(w, gewinner["titel"], erg["preis"])
            res["ki"] = "bestätigt" if bestaetigt else "nicht bestätigt"
            res["verletzt"] = bestaetigt
    return res


def _ha_zustaende(entity_ids: list[str]) -> dict | None:
    """Read entity states from Home Assistant (read-only REST, local token).
    Returns {entity_id: state dict} or None if HA is unreachable."""
    try:
        token = HA_TOKEN_DATEI.read_text().strip()
    except OSError:
        return None
    erg = {}
    for eid in entity_ids:
        req = urllib.request.Request(f"{HA_URL}/api/states/{eid}",
                                     headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                erg[eid] = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:          # entity doesn't exist -> treated as unknown
                erg[eid] = {"state": "unknown", "attributes": {}}
                continue
            return None
        except (OSError, ValueError):
            return None
    return erg


# Since 2026-12-03 also start and cancel: the user got no message for several
# cancelled test prints and wanted to know when a print starts.
DRUCKER_EREIGNISSE = ("fertig", "fehler", "gestartet", "abgebrochen")


def _pruefe_drucker(w: dict) -> dict:
    """3D printer (OctoPrint via Home Assistant, ADR-0137).
    ereignis "fertig": the last job reached 100 % and the printer no longer prints.
    ereignis "fehler": OctoPrint reports an error (error sensor or error state).
    ereignis "gestartet": the printer prints (fires once per print, on the change).
    ereignis "abgebrochen": the printer stopped below 100 % without an error --
      OctoPrint keeps the progress of a cancelled job until the next one starts,
      so the condition holds until then and fires exactly once.
    Printer switched off / OctoPrint unavailable counts as "not readable" -- never
    a false alarm, and the watcher keeps its state until the printer is back."""
    p = w["parameter"]; pre = p["praefix"]
    ids = {"druckt": f"binary_sensor.{pre}_printing", "fehler": f"binary_sensor.{pre}_printing_error",
           "zustand": f"sensor.{pre}_current_state", "prozent": f"sensor.{pre}_job_percentage",
           "datei": f"sensor.{pre}_current_file"}
    z = _ha_zustaende(list(ids.values()))
    if z is None:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    st = {k: str(z[v].get("state", "unknown")) for k, v in ids.items()}
    if st["zustand"] in ("unavailable", "unknown") and st["druckt"] in ("unavailable", "unknown"):
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    datei = st["datei"] if st["datei"] not in ("unavailable", "unknown", "None", "") else ""
    datei = re.sub(r"\.gcode$", "", datei)
    if p["ereignis"] == "fehler":
        fehler = st["fehler"] == "on" or "error" in st["zustand"].lower()
        return {"lesbar": True, "verletzt": fehler, "wert": st["zustand"],
                "text": f"3D-Druck: Fehler ({st['zustand']})" + (f" -- {datei}" if datei else "")}
    try:
        prozent = float(st["prozent"])
    except ValueError:
        prozent = 0.0
    if p["ereignis"] == "gestartet":
        return {"lesbar": True, "verletzt": st["druckt"] == "on", "wert": round(prozent, 1),
                "text": "3D-Druck gestartet" + (f": {datei}" if datei else "")}
    if p["ereignis"] == "abgebrochen":
        abbruch = (st["druckt"] == "off" and 0 < prozent < 100 and "error" not in st["zustand"].lower()) \
            or st["zustand"].lower().startswith("cancel")
        return {"lesbar": True, "verletzt": abbruch, "wert": round(prozent, 1),
                "text": f"3D-Druck abgebrochen bei {prozent:.0f} %" + (f": {datei}" if datei else "")}
    fertig = st["druckt"] == "off" and prozent >= 100 and "error" not in st["zustand"].lower()
    return {"lesbar": True, "verletzt": fertig, "wert": round(prozent, 1),
            "text": "3D-Druck fertig" + (f": {datei}" if datei else "")}


TYP_REGISTRY = {
    "preis": _pruefe_preis,
    "dienst_offline": _pruefe_dienst_offline,
    "ressource": _pruefe_ressource,
    "systemd_fehler": _pruefe_systemd_fehler,
    "drucker": _pruefe_drucker,
}
_MELDE_TITEL = {"preis": "Preisalarm", "dienst_offline": "Dienst ausgefallen",
                "ressource": "Ressourcen-Alarm", "systemd_fehler": "Dienstfehler",
                "drucker": "3D-Drucker"}


# --- Notification channels (push, voice) -------------------------------------
def voice_bereit() -> bool:
    ziel = str(_lies_json(VOICE_KONFIG, {}).get("ziel") or "")
    return bool(re.fullmatch(r"(assist_satellite|media_player)\.[a-z0-9_]+", ziel))


def _voice_ansage(text: str) -> dict:
    """Announcement via Home Assistant. The target is in the unversioned file
    config/mnemo/zugaenge/alarme-stimme.json: {"ziel": "assist_satellite.…"
    or "media_player.…", "tts": "tts.piper"}. A voice satellite gets
    assist_satellite.announce, a speaker tts.speak. Without "tts" the chosen answer
    voice speaks (ADR-0212), like everywhere else."""
    k = _lies_json(VOICE_KONFIG, {})
    ziel = str(k.get("ziel") or "")
    if not re.fullmatch(r"(assist_satellite|media_player)\.[a-z0-9_]+", ziel):
        return {"ok": False, "grund": "kein Lautsprecher konfiguriert (alarme-stimme.json)"}
    antwort = ha_tts._assist_stimme()
    tts = str(k.get("tts") or antwort["engine"])
    if not re.fullmatch(r"tts\.[a-z0-9_]+", tts):
        return {"ok": False, "grund": "tts-Angabe ungueltig"}
    if ziel.startswith("assist_satellite."):
        dienst, daten = "assist_satellite/announce", {"entity_id": ziel, "message": text}
    else:
        dienst, daten = "tts/speak", {"entity_id": tts, "media_player_entity_id": ziel, "message": text}
        if not k.get("tts"):
            daten.update(language=antwort["language"], options={"voice": antwort["voice"]})
    try:
        token = HA_TOKEN_DATEI.read_text().strip()
        req = urllib.request.Request(
            f"{HA_URL}/api/services/{dienst}", data=json.dumps(daten).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return {"ok": r.status in (200, 201)}
    except (OSError, urllib.error.URLError) as exc:
        return {"ok": False, "grund": str(exc)[:120]}


def _melden(waechter: dict, text: str, tipp_url: str | None, titel: str | None = None) -> dict:
    """Notify via the chosen channels. Fail-safe: if the announcement fails
    and push was not chosen anyway, the message goes out as push
    instead -- a message is never silently lost, nothing crashes.

    ``tipp_url`` (already whitelist-checked) becomes ``url`` in the push: the
    service worker opens foreign links in a new window, otherwise the app page.
    """
    # A check may bring its own, more precise title (ADR-0160, e.g. "Störung: Zertifikatsprüfung").
    titel = titel or _MELDE_TITEL.get(waechter["typ"], "Alarm")
    kanaele = waechter.get("kanaele") or ["push"]
    ergebnis: dict = {}

    def push() -> dict:
        return push_notify.send_all(titel, text, url=(tipp_url or "/alarme"),
                                    tag=f"alarm:{waechter['id']}", urgency="high")

    if "push" in kanaele:
        ergebnis["push"] = push()
    if "voice" in kanaele:
        gesprochen = f"{titel}: {text}".replace("€", "Euro").replace("—", ",").replace("%", "Prozent")
        ergebnis["voice"] = _voice_ansage(gesprochen)
        if not ergebnis["voice"].get("ok") and "push" not in kanaele:
            ergebnis["push_ersatz"] = push()
    return ergebnis


# --- Evaluating a watcher ----------------------------------------------------
def _ein_waechter(waechter: dict, state: dict, jetzt: float, *,
                  erzwingen: bool = False) -> bool:
    """Evaluate one watcher and notify if needed; True if it was due.
    ``erzwingen`` ignores the check interval (for "check now")."""
    st = state["waechter"].setdefault(waechter["id"], {})

    # The long-running service ticks every few seconds; each watcher has its
    # own interval (local short = almost real time, price strictly throttled).
    if not erzwingen and (jetzt - st.get("letzter_check_epoch", 0)) < waechter["intervall_sek"]:
        return False

    res = TYP_REGISTRY[waechter["typ"]](waechter)
    st.update({"letzter_check": _jetzt_iso(), "letzter_check_epoch": jetzt,
               "lesbar": res["lesbar"], "wert": res.get("wert"),
               "text": res.get("text", ""), "ki": res.get("ki")})
    if waechter["typ"] == "preis":  # display fields of the price card
        st.update({"letzter_preis": res.get("wert"), "letzte_quelle": res.get("quelle"),
                   "angebot_url": res.get("link"), "quellen_detail": res.get("detail", [])})

    # Should tapping the notification open the offer link?
    # Only if opted in AND a whitelist-checked link exists.
    tipp_url = None
    if waechter["typ"] == "preis" and waechter.get("bei_tipp_link_oeffnen"):
        kandidat = res.get("link") or waechter["parameter"].get("url") or None
        if kandidat and _tipp_url_ok(kandidat):
            tipp_url = kandidat

    # Core rules: never notify on "not readable"; debounce (N violations
    # in a row, against flapping); dedupe (notify again only when the condition
    # was gone in between or the cooldown has expired).
    if res["lesbar"] and res["verletzt"]:
        st["verletzt_folge"] = st.get("verletzt_folge", 0) + 1
        cooldown_vorbei = (jetzt - st.get("zuletzt_gemeldet_epoch", 0)) >= COOLDOWN_STUNDEN * 3600
        if waechter["typ"] in _EINMALIG_JE_EREIGNIS:
            cooldown_vorbei = False      # one notification per event, see _EINMALIG_JE_EREIGNIS
        if st["verletzt_folge"] >= waechter.get("entprellung", 1) and (not st.get("ausgeloest") or cooldown_vorbei):
            st["letzte_meldung"] = _melden(waechter, res["text"], tipp_url, res.get("titel"))
            st["ausgeloest"] = True
            st["zuletzt_gemeldet"] = _jetzt_iso()
            st["zuletzt_gemeldet_epoch"] = jetzt
    elif res["lesbar"]:
        st["verletzt_folge"] = 0
        st["ausgeloest"] = False  # condition gone -> watcher "armed" again
    return True


def pruefe_alle(erzwingen: bool = False) -> dict:
    """Alle aktiven, faelligen Waechter pruefen (Dauerdienst bzw. "jetzt pruefen")."""
    konfig = konfig_laden()
    with _lock:
        state = _state_laden()
        jetzt = time.time()
        geprueft = 0
        for w in konfig["waechter"]:
            if not w.get("aktiv"):
                continue
            try:
                validiert = validiere_waechter(w)
            except AlarmError as exc:
                sys.stderr.write(f"[alarme] Waechter uebersprungen ({w.get('id')}): {exc}\n")
                continue
            try:
                geprueft += bool(_ein_waechter(validiert, state, jetzt, erzwingen=erzwingen))
            except Exception as exc:  # noqa: BLE001 -- one watcher must not stop the others
                sys.stderr.write(f"[alarme] Pruefung fehlgeschlagen ({w.get('id')}): {str(exc)[:160]}\n")
        if geprueft:  # only write when something happened (the service ticks often)
            _state_speichern(state)
    return {"geprueft": geprueft, "waechter_gesamt": len(konfig["waechter"])}


def dienst_schleife() -> None:
    """Long-running service (mnemosyneum-alarme.service): every DIENST_TAKT_SEK check
    which watchers are due. The config is read fresh each time --
    changes from the tile take effect without a restart."""
    sys.stderr.write(f"[alarme] Dauerdienst gestartet (Takt {DIENST_TAKT_SEK}s)\n")
    while True:
        try:
            pruefe_alle()
        except Exception as exc:  # noqa: BLE001 -- the service always keeps running
            sys.stderr.write(f"[alarme] Durchlauf fehlgeschlagen: {str(exc)[:200]}\n")
        time.sleep(DIENST_TAKT_SEK)


# --- Status for the user interface -------------------------------------------
def status() -> dict:
    """Configuration + runtime state + push/voice status for the tile page."""
    konfig = konfig_laden()
    state = _state_laden()
    abos = len(push_notify.load_subscriptions())
    waechter = []
    for w in konfig["waechter"]:
        try:  # show normalized (old configs: intervall_min/aktion)
            w = validiere_waechter(w)
        except AlarmError:
            pass
        st = state["waechter"].get(w.get("id"), {})
        waechter.append({**w, "zustand": {
            "letzter_check": st.get("letzter_check"),
            "letzter_preis": st.get("letzter_preis"),
            "letzte_quelle": st.get("letzte_quelle"),
            "lesbar": st.get("lesbar"),
            "wert": st.get("wert"),
            "text": st.get("text"),
            "ki": st.get("ki"),
            "angebot_url": st.get("angebot_url"),
            "ausgeloest": st.get("ausgeloest", False),
            "zuletzt_gemeldet": st.get("zuletzt_gemeldet"),
            "quellen_detail": st.get("quellen_detail", []),
        }})
    return {"waechter": waechter, "typen": list(TYPEN), "quellen": list(PREIS_QUELLEN),
            "kanaele": list(KANAELE), "ressourcen": list(RESSOURCEN),
            "voice_bereit": voice_bereit(), "push_abos": abos, "jetzt": _jetzt_iso()}


# --- Free text -> watcher (local/external LLM, strictly validated) -----------
_LLM_SYSTEM = (
    "Du wandelst eine deutsche Alarm-Regel in GENAU EINEN strukturierten "
    "Waechter um und antwortest NUR mit JSON (keine Erklaerung). Erlaubte Typen: "
    "1) Preis faellt unter einen Wert: "
    '{"typ":"preis","titel":"<kurzer Name>","schwelle":<Euro>,'
    '"parameter":{"suchbegriff":"<Produkt>","quellen":["amazon","geizhals"],'
    '"preis_min":<Zahl>,"preis_max":<Zahl>}} '
    "(preis_min/preis_max = grobes Plausibilitaetsfenster, z. B. Haelfte und Dreifaches der Schwelle). "
    "2) Ein Container/Dienst laeuft nicht: "
    '{"typ":"dienst_offline","titel":"<Name>","parameter":{"dienst":"<Container- oder Dienstname>"}} '
    "3) Auslastung ueber einem Prozentwert (messwert = cpu, ram, gpu oder platte; "
    "bei platte optional ziel = Pfad): "
    '{"typ":"ressource","titel":"<Name>","schwelle":<Prozent>,"parameter":{"messwert":"platte","ziel":"/"}} '
    "4) Irgendein systemd-Dienst ist fehlgeschlagen: "
    '{"typ":"systemd_fehler","titel":"<Name>","parameter":{}} '
    'Zusaetzlich immer "aktiv":true und "kanaele": ["push"] fuer eine Benachrichtigung, '
    '["voice"] fuer eine gesprochene Ansage, oder beides. '
    "Laesst sich die Regel mit keinem dieser Typen abbilden, antworte "
    '{"fehler":"nicht abbildbar"}.'
)


def _externes_llm_aktiv_fuer_ask() -> dict | None:
    """Read the external LLM config if active and enabled for the Ask API."""
    k = _lies_json(EXTLLM_KONFIG, {})
    nf = (k.get("nutzen_fuer") or {})
    if k.get("aktiv") and nf.get("ask_api", True) and k.get("base_url") and k.get("api_key") and k.get("modell"):
        return k
    return None


def _llm_json(freitext: str) -> dict:
    """Freitext-Regel ans LLM geben (Deutung zu einem Waechter)."""
    return _llm_frage(_LLM_SYSTEM, f"Regel: {freitext.strip()[:500]}")


def _ki_chat() -> dict:
    """Central chat model + num_ctx (config/mnemo/ki-modelle.json via rag.core)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from rag.core import ki_modelle
    return ki_modelle()["chat"]


def _llm_frage(system: str, nutzer: str) -> dict:
    """Pass system and user text to the LLM and return the (strict) JSON.

    Prefers the external LLM when it is active (like the Ask API); otherwise the
    local Ollama (central chat model, ki-modelle.json). Both get the same prompt; the result
    is then strictly validated on the server -- so the LLM may only
    *suggest*, never enforce anything.
    """
    extern = _externes_llm_aktiv_fuer_ask()
    if extern:
        body = json.dumps({
            "model": extern["modell"],
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": nutzer}],
            "temperature": 0, "max_tokens": 400,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        req = urllib.request.Request(
            extern["base_url"].rstrip("/") + "/chat/completions", data=body,
            headers={"Authorization": f"Bearer {extern['api_key']}",
                     "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            antwort = json.loads(r.read().decode("utf-8"))
        inhalt = antwort["choices"][0]["message"]["content"]
    else:
        # Local Ollama on the host (the Job API runs on the host).
        chat = _ki_chat()
        body = json.dumps({
            "model": chat["modell"],
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": nutzer}],
            "format": "json", "think": False, "stream": False,
            # Same num_ctx as all other callers, otherwise Ollama reloads the model.
            "options": {"temperature": 0, "num_ctx": int(chat["num_ctx"])},
        }).encode("utf-8")
        req = urllib.request.Request("http://localhost:11434/api/chat", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            antwort = json.loads(r.read().decode("utf-8"))
        inhalt = antwort["message"]["content"]
    # The model returns JSON; to be safe, cut out the first {...}.
    inhalt = inhalt.strip()
    g = re.search(r"\{.*\}", inhalt, re.DOTALL)
    return json.loads(g.group(0) if g else inhalt)


def freitext_deuten(freitext: str) -> dict:
    """Interpret a free-text rule and return it as a validated watcher.

    IMPORTANT: NOTHING is saved. The UI shows the interpretation,
    the user confirms (or edits) it and only then saves via the
    normal save path -- so a misinterpretation never silently creates a
    wrong alarm.
    """
    freitext = (freitext or "").strip()
    if not freitext:
        raise AlarmError(t("Bitte eine Regel eingeben", "please enter a rule"))
    try:
        roh = _llm_json(freitext)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AlarmError(t("Das KI-Modell ist gerade nicht erreichbar: ", "the AI model is not reachable right now: ")
                         + str(exc)[:120]) from exc
    except (ValueError, KeyError, IndexError) as exc:
        raise AlarmError(t("Die Antwort des Modells war nicht lesbar: ", "the model's answer was not readable: ")
                         + str(exc)[:120]) from exc

    if not isinstance(roh, dict) or roh.get("fehler") or not roh.get("typ"):
        raise AlarmError(
            "Daraus konnte ich keinen Alarm bilden. Unterstuetzt werden: Preis, "
            "Dienst laeuft nicht, Auslastung (CPU/RAM/GPU/Platte) und fehlgeschlagene "
            "Dienste, z. B. „Wenn RTX 5060 Ti 16GB unter 600 € dann benachrichtige "
            "mich“ oder „Wenn die Platte ueber 90 % voll ist, sag es mir“.")
    # Strict validation against the whitelist -- same rules as for the form.
    try:
        waechter = validiere_waechter(roh)
    except AlarmError as exc:
        raise AlarmError(t(f"So ist die Regel nicht umsetzbar: {exc}", f"the rule can't be implemented like this: {exc}")) from exc
    return {"waechter": waechter, "deutung": _deutung_text(waechter)}


def _deutung_text(w: dict) -> str:
    """Short, understandable sentence of the interpretation -- shown for confirmation.
    In the reader's language (ADR-0149): the UI shows it right away."""
    wie = " + ".join({"push": t("Benachrichtigung", "notification"), "voice": t("Ansage", "announcement")}.get(k, k)
                     for k in w["kanaele"])
    p = w["parameter"]
    if w["typ"] == "preis":
        quellen = " + ".join({"amazon": "Amazon", "geizhals": "Geizhals"}.get(q, q) for q in p["quellen"])
        suche = p["suchbegriff"] or p.get("url", "")
        return t(f"Typ Preis, Suche „{suche}“, Schwelle {w['schwelle']:.0f} €, Quelle {quellen}, Meldung per {wie}",
                 f"Type price, search \"{suche}\", threshold {w['schwelle']:.0f} €, source {quellen}, report by {wie}")
    if w["typ"] == "dienst_offline":
        return t(f"Typ Dienst läuft nicht, Dienst „{p['dienst']}“, Meldung per {wie}",
                 f"Type service not running, service \"{p['dienst']}\", report by {wie}")
    if w["typ"] == "ressource":
        ziel = f" {p['ziel']}" if p.get("ziel") else ""
        return t(f"Typ Auslastung, {p['messwert'].upper()}{ziel} über {w['schwelle']:.0f} %, Meldung per {wie}",
                 f"Type load, {p['messwert'].upper()}{ziel} above {w['schwelle']:.0f} %, report by {wie}")
    return t(f"Typ fehlgeschlagene Dienste, Meldung per {wie}", f"Type failed services, report by {wie}")


# --- CLI (test / manual run) -------------------------------------------------
def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "pruefen":
        print(json.dumps(pruefe_alle(erzwingen="--jetzt" in argv), ensure_ascii=False))
        return 0
    if cmd == "dienst":
        dienst_schleife()
        return 0
    if cmd == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "preis" and len(argv) > 2:
        # Quick real test: alarme_manager.py preis "RTX 5060 Ti 16GB" [min] [max]
        p = {"suchbegriff": argv[2], "quellen": list(PREIS_QUELLEN),
             "preis_min": float(argv[3]) if len(argv) > 3 else 1,
             "preis_max": float(argv[4]) if len(argv) > 4 else SCHWELLE_MAX}
        print(json.dumps(preis_ermitteln(p), ensure_ascii=False, indent=2))
        return 0
    if cmd == "deuten" and len(argv) > 2:
        try:
            print(json.dumps(freitext_deuten(" ".join(argv[2:])), ensure_ascii=False, indent=2))
        except AlarmError as exc:
            print("Fehler:", exc)
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
