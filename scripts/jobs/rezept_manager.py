"""ADR-0206. Turn a recipe link into a saved note.

What this module does
---------------------
Given a URL, it fetches the page (public addresses only -- the same SSRF guard
as the knowledge crawler), extracts the recipe, and stores it as a Markdown note
in a local "Rezepte" collection. The Job API offers it at /v1/rezept; the
dashboard shows the collection; and the saved note's plain text is what the Mac
agent files into Apple Notes (folder "Rezepte").

Extraction strategy (most robust first)
  1. schema.org/Recipe as JSON-LD (<script type="application/ld+json">) --
     almost every recipe site embeds it: name, ingredients, steps, yield, times.
  2. Fallback: the page <title> plus a short text excerpt, so a link is never
     lost even when there is no structured recipe.

Sections
  1. Safe fetch (public-only, bounded)        -- reused SSRF guard
  2. Recipe extraction (JSON-LD + fallback)
  3. Rendering (Markdown note + plain text)
  4. Storage (collection + index)             -- config/mnemo/rezepte/
"""
from __future__ import annotations

import html as _html
import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from sprache import t

UA = "Mozilla/5.0 (compatible; MnemosyneumRezept/1.0; +https://github.com/Mark3rr/mnemosyneum)"
_STORE = Path(__file__).resolve().parents[2] / "config" / "mnemo" / "rezepte"
_INDEX = _STORE / "index.json"
_MAX_HTML = 5_000_000
_MAX_ITEMS = 500
_lock = threading.Lock()


class RezeptFehler(ValueError):
    """Only localized, user-safe errors cross the HTTP boundary."""
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


# =============================================================================
# 1. Safe fetch -- public addresses only, bounded (mirrors wissen_worker._fetch)
# =============================================================================
def _public(url: str) -> bool:
    """Fetch public addresses only: no localhost, home network, link-local or
    Docker ranges -- otherwise a crafted link could reach internal services."""
    host = urllib.parse.urlsplit(url).hostname or ""
    if not host or host.endswith((".local", ".fritz.box", ".lan", ".internal", ".home")):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


class _PublicOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _public(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_PublicOnlyRedirect)


def _fetch(url: str) -> str:
    if not re.match(r"https?://", url, re.I) or not _public(url):
        raise RezeptFehler(t("Nur öffentliche http(s)-Links.", "Public http(s) links only."), 422)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "de,en;q=0.7"})
        with _opener.open(req, timeout=20) as r:
            if "html" not in (r.headers.get("Content-Type") or ""):
                raise RezeptFehler(t("Das ist keine Webseite.", "That is not a web page."), 422)
            return r.read(_MAX_HTML).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except RezeptFehler:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RezeptFehler(t(f"Seite nicht erreichbar ({exc}).", f"Page unreachable ({exc})."), 502) from None


# =============================================================================
# 2. Recipe extraction -- schema.org/Recipe (JSON-LD), then a safe fallback
# =============================================================================
def _clean(value) -> str:
    """One readable line: strip tags, unescape entities, collapse whitespace."""
    if isinstance(value, dict):
        value = value.get("text") or value.get("name") or value.get("@value") or ""
    if not isinstance(value, str):
        value = str(value)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def _iso_dauer(value) -> str:
    """ISO-8601 duration (PT1H30M) -> '1 h 30 min'. Non-matching -> cleaned text."""
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?", str(value or "").strip())
    if not m or not (m.group(1) or m.group(2)):
        return _clean(value)
    h, mi = int(m.group(1) or 0), int(m.group(2) or 0)
    return " ".join(p for p in (f"{h} h" if h else "", f"{mi} min" if mi else "") if p)


def _steps(instructions) -> list[str]:
    """recipeInstructions comes as a string, a list of strings, HowToStep objects
    or HowToSection groups. Flatten all of them into plain step lines."""
    out: list[str] = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            typ = node.get("@type") or ""
            if "HowToSection" in typ or node.get("itemListElement"):
                walk(node.get("itemListElement"))
            else:
                s = _clean(node)
                if s:
                    out.append(s)
        elif isinstance(node, str):
            # A single string may hold several sentences / newlines.
            for line in re.split(r"[\r\n]+|(?<=[.!?])\s{2,}", node):
                s = _clean(line)
                if s:
                    out.append(s)
    walk(instructions)
    return out[:120]


def _find_recipe(data) -> dict | None:
    """Locate a schema.org Recipe object anywhere in a parsed JSON-LD blob
    (bare object, array, or an @graph container)."""
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            typ = node.get("@type")
            types = typ if isinstance(typ, list) else [typ]
            if any(isinstance(x, str) and x.lower().endswith("recipe") for x in types):
                return node
            stack.extend(v for v in node.values() if isinstance(v, (list, dict)))
    return None


