# =============================================================================
# werkzeuge.py -- the shared tool list for chat, voice/terminal and mnemo (ADR-0213)
# -----------------------------------------------------------------------------
# One catalogue of everything Mnemosyneum can *do* on request, so the same tools
# are reachable from every surface: the chat (Open WebUI, via the MCP server),
# voice and the terminal, and the `mnemo werkzeuge` command. Before this, each
# surface had its own list (the MCP server's read-only tools, the Mac agent's
# jobs, the shared shopping list), and the chat could not trigger an action that
# changes anything.
#
# The rule the owner set (AskUserQuestion, 2026-12): "all tools reachable, the
# changing ones only after a confirmation in the app."
#
#   * READ-ONLY tools (aendert = False) run straight away on their own surface
#     (the chat's MCP tools, the terminal's ask path). This module only lists
#     them -- it is the single catalogue the surfaces advertise.
#   * CHANGING tools (aendert = True) are never run on a request alone. Calling
#     one through ausfuehren() queues a PROPOSAL (vorschlaege.py); the owner
#     approves it in the iPhone app (Face ID / Touch ID), and only then does
#     ausfuehren_bestaetigt() run the real action. This is the ADR-0191 line:
#     chat/terminal may propose, only an administrator applies. The terminal's
#     read-only device key can never confirm, so a lost terminal cannot push a
#     change through -- at worst it leaves a proposal the owner declines.
#
# The shared shopping list keeps its own proven path (erinnerungen.py, ADR-0173,
# already gated and already wired into the app); it is listed here for a complete
# catalogue but routed to that existing flow, not duplicated.
#
# Used by: job_api.py (routes /v1/werkzeuge, /v1/werkzeug/<name>), the MCP server
#          (scripts/mcp/mnemo_mcp.py, which POSTs the changing tools here so the
#          chat gets them gated), vorschlaege.py (runs the action on a "Yes").
# =============================================================================
from __future__ import annotations

import vorschlaege

# The surfaces a tool may be offered on. A tool missing a surface is simply not
# listed there (e.g. a changing tool is still *listed* on the terminal, because
# the terminal is allowed to propose -- it just cannot confirm).
BEREICHE = ("chat", "sprache", "terminal", "mnemo")


class WerkzeugFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# Folders the Mac app agrees to write notes into (its own allow-list, Notiz.swift;
# owner's decisions 2026-12-24 and 2026-12-26). Any other folder would only fail
# after the "Yes". The first one is used when a request names none.
NOTIZ_ORDNER = ("Mnemo", "Rezepte")


# --- the changing tools' real actions (run only after the owner's "Yes") -----
# Each returns a short human line describing what happened; it is stored on the
# proposal and shown in the app. They import their backend lazily so this module
# stays importable in contexts that don't have every backend (e.g. a bare CLI).

def _run_notiz(p: dict) -> str:
    """Queue an Apple-Notes note for the Mac agent (ADR-0206). Apple Notes has no
    server API, so the Mac app writes it; the job waits until the Mac is awake."""
    import mac_agent
    ordner = str(p.get("ordner") or "")
    titel = str(p.get("titel") or "").strip()[:200]
    text = str(p.get("text") or "").strip()[:4000]
    if not titel and not text:
        raise WerkzeugFehler("Notiz ohne Inhalt")
    mac_agent.auftrag("notiz", {"ordner": ordner, "titel": titel, "text": text}, von="werkzeug")
    return f"Notiz „{titel or text[:40]}“ für den Ordner „{ordner}“ eingereiht."


def _run_imessage(p: dict) -> str:
    """Queue an iMessage for the Mac agent (ADR-0197). Only the Mac can send it."""
    import mac_agent
    ziel = str(p.get("ziel") or "").strip()[:120]
    text = str(p.get("text") or "").strip()[:2000]
    if not ziel or not text:
        raise WerkzeugFehler("Empfänger oder Text fehlt")
    mac_agent.auftrag("imessage", {"ziel": ziel, "text": text}, von="werkzeug")
    return f"iMessage an {ziel} eingereiht."


