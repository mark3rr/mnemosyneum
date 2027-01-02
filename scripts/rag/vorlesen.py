"""Speak a given text, or read a recipe, the shopping list or an article aloud (ADR-0215).

"Sprich: Das Essen ist fertig" and "Lies mir den Artikel über die Nachtschicht vor" are no
questions: the knowledge answer would rephrase or summarise. Here the text comes back as it
is, and the asking device speaks it in the chosen voice.

Used by: api_server.py (/ask and /ask/stream) and scripts/jobs/job_api.py (the terminal,
before its own recipe and house rules).
What counts as such a request is decided by vorlesebitte() in the Home Assistant component's
weiche.py. That file is loaded from there, because the component runs in Home Assistant's
container and cannot import from scripts/.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_KOMPONENTE = REPO / "services/smarthome/homeassistant/config/custom_components/mnemosyneum_conversation"

# An article is read up to here: about three minutes of speech, a minute of preparation
# (the terminal waits 150 s) and still small enough for the relay on the road.
MAX_ZEICHEN = 2000
# Recipes are read completely; this is only what the terminal can take in.
MAX_REZEPT = 4000
# Below this the best match is probably about something else: say so instead of reading it.
MIN_TREFFER = 0.65
_FUELL = {"artikel", "text", "seite", "beitrag", "dokument", "wiki", "anleitung", "bitte", "über", "ueber", "von", "vom", "zum",
          "zur", "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "mein", "meine", "meinen", "aus", "mit", "und"}


def _baustein(name: str):
    """A module of the Home Assistant component that is pure text matching."""
    spec = importlib.util.spec_from_file_location(f"mnemo_{name}", _KOMPONENTE / f"{name}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _weiche():
    return _baustein("weiche")


try:
    vorlesebitte = _weiche().vorlesebitte
    musikbitte = _baustein("musikbitte").musikbitte
    schnittbitte = _baustein("musikbitte").schnittbitte
    lichtbitte = _baustein("lichtbitte").lichtbitte        # "Badlicht lila" names no room and no device word
except (OSError, AttributeError):          # installation without the Home Assistant component
    def vorlesebitte(text):
        return None

    def musikbitte(text, orte=()):
        return None

    def schnittbitte(text):
        return False

    def lichtbitte(text, raeume):
        return None


def ist_fuers_haus(text: str, bereiche: list[str]) -> bool:
    """Does the house (or its weather) answer this? The same decision as in Home Assistant's
    agent; without that component everything goes there, as before. A bare "Weiter" stays
    here: at the terminal it means the conversation, not the music (ADR-0223)."""
    musik = musikbitte(text, bereiche)
    if (musik and musik["ausdruecklich"]) or schnittbitte(text) or lichtbitte(text, bereiche):
        return True
    try:
        weiche = _weiche()
        return weiche.ist_wetterfrage(text) or weiche.ist_hausfrage(text, [b.lower() for b in bereiche])
    except (OSError, AttributeError):
        return True


def sprechtext(markdown: str) -> str:
    """Article text without anything that only makes sense on a screen."""
    t = re.sub(r"<!--.*?-->|^```.*?^```", "", markdown, flags=re.S | re.M)
    t = re.sub(r"^[ \t]*(?:\|.*|🇬🇧.*|---+)$", "", t, flags=re.M)        # tables, language switch, rules
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"^#+[ \t]*(.+?)[ \t]*$", r"\1.", t, flags=re.M)              # a heading ends like a sentence
    t = re.sub(r"^[ \t]*(?:[-*+>]|\d+\.)[ \t]+", "", t, flags=re.M)
    t = re.sub(r"[*`_#]", "", t)
    t = re.sub(r"(?<!\n)\n(?!\n)", " ", t)
    return re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t]+", " ", t)).replace("..", ".").strip()


def _kuerzen(text: str, grenze: int = MAX_ZEICHEN) -> str:
    if len(text) <= grenze:
        return text
    kopf = text[:grenze]
    enden = [m.end() for m in re.finditer(r"(?<!\b\w)(?<!\d)[.!?…](?=\s)", kopf)]
    return (kopf[:enden[-1]] if enden else kopf.rsplit(" ", 1)[0]) + " Das war der Anfang. Der ganze Text ist länger."


def _aus_eigenen_daten(was: str) -> str | None:
    """Shopping list and recipes; the honest limit for notes and messages."""
    sys.path.insert(0, str(REPO / "scripts" / "jobs")) if str(REPO / "scripts" / "jobs") not in sys.path else None
    klein = was.lower()
    if re.search(r"einkaufs(?:liste|zettel)", klein):
        import erinnerungen
        liste = next((d for n, d in erinnerungen.listen().items() if n.strip().lower() == "einkaufen"), {})
        # Entries without a letter are separators ("-----").
        offen = [e["titel"].strip() for e in liste.get("eintraege", [])
                 if not e.get("erledigt") and re.search(r"\w", e["titel"].replace("_", ""))]
        return "Auf der Einkaufsliste stehen: " + ", ".join(offen) + "." if offen else "Die Einkaufsliste ist leer."
    if re.search(r"\b(?:notiz|notizen|nachricht|nachrichten|e-?mails?)\b", klein):
        return "Notizen und Nachrichten kann ich nicht vorlesen. Rezepte, die Einkaufsliste und Artikel aus der Wissensbasis schon."
    import rezept_manager
    genannt = "rezept" in klein
    art, inhalt = rezept_manager.suche(was if genannt else f"Rezept {was}")
    if art == "treffer" and (genannt or rezept_manager._norm(was) == rezept_manager._norm(inhalt["titel"])):
        text = re.sub(r"^\s*(?:\[Quelle\].*|Quelle:?.*)$", "", inhalt.get("text", ""), flags=re.M)
        text = re.sub(r"\s+\d{1,2}\s+(?=[.!?](?:\s|$))", "", text)      # leftover footnote numbers
        return _kuerzen(sprechtext(text), MAX_REZEPT)
    if genannt:
        return "Dieses Rezept habe ich nicht gefunden."
    return None


def _artikel(was: str, include_private: bool) -> str:
    """The best matching document as a whole -- with the same rights as a question."""
    from rag import core
    worte = [w for w in re.findall(r"\w{3,}", was.lower()) if w not in _FUELL]
    for treffer in core.search(was, top_k=5, include_private=include_private):
        passt = any(w[:6] in treffer.title.lower() or w[:6] in treffer.source_uri.lower() for w in worte)
        pfad = core.resolve_uri(treffer.source_uri)
        if treffer.score >= MIN_TREFFER and passt and pfad and pfad.is_file():
            return _kuerzen(sprechtext(pfad.read_text(encoding="utf-8")))
    return "Dazu habe ich keinen Artikel gefunden, den ich vorlesen kann."


def antwort_fuer(text: str, include_private: bool = False) -> str | None:
    """What to speak for this request, or None when it is an ordinary question."""
    bitte = vorlesebitte(text or "")
    if bitte is None:
        return None
    art, inhalt = bitte
    if art == "text":
        return inhalt
    if art == "letzte":                    # only the terminal keeps its last answer (job_api.py)
        return "Ich weiß gerade nicht, was ich noch einmal vorlesen soll."
    return _aus_eigenen_daten(inhalt) or _artikel(inhalt, include_private)
