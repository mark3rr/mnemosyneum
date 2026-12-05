"""
title: Webflyer
author: Mnemosyneum
description: Websites aus Flyern (Webflyer-Agent) im Chat bearbeiten: Seiten lesen und ändern, Farben und Schrift setzen.
version: 1.0.0
"""
# =============================================================================
# Open WebUI tool "Webflyer" (ADR-0145)
# -----------------------------------------------------------------------------
# Lets the Mnemo-Coder chat edit the websites the webflyer agent built from
# customer flyers: list projects, read pages, save a changed page, set colours
# and font, edit contact data. Every change rebuilds the site; the preview is on
# the /webflyer page.
#
# Installed by: scripts/openwebui_seed_config.py (table "tool", id "webflyer",
#               attached to the Mnemo-Coder model). Source of truth is this file.
# Talks to:     the Job API (/v1/webflyer/...) with its own key that may ONLY use
#               the webflyer routes (client "openwebui-webflyer", scope "webflyer").
#               The seed puts the key into the valve; it is never in Git.
# Third-party data: page texts of customer sites end up in this chat's history.
#               Hint in the tool answers: use a temporary chat for customer work.
# Runs inside the openwebui container: standard library only (+ pydantic,
# which Open WebUI ships).
# =============================================================================
import json
import re
import time
import urllib.error
import urllib.request

from pydantic import BaseModel, Field

_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_FONTS = ("serifenlos", "rund", "serif", "schreib", "technisch")
_CONTACT = ("name", "titel", "strasse", "plz", "ort", "telefon", "email", "web")


