#!/usr/bin/env python3
# =============================================================================
# workflow.py -- Workflow-/Rezept-Register (SKIZZE / Prototyp v0, ADR-0198-Entwurf)
# -----------------------------------------------------------------------------
# „Lobster-artige" benannte, wiederverwendbare Abläufe: ein Rezept ist eine Folge
# von SICHEREN Schritten aus vorhandenen Bausteinen -- kein beliebiger Code (wie
# beim Skill-Register, ADR-0189). Ein Schritt gibt Text; der nächste kann ihn per
# {schritt-id} oder {vorige} einsetzen, Parameter per {name}.
#
# Zweck der Skizze: zeigen, dass benannte LLM-/Automations-Rezepte aus dem Stack
# zusammensetzbar sind (Listen, Websuche, Wissen, Benachrichtigung) -- lokal,
# ohne Fremdprodukt, LLM-nativer als n8n. NOCH KEIN fertiger Dienst: Kachel,
# Trigger/Timer, Agent-Schritt und Ereignis-Auslöser folgen nach Freigabe.
#
# Schritt-Typen (v0):
#   liste           offene Einträge einer Erinnerungsliste (erinnerungen, read-only)
#   web_suchen      Treffer über die eigene SearXNG (lokal, keyless)
#   wissen_fragen   Frage an den Ask-Dienst (Schlüssel aus api-clients.json)
#   benachrichtigen Push/Telegram (nutzt morgenbriefing-Sender; Trockenlauf default)
#
# Lauf (Trockenlauf, sendet nichts):
#   python3 scripts/jobs/workflow.py scripts/jobs/workflows/tagesstart.json
# =============================================================================
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import erinnerungen
import morgenbriefing          # Wiederverwendung der Kanal-Sender

REPO_ROOT = Path(__file__).resolve().parents[2]
SEARXNG = "http://127.0.0.1:8888"
ASK_URL = "http://127.0.0.1:5060"


# --- Vorlagen füllen ---------------------------------------------------------
def fuelle(text: str, ctx: dict) -> str:
    """Ersetzt {name} durch ctx[name] (Parameter oder frühere Schritt-Ergebnisse)."""
    def ersetze(m):
        return str(ctx.get(m.group(1), m.group(0)))
    return re.sub(r"\{([a-z0-9_]+)\}", ersetze, str(text or ""), flags=re.I)


# --- Schritt-Typen (geben Text zurück) ---------------------------------------
def _liste(args, ctx):
    name = fuelle(args.get("liste", ""), ctx)
    alle = erinnerungen.listen() or {}
    eintr = (alle.get(name) or {}).get("eintraege", []) if isinstance(alle.get(name), dict) else []
    offen = [e.get("titel", "") for e in eintr
             if isinstance(e, dict) and not e.get("erledigt") and str(e.get("titel", "")).strip("— ").strip()]
    return (", ".join(offen) if offen else "nichts offen")


def _web_suchen(args, ctx):
    q = fuelle(args.get("query", ""), ctx)
    try:
        n = max(1, min(5, int(args.get("max", 3))))
    except (TypeError, ValueError):
        n = 3
    url = SEARXNG + "/search?" + urllib.parse.urlencode({"q": q, "format": "json", "language": "de"})
    with urllib.request.urlopen(url, timeout=20) as r:
        treffer = json.loads(r.read() or b"{}").get("results", [])
    zeilen = []
    for t in treffer:
        u = urllib.parse.urlsplit(str(t.get("url") or ""))
        if u.scheme in ("http", "https") and u.netloc:
            zeilen.append(f"{t.get('title', '')} — {t.get('url')}")
        if len(zeilen) >= n:
            break
    return "\n".join(zeilen) if zeilen else "keine Treffer"


def _wissen_fragen(args, ctx):
    frage = fuelle(args.get("frage", ""), ctx)
    try:
        clients = json.loads((REPO_ROOT / "config" / "mnemo" / "api-clients.json").read_text())
        key = next(iter(clients.values()))["key"]
    except (OSError, ValueError, StopIteration, KeyError):
        return "(kein Ask-Schlüssel konfiguriert)"
    req = urllib.request.Request(ASK_URL + "/v1/ask",
                                 data=json.dumps({"question": frage, "kurz": True}).encode(),
                                 headers={"Content-Type": "application/json", "X-Mnemo-Api-Key": key})
    with urllib.request.urlopen(req, timeout=60) as r:
        return str(json.loads(r.read() or b"{}").get("answer", "")).strip()