def _image(node) -> str:
    img = node.get("image")
    if isinstance(img, list):
        img = img[0] if img else ""
    if isinstance(img, dict):
        img = img.get("url") or ""
    return img if isinstance(img, str) else ""


def _extract(html_text: str, url: str) -> dict:
    """Return a recipe dict: titel, zutaten[], schritte[], plus optional meta."""
    recipe = None
    for block in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                            html_text, re.S | re.I):
        try:
            recipe = _find_recipe(json.loads(block.strip()))
        except (ValueError, RecursionError):
            continue
        if recipe:
            break

    if recipe:
        zutaten = [_clean(z) for z in (recipe.get("recipeIngredient") or recipe.get("ingredients") or []) if _clean(z)]
        schritte = _steps(recipe.get("recipeInstructions"))
        titel = _clean(recipe.get("name")) or _seiten_titel(html_text) or url
        return {
            "titel": titel[:200],
            "zutaten": zutaten[:120],
            "schritte": schritte,
            "portionen": _clean(recipe.get("recipeYield")),
            "zeit": _iso_dauer(recipe.get("totalTime") or recipe.get("cookTime") or recipe.get("prepTime")),
            "beschreibung": _clean(recipe.get("description"))[:600],
            "bild": _image(recipe),
            "quelle": url,
            "strukturiert": bool(zutaten or schritte),
        }

    # Fallback: no structured recipe -- keep the title and a short excerpt so the
    # link is never lost; the user can still open the source.
    titel = _seiten_titel(html_text) or url
    text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", " ",
                                                      html_text, flags=re.S | re.I))).strip()
    return {"titel": titel[:200], "zutaten": [], "schritte": [], "portionen": "", "zeit": "",
            "beschreibung": text[:600], "bild": "", "quelle": url, "strukturiert": False}


def _seiten_titel(html_text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.S | re.I)
    return _clean(m.group(1)) if m else ""


# =============================================================================
# 3. Rendering -- Markdown note (collection) and plain text (Apple Notes)
# =============================================================================
def markdown(r: dict) -> str:
    lines = [f"# {r['titel']}", ""]
    meta = " · ".join(p for p in (r.get("portionen"), r.get("zeit")) if p)
    if meta:
        lines += [f"*{meta}*", ""]
    if r.get("beschreibung") and r.get("strukturiert"):
        lines += [r["beschreibung"], ""]
    if r.get("zutaten"):
        lines += ["## Zutaten", ""] + [f"- {z}" for z in r["zutaten"]] + [""]
    if r.get("schritte"):
        lines += ["## Zubereitung", ""] + [f"{i}. {s}" for i, s in enumerate(r["schritte"], 1)] + [""]
    if not r.get("strukturiert") and r.get("beschreibung"):
        lines += [r["beschreibung"], ""]
    lines += [f"[Quelle]({r['quelle']})", ""]
    return "\n".join(lines)


def notiz_text(r: dict) -> str:
    """Plain text for Apple Notes (no Markdown syntax, Notes renders it as-is)."""
    lines = [r["titel"]]
    meta = " · ".join(p for p in (r.get("portionen"), r.get("zeit")) if p)
    if meta:
        lines.append(meta)
    if r.get("zutaten"):
        lines += ["", "Zutaten:"] + [f"• {z}" for z in r["zutaten"]]
    if r.get("schritte"):
        lines += ["", "Zubereitung:"] + [f"{i}. {s}" for i, s in enumerate(r["schritte"], 1)]
    if not r.get("strukturiert") and r.get("beschreibung"):
        lines += ["", r["beschreibung"]]
    lines += ["", f"Quelle: {r['quelle']}"]
    return "\n".join(lines)


# Recipe questions over voice/terminal get a long recipe read in pieces: first
# the ingredients, then the preparation on "weiter" (ADR-0206 Nachtrag). A spoken
# wall of text is useless; this is the same "step at a time" the owner asked for.
_ZUBEREITUNG = re.compile(r"(?mi)^\s*#*\s*(zubereitung|preparation|anleitung|instructions|steps?)\s*:?\s*$")


