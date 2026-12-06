"""
title: SVG-Grafik
author: Mnemosyneum
description: Logos, Illustrationen und Grafiken als saubere SVG-Vektorgrafik erzeugen (lokal: Bildmodell + Vektorisierer).
version: 1.0.0
"""
# =============================================================================
# Open WebUI tool "SVG-Grafik" (ADR-0152)
# -----------------------------------------------------------------------------
# The chat asks for a logo or illustration "als SVG". The language model writing
# SVG code itself gave poor results (2026-12-06: a hand-written Biergarten badge
# the owner called "schrecklich" next to the generated picture). So this tool
# lets the image bridge draw a flat illustration (Qwen-Image) and trace it into
# ~150 flat vector shapes, then shows the SVG right in the chat with download
# links for the SVG and the original picture.
#
# Installed by: scripts/openwebui_seed_config.py (table "tool", id "svg_grafik",
#               attached to the chat models). Source of truth is this file.
# Talks to:     the image bridge on the host, POST /v1/svg/generations
#               (scripts/rag/image_server.py; ~1-2 minutes per graphic).
# Display:      an inline HTMLResponse -- Open WebUI shows it as an embedded,
#               sandboxed frame under the answer and keeps it in the chat.
# Runs inside the openwebui container: standard library only (+ pydantic and
# fastapi, which Open WebUI ships).
# =============================================================================
import base64
import html
import json
import urllib.error
import urllib.request

from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

# --- Embedded view -----------------------------------------------------------
# Self-contained page (no external files: the frame is sandboxed). The SVG is
# shown as an <img> from a data URL, so scripts inside a traced SVG can't run.
_PAGE = """<!doctype html><meta charset="utf-8">
<style>
  body {{ margin: 0; font: 14px system-ui, sans-serif; color: #222; background: transparent; }}
  img {{ display: block; width: 100%; height: auto; border-radius: 8px; }}
  p {{ margin: 8px 0 0; display: flex; gap: 16px; flex-wrap: wrap; }}
  a {{ color: #b8860b; }}
  @media (prefers-color-scheme: dark) {{ body {{ color: #eee; }} }}
</style>
<img src="data:image/svg+xml;base64,{svg_b64}" alt="{alt}">
<p><a download="{name}.svg" href="data:image/svg+xml;base64,{svg_b64}">SVG herunterladen</a>
<a download="{name}.png" href="data:image/png;base64,{png_b64}">Vorlage (PNG)</a>
<span>{paths} Flächen</span></p>
"""


def _file_name(text: str) -> str:
    """Short ASCII file name from the description ("Logo für Biergarten" -> logo-fur-biergarten)."""
    keep = "".join(c.lower() if c.isascii() and c.isalnum() else "-" for c in text)
    return "-".join(part for part in keep.split("-") if part)[:40] or "grafik"


class Tools:
    class Valves(BaseModel):
        bridge_url: str = Field("http://host.docker.internal:5051", description="Bild-Bridge (Host)")
        timeout: int = Field(420, description="Sekunden je Grafik (Bild + Vektorisieren)")

    def __init__(self):
        self.valves = self.Valves()

    async def svg_erzeugen(self, beschreibung: str, farben: int = 14, __event_emitter__=None):
        """
        Erzeuge ein Logo, eine Illustration oder Grafik als SVG-Vektorgrafik und zeige sie im Chat an.
        Nutze dieses Werkzeug immer, wenn der Nutzer ein Logo oder eine Grafik als SVG/Vektor möchte.
        Schreibe danach KEINEN eigenen SVG-Code -- die Grafik ist schon sichtbar; antworte nur kurz.
        :param beschreibung: Was zu sehen sein soll, möglichst konkret (Motiv, Farben, Stil, ggf. Schriftzug in Anführungszeichen).
        :param farben: Anzahl der Farben (4-32, Standard 14; weniger = einfacher, mehr = detailreicher).
        """
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {
                "description": "Zeichne Grafik und vektorisiere sie (1-2 Minuten) ...", "done": False}})
        payload = json.dumps({"prompt": beschreibung, "size": "1328x1328", "farben": farben}).encode()
        req = urllib.request.Request(self.valves.bridge_url.rstrip("/") + "/v1/svg/generations", data=payload,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.valves.timeout) as r:
                result = json.loads(r.read())
        except urllib.error.HTTPError as exc:
            message = exc.read().decode(errors="replace")[:300]
            return f"Fehler der Bild-Bridge ({exc.code}): {message}"
        except (urllib.error.URLError, TimeoutError) as exc:
            return f"Bild-Bridge nicht erreichbar: {exc}"
        finally:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Grafik fertig", "done": True}})
        svg = result["svg"]
        page = _PAGE.format(svg_b64=base64.b64encode(svg.encode()).decode(), png_b64=result["png_b64"],
                            alt=html.escape(beschreibung), name=_file_name(beschreibung),
                            paths=svg.count("<path"))
        context = ("Die SVG-Grafik ist erzeugt und wird dem Nutzer bereits angezeigt, mit Download-Links. "
                   "Schreibe keinen SVG-Code. Antworte in einem Satz und biete an, Farben, Motiv oder "
                   "Detailgrad (Anzahl Farben) zu ändern.")
        return HTMLResponse(content=page, headers={"Content-Disposition": "inline"}), context