def _benachrichtigen(args, ctx, trocken):
    titel = fuelle(args.get("titel", "Workflow"), ctx)
    text = fuelle(args.get("text", ""), ctx)
    if trocken:
        return f"[Trockenlauf] würde senden:\n{titel}\n{text}"
    ergebnisse = []
    for k in args.get("kanaele", [{"typ": "push"}]):
        if k.get("typ") == "push":
            ergebnisse.append("push:" + str(morgenbriefing._sende_push(titel, text)))
        elif k.get("typ") == "telegram":
            ergebnisse.append("telegram:" + str(morgenbriefing._sende_telegram(k.get("chat_id"), titel, text)))
    return " · ".join(ergebnisse)


def _chat_modell() -> str:
    try:
        return json.loads((REPO_ROOT / "config" / "mnemo" / "ki-modelle.json").read_text())["chat"]["modell"]
    except (OSError, ValueError, KeyError):
        return "qwen3:8b"


def _agent(args, ctx):
    """LLM-Schritt (lokal, Ollama): freie Aufgabe auf den bisherigen Ergebnissen --
    das macht Rezepte LLM-nativ (Zusammenfassen, Planen, Formulieren)."""
    prompt = fuelle(args.get("prompt", ""), ctx)
    body = {"model": args.get("modell") or _chat_modell(), "prompt": prompt,
            "stream": False, "think": False}
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return str(json.loads(r.read() or b"{}").get("response", "")).strip()


def _termine(args, ctx):
    """Termine der nächsten Tage aus Home-Assistant-Kalendern (wiederverwendet)."""
    return morgenbriefing._inhalt_termine({"kalender": args.get("kalender", []),
                                           "tage": args.get("tage", 1)}) or "keine Termine"


