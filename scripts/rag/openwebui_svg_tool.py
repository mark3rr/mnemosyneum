"""
title: SVG-Grafik
author: Mnemosyneum
description: Neue Logos und Grafiken als saubere SVG-Vektorgrafik erzeugen (lokal: Bildmodell + Vektorisierer), Feinschliff in der Kachel „Logo & SVG“. Nicht für Fotos.
version: 2.0.0
"""
# =============================================================================
# Open WebUI tool "SVG-Grafik" (ADR-0152, ADR-0153)
# -----------------------------------------------------------------------------
# 2026-12-06: with an uploaded photo and "mach daraus ein 90er-Jahre-Bild" the
# model picked THIS tool (it was the only picture tool it knew) and drew an
# unrelated logo. The docstring now rules out photos and points to the built-in
# edit_image (ADR-0167).
#
# The chat asks for a logo or illustration "als SVG". The language model writing
# SVG code itself gave poor results (2026-12-06: a hand-written Biergarten badge
# the owner called "schrecklich" next to the generated picture). So this tool
# creates a project on the logo page (tile "Logo & SVG", scripts/jobs/logo_manager.py):
# the image model draws a flat picture, the vectorizer traces it into clean
# shapes. The chat shows the SVG with download links and a link to the page,
# where colours and detail can be adjusted with sliders.
#
# Installed by: scripts/openwebui_seed_config.py (table "tool", id "svg_grafik",
#               attached to the chat models). Source of truth is this file.
# Talks to:     the Job API (/v1/logo/...) with its own key that may ONLY use
#               the logo routes (client "openwebui-logo", scope "logo"). The seed
#               puts the key into the valve; it is never in Git.
# Display:      an inline HTMLResponse -- Open WebUI shows it as an embedded,
#               sandboxed frame under the answer and keeps it in the chat.
# Runs inside the openwebui container: standard library only (+ pydantic and
# fastapi, which Open WebUI ships).
# =============================================================================
import asyncio
import base64
import html
import json
import time
import urllib.error
import urllib.request

from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

# --- Embedded view -----------------------------------------------------------
# Self-contained page (no external files: the frame is sandboxed). The SVG is
# shown as an <img> from a data URL, so scripts inside a traced SVG can't run.
# Only the SVG is embedded (the PNG would add ~2 MB to every chat message);
# the picture is on the logo page.
_PAGE = """<!doctype html><meta charset="utf-8">
<style>
  body {{ margin: 0; font: 14px system-ui, sans-serif; color: #222; background: transparent; }}
  img {{ display: block; width: 100%; max-width: 640px; height: auto; border-radius: 8px; background: #fff; }}
  p {{ margin: 8px 0 0; display: flex; gap: 16px; flex-wrap: wrap; }}
  a {{ color: #b8860b; }}
  @media (prefers-color-scheme: dark) {{ body {{ color: #eee; }} a {{ color: #f7b733; }} }}
</style>
<img src="data:image/svg+xml;base64,{svg_b64}" alt="{alt}">
<p><a download="{name}.svg" href="data:image/svg+xml;base64,{svg_b64}">SVG herunterladen</a>
<a href="{page}" target="_blank" rel="noopener">In der Kachel feinjustieren (Farben, Detail, PNG)</a>
<span>{paths} Flächen</span></p>
"""
POLL_SECONDS = 4


def _file_name(text: str) -> str:
    """Short ASCII file name from the description ("Logo für Biergarten" -> logo-fur-biergarten)."""
    keep = "".join(c.lower() if c.isascii() and c.isalnum() else "-" for c in text)
    return "-".join(part for part in keep.split("-") if part)[:40] or "grafik"


