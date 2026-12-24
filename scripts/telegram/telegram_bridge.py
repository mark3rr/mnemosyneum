#!/usr/bin/env python3
# =============================================================================
# telegram_bridge.py -- Telegram als Kanal zu Mnemosyneum (ADR-0187)
# -----------------------------------------------------------------------------
# Erster externer Messenger des Agentenplattform-Ausbaus (Bereich 1,
# docs/architecture/AUSBAU-AGENTENPLATTFORM.md). Der Besitzer schreibt
# Mnemosyneum über Telegram; die Antwort kommt aus der lokalen Wissensbasis
# (Ask-Dienst). Nur Fragen von freigeschalteten Chats werden beantwortet.
#
# OPT-IN / CONFIG-GATED: Ohne Konfiguration tut der Dienst nichts und beendet
# sich sauber. Konfiguration (Geheimnis, 0600, nicht in Git/Paket):
#   config/mnemo/zugaenge/telegram.json
#     { "enabled": true,
#       "token": "<Bot-Token von @BotFather>",
#       "allowlist": [123456789],            // erlaubte Telegram-Chat-IDs
#       "ask_key": "<Schlüssel aus api-clients.json>" }
# Ausgehend wird nur api.telegram.org erreicht; der Netzrichtlinie der
# Installation muss das erlaubt sein. Der Token verlässt den Server nur zu
# api.telegram.org. Nichts wird verändert -- nur gelesen und geantwortet.
#
# Start: systemd-Dienst mnemo-telegram.service (nur wo die Konfig existiert).
# Abhängigkeiten: nur die Python-Standardbibliothek.
# =============================================================================
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KONFIG = REPO / "config" / "mnemo" / "zugaenge" / "telegram.json"
ASK_URL = os.environ.get("MNEMO_ASK_URL", "http://127.0.0.1:5060").rstrip("/")
TELEGRAM = os.environ.get("TELEGRAM_API", "https://api.telegram.org").rstrip("/")
MAX_TEXT = 4000                         # Telegram-Nachrichtenlänge


def konfig():
    """Gültige Konfiguration oder None (dann ist der Dienst inaktiv)."""
    try:
        c = json.loads(KONFIG.read_text())
    except (OSError, ValueError):
        return None
    if not c.get("enabled") or not c.get("token"):
        return None
    try:
        c["allowlist"] = {int(x) for x in (c.get("allowlist") or [])}
    except (TypeError, ValueError):
        c["allowlist"] = set()
    return c


def _http(method, url, body=None, headers=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict(headers or {}))
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as antwort:
        return json.loads(antwort.read() or b"{}")


def tg(token, methode, body=None, timeout=60):
    """Ein Aufruf der Telegram-Bot-API."""
    url = f"{TELEGRAM}/bot{token}/{methode}"
    return _http("POST" if body is not None else "GET", url, body, timeout=timeout)


def fragen(frage, ask_key):
    """Die Frage an den lokalen Ask-Dienst geben und die Antwort mit Quellen holen."""
    r = _http("POST", ASK_URL + "/v1/ask", {"question": frage, "kurz": True},
              headers={"X-Mnemo-Api-Key": ask_key} if ask_key else {})
    text = str(r.get("answer", "")).strip() or "(keine Antwort)"
    quellen = r.get("sources") or []
    if quellen:
        text += "\n\nQuellen: " + ", ".join(str(q.get("title") or q.get("uri") or "?") for q in quellen[:5])
    return text