# --- the catalogue -----------------------------------------------------------
# kategorie groups the tools in the list for the app/CLI. "kanal" marks a tool
# that is gated by another, already-wired path (the shopping list) rather than by
# the generic proposal queue -- it is listed, but ausfuehren() points at it.
REGISTRY: list[dict] = [
    # --- knowledge & web (read-only) -----------------------------------------
    {"name": "wissen_fragen", "aendert": False, "kategorie": "wissen",
     "titel": "Wissensbasis fragen", "titel_en": "Ask the knowledge base",
     "beschreibung": "Stellt eine Frage an die Wissensbasis und antwortet mit Quellen.",
     "beschreibung_en": "Ask the knowledge base and get an answer with sources.",
     "bereiche": ("chat", "sprache", "terminal", "mnemo")},
    {"name": "wissen_suchen", "aendert": False, "kategorie": "wissen",
     "titel": "Wissen durchsuchen", "titel_en": "Search knowledge",
     "beschreibung": "Listet passende Quellen, ohne eine Antwort zu formulieren.",
     "beschreibung_en": "List matching sources without composing an answer.",
     "bereiche": ("chat", "terminal", "mnemo")},
    {"name": "web_suchen", "aendert": False, "kategorie": "web",
     "titel": "Im Web suchen", "titel_en": "Search the web",
     "beschreibung": "Sucht live über die eigene Suchmaschine (SearXNG).",
     "beschreibung_en": "Live search via the own engine (SearXNG).",
     "bereiche": ("chat", "sprache", "terminal", "mnemo")},
    {"name": "web_seite_lesen", "aendert": False, "kategorie": "web",
     "titel": "Webseite lesen", "titel_en": "Read a web page",
     "beschreibung": "Holt den lesbaren Text einer öffentlichen Seite (SSRF-geschützt).",
     "beschreibung_en": "Fetch the readable text of a public page (SSRF-guarded).",
     "bereiche": ("chat", "mnemo")},
    # --- own data (read-only) ------------------------------------------------
    {"name": "rezept_suchen", "aendert": False, "kategorie": "eigene-daten",
     "titel": "Rezepte durchsuchen", "titel_en": "Search recipes",
     "beschreibung": "Durchsucht die eigenen Rezepte (Apple Notes + gespeicherte Links).",
     "beschreibung_en": "Search your own recipes (Apple Notes + saved links).",
     "bereiche": ("chat", "sprache", "terminal", "mnemo")},
    {"name": "einkauf_liste", "aendert": False, "kategorie": "eigene-daten",
     "titel": "Einkaufsliste lesen", "titel_en": "Read the shopping list",
     "beschreibung": "Zeigt die offenen Einträge der Einkaufsliste.",
     "beschreibung_en": "Show the open items of the shopping list.",
     "bereiche": ("chat", "sprache", "terminal", "mnemo")},
    # --- system (read-only) --------------------------------------------------
    {"name": "system_status", "aendert": False, "kategorie": "system",
     "titel": "Systemzustand", "titel_en": "System state",
     "beschreibung": "CPU, RAM, GPUs und Container des Servers.",
     "beschreibung_en": "The server's CPU, RAM, GPUs and containers.",
     "bereiche": ("chat", "terminal", "mnemo")},

    # --- changing tools: proposal -> confirm in the app ----------------------
    {"name": "einkauf_hinzufuegen", "aendert": True, "kategorie": "eigene-daten",
     "titel": "Zur Einkaufsliste", "titel_en": "Add to the shopping list",
     "beschreibung": "Schlägt einen Eintrag für die Einkaufsliste vor (Bestätigung in der App).",
     "beschreibung_en": "Propose a shopping-list item (confirmed in the app).",
     "bereiche": ("chat", "sprache", "terminal", "mnemo"),
     # Routed to the existing, already-wired shopping flow (erinnerungen, ADR-0173)
     # instead of the generic queue, so the app's current confirmation keeps working.
     "kanal": "erinnerungen"},
    {"name": "notiz_anlegen", "aendert": True, "kategorie": "eigene-daten",
     "titel": "Notiz anlegen", "titel_en": "Create a note",
     "beschreibung": "Legt eine Notiz in Apple Notes an (Bestätigung in der App).",
     "beschreibung_en": "Create a note in Apple Notes (confirmed in the app).",
     "bereiche": ("chat", "sprache", "terminal", "mnemo"),
     "parameter": ["ordner", "titel", "text"], "_run": _run_notiz,
     "_grenzen": {"ordner": 80, "titel": 200, "text": 4000}},
    {"name": "nachricht_senden", "aendert": True, "kategorie": "nachrichten",
     "titel": "iMessage senden", "titel_en": "Send an iMessage",
     "beschreibung": "Sendet eine iMessage über den Mac (Bestätigung in der App).",
     "beschreibung_en": "Send an iMessage via the Mac (confirmed in the app).",
     "bereiche": ("chat", "sprache", "terminal", "mnemo"),
     "parameter": ["ziel", "text"], "_run": _run_imessage,
     "_grenzen": {"ziel": 120, "text": 2000}},
]

_BY_NAME = {w["name"]: w for w in REGISTRY}


