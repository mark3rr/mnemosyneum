#!/usr/bin/env python3
"""Webflyer worker: flyer -> content + style -> small static website (ADR-0142).

Runs INSIDE the sandbox started by scripts/jobs/webflyer_manager.py: as user
mnemo-webflyer, without network, only the project folder writable. The model
(Ollama) is reached through the chat-only Unix-socket gate
(scripts/agents/lokal_proxy.py) given in MNEMO_OLLAMA_SOCKET. Customer data
never leaves the project folder (AGENTS.md, third-party data).

Usage (by the manager, not by hand):
  worker.py extract <project_dir>          flyer -> content.json + style.json
  worker.py build   <project_dir>          content + style -> site/
  worker.py style   <project_dir> <wish>   dialog: change style/texts, then build

Project folder layout:
  flyer.<ext>     the uploaded flyer (image or PDF)
  content.json    texts and contact data (editable on the /webflyer page)
  style.json      colours, font style, light/dark
  site/           the generated website (index, impressum, datenschutz, css)
"""
from __future__ import annotations

import base64
import html
import http.client
import io
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

# --- Configuration -----------------------------------------------------------
VISION_MODEL = os.environ.get("MNEMO_WEBFLYER_VISION", "qwen2.5vl:7b")
TEXT_MODEL = os.environ.get("MNEMO_WEBFLYER_TEXT", "qwen3:30b-a3b-instruct-2507-q4_K_M")
TEMPLATES = Path(__file__).resolve().parent / "vorlage"
MAX_IMAGE_SIDE = 1600      # vision model input; larger flyers are scaled down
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
 "leistungen": ["Angebot 1", "Angebot 2"],
 "oeffnungszeiten": [{"tage": "Mo-Fr", "zeiten": "9-18 Uhr"}],
 "kontakt": {"inhaber": "", "strasse": "", "plz": "", "ort": "", "telefon": "", "email": "", "web": ""},
 "schriftstil": "serifenlos | rund | serif | schreib | technisch",
 "wirkung": "hell | dunkel"}
Übernimm Texte wörtlich, erfinde nichts. Was nicht auf dem Flyer steht, bleibt leer.
Aufzählungen von Angeboten/Leistungen gehören NUR in "leistungen", nicht zusätzlich in "abschnitte"."""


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


# --- Flyer image: load, scale, measure colours ----------------------------------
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

    def lum(c):
        r, g, b = (x / 255 for x in c)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def sat(c):
        return (max(c) - min(c)) / 255

    hexc = lambda c: "#%02x%02x%02x" % c  # noqa: E731
    total = sum(n for n, _ in counts)
    background = counts[0][1]                                    # largest area
    # Brand colours: saturated AND covering a real share of the flyer -- by
    # saturation alone a small orange footer beat the big yellow header
    # (test flyer 2026-12-05). The background itself is not a brand colour.
    score = {c: sat(c) * (n / total) ** 0.5 for n, c in counts if c != background}
    vivid = sorted(score, key=score.get, reverse=True) or [background]
    primary = vivid[0]
    # 80: orange vs. yellow is ~87 apart, two shades of the same blue ~50.
    far = lambda x, y: sum(abs(a - b) for a, b in zip(x, y)) > 80  # noqa: E731 -- clearly different colour
    accent = next((c for c in vivid[1:] if far(c, primary) and far(c, background)), background)
    return {"primaer": hexc(primary), "akzent": hexc(accent), "hintergrund": hexc(background),
            "text": "#1b1b1f" if lum(background) > 0.5 else "#f5f5f7"}


# --- Steps ---------------------------------------------------------------------
def extract(project: Path) -> None:
    img = flyer_image(project)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    raw = chat(VISION_MODEL, EXTRACT_PROMPT, [base64.b64encode(buf.getvalue()).decode()])
    content = json.loads(raw)
    stil = str(content.pop("schriftstil", "serifenlos")).split("|")[0].strip().lower()
    wirkung = str(content.pop("wirkung", "hell")).split("|")[0].strip().lower()
    style = {"farben": measure_colours(img), "schrift": stil if stil in FONT_STACKS else "serifenlos",
             "wirkung": "dunkel" if wirkung == "dunkel" else "hell"}
    (project / "content.json").write_text(json.dumps(content, indent=2, ensure_ascii=False))
    (project / "style.json").write_text(json.dumps(style, indent=2, ensure_ascii=False))
    print(f"ausgelesen: {content.get('name')!r}, Farben {style['farben']}, Schrift {style['schrift']}")


BULLET = re.compile(r"^\s*[-*•]\s+")   # list item marker in the flyer texts


def _md(text: str) -> str:
    """Tiny Markdown -> HTML: paragraphs, lists, **bold**, *italic*, line breaks."""
    out, items = [], []
    for block in re.split(r"\n\s*\n", (text or "").strip()):
        lines = block.splitlines()
        if lines and all(BULLET.match(l) for l in lines):
            items = "".join("<li>" + _inline(BULLET.sub("", l)) + "</li>" for l in lines)
            out.append(f"<ul>{items}</ul>")
        elif block.strip():
            out.append("<p>" + "<br>".join(_inline(l) for l in lines) + "</p>")
    return "\n".join(out)


def _inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)


def _on(colour: str) -> str:
    """Readable text colour on a background: dark on light, white on dark."""
    try:
        r, g, b = (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    except (ValueError, TypeError):
        return "#ffffff"
    return "#1b1b1f" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.6 else "#ffffff"


def _contrast(a: str, b: str) -> float:
    """WCAG contrast ratio of two #rrggbb colours (1 = none, 21 = black/white)."""
    def lum(c):
        ch = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    try:
        la, lb = sorted((lum(a), lum(b)), reverse=True)
    except (ValueError, TypeError, IndexError):
        return 21.0
    return (la + 0.05) / (lb + 0.05)


