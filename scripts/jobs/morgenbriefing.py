#!/usr/bin/env python3
# =============================================================================
# morgenbriefing.py -- konfigurierbares Morgenbriefing je Person (ADR-0197)
# -----------------------------------------------------------------------------
# Schickt jeder konfigurierten Person morgens EINE kurze, scanbare Nachricht mit
# dem, was sie wissen will -- über die Kanäle, die sie gewählt hat. Fokusfreundlich
# (ADR-0194): das Wichtigste zuerst, gebündelt statt viele Einzel-Pushs.
#
# Eigenes Modul -- rührt Codex' briefing.py (Fokus-Briefing, ADR-0194/0196) NICHT
# an; es liest nur die Erinnerungslisten (erinnerungen.listen(), read-only) und
# nutzt die vorhandenen Bausteine:
#   Kanäle   push  -> push_notify.send_all (Web-Push, ADR-0105; an alle Geräte)
#            telegram -> api.telegram.org (Token aus telegram.json, an eine chat_id)
#            whatsapp/imessage -> reserviert, noch NICHT umgesetzt (Geräte-Brücke nötig)
#   Inhalte  listen  -> offene Einträge der gewählten Erinnerungslisten
#            termine -> Home-Assistant-Kalender (/api/calendars/<cal>)
#
# Opt-in/config-gated: ohne config/mnemo/zugaenge/morgenbriefing.json tut es nichts.
# Ein Timer (mnemo-morgenbriefing.timer) ruft dieses Skript alle ~10 min; gesendet
# wird an jede Person, deren Uhrzeit heute erreicht ist und die heute noch nichts
# bekam (Zustand in generated/, damit nichts doppelt kommt).
#
# Abhängigkeiten: Standardbibliothek + die Geschwister-Module im selben Ordner.
# Start von Hand:  python3 scripts/jobs/morgenbriefing.py [--test "Name"]
# =============================================================================
from __future__ import annotations

import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

import erinnerungen          # nur lesend: erinnerungen.listen()
import push_notify

REPO_ROOT = Path(__file__).resolve().parents[2]
KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "morgenbriefing.json"
ZUSTAND = REPO_ROOT / "generated" / "morgenbriefing-zustand.json"
TELEGRAM_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "telegram.json"
HA_URL = "http://127.0.0.1:8123"
HA_TOKEN_DATEI = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"