def teile(text: str, maxlen: int = 1100) -> list[str]:
    """Split one recipe's plain text into parts for reading aloud step by step.

    Part 1 is the head up to and including the ingredients (everything before the
    preparation heading). The preparation then follows, cut into chunks of at most
    `maxlen` characters at line boundaries so numbered steps stay whole. A recipe
    with no preparation heading (e.g. a free-form Apple note) is simply chunked by
    length. A short recipe stays a single part.
    """
    text = (text or "").strip()
    if not text:
        return []
    # A recipe that fits in one message is read whole -- pagination is only for
    # the long ones the owner found truncated before.
    if len(text) <= maxlen:
        return [text]

    # Find where the preparation begins (if the recipe marks it at all).
    m = _ZUBEREITUNG.search(text)
    if m:
        kopf = text[:m.start()].rstrip()          # title + meta + ingredients
        rest = text[m.start():].strip()           # "Zubereitung:" + the steps
    else:
        kopf, rest = text, ""

    teile_liste: list[str] = []
    if kopf:
        teile_liste.append(kopf)

    # Chunk the preparation (or the whole text, if there was no heading) by lines,
    # never splitting a line, so a numbered step is never cut in half.
    quelle = rest if rest else ("" if kopf else text)
    puffer = ""
    for zeile in quelle.splitlines():
        if puffer and len(puffer) + len(zeile) + 1 > maxlen:
            teile_liste.append(puffer.rstrip())
            puffer = ""
        puffer += zeile + "\n"
    if puffer.strip():
        teile_liste.append(puffer.rstrip())

    # If the head alone already exceeds maxlen (a huge ingredient list), chunk it
    # too, so no single part is unreadably long.
    ausgeglichen: list[str] = []
    for teil in teile_liste:
        if len(teil) <= maxlen:
            ausgeglichen.append(teil)
            continue
        rest_teil = teil
        while len(rest_teil) > maxlen:
            schnitt = rest_teil.rfind("\n", 0, maxlen)
            if schnitt <= 0:
                schnitt = maxlen
            ausgeglichen.append(rest_teil[:schnitt].rstrip())
            rest_teil = rest_teil[schnitt:].lstrip("\n")
        if rest_teil.strip():
            ausgeglichen.append(rest_teil)
    return [t for t in ausgeglichen if t.strip()]


# =============================================================================
# 4. Storage -- the local collection and its index
# =============================================================================
def _load_index() -> list[dict]:
    try:
        data = json.loads(_INDEX.read_text())
        return data.get("rezepte") if isinstance(data, dict) else []
    except (OSError, ValueError):
        return []


def _store_index(items: list[dict]) -> None:
    _STORE.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(_STORE))
    with os.fdopen(fd, "w") as f:
        json.dump({"rezepte": items}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _INDEX)
    os.chmod(_INDEX, 0o644)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:48]


def aus_url(url: str) -> dict:
    """Fetch, extract and save one recipe. Returns the index entry (+ markdown)."""
    url = str(url or "").strip()
    if not re.match(r"https?://\S+$", url):
        raise RezeptFehler(t("Bitte einen gültigen Link schicken.", "Please send a valid link."))
    rezept = _extract(_fetch(url), url)
    md = markdown(rezept)
    with _lock:
        items = _load_index()
        rid = (_slug(rezept["titel"]) or "rezept") + "-" + format(int(time.time()) % 100000, "05d")
        _STORE.mkdir(parents=True, exist_ok=True)
        (_STORE / f"{rid}.md").write_text(md)
        eintrag = {"id": rid, "titel": rezept["titel"], "quelle": url,
                   "stand": int(time.time()), "strukturiert": rezept["strukturiert"],
                   "portionen": rezept.get("portionen", ""), "zeit": rezept.get("zeit", "")}
        items.insert(0, eintrag)
        _store_index(items[:_MAX_ITEMS])
    return {**eintrag, "markdown": md, "notiz": notiz_text(rezept), "rezept": rezept}


def liste() -> dict:
    return {"rezepte": _load_index()}


def eines(rid: str) -> dict:
    entry = next((e for e in _load_index() if e["id"] == rid), None)
    if not entry:
        raise RezeptFehler(t("Rezept nicht gefunden.", "Recipe not found."), 404)
    try:
        md = (_STORE / f"{rid}.md").read_text()
    except OSError:
        md = ""
    return {**entry, "markdown": md}


def loeschen(rid: str) -> dict:
    with _lock:
        items = [e for e in _load_index() if e["id"] != rid]
        _store_index(items)
    try:
        (_STORE / f"{_slug(rid)}.md").unlink()
    except OSError:
        pass
    return {"rezepte": items}


# =============================================================================
# 6. Recipes from Apple Notes (ADR-0206 extension, 2026-12-26)
# -----------------------------------------------------------------------------
# The Mac agent's read-only tool "rezepte_lesen" reports the whole Apple Notes
# folder "Rezepte"; the server keeps one copy (replaced on every report, so a
# deleted note disappears here too) SEPARATE from the link-saved recipes, in the
# same gitignored folder. Questions from chat/voice/terminal search BOTH sources.
# Recipe texts never go to Git, the package or the web.
# =============================================================================
import unicodedata  # noqa: E402

_NOTIZEN = _STORE / "notizen.json"
_MAX_NOTE_LEN = 20_000


