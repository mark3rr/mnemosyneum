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
