#!/usr/bin/env python3
"""Webflyer worker: flyer -> pages of the flat-file CMS in the flyer's design (ADR-0142, ADR-0145).

Runs INSIDE the sandbox started by scripts/jobs/webflyer_manager.py: as user
mnemo-webflyer, without network, only the project folder writable. The model
(Ollama) is reached through the chat-only Unix-socket gate
(scripts/agents/lokal_proxy.py) given in MNEMO_OLLAMA_SOCKET. Customer data
never leaves the project folder (AGENTS.md, third-party data).

Usage (by the manager, not by hand):
  worker.py extract <project_dir>          flyer -> flyer.json + style.json, then pages
  worker.py seiten  <project_dir>          flyer.json -> seiten/*.md (overwrites edits!)
  worker.py build   <project_dir>          style -> site/assets/design.css + logo, preview
  worker.py style   <project_dir> <wish>   dialog: change style and/or page texts, then build

Project folder layout:
  flyer.<ext>      the uploaded flyer (image or PDF); deleted on hand-over
  flyer.json       what the vision model read (initial source for the pages)
  kontakt.json     contact data -> CMS config "visitenkarte" ([[visitenkarte]], [[karte]])
  style.json       colours, font style, light/dark
  seiten/*.md      the CMS pages -- from the first extract on the source of truth,
                   edited on the /webflyer page, in the coder chat or in /admin
  site/            the complete CMS instance (code copied in by the manager)
  vorschau/*.html  rendered pages for the preview iframe

Why pages are the source of truth (not flyer.json): the owner wants to keep
editing texts in the coder chat; regenerating everything from the flyer on
every build would throw those edits away.
"""
from __future__ import annotations

import base64
import http.client
import io
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

# --- Configuration -----------------------------------------------------------
VISION_MODEL = os.environ.get("MNEMO_WEBFLYER_VISION", "qwen2.5vl:7b")
TEXT_MODEL = os.environ.get("MNEMO_WEBFLYER_TEXT", "qwen3:30b-a3b-instruct-2507-q4_K_M")
TEMPLATES = Path(__file__).resolve().parent / "vorlage"
MAX_IMAGE_SIDE = 1600      # vision model input; larger flyers are scaled down
PRODUCTS_ON_START = 6      # up to this many products stay on the start page;
                           # more get their own menu/offer page
PAGE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")   # page slugs = file names in seiten/
# Font styles -> local font stacks (no Google Fonts: nothing is loaded from third
# parties, the privacy policy stays short).
FONT_STACKS = {
    "serifenlos": 'system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
    "rund": 'ui-rounded, "SF Pro Rounded", "Nunito", "Varela Round", system-ui, sans-serif',
    "serif": 'Georgia, "Iowan Old Style", "Palatino Linotype", "Times New Roman", serif',
    "schreib": '"Segoe Script", "Brush Script MT", "Snell Roundhand", cursive',
    "technisch": 'ui-monospace, "SF Mono", Menlo, Consolas, monospace',
}

EXTRACT_PROMPT = """Lies diesen Flyer vollständig und gib NUR JSON zurück, ohne Erklärung:
{"name": "Firmen- oder Veranstaltungsname", "slogan": "Untertitel/Slogan oder leer",
 "beschreibung": "1-3 Sätze, worum es geht",
 "abschnitte": [{"titel": "Überschrift", "text": "Text des Abschnitts (Markdown erlaubt)"}],
 "produkte_titel": "passende Überschrift für das Angebot, z. B. Speisekarte, Angebot, Leistungen",
 "kategorien": [{"titel": "Kategorie oder leer", "produkte": [{"name": "Produkt", "beschreibung": "Zutaten/Details oder leer", "preis": "Preis wie gedruckt, z. B. 6,50 € oder leer"}]}],
 "oeffnungszeiten": [{"tage": "Mo-Fr", "zeiten": "9-18 Uhr"}],
 "kontakt": {"inhaber": "", "strasse": "", "plz": "", "ort": "", "telefon": "", "email": "", "web": ""},
 "schriftstil": "serifenlos | rund | serif | schreib | technisch",
 "wirkung": "hell | dunkel"}
Übernimm Texte und Preise wörtlich, erfinde nichts. Was nicht auf dem Flyer steht, bleibt leer.
Alle Produkte, Gerichte, Angebote und Leistungen gehören NUR in "kategorien", nicht zusätzlich in "abschnitte"."""