def rezept_speichern(url: str) -> str:
    """ADR-0206: einen Rezept-Link in der Sammlung speichern und in Apple Notes
    (Ordner "Rezepte") einreihen. Die Job-Module werden spät importiert, damit die
    Brücke auch ohne sie startet. Gibt eine kurze Antwortzeile zurück."""
    sys.path.insert(0, str(REPO / "scripts" / "jobs"))
    try:
        import rezept_manager
    except Exception as exc:  # noqa: BLE001
        return f"Rezept-Dienst nicht verfügbar: {exc}"
    try:
        r = rezept_manager.aus_url(url)
    except rezept_manager.RezeptFehler as exc:
        return f"Konnte das Rezept nicht holen: {exc}"
    except Exception as exc:  # noqa: BLE001
        return f"Fehler beim Rezept: {exc}"
    apple = ""
    try:
        import mac_agent
        mac_agent.auftrag("notiz", {"ordner": "Rezepte", "titel": r["titel"], "text": r["notiz"]}, "telegram")
        apple = " (auch an Apple Notizen)"
    except Exception:  # noqa: BLE001 -- Notes ist optional
        apple = ""
    art = "Rezept gespeichert" if r.get("strukturiert") else "Als Link gespeichert (kein Rezept erkannt)"
    return f"✅ {art}: {r['titel']}{apple}"


def verarbeite(update, allowlist, senden, beantworten, rezept=None) -> int:
    """Ein einzelnes Telegram-Update behandeln. `senden(chat, text)` schickt eine
    Nachricht, `beantworten(frage)` liefert die Antwort, `rezept(url)` speichert
    einen Rezept-Link (ADR-0206). Gibt den nächsten Offset zurück (update_id + 1).
    Reine Entscheidungslogik -- offline testbar."""
    offset = int(update.get("update_id", 0)) + 1
    msg = update.get("message") or update.get("edited_message") or {}
    chat = (msg.get("chat") or {}).get("id")
    text = str(msg.get("text") or "").strip()
    if chat is None or not text:
        return offset
    if chat not in allowlist:
        # Unbekannter Chat: nicht weiterleiten. Die Chat-ID nennen, damit der
        # Besitzer sie in die Zulassungsliste eintragen kann.
        senden(chat, f"Nicht freigeschaltet. Deine Chat-ID: {chat}")
        return offset
    if text.startswith("/start"):
        senden(chat, "Mnemosyneum ist verbunden. Schick mir eine Frage -- oder einen Rezept-Link für den Ordner „Rezepte“.")
        return offset
    # Enthält die Nachricht einen Link? -> als Rezept behandeln (ADR-0206),
    # sonst wie gehabt an den Ask-Dienst (ADR-0187).
    urls = re.findall(r"https?://[^\s]+", text)
    if urls and rezept is not None:
        senden(chat, "\n".join(rezept(u.rstrip(".,);]")) for u in urls[:5]))
        return offset
    senden(chat, beantworten(text))
    return offset


def schleife() -> int:
    """Long-Poll-Schleife. Beendet sich sauber (0), solange nicht konfiguriert."""
    offset = 0
    while True:
        cfg = konfig()
        if cfg is None:
            print("Telegram-Brücke: nicht konfiguriert -- inaktiv.", file=sys.stderr)
            return 0
        token, allowlist, ask_key = cfg["token"], cfg["allowlist"], cfg.get("ask_key", "")
        try:
            antwort = tg(token, f"getUpdates?offset={offset}&timeout=30", timeout=40)
        except Exception as exc:  # noqa: BLE001 -- Netzfehler: kurz warten, weiter
            print("Telegram getUpdates Fehler:", exc, file=sys.stderr)
            time.sleep(5)
            continue
        for update in antwort.get("result", []):
            def senden(chat, text, _t=token):
                try:
                    tg(_t, "sendMessage", {"chat_id": chat, "text": text[:MAX_TEXT]})
                except Exception as exc:  # noqa: BLE001 -- eine Antwort darf die Schleife nicht stoppen
                    print("Telegram sendMessage Fehler:", exc, file=sys.stderr)

            def beantworten(frage, _k=ask_key):
                try:
                    return fragen(frage, _k)
                except Exception as exc:  # noqa: BLE001
                    return f"Konnte gerade nicht antworten: {exc}"

            offset = verarbeite(update, allowlist, senden, beantworten, rezept_speichern)


if __name__ == "__main__":
    raise SystemExit(schleife())