def _ha_token():
    return (REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret").read_text(encoding="utf-8").strip()


def _haussteuerung(args, ctx):
    """STEUER-Schritt (schreibend): ruft einen Home-Assistant-Dienst auf, z. B.
    light.turn_on. Nur mit Rezept-Freigabe `darf_steuern` (siehe ausfuehren)."""
    dienst = str(args.get("dienst", ""))            # z. B. "light.turn_on"
    if "." not in dienst:
        return "(ungültiger Dienst, erwartet domain.service)"
    domain, service = dienst.split(".", 1)
    daten = {k: fuelle(v, ctx) if isinstance(v, str) else v for k, v in (args.get("daten") or {}).items()}
    req = urllib.request.Request(f"http://127.0.0.1:8123/api/services/{domain}/{service}",
                                 data=json.dumps(daten).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {_ha_token()}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return f"ausgeführt: {dienst} ({r.status})"


# Welche Schritte lesend/ungefährlich (immer erlaubt) bzw. steuernd/schreibend
# (nur mit `darf_steuern: true`) sind, baut ausfuehren() auf -- so bleiben die
# Funktionen in Tests mockbar.


# --- Ausführung --------------------------------------------------------------
def ausfuehren(rezept: dict, parameter: dict | None = None, trocken: bool = True) -> list[dict]:
    """Führt die Schritte nacheinander aus; jeder Schritt sieht Parameter und
    die Ergebnisse der vorigen (per {id}/{vorige}). Gibt eine Spur zurück."""
    # Zuordnung erst hier (nicht beim Laden), damit Tests die Schritte mocken können.
    lesend = {"liste": _liste, "web_suchen": _web_suchen, "wissen_fragen": _wissen_fragen,
              "termine": _termine, "agent": _agent}
    steuernd = {"haussteuerung": _haussteuerung}
    darf_steuern = bool(rezept.get("darf_steuern"))
    ctx = dict(rezept.get("parameter") or {})
    ctx.update(parameter or {})
    spur = []
    for i, schritt in enumerate(rezept.get("schritte", [])):
        typ = schritt.get("typ")
        sid = schritt.get("id") or f"schritt{i}"
        try:
            if typ == "benachrichtigen":
                ergebnis = _benachrichtigen(schritt, ctx, trocken)
            elif typ in lesend:
                ergebnis = lesend[typ](schritt, ctx)
            elif typ in steuernd:
                # Schreibende/steuernde Schritte nur mit ausdrücklicher Rezept-Freigabe.
                ergebnis = (steuernd[typ](schritt, ctx) if darf_steuern
                            else "(gesperrt: Schritt braucht darf_steuern=true im Rezept)")
            else:
                ergebnis = f"(unbekannter Schritt-Typ: {typ})"
        except Exception as exc:  # noqa: BLE001 -- ein Schritt-Fehler stoppt nur ihn
            ergebnis = f"(Fehler: {exc})"
        ctx[sid] = ergebnis
        ctx["vorige"] = ergebnis
        spur.append({"id": sid, "typ": typ, "ergebnis": ergebnis})
    return spur


# --- Register: Rezepte finden, Zeitplan, letzter Lauf ------------------------
# Mitgelieferte Rezepte im Repo, eigene (geheim, nicht in Git) daneben.
WF_SHIPPED = REPO_ROOT / "scripts" / "jobs" / "workflows"
WF_USER = REPO_ROOT / "config" / "mnemo" / "workflows"
REGISTRY = REPO_ROOT / "generated" / "workflow-register.json"


def rezepte() -> dict:
    """Alle verfügbaren Rezepte {name: rezept} (eigene überschreiben mitgelieferte)."""
    gefunden = {}
    for ordner in (WF_SHIPPED, WF_USER):
        for f in sorted(ordner.glob("*.json")) if ordner.is_dir() else []:
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
                gefunden[r.get("name") or f.stem] = r
            except (OSError, ValueError):
                continue
    return gefunden


def _registry() -> dict:
    try:
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _registry_speichern(d: dict) -> None:
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def enable(name: str, zeit: str | None = None) -> dict:
    reg = _registry()
    e = reg.get(name, {})
    e["aktiv"] = True
    if zeit:
        e["zeit"] = zeit
    reg[name] = e
    _registry_speichern(reg)
    return e


def disable(name: str) -> dict:
    reg = _registry()
    reg.setdefault(name, {})["aktiv"] = False
    _registry_speichern(reg)
    return reg[name]


def faellige(jetzt: dt.datetime | None = None) -> list[dict]:
    """Der Timer: aktivierte Rezepte, deren Zeit heute erreicht ist und die heute
    noch nicht liefen, ausführen (ECHT senden) und merken."""
    jetzt = jetzt or dt.datetime.now()
    heute = jetzt.date().isoformat()
    reg, alle = _registry(), rezepte()
    ergebnisse = []
    for name, e in reg.items():
        if not e.get("aktiv") or name not in alle or e.get("letzter_lauf", "")[:10] == heute:
            continue
        try:
            h, m = str(e.get("zeit", "07:00")).split(":")
            if jetzt < jetzt.replace(hour=int(h), minute=int(m), second=0, microsecond=0):
                continue
        except (ValueError, TypeError):
            continue
        ergebnisse.append({"name": name, "spur": ausfuehren(alle[name], trocken=False)})
        e["letzter_lauf"] = jetzt.isoformat(timespec="minutes")
    if ergebnisse:
        _registry_speichern(reg)
    return ergebnisse


# --- CLI (mnemo workflow …) --------------------------------------------------
def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "list"
    reg = _registry()
    if cmd == "list":
        for name, r in sorted(rezepte().items()):
            e = reg.get(name, {})
            status = ("an " + e.get("zeit", "?")) if e.get("aktiv") else "aus"
            print(f"  {status:<10} {name:<16} {r.get('titel', '')}  (Schritte: {len(r.get('schritte', []))})")
        return 0
    if cmd == "show" and len(argv) > 1:
        print(json.dumps(rezepte().get(argv[1], {"fehler": "unbekannt"}), ensure_ascii=False, indent=2))
        return 0
    if cmd == "run" and len(argv) > 1:
        # Datei ODER Rezeptname; --senden sendet wirklich, sonst Trockenlauf.
        quelle = Path(argv[1])
        r = json.loads(quelle.read_text(encoding="utf-8")) if quelle.is_file() else rezepte().get(argv[1])
        if not r:
            print("unbekanntes Rezept", file=sys.stderr)
            return 1
        trocken = "--senden" not in argv
        print(f"Rezept: {r.get('titel', r.get('name'))} (trocken={trocken})\n")
        for s in ausfuehren(r, trocken=trocken):
            print(f"▶ {s['id']} [{s['typ']}]:\n{s['ergebnis']}\n")
        return 0
    if cmd == "enable" and len(argv) > 1:
        zeit = argv[argv.index("--zeit") + 1] if "--zeit" in argv else None
        print("aktiviert:", enable(argv[1], zeit))
        return 0
    if cmd == "disable" and len(argv) > 1:
        print("deaktiviert:", disable(argv[1]))
        return 0
    if cmd == "faellig":                       # vom Timer aufgerufen
        for r in faellige():
            print(json.dumps({"name": r["name"], "schritte": len(r["spur"])}, ensure_ascii=False))
        return 0
    print("usage: workflow.py list|show <n>|run <n|datei> [--senden]|enable <n> [--zeit HH:MM]|disable <n>|faellig",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