# Second source next to the image: the vision model (7B) misread opening hours,
# house number, postcode and e-mail of the test flyer (2026-12-05), Tesseract got
# them right. So the model gets both: the image for layout and meaning, the OCR
# text for exact spelling.
OCR_HINT = """

Exakter Text des Flyers aus der Texterkennung (einzelne Zeichen können falsch sein).
Nutze ihn für die genaue Schreibweise von Namen, Adresse, Telefon, E-Mail, Zeiten und Preisen,
das Bild für Aufbau und Zusammenhang:
<<<
{text}
>>>"""


# --- Model access through the gate ---------------------------------------------
class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost", timeout=600)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def chat(model: str, prompt: str, images: list[str] | None = None, as_json: bool = True) -> str:
    msg = {"role": "user", "content": prompt, **({"images": images} if images else {})}
    body = json.dumps({"model": model, "messages": [msg], "stream": False, "think": False,
                       **({"format": "json"} if as_json else {}),
                       "options": {"temperature": 0.1, "num_ctx": 16384}})
    conn = _UnixHTTP(os.environ["MNEMO_OLLAMA_SOCKET"])
    conn.request("POST", "/api/chat", body, {"Content-Type": "application/json", "Connection": "close"})
    resp = conn.getresponse()
    data = resp.read()
    if resp.status != 200:
        raise RuntimeError(f"Ollama {resp.status}: {data[:200]!r}")
    return json.loads(data)["message"]["content"]


# --- Small helpers -------------------------------------------------------------
def _load(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def _clean(s) -> str:
    """One line of flyer text as safe Markdown: no line breaks, no table pipes,
    no "[[" (would become a CMS building block)."""
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "/").replace("[[", "[").strip()


def _fill(template: str, values: dict) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values.get(m.group(1), "")), template)


def _front_value(s) -> str:
    """Front matter values are single lines without a leading '-' or '#'."""
    return _clean(s).lstrip("-# ") or "–"