class Tools:
    class Valves(BaseModel):
        api_url: str = Field("http://host.docker.internal:5070/v1", description="Job API base URL")
        api_key: str = Field("", description="Job API key (scope logo; set by the seed)")
        seite_url: str = Field("https://mnemosyneum.fritz.box:9443/logo", description="Logo page in the browser")
        timeout: int = Field(480, description="Sekunden je Grafik (Bild + Vektorisieren)")

    def __init__(self):
        self.valves = self.Valves()

    def _call(self, method: str, path: str, body: dict | None = None, raw: bool = False):
        req = urllib.request.Request(self.valves.api_url.rstrip("/") + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Mnemo-Api-Key": self.valves.api_key})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read()
        return data if raw else json.loads(data)

    async def svg_erzeugen(self, beschreibung: str, art: str = "logo", farben: int = 14, detail: int = 3,
                           __event_emitter__=None):
        """
        Erzeuge ein NEUES Logo oder eine Grafik als SVG-Vektorgrafik und zeige sie im Chat an.
        Nur verwenden, wenn der Nutzer ausdrücklich ein Logo, eine SVG- oder Vektorgrafik möchte.
        NICHT verwenden für Fotos oder normale Bilder und NIE, um ein hochgeladenes Foto zu verändern
        (Stil, Filter, "im Stil der 90er" usw.) -- dafür gibt es das Werkzeug edit_image.
        Schreibe danach KEINEN eigenen SVG-Code -- die Grafik ist schon sichtbar; antworte nur kurz.
        :param beschreibung: Was zu sehen sein soll, möglichst konkret (Motiv, Farben, Stil, ggf. Schriftzug in Anführungszeichen).
        :param art: "logo" (Emblem auf weißem Grund) oder "illustration" (Szene).
        :param farben: Anzahl der Farben (2-24, Standard 14; weniger = schlichter, mehr = näher am Bild).
        :param detail: Detailgrad 1-5 (1 = wenige glatte Formen, 5 = jedes kleine Detail; Standard 3).
        """
        async def melden(text: str, fertig: bool = False):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": text, "done": fertig}})

        try:
            await melden("Zeichne die Grafik (etwa 1 Minute) …")
            projekt = await asyncio.to_thread(self._call, "POST", "/logo",
                                              {"beschreibung": beschreibung, "art": art})
            pid, ende = projekt["id"], time.time() + self.valves.timeout
            while projekt["status"] not in ("fertig", "done", "fehler", "error"):
                if time.time() > ende:
                    return "Zeitüberschreitung beim Zeichnen -- die Grafik erscheint später in der Kachel „Logo & SVG“."
                await asyncio.sleep(POLL_SECONDS)
                projekt = await asyncio.to_thread(self._call, "GET", f"/logo/{pid}")
            if projekt.get("fehler"):
                return "Fehler beim Zeichnen: " + projekt["fehler"]
            await melden("Vektorisiere …")
            farben, detail = max(2, min(int(farben), 24)), max(1, min(int(detail), 5))
            svg = (await asyncio.to_thread(self._call, "GET", f"/logo/{pid}/svg?farben={farben}&detail={detail}",
                                           None, True)).decode()
        except urllib.error.HTTPError as exc:
            return f"Fehler der Job-API ({exc.code}): {exc.read().decode(errors='replace')[:300]}"
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as exc:
            return f"Job-API nicht erreichbar: {exc}"
        finally:
            await melden("Grafik fertig", True)
        page = _PAGE.format(svg_b64=base64.b64encode(svg.encode()).decode(), alt=html.escape(beschreibung),
                            name=_file_name(beschreibung), page=html.escape(f"{self.valves.seite_url}#{pid}"),
                            paths=svg.count("<path"))
        context = ("Die SVG-Grafik ist erzeugt und wird dem Nutzer bereits angezeigt, mit Download-Link und "
                   "einem Link zur Kachel „Logo & SVG“, wo er Farben und Detail mit Reglern einstellen kann. "
                   "Schreibe keinen SVG-Code. Antworte in einem Satz und biete an, Motiv oder Farben zu ändern.")
        return HTMLResponse(content=page, headers={"Content-Disposition": "inline"}), context