# --- catalogue access --------------------------------------------------------
def liste(bereich: str | None = None, sprache: str = "de") -> list[dict]:
    """The public catalogue (no handlers), optionally for one surface. Each entry
    carries the label and description in the asked language, whether it changes
    something, and whether it is confirmed in the app."""
    en = sprache == "en"
    aus = []
    for w in REGISTRY:
        if bereich and bereich not in w["bereiche"]:
            continue
        aus.append({
            "name": w["name"],
            "titel": w["titel_en"] if en else w["titel"],
            "beschreibung": w["beschreibung_en"] if en else w["beschreibung"],
            "aendert": w["aendert"],
            "kategorie": w["kategorie"],
            "bestaetigung": "app" if w["aendert"] else None,
            "parameter": w.get("parameter", []),
        })
    return aus


def _vorschlag_titel(w: dict, parameter: dict) -> str:
    """One human line for the proposal card in the app."""
    name = w["name"]
    if name == "notiz_anlegen":
        return f"Notiz anlegen: {str(parameter.get('titel') or parameter.get('text') or '')[:60]}"
    if name == "nachricht_senden":
        return f"iMessage an {str(parameter.get('ziel') or '?')[:40]}: {str(parameter.get('text') or '')[:40]}"
    if name == "einkauf_hinzufuegen":
        return f"Einkaufsliste: {str(parameter.get('titel') or '')[:60]}"
    return w["titel"]


# --- the gate ----------------------------------------------------------------
def ausfuehren(name: str, parameter: dict | None, bereich: str, von: str = "") -> dict:
    """Entry point for the surfaces to invoke a CHANGING tool. It never applies
    the change: it validates the tool and the surface and queues a proposal that
    the owner confirms in the app. Read-only tools are not run here -- they
    execute directly on their surface (the chat's MCP tools, the terminal's ask
    path), so calling them through this gate is a usage error.
    """
    w = _BY_NAME.get(name)
    parameter = parameter if isinstance(parameter, dict) else {}
    if w is None:
        raise WerkzeugFehler(f"Unbekanntes Werkzeug: {name}", 404)
    if bereich not in w["bereiche"]:
        raise WerkzeugFehler(f"Werkzeug „{name}“ ist über {bereich} nicht verfügbar", 403)
    if not w["aendert"]:
        # A read-only tool reaches its result on its own surface; funnelling it
        # through the confirm gate would be wrong (and pointless).
        raise WerkzeugFehler(f"Werkzeug „{name}“ ist nur lesend und läuft direkt, nicht über Bestätigung", 400)

    # The owner confirms exactly what is carried out. The actions cut their texts
    # at these lengths, so anything longer is refused here instead of being
    # shortened silently after the "Yes".
    for feld, grenze in w.get("_grenzen", {}).items():
        if len(str(parameter.get(feld) or "")) > grenze:
            raise WerkzeugFehler(f"{feld} ist zu lang (höchstens {grenze} Zeichen)", 400)

    if name == "notiz_anlegen":
        # Filled in before queueing, so the owner sees the folder in the app.
        parameter = {**parameter, "ordner": parameter.get("ordner") or NOTIZ_ORDNER[0]}
        if parameter["ordner"] not in NOTIZ_ORDNER:
            raise WerkzeugFehler("Notizen sind nur in diesen Ordnern erlaubt: " + ", ".join(NOTIZ_ORDNER), 400)

    titel = _vorschlag_titel(w, parameter)

    # The shopping list is already gated by its own app flow -- reuse it so the
    # owner's existing confirmation keeps working instead of a second queue.
    if w.get("kanal") == "erinnerungen":
        import erinnerungen
        v = erinnerungen.vorschlagen("Einkaufen", str(parameter.get("titel") or "")[:200], "hinzufuegen")
        return {"status": "vorschlag", "kanal": "erinnerungen",
                "id": v.get("id"), "titel": titel,
                "hinweis": "Als Vorschlag in deiner Einkaufsliste – bestätige ihn in der App."}

    # Everything else goes to the generic proposal queue.
    v = vorschlaege.vorschlagen(name, titel, parameter, von=von or bereich)
    return {"status": "vorschlag", "kanal": "vorschlaege",
            "id": v["id"], "titel": titel,
            "hinweis": "Als Vorschlag in deine App gelegt – bestätige ihn dort."}


def ausfuehren_bestaetigt(name: str, parameter: dict | None) -> str:
    """Run a changing tool's real action AFTER the owner confirmed it in the app.
    Called by vorschlaege.ergebnis() on a "Yes". Never call this on a request."""
    w = _BY_NAME.get(name)
    if w is None or "_run" not in w:
        raise WerkzeugFehler(f"Werkzeug „{name}“ kann nicht ausgeführt werden", 400)
    return w["_run"](parameter if isinstance(parameter, dict) else {})