def _heading(f: dict) -> str:
    """Brand colour for headings only where it is readable on the background (>= 3:1)."""
    bg = f.get("hintergrund", "#ffffff")
    for c in (f.get("primaer"), f.get("akzent")):
        if c and _contrast(c, bg) >= 3:
            return c
    return f.get("text", "#1b1b1f")


def _fill(template: str, values: dict) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values.get(m.group(1), "")), template)


def build(project: Path) -> None:
    content = json.loads((project / "content.json").read_text())
    style = json.loads((project / "style.json").read_text())
    k = content.get("kontakt") or {}
    e = lambda s: html.escape(str(s or ""))  # noqa: E731
    adresse = ", ".join(x for x in (k.get("strasse"), " ".join(x for x in (k.get("plz"), k.get("ort")) if x)) if x)
    # A section that only repeats the offer list is dropped (the vision model
    # put "Unser Service" both into a section and into the offers, test 2026-12-05).
    angebot = {x.strip().lower() for x in content.get("leistungen") or [] if x}

    def _doppelt(a: dict) -> bool:
        punkte = {BULLET.sub("", l).strip().lower() for l in (a.get("text") or "").splitlines() if l.strip()}
        return bool(punkte) and punkte <= angebot

    abschnitte = "\n".join(f'<section class="abschnitt"><h2>{e(a.get("titel"))}</h2>{_md(a.get("text"))}</section>'
                           for a in content.get("abschnitte") or [] if (a.get("titel") or a.get("text")) and not _doppelt(a))
    leistungen = "".join(f"<li>{e(x)}</li>" for x in content.get("leistungen") or [] if x)
    zeiten = "".join(f"<tr><th>{e(z.get('tage'))}</th><td>{e(z.get('zeiten'))}</td></tr>"
                     for z in content.get("oeffnungszeiten") or [] if z.get("tage") or z.get("zeiten"))
    kontakt = "".join(x for x in (
        f'<li><a href="tel:{re.sub(r"[^0-9+]", "", k.get("telefon") or "")}">{e(k.get("telefon"))}</a></li>' if k.get("telefon") else "",
        f'<li><a href="mailto:{e(k.get("email"))}">{e(k.get("email"))}</a></li>' if k.get("email") else "",
        f"<li>{e(adresse)}</li>" if adresse else ""))
    f = style.get("farben") or {}
    values = {
        "name": e(content.get("name")), "slogan": e(content.get("slogan")),
        "beschreibung": _md(content.get("beschreibung")), "abschnitte": abschnitte,
        "leistungen": f'<section class="abschnitt"><h2>Angebot</h2><ul class="leistungen">{leistungen}</ul></section>' if leistungen else "",
        "zeiten": f'<section class="abschnitt"><h2>Öffnungszeiten</h2><table class="zeiten">{zeiten}</table></section>' if zeiten else "",
        "kontakt": f'<ul class="kontakt">{kontakt}</ul>' if kontakt else "",
        "adresse": e(adresse), "karte_url": e("https://www.google.com/maps?output=embed&q=" + adresse.replace(" ", "+")),
        "route_url": e("https://www.google.com/maps/dir/?api=1&destination=" + adresse.replace(" ", "+")),
        "karte_anzeigen": "" if adresse else "hidden",
        "inhaber": e(k.get("inhaber") or content.get("name")), "strasse": e(k.get("strasse")),
        "plzort": e(" ".join(x for x in (k.get("plz"), k.get("ort")) if x)),
        "telefon": e(k.get("telefon")), "email": e(k.get("email")),
        "primaer": f.get("primaer", "#2b6cb0"), "akzent": f.get("akzent", "#ed8936"),
        "hintergrund": f.get("hintergrund", "#ffffff"), "text": f.get("text", "#1b1b1f"),
        "schrift": FONT_STACKS.get(style.get("schrift"), FONT_STACKS["serifenlos"]),
        # White text on a yellow header was unreadable (test flyer 2026-12-05).
        "auf_primaer": _on(f.get("primaer", "#2b6cb0")), "auf_akzent": _on(f.get("akzent", "#ed8936")),
        "ueberschrift": _heading(f),
    }
    site = project / "site"
    site.mkdir(exist_ok=True)
    for t in TEMPLATES.iterdir():
        (site / t.name).write_text(_fill(t.read_text(), values))
    print(f"gebaut: {', '.join(sorted(p.name for p in site.iterdir()))}")