class Tools:
    class Valves(BaseModel):
        api_url: str = Field("http://host.docker.internal:5070/v1", description="Job API base URL")
        api_key: str = Field("", description="Key of the Job API client openwebui-webflyer (set by the seed)")

    def __init__(self):
        self.valves = self.Valves()

    # --- Job API ----------------------------------------------------------------
    def _api(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            self.valves.api_url.rstrip("/") + "/" + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"X-Mnemo-Api-Key": self.valves.api_key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as exc:
            try:
                msg = json.loads(exc.read()).get("error", {}).get("message", "")
            except ValueError:
                msg = ""
            raise RuntimeError(msg or f"HTTP {exc.code}") from None

    def _save(self, pid: str, body: dict) -> None:
        """Save changes; if the agent is still building the last change (409),
        wait a moment instead of failing -- the model often saves twice in a row."""
        for attempt in range(15):
            try:
                self._api("POST", f"webflyer/{pid}/inhalt", body)
                return
            except RuntimeError as exc:
                if "arbeitet gerade" not in str(exc) or attempt == 14:
                    raise
                time.sleep(2)

    def _project(self, projekt: str) -> dict:
        """Find a project by id or (part of its) name."""
        items = self._api("GET", "webflyer").get("projekte", [])
        p = projekt.strip().lower()
        hits = [x for x in items if x["id"] == p] or [x for x in items if p and p in (x.get("name") or "").lower()]
        if len(hits) != 1:
            names = ", ".join(x.get("name", "?") for x in items) or "keine"
            raise RuntimeError(f"Projekt '{projekt}' nicht eindeutig gefunden. Vorhanden: {names}")
        return self._api("GET", f"webflyer/{hits[0]['id']}")

    # --- Tools for the model ------------------------------------------------------
    def webflyer_projekte(self) -> str:
        """
        Listet alle Webflyer-Projekte (Websites aus Flyern) mit Name und Status.
        """
        try:
            items = self._api("GET", "webflyer").get("projekte", [])
        except Exception as exc:  # noqa: BLE001 -- the model gets the error as text
            return f"Fehler: {exc}"
        if not items:
            return "Es gibt noch keine Webflyer-Projekte. Neue legt man auf der Seite /webflyer an."
        return "\n".join(f"- {x.get('name')} (Status: {x.get('status')})" for x in items)

    def webflyer_seiten_lesen(self, projekt: str) -> str:
        """
        Liest alle Seiten eines Webflyer-Projekts als Markdown (mit Kopfdaten zwischen ---),
        dazu Kontaktdaten und Gestaltung. Vor jeder Änderung zuerst lesen.
        :param projekt: Name (oder Teil davon) des Projekts
        """
        try:
            p = self._project(projekt)
        except Exception as exc:  # noqa: BLE001
            return f"Fehler: {exc}"
        parts = [f"Projekt: {p.get('name')} (Status: {p.get('status')})",
                 "Hinweis: Kundentexte stehen jetzt im Chatverlauf -- für Kundenarbeit besser einen temporären Chat nutzen."]
        for slug, text in (p.get("seiten") or {}).items():
            parts.append(f"=== Seite '{slug}' ===\n{text}")
        parts.append("=== Kontakt ===\n" + json.dumps(p.get("kontakt") or {}, ensure_ascii=False))
        parts.append("=== Gestaltung ===\n" + json.dumps(p.get("stil") or {}, ensure_ascii=False))
        return "\n\n".join(parts)

    def webflyer_seite_speichern(self, projekt: str, seite: str, markdown: str) -> str:
        """
        Speichert eine Seite (vollständiger Markdown-Text inklusive Kopfdaten zwischen ---) und baut
        die Website neu. Neue Seitennamen legen eine neue Seite an. Bausteine wie [[karte]] und
        [[visitenkarte]] bleiben erhalten. Preise, Adresse und Telefon nie erfinden.
        :param projekt: Name (oder Teil davon) des Projekts
        :param seite: Seitenname, z. B. start, produkte, impressum, datenschutz
        :param markdown: der komplette neue Text der Seite
        """
        try:
            p = self._project(projekt)
            self._save(p['id'], {"seiten": {seite.strip().lower(): markdown}})
        except Exception as exc:  # noqa: BLE001
            return f"Fehler: {exc}"
        return f"Seite '{seite}' gespeichert, die Website wird neu gebaut. Vorschau auf der Seite /webflyer."

    def webflyer_gestaltung(self, projekt: str, hauptfarbe: str = "", akzentfarbe: str = "",
                            hintergrund: str = "", textfarbe: str = "", schrift: str = "") -> str:
        """
        Ändert Farben (#rrggbb) und/oder Schriftstil einer Webflyer-Website. Leere Werte bleiben unverändert.
        :param projekt: Name (oder Teil davon) des Projekts
        :param hauptfarbe: Farbe der Kopfleiste, z. B. #c62828
        :param akzentfarbe: Farbe von Knöpfen und Linien
        :param hintergrund: Seitenhintergrund
        :param textfarbe: Farbe des Fließtexts
        :param schrift: serifenlos, rund, serif, schreib oder technisch
        """
        try:
            p = self._project(projekt)
            stil = p.get("stil") or {}
            farben = dict(stil.get("farben") or {})
            for key, value in (("primaer", hauptfarbe), ("akzent", akzentfarbe),
                               ("hintergrund", hintergrund), ("text", textfarbe)):
                if value:
                    if not _COLOUR.match(value.strip()):
                        return f"Fehler: {value} ist keine Farbe im Format #rrggbb"
                    farben[key] = value.strip()
            if schrift and schrift not in _FONTS:
                return f"Fehler: Schriftstil muss einer von {', '.join(_FONTS)} sein"
            stil = {**stil, "farben": farben, **({"schrift": schrift} if schrift else {})}
            self._save(p['id'], {"stil": stil})
        except Exception as exc:  # noqa: BLE001
            return f"Fehler: {exc}"
        return "Gestaltung geändert, die Website wird neu gebaut. Vorschau auf der Seite /webflyer."

    def webflyer_kontakt(self, projekt: str, feld: str, wert: str) -> str:
        """
        Ändert eine Kontaktangabe der Website (für Visitenkarte, Karte und vCard).
        :param projekt: Name (oder Teil davon) des Projekts
        :param feld: name, titel, strasse, plz, ort, telefon, email oder web
        :param wert: neuer Wert
        """
        if feld not in _CONTACT:
            return f"Fehler: Feld muss eines von {', '.join(_CONTACT)} sein"
        try:
            p = self._project(projekt)
            kontakt = {**(p.get("kontakt") or {}), feld: wert}
            kontakt["firma"] = kontakt.get("name", "")
            self._save(p['id'], {"kontakt": kontakt})
        except Exception as exc:  # noqa: BLE001
            return f"Fehler: {exc}"
        return f"Kontakt '{feld}' geändert, die Website wird neu gebaut."