# --- Flyer image: load, scale, OCR, measure colours --------------------------------
def ocr_text(project: Path) -> str:
    """Text of the flyer via Tesseract (German + English); empty if not installed."""
    f = next(project.glob("flyer-seite1.png"), None) or next(project.glob("flyer.*"))
    try:
        r = subprocess.run(["tesseract", str(f), "-", "-l", "deu+eng"], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return re.sub(r"\n{3,}", "\n\n", r.stdout).strip()[:6000] if r.returncode == 0 else ""


def flyer_image(project: Path):
    """The flyer as a PIL image (first page for PDFs)."""
    from PIL import Image  # python3-pil; imported here so build() works without it
    f = next(project.glob("flyer.*"))
    if f.suffix.lower() == ".pdf":
        png = project / "flyer-seite1.png"
        subprocess.run(["pdftoppm", "-png", "-r", "150", "-singlefile", str(f), str(png.with_suffix(""))], check=True)
        f = png
    img = Image.open(f).convert("RGB")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    return img


def measure_colours(img) -> dict:
    """Dominant colours from the pixels (not guessed by the model)."""
    small = img.copy()
    small.thumbnail((200, 200))
    pal = small.quantize(colors=8, method=2).convert("RGB")   # median cut, 8 colours
    counts = sorted(pal.getcolors(200 * 200), reverse=True)  # [(count, (r,g,b)), ...]

    def sat(c):
        return (max(c) - min(c)) / 255

    hexc = lambda c: "#%02x%02x%02x" % c  # noqa: E731
    total = sum(n for n, _ in counts)
    background = counts[0][1]                                    # largest area
    # Brand colours: saturated AND covering a real share of the flyer -- by
    # saturation alone a small orange footer beat the big yellow header
    # (test flyer 2026-12-05). The background itself is not a brand colour.
    score = {c: sat(c) * (n / total) ** 0.5 for n, c in counts if c != background}
    # The header band carries the brand more than a footer of the same size: on the
    # kebab test flyer the yellow footer beat the red header with the shop name.
    top = pal.crop((0, 0, pal.width, max(1, pal.height // 5)))
    top_colour = max(top.getcolors(200 * 200))[1]
    if top_colour in score:
        score[top_colour] *= 1.5
    vivid = sorted(score, key=score.get, reverse=True) or [background]
    primary = vivid[0]
    # 80: orange vs. yellow is ~87 apart, two shades of the same blue ~50.
    far = lambda x, y: sum(abs(a - b) for a, b in zip(x, y)) > 80  # noqa: E731 -- clearly different colour
    accent = next((c for c in vivid[1:] if far(c, primary) and far(c, background)), background)
    return {"primaer": hexc(primary), "akzent": hexc(accent), "hintergrund": hexc(background),
            "text": "#1b1b1f" if _luminance(hexc(background)) > 0.5 else "#f5f5f7"}


# --- Colour maths (readability) ----------------------------------------------------
def _luminance(colour: str) -> float:
    """Relative luminance (WCAG) of #rrggbb; 0 = black, 1 = white."""
    try:
        ch = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    except (ValueError, TypeError, IndexError):
        return 1.0
    ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def _contrast(a: str, b: str) -> float:
    """WCAG contrast ratio of two colours (1 = none, 21 = black/white)."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _on(colour: str) -> str:
    """Readable text colour on a background. White text on a yellow header
    was unreadable (test flyer 2026-12-05) -- so pick by contrast."""
    return "#1b1b1f" if _contrast(colour, "#1b1b1f") >= _contrast(colour, "#ffffff") else "#ffffff"


def _heading(f: dict) -> str:
    """Brand colour for headings only where it is readable on the background (>= 3:1)."""
    bg = f.get("hintergrund", "#ffffff")
    for c in (f.get("primaer"), f.get("akzent")):
        if c and _contrast(c, bg) >= 3:
            return c
    return f.get("text", "#1b1b1f")


def _hex(c, fallback: str) -> str:
    """Only real #rrggbb values reach the CSS (the style dialog's model could write anything)."""
    return c if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) else fallback


# --- Step 1: read the flyer ------------------------------------------------------------
def extract(project: Path) -> None:
    img = flyer_image(project)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    text = ocr_text(project)
    prompt = EXTRACT_PROMPT + (OCR_HINT.format(text=text) if text else "")
    raw = chat(VISION_MODEL, prompt, [base64.b64encode(buf.getvalue()).decode()])
    flyer = json.loads(raw)
    stil = str(flyer.pop("schriftstil", "serifenlos")).split("|")[0].strip().lower()
    wirkung = str(flyer.pop("wirkung", "hell")).split("|")[0].strip().lower()
    style = {"farben": measure_colours(img), "schrift": stil if stil in FONT_STACKS else "serifenlos",
             "wirkung": "dunkel" if wirkung == "dunkel" else "hell"}
    _save(project / "flyer.json", flyer)
    _save(project / "style.json", style)
    n = sum(len(k.get("produkte") or []) for k in flyer.get("kategorien") or [])
    print(f"ausgelesen: {flyer.get('name')!r}, {n} Produkte, Farben {style['farben']}, Schrift {style['schrift']}")


# --- Step 2: flyer.json -> CMS pages ---------------------------------------------------
def _products_md(kategorien: list) -> str:
    """Products as Markdown tables, one per category: the CMS renders them as a
    menu card (assets/flyer.css), and they stay easy to edit by hand."""
    out = []
    for kat in kategorien or []:
        rows = [p for p in kat.get("produkte") or [] if _clean(p.get("name"))]
        if not rows:
            continue
        if _clean(kat.get("titel")):
            out.append(f"### {_clean(kat.get('titel'))}\n")
        with_price = any(_clean(p.get("preis")) for p in rows)
        out.append("| Produkt | Preis |\n|---|--:|" if with_price else "| Produkt |\n|---|")
        for p in rows:
            name = f"**{_clean(p.get('name'))}**"
            if _clean(p.get("beschreibung")):
                name += f" – {_clean(p.get('beschreibung'))}"
            out.append(f"| {name} | {_clean(p.get('preis'))} |" if with_price else f"| {name} |")
        out.append("")
    return "\n".join(out).strip()


def _sections_md(flyer: dict) -> str:
    """Free text sections of the flyer. Sections that repeat the products are
    dropped: the vision model put "Unser Service" (2026-12-05) and a whole
    "Speisekarte" (kebab test flyer) into both places, despite the prompt rule."""
    kats = flyer.get("kategorien") or []
    products = {_clean(p.get("name")).lower() for k in kats for p in k.get("produkte") or []}
    menu_titles = {_clean(flyer.get("produkte_titel")).lower()} | {_clean(k.get("titel")).lower() for k in kats}
    out = []
    for a in flyer.get("abschnitte") or []:
        titel, text = _clean(a.get("titel")), str(a.get("text") or "").replace("[[", "[").strip()
        lines = [re.sub(r"^\s*[-*•]\s+", "", l).strip().lower() for l in text.splitlines() if l.strip()]
        hits = sum(any(p and p in l for p in products) for l in lines)
        repeats_menu = (titel.lower() in menu_titles - {""}) or (lines and hits * 3 >= len(lines))
        if (titel or text) and not repeats_menu:
            out.append((f"## {titel}\n\n" if titel else "") + text)
    return "\n\n".join(out)


def seiten(project: Path) -> None:
    """Write seiten/*.md from flyer.json -- overwrites earlier edits (the manager
    asks before this runs on an existing project)."""
    flyer = _load(project / "flyer.json", {})
    k = {key: _clean(v) for key, v in (flyer.get("kontakt") or {}).items()}
    name = _clean(flyer.get("name")) or "Unsere Website"
    plzort = " ".join(x for x in (k.get("plz"), k.get("ort")) if x)
    adresse = ", ".join(x for x in (k.get("strasse"), plzort) if x)
    produkte = _products_md(flyer.get("kategorien"))
    count = produkte.count("\n| **")
    titel = _clean(flyer.get("produkte_titel")) or "Angebot"
    zeiten = [z for z in flyer.get("oeffnungszeiten") or [] if _clean(z.get("tage")) or _clean(z.get("zeiten"))]
    kontaktzeilen = "  \n".join(x for x in (
        f"Telefon: {k['telefon']}" if k.get("telefon") else "", f"E-Mail: {k['email']}" if k.get("email") else "",
        f"Web: {k['web']}" if k.get("web") else "")) or "Telefon oder E-Mail hier ergänzen."
    values = {
        "name": _front_value(name), "slogan": _front_value(flyer.get("slogan") or flyer.get("beschreibung")),
        "beschreibung": str(flyer.get("beschreibung") or "").replace("[[", "[").strip(),
        "abschnitte": _sections_md(flyer),
        "produkte_titel": _front_value(titel), "produkte": produkte,
        # Few products: right on the start page; many: own page, linked from the start page.
        "produkte_kurz": (f"## {titel}\n\n{produkte}" if count <= PRODUCTS_ON_START
                          else f"## {titel}\n\nDas ganze Angebot: [{titel}](produkte)") if produkte else "",
        "zeiten": ("## Öffnungszeiten\n\n| Tage | Zeiten |\n|---|---|\n" + "\n".join(
            f"| {_clean(z.get('tage'))} | {_clean(z.get('zeiten'))} |" for z in zeiten)) if zeiten else "",
        "route": (f"[Route in Google Maps planen](https://www.google.com/maps/dir/?api=1&destination="
                  f"{quote_plus(adresse)})") if adresse else "",
        # Imprint lines end with two spaces (Markdown line break); the privacy
        # policy uses the same data in one line -- hence two variants.
        "inhaber": k.get("inhaber") or name, "strasse": k.get("strasse") or "Straße und Hausnummer ergänzen",
        "inhaber_zeile": (k.get("inhaber") or name) + "  ",
        "strasse_zeile": (k.get("strasse") or "Straße und Hausnummer ergänzen") + "  ",
        "plzort": plzort or "PLZ und Ort ergänzen", "kontaktzeilen": kontaktzeilen,
        "email_zusatz": f", {k['email']}" if k.get("email") else "",
    }
    out = project / "seiten"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.md"):
        old.unlink()
    for t in TEMPLATES.glob("*.md"):
        if t.stem == "produkte" and (not produkte or count <= PRODUCTS_ON_START):
            continue
        text = _fill(t.read_text(), values)
        (out / t.name).write_text(re.sub(r"\n{3,}", "\n\n", text).strip() + "\n")
    # Contact data for the CMS building blocks [[visitenkarte]] / [[karte]] / vCard.
    _save(project / "kontakt.json", {"name": name, "firma": name, "titel": _clean(flyer.get("slogan")),
                                      "email": k.get("email", ""), "telefon": k.get("telefon", ""),
                                      "strasse": k.get("strasse", ""), "plz": k.get("plz", ""),
                                      "ort": k.get("ort", ""), "web": k.get("web", "")})
    print(f"Seiten: {', '.join(sorted(p.stem for p in out.glob('*.md')))}")


# --- Step 3: design + preview --------------------------------------------------------------
def design_css(style: dict) -> str:
    f = style.get("farben") or {}
    bg = _hex(f.get("hintergrund"), "#ffffff")
    colours = {"primaer": _hex(f.get("primaer"), "#2b6cb0"), "akzent": _hex(f.get("akzent"), "#ed8936"),
               "hintergrund": bg, "text": _hex(f.get("text"), "#1b1b1f" if _luminance(bg) > 0.5 else "#f5f5f7")}
    # Text colour that is unreadable on the background (style dialog) -> fall back.
    if _contrast(colours["text"], bg) < 4.5:
        colours["text"] = _on(bg)
    lines = [f"  --{k}: {v};" for k, v in colours.items()]
    lines += [f"  --auf-primaer: {_on(colours['primaer'])};", f"  --auf-akzent: {_on(colours['akzent'])};",
              f"  --ueberschrift: {_heading(colours)};",
              f"  --schrift: {FONT_STACKS.get(style.get('schrift'), FONT_STACKS['serifenlos'])};"]
    return ("/* Generated by scripts/webflyer/worker.py from style.json (ADR-0145) -- edit the\n"
            "   colours on the /webflyer page or in the coder chat, not here. */\n"
            ":root {\n" + "\n".join(lines) + "\n}\n")


def logo_svg(name: str, style: dict) -> str:
    """Simple monogram (first letter on the main colour) -- never the Mnemosyneum logo."""
    f = style.get("farben") or {}
    bg = _hex(f.get("primaer"), "#2b6cb0")
    letter = (re.sub(r"[^\wÄÖÜäöü]", "", name)[:1] or "W").upper()
    letter = {"&": "&amp;", "<": "&lt;", ">": "&gt;"}.get(letter, letter)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
            f'<circle cx="20" cy="20" r="19" fill="{_on(bg)}"/><circle cx="20" cy="20" r="17" fill="{bg}"/>'
            f'<text x="20" y="27" text-anchor="middle" font-family="system-ui, sans-serif" font-size="20" '
            f'font-weight="700" fill="{_on(bg)}">{letter}</text></svg>\n')


# MNEMO_VORSCHAU_RENDER: the preview shows the real pages even while the site
# is in test mode (services/website/app/Baustelle.php honours it only on the CLI).
RENDER_PHP = ("define('MNEMO_VORSCHAU_RENDER', true);"
              "$_SERVER['REQUEST_METHOD'] = 'GET'; $_SERVER['HTTP_HOST'] = 'vorschau';"
              "$_SERVER['SCRIPT_NAME'] = getenv('WF_SCRIPT'); $_SERVER['REQUEST_URI'] = getenv('WF_URI');"
              "require 'index.php';")


def render_preview(project: Path, base: str) -> None:
    """Render every page with php-cli into vorschau/<slug>.html.

    No PHP server is needed: the CMS takes the request from $_SERVER. php-cli
    overwrites SCRIPT_NAME with the script path, so a one-line wrapper sets the
    request values first (RENDER_PHP). SCRIPT_NAME sets the base path, so all
    links point into the preview route of the Job API (base, e.g.
    /v1/webflyer/<id>/vorschau)."""
    site, out = project / "site", project / "vorschau"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.html"):
        old.unlink()
    for page in sorted((site / "content" / "pages").glob("*.md")):
        slug = page.stem
        env = {"PATH": "/usr/bin:/bin", "WF_SCRIPT": f"{base}/index.php",
               "WF_URI": f"{base}/{'' if slug == 'start' else slug}"}
        r = subprocess.run(["php", "-d", "display_errors=stderr", "-r", RENDER_PHP], cwd=site, env=env,
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0 or "<html" not in r.stdout:
            raise RuntimeError(f"Vorschau {slug}: {r.stderr[-500:] or 'keine Ausgabe'}")
        (out / f"{slug}.html").write_text(r.stdout)
    print(f"Vorschau: {', '.join(sorted(p.stem for p in out.glob('*.html')))}")


def build(project: Path) -> None:
    style = _load(project / "style.json", {})
    name = _load(project / "kontakt.json", {}).get("name") or "Website"
    assets = project / "site" / "assets"
    (assets / "design.css").write_text(design_css(style))
    (assets / "logo.svg").write_text(logo_svg(name, style))
    render_preview(project, os.environ.get("MNEMO_WEBFLYER_PREVIEW_BASE", "/vorschau"))


# --- Style dialog --------------------------------------------------------------------------
STYLE_PROMPT = """Du hilfst, eine kleine Website anzupassen. Aktueller Stil (JSON) und Seiten (Markdown):
STIL: {style}
SEITEN: {pages}
Wunsch des Nutzers: "{wish}"
Gib NUR JSON zurück: {{"style": <kompletter Stil, nur falls geändert, sonst null>,
 "seiten": {{"<seitenname>": "<kompletter neuer Markdown-Text inkl. Kopfdaten zwischen ---, nur geänderte Seiten>"}},
 "antwort": "1 Satz, was du geändert hast (duzen)"}}
Farben als #rrggbb, schrift aus: {fonts}, wirkung: hell oder dunkel.
Ändere nur, was gewünscht ist. Erfinde keine Fakten (Adresse, Telefon, Preise). Bausteine wie [[karte]] und [[visitenkarte]] bleiben erhalten."""


def style_dialog(project: Path, wish: str) -> None:
    style = _load(project / "style.json", {})
    pages = {p.stem: p.read_text() for p in sorted((project / "seiten").glob("*.md"))}
    out = json.loads(chat(TEXT_MODEL, STYLE_PROMPT.format(style=json.dumps(style, ensure_ascii=False),
                                                          pages=json.dumps(pages, ensure_ascii=False),
                                                          wish=wish.replace('"', "'"), fonts=", ".join(FONT_STACKS))))
    if isinstance(out.get("style"), dict):
        _save(project / "style.json", out["style"])
    for slug, text in (out.get("seiten") or {}).items():
        # Only existing pages, only text that still has front matter -- a model
        # answer must not create files with odd names or break a page.
        if slug in pages and isinstance(text, str) and text.lstrip().startswith("---"):
            (project / "seiten" / f"{slug}.md").write_text(text.strip() + "\n")
    print("ANTWORT: " + str(out.get("antwort") or "Erledigt."))
    print("GEAENDERT: " + ",".join(s for s in (out.get("seiten") or {}) if s in pages))


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("extract", "seiten", "build", "style"):
        print(__doc__)
        return 2
    project = Path(argv[2])
    if argv[1] == "extract":
        extract(project)
        seiten(project)
    elif argv[1] == "seiten":
        seiten(project)
    elif argv[1] == "build":
        build(project)
    else:
        style_dialog(project, " ".join(argv[3:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