STYLE_PROMPT = """Du hilfst, eine kleine Website (Webflyer) anzupassen. Aktueller Stil und Inhalt:
STIL: {style}
INHALT: {content}
Wunsch des Nutzers: "{wish}"
Gib NUR JSON zurück: {{"style": <kompletter neuer Stil>, "content": <kompletter neuer Inhalt>, "antwort": "1 Satz, was du geändert hast (duzen)"}}.
Farben als #rrggbb, schrift aus: {fonts}, wirkung: hell oder dunkel. Ändere nur, was gewünscht ist; erfinde keine Fakten (Adresse, Telefon, Preise)."""


def style_dialog(project: Path, wish: str) -> None:
    style = json.loads((project / "style.json").read_text())
    content = json.loads((project / "content.json").read_text())
    out = json.loads(chat(TEXT_MODEL, STYLE_PROMPT.format(style=json.dumps(style, ensure_ascii=False),
                                                          content=json.dumps(content, ensure_ascii=False),
                                                          wish=wish.replace('"', "'"), fonts=", ".join(FONT_STACKS))))
    if isinstance(out.get("style"), dict):
        (project / "style.json").write_text(json.dumps(out["style"], indent=2, ensure_ascii=False))
    if isinstance(out.get("content"), dict):
        (project / "content.json").write_text(json.dumps(out["content"], indent=2, ensure_ascii=False))
    build(project)
    print("ANTWORT: " + str(out.get("antwort") or "Erledigt."))


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("extract", "build", "style"):
        print(__doc__)
        return 2
    project = Path(argv[2])
    if argv[1] == "extract":
        extract(project)
        build(project)
    elif argv[1] == "build":
        build(project)
    else:
        style_dialog(project, " ".join(argv[3:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