def _norm(text: str) -> str:
    """Lower-case, accent-folded, punctuation->space -- so "Tiramisù" matches
    "tiramisu" and "Pfannkuchen-Rezept" matches "pfannkuchenrezept"."""
    s = unicodedata.normalize("NFKD", (text or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def notizen_setzen(notizen: list) -> dict:
    """Replace the stored Apple-Notes recipe copy. Returns {gespeichert: N}."""
    sauber = []
    for n in (notizen or [])[:_MAX_ITEMS]:
        if not isinstance(n, dict):
            continue
        titel = str(n.get("titel") or "").strip()[:200]
        text = str(n.get("text") or "")[:_MAX_NOTE_LEN]
        if not titel and not text:
            continue
        sauber.append({"id": str(n.get("id") or "")[:120], "titel": titel,
                       "text": text, "geaendert": int(n.get("geaendert") or 0)})
    with _lock:
        _STORE.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(_STORE))
        with os.fdopen(fd, "w") as f:
            json.dump({"notizen": sauber}, f, ensure_ascii=False)
        os.replace(tmp, _NOTIZEN)
        os.chmod(_NOTIZEN, 0o600)        # recipe text stays private to the owner
    return {"gespeichert": len(sauber)}


def _notizen_laden() -> list:
    try:
        return json.loads(_NOTIZEN.read_text()).get("notizen") or []
    except (OSError, ValueError):
        return []


def alle() -> list:
    """Unified recipe list from both sources: link-saved (markdown) and Apple
    Notes. De-duplicated by normalised title (a link recipe the "notiz" tool also
    wrote into the folder appears once); the link copy wins (it is structured)."""
    rezepte, gesehen = [], set()
    for e in _load_index():                      # link-saved recipes
        key = _norm(e.get("titel", ""))
        try:
            text = (_STORE / f"{e['id']}.md").read_text()
        except OSError:
            text = ""
        rezepte.append({"titel": e.get("titel", ""), "text": text, "quelle": "gespeichert"})
        gesehen.add(key)
    for n in _notizen_laden():                   # Apple Notes recipes
        key = _norm(n.get("titel", ""))
        if key and key in gesehen:
            continue
        rezepte.append({"titel": n.get("titel", ""), "text": n.get("text", ""), "quelle": "notiz"})
        gesehen.add(key)
    return rezepte


_REZEPT_STOPP = ("gib", "mir", "zeig", "zeige", "hol", "hole", "mein", "meine", "meinen",
                 "meins", "das", "der", "die", "ein", "eine", "einen", "einfaches",
                 "einfache", "fur", "von", "habe", "hast", "ich", "bitte", "rezept",
                 "rezepte", "kochanleitung", "wie", "mache", "koche", "kannst", "du")


def _gericht(frage: str) -> str:
    """Pull the likely dish out of a recipe question ("Habe ich ein
    Pfannkuchenrezept" -> "pfannkuchen") for the web query / the 'none' answer."""
    nf = _norm(frage).replace("rezepte", " ").replace("rezept", " ")
    worte = [w for w in nf.split() if w not in _REZEPT_STOPP]
    return " ".join(worte).strip()


def suche(frage: str):
    """Answer recipe questions from the OWN recipes (both sources). Returns a
    tuple (art, nutzlast): ("liste", [titel,...]) | ("treffer", rezept) |
    ("keins", gericht) | (None, None) if it is not a recipe question."""
    nf = _norm(frage)
    if "rezept" not in nf and "kochen" not in nf and "zubereit" not in nf:
        return (None, None)
    rezepte = alle()
    nf_join = nf.replace(" ", "")
    # A specific recipe named by (part of) its title, accent-insensitive: the
    # whole title, or a significant title word ("Pfannkuchen" in "Omas
    # Pfannkuchen" matches "Pfannkuchenrezept").
    for r in rezepte:
        tn = _norm(r["titel"])
        # significant title words only: length >= 4 and not a generic recipe word
        # ("rezept", "beste", "das" ...), so a title like "… das beste Rezept"
        # does not match every question that contains "Rezept".
        worte = [w for w in tn.split() if len(w) >= 4 and w not in _REZEPT_STOPP
                 and w not in ("beste", "besten", "bestes", "original", "originalrezept", "einfach")]
        if tn and (tn in nf or any(w in nf_join for w in worte)):
            return ("treffer", r)
    # "Which recipes do I have?" style.
    if any(w in nf for w in ("welche", "liste", "auflisten", "alle rezepte",
                             "was fur rezept", "rezepte habe", "rezepte gibt")):
        return ("liste", [r["titel"] for r in rezepte if r["titel"]])
    # Named a dish we do not have.
    return ("keins", _gericht(frage))