# --- Konfiguration / Zustand -------------------------------------------------
def konfig() -> dict | None:
    """Die Morgenbriefing-Konfiguration, oder None wenn sie fehlt."""
    try:
        d = json.loads(KONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def _zustand_laden() -> dict:
    try:
        return json.loads(ZUSTAND.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _zustand_speichern(z: dict) -> None:
    ZUSTAND.parent.mkdir(parents=True, exist_ok=True)
    ZUSTAND.write_text(json.dumps(z, ensure_ascii=False), encoding="utf-8")


def _sicher(fn, standard):
    """Eine Quelle/ein Kanal darf nicht das ganze Briefing kippen."""
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return standard


# --- Inhalte (geben kurze Textblöcke) ----------------------------------------
def _inhalt_listen(cfg: dict) -> str:
    """Offene Einträge der gewählten Erinnerungslisten (das Wichtigste zuerst)."""
    alle = _sicher(erinnerungen.listen, {}) or {}
    zeilen: list[str] = []
    for name in cfg.get("listen", []):
        # Eine Liste, die nie übertragen wurde, ist nicht leer. "nichts offen" war hier
        # schon einmal falsch: drei Aufgaben standen auf dem iPhone (2026-12-29).
        if not isinstance(alle.get(name), dict):
            zeilen.append(f"{name}: noch nicht vom Mac übertragen")
            continue
        eintraege = alle[name].get("eintraege", [])
        offen = [e.get("titel", "") for e in eintraege
                 if isinstance(e, dict) and not e.get("erledigt") and str(e.get("titel", "")).strip("— ").strip()]
        if offen:
            zeilen.append(f"{name}: " + ", ".join(offen[:8]) + ("…" if len(offen) > 8 else ""))
        else:
            zeilen.append(f"{name}: nichts offen")
    return "\n".join(zeilen)


def _wann(zeit: str, heute: dt.date) -> str:
    """"Heute 20:30", "Morgen 05:00", "Do 31.12. ganztägig" -- ohne den Tag las sich der
    Müll von morgen früh wie ein Termin von heute (2026-12-29)."""
    try:
        tag = dt.date.fromisoformat(zeit[:10])
    except ValueError:
        return ""
    abstand = (tag - heute).days
    # Ein mehrtägiger Termin, der schon läuft, gehört zu heute.
    name = "Heute" if abstand <= 0 else "Morgen" if abstand == 1 else f"{('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')[tag.weekday()]} {tag:%d.%m.}"
    return f"{name} {zeit[11:16] if 'T' in zeit else 'ganztägig'}"


def _inhalt_termine(cfg: dict) -> str:
    """Termine der nächsten Tage aus den gewählten Home-Assistant-Kalendern."""
    try:
        token = HA_TOKEN_DATEI.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    tage = max(1, min(14, int(cfg.get("tage", 1) or 1)))
    jetzt = dt.datetime.now().astimezone()
    start = jetzt.strftime("%Y-%m-%dT%H:%M:%S")
    ende = (jetzt + dt.timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%S")
    zeilen: list[str] = []
    for kal in cfg.get("kalender", []):
        def holen(kal=kal):
            url = f"{HA_URL}/api/calendars/{kal}?start={start}&end={ende}"
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read() or b"[]")
        for ev in _sicher(holen, [])[:6]:
            s = (ev.get("start") or {})
            zeit = s.get("dateTime") or s.get("date") or ""
            zeilen.append(f"{_wann(zeit, jetzt.date())} {ev.get('summary', '')}".strip())
    return "\n".join(zeilen) if zeilen else ""


def baue_briefing(empfaenger: dict) -> tuple[str, str]:
    """Titel + kurzer, scanbarer Text für eine Person."""
    # Zuordnung erst hier aufbauen (nicht beim Laden), damit Tests die Inhalts-
    # funktionen mocken können.
    verfuegbar = {"listen": _inhalt_listen, "termine": _inhalt_termine}
    bloecke = []
    for inhalt in empfaenger.get("inhalte", []):
        fn = verfuegbar.get(inhalt.get("typ"))
        if fn:
            block = _sicher(lambda fn=fn, inhalt=inhalt: fn(inhalt), "").strip()
            if block:
                bloecke.append(block)
    text = "\n".join(bloecke) if bloecke else "Nichts Offenes – freier Kopf."
    titel = f"Guten Morgen, {empfaenger.get('name', '')}".strip().rstrip(",")
    return titel, text


# --- Kanäle (geben ein Ergebnis-Dict, werfen nicht) --------------------------
def _sende_push(titel: str, text: str) -> dict:
    return _sicher(lambda: push_notify.send_all(titel, text, url="/nachricht", tag="morgenbriefing"),
                   {"fehler": "push nicht verfügbar"})


def _sende_telegram(chat_id, titel: str, text: str) -> dict:
    try:
        tk = json.loads(TELEGRAM_KONFIG.read_text(encoding="utf-8")).get("token")
    except (OSError, ValueError):
        tk = None
    if not tk or not chat_id:
        return {"fehler": "telegram nicht konfiguriert"}

    def senden():
        url = f"https://api.telegram.org/bot{tk}/sendMessage"
        daten = json.dumps({"chat_id": chat_id, "text": f"{titel}\n\n{text}"[:4000]}).encode()
        req = urllib.request.Request(url, data=daten, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return {"ok": json.loads(r.read() or b"{}").get("ok", False)}
    return _sicher(senden, {"fehler": "telegram senden fehlgeschlagen"})


# iMessage (ADR-0197): Apple hat keine Server-API -- iMessage geht nur vom Mac.
# Wir reihen den Versand als Mac-Auftrag ein (Werkzeug "imessage", Parameter
# {ziel, text}); die Mac-App sendet ihn via Messages beim nächsten Heartbeat.
# Fire-and-forget: Erfolg heißt "an den Mac übergeben", nicht "zugestellt".
# "ziel" ist der iMessage-Kontakt (Telefonnummer oder Apple-ID-E-Mail).
def _sende_imessage(ziel: str | None, titel: str, text: str) -> dict:
    if not ziel:
        return {"fehler": "imessage: kein Ziel (Telefon/Apple-ID) konfiguriert"}

    def uebergeben():
        import mac_agent  # lokal importiert: nur dieser Kanal braucht die Mac-Brücke
        a = mac_agent.auftrag("imessage", {"ziel": str(ziel), "text": f"{titel}\n\n{text}"[:2000]},
                              von="morgenbriefing")
        return {"ok": True, "status": "an den Mac übergeben", "auftrag": a.get("id")}
    return _sicher(uebergeben, {"fehler": "imessage: Übergabe an den Mac fehlgeschlagen"})


# Noch nicht umgesetzt -- brauchen eine Geräte-Brücke (dokumentiert im Wiki).
def _sende_nicht_verfuegbar(_kanal, _titel, _text) -> dict:
    return {"fehler": "Kanal noch nicht verfügbar (Geräte-Brücke nötig)"}


def senden_an(empfaenger: dict) -> dict:
    titel, text = baue_briefing(empfaenger)
    ergebnis: dict = {"name": empfaenger.get("name"), "kanaele": {}}
    for kanal in empfaenger.get("kanaele", []):
        typ = kanal.get("typ")
        if typ == "push":
            ergebnis["kanaele"]["push"] = _sende_push(titel, text)
        elif typ == "telegram":
            ergebnis["kanaele"]["telegram"] = _sende_telegram(kanal.get("chat_id"), titel, text)
        elif typ == "imessage":
            # Ziel (Nummer/E-Mail) trägt der Besitzer selbst ein; auf dem Mac
            # prüft die Freigabeliste (ADR-0197). Kontakte bleiben lokal (ADR-0200).
            ergebnis["kanaele"]["imessage"] = _sende_imessage(kanal.get("ziel"), titel, text)
        elif typ == "whatsapp":
            ergebnis["kanaele"][typ] = _sende_nicht_verfuegbar(typ, titel, text)
        else:
            ergebnis["kanaele"][str(typ)] = {"fehler": "unbekannter Kanal"}
    return ergebnis


# --- Fälligkeit (Uhrzeit erreicht + heute noch nicht gesendet) ---------------
def faellige(cfg: dict, jetzt: dt.datetime, zustand: dict) -> list[dict]:
    heute = jetzt.date().isoformat()
    raus = []
    for e in cfg.get("empfaenger", []):
        if not e.get("aktiv"):
            continue
        try:
            h, m = str(e.get("zeit", "07:00")).split(":")
            geplant = jetzt.replace(hour=int(h), minute=int(m), second=0, microsecond=0)
        except (ValueError, TypeError):
            continue
        if jetzt >= geplant and zustand.get(e.get("name")) != heute:
            raus.append(e)
    return raus


def senden_faellige(jetzt: dt.datetime | None = None) -> list[dict]:
    """Das tut der Timer: an jede fällige Person senden, dann merken."""
    cfg = konfig()
    if cfg is None:
        return []
    jetzt = jetzt or dt.datetime.now()
    zustand = _zustand_laden()
    ergebnisse = []
    for e in faellige(cfg, jetzt, zustand):
        ergebnisse.append(senden_an(e))
        zustand[e.get("name")] = jetzt.date().isoformat()
    if ergebnisse:
        _zustand_speichern(zustand)
    return ergebnisse


def main(argv: list[str]) -> int:
    # --test "Name": einmalig an diese Person senden (für den Dashboard-Testknopf).
    if len(argv) >= 2 and argv[0] == "--test":
        cfg = konfig() or {}
        e = next((x for x in cfg.get("empfaenger", []) if x.get("name") == argv[1]), None)
        print(json.dumps(senden_an(e) if e else {"fehler": "Empfänger nicht gefunden"}, ensure_ascii=False))
        return 0
    for r in senden_faellige():
        print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
