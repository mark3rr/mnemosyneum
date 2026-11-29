#!/usr/bin/env python3
"""Alarm-Agent fuer Mnemosyneum (ADR-0123).

Ein *generischer*, erweiterbarer Waechter-Dienst: er ueberwacht Bedingungen und
meldet per Web-Push (ADR-0105) an alle App-Abos, sobald eine Bedingung erfuellt
ist. Der erste und bislang einzige Waechter-Typ ist ``preis`` -- ein
Preisalarm, der eine Such-/Produktseite abruft, den niedrigsten plausiblen
Preis liest und mit einer Schwelle vergleicht.

Rolle im System
    - Dieses Modul ist die fachliche Schicht (Konfiguration, Preis-Ermittlung,
      Auswertung, Dedupe/Cooldown, Push, Freitext->Waechter).
    - ``alarme_pruefen.py`` ist der Taktgeber (systemd-Timer, alle 3 h) und ruft
      ``pruefe_alle()`` auf.
    - ``job_api.py`` liefert die Kachel-Seite ``/alarme`` aus und bietet die
      schreibenden Endpunkte (nur Verwalter), die hier die Funktionen aufrufen.

Dateien
    config/mnemo/alarme.json          Laufzeit-Konfiguration (NICHT in Git;
                                      aus alarme.example.json erstellt)
    config/mnemo/alarme.example.json  getrackte Vorlage (mit GPU-Preisalarm)
    generated/alarme/state.json       Laufzeit-Zustand (NICHT in Git): letzter
                                      Preis, letzte Pruefung, zuletzt gemeldet.
                                      Bewusst getrennt von der Konfiguration, wie
                                      bei der Nachtschicht (ADR-0107): so
                                      schreibt der Timer nie in die vom Nutzer
                                      ueber die Kachel bearbeitete Konfig.

Datenschutz / Netz
    - Beim Abruf ein *generischer* User-Agent mit dem Zusatz
      "Mnemosyneum-Preiswecker"; NIEMALS eine E-Mail-Adresse o. a. persoenliche
      Angabe in Header/URL. Keine Konten, keine Logins.
    - Nur ``http(s)``-Abrufe oeffentlicher Seiten; die erlaubten Shops liegen
      fest im Code (Whitelist), damit aus einer (auch per Freitext erzeugten)
      Regel nie ein beliebiger Request/eine beliebige URL werden kann.

Abhaengigkeiten: nur Python-Standardbibliothek (urllib, re) sowie das
nachbarschaftliche Modul ``push_notify`` -- bewusst keine neuen Pakete
(AGENTS.md: neue Abhaengigkeiten nur mit klarem Mehrwert).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

# push_notify liegt im selben Verzeichnis (scripts/jobs/) -- Senden an alle Abos.
import push_notify

# --- Pfade und Konstanten ----------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
KONFIG_DATEI = REPO_ROOT / "config" / "mnemo" / "alarme.json"
VORLAGE_DATEI = REPO_ROOT / "config" / "mnemo" / "alarme.example.json"
STATE_DATEI = REPO_ROOT / "generated" / "alarme" / "state.json"
# Secret-Konfig des optionalen externen LLM (gleiche Datei wie die Kachel
# "Externes LLM"); wird fuer die Freitext-Deutung und die KI-Gegenpruefung
# genutzt, wenn aktiv.
EXTLLM_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "externes-llm.json"
# Sprach-Ansage ueber Home Assistant (Kanal "voice"): Verbindungs- und
# Zieldaten (HA-URL, Token, Dienst-Variante, Ziel-Entitaet). Liegt in
# config/mnemo/zugaenge/ (0600, gitignored); Vorlage: alarme-stimme.example.json.
VOICE_KONFIG = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "alarme-stimme.json"

# Generischer Browser-User-Agent mit klarer Kennzeichnung des Zwecks. Ein reiner
# "Python-urllib"-UA wird von Amazon mit 503 abgewiesen; ein realistischer
# Browser-UA kommt durch. Der Zusatz macht ehrlich sichtbar, wer da abruft --
# ohne jede persoenliche Angabe (ADR-0123, Datenschutz).
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/125.0 Safari/537.36 Mnemosyneum-Preiswecker")

# Unterstuetzte Waechter-Typen (Whitelist). Jeder Typ ist ein kleines Plugin:
# eine Pruef-Funktion + ein Parameter-Validierer + Default-/Mindestintervall
# (siehe TYP_REGISTRY weiter unten). Neue Typen kommen ausschliesslich dort dazu;
# die Validierung laesst nur diese Typen und ihre Felder zu.
TYPEN = ("preis", "dienst_offline", "ressource", "systemd_fehler")
# Erlaubte Preisquellen (Whitelist) -> feste Such-URL-Bauer. Aus einer Regel
# darf nie eine beliebige URL werden; nur diese Shops sind abrufbar.
PREIS_QUELLEN = ("amazon", "geizhals")
# Erlaubte Hosts fuer jede abrufbare oder per Push geoeffnete URL (Whitelist).
# Gilt sowohl fuer eine konfigurierte Produkt-URL als auch fuer den Link, der
# beim Tippen auf die Benachrichtigung geoeffnet wird -- nie ein fremdes Ziel.
ERLAUBTE_HOSTS = ("amazon.de", "geizhals.de", "geizhals.eu")
# Erlaubte Melde-Kanaele (Aktion "dann ..."). Struktur offen fuer spaetere
# Kanaele (E-Mail/Log); derzeit Push und Sprach-Ansage ueber Home Assistant.
KANAELE = ("push", "voice")
# Erlaubte Messwerte des Ressourcen-Waechters.
RESSOURCEN = ("cpu", "ram", "gpu", "platte")

# Grenzen fuer die Validierung (gegen Unsinn und Tippfehler). Intervalle jetzt in
# SEKUNDEN -- der Alarm-Agent laeuft resident (Dauerdienst), lokale Bedingungen
# nahezu in Echtzeit, Preis-Abrufe hart gedrosselt (Bot-Sperre/ToS der Shops).
INTERVALL_MIN_SEK = 5             # absolute Untergrenze
INTERVALL_MAX_SEK = 7 * 24 * 3600  # Obergrenze (eine Woche)
PREIS_MIN_INTERVALL_SEK = 1800   # Preis-Wecker NIE schneller als alle 30 min
SCHWELLE_MAX = 10_000_000        # obere Plausibilitaetsgrenze fuer Schwelle/Preis
# Nach dem Melden erst nach dieser Zeit erneut melden, falls die Bedingung
# dauerhaft erfuellt bleibt -- gegen Wiederholen derselben Meldung.
COOLDOWN_STUNDEN = 24
# Takt der Dienst-Schleife: so oft wird geprueft, welche Waechter faellig sind.
DIENST_TAKT_SEK = 5

_lock = threading.Lock()


# --- kleine Helfer -----------------------------------------------------------
def _jetzt_iso() -> str:
    """Aktuelle Zeit als ISO-8601 (lokale Zeitzone)."""
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def _lies_json(pfad: Path, standard):
    try:
        return json.loads(pfad.read_text())
    except (OSError, ValueError):
        return standard


def _schreib_json(pfad: Path, daten, modus: int = 0o600) -> None:
    """Atomar schreiben (tmp + rename), damit nie eine halbe Datei entsteht."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(pfad.suffix + ".tmp")
    tmp.write_text(json.dumps(daten, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, modus)
    tmp.replace(pfad)


# --- Konfiguration: Laden, Validieren, Speichern -----------------------------
def konfig_laden() -> dict:
    """Konfiguration laden; fehlt sie, die Vorlage als Grundlage nehmen."""
    k = _lies_json(KONFIG_DATEI, None)
    if k is None:
        k = _lies_json(VORLAGE_DATEI, {"waechter": []})
    if not isinstance(k, dict):
        k = {"waechter": []}
    k.setdefault("waechter", [])
    return k


class AlarmError(ValueError):
    """Fachlicher Fehler (ungueltige Eingabe) -- die Job API macht daraus 400."""


def _host_erlaubt(url: str) -> bool:
    """True, wenn der Host der URL in der Shop-Whitelist liegt (exakt oder
    als Subdomain). Grundlage fuer jede abrufbare und jede per Push geoeffnete
    URL -- so wird aus keiner Regel ein Abruf/Link auf ein fremdes Ziel."""
    host = urlparse(url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in ERLAUBTE_HOSTS)


def _tipp_url_ok(url: str) -> bool:
    """Darf diese URL beim Tippen auf die Benachrichtigung geoeffnet werden?
    Nur http/https und nur erlaubte Hosts (gleiche Whitelist wie der Abruf)."""
    return bool(url) and url.startswith(("http://", "https://")) and _host_erlaubt(url)


def _zahl(wert, name: str) -> float:
    """Eine Zahl aus JSON-Eingabe robust lesen (auch "600" oder "599,90")."""
    if isinstance(wert, bool):  # bool ist in Python eine int-Unterklasse -> ausschliessen
        raise AlarmError(f"{name}: Zahl erwartet")
    if isinstance(wert, (int, float)):
        return float(wert)
    if isinstance(wert, str):
        s = wert.strip().replace(" ", "").replace("€", "").replace("EUR", "")
        s = s.replace(".", "").replace(",", ".") if "," in s else s
        try:
            return float(s)
        except ValueError:
            pass
    raise AlarmError(f"{name}: keine gueltige Zahl ({wert!r})")


# Default- und Mindestwerte je Typ. intervall/min_intervall in Sekunden.
# "braucht_schwelle": ob eine Schwelle Pflicht ist. Ein neuer Typ traegt sich
# hier und in TYP_REGISTRY (Pruef-Funktion) ein -- sonst nichts.
_TYP_DEFAULTS = {
    "preis":          {"intervall": 10800, "min_intervall": PREIS_MIN_INTERVALL_SEK, "entprellung": 1, "braucht_schwelle": True},
    "dienst_offline": {"intervall": 30,    "min_intervall": 10, "entprellung": 1, "braucht_schwelle": False},
    "ressource":      {"intervall": 30,    "min_intervall": 10, "entprellung": 3, "braucht_schwelle": True},
    "systemd_fehler": {"intervall": 60,    "min_intervall": 30, "entprellung": 1, "braucht_schwelle": False},
}


def validiere_waechter(roh: dict) -> dict:
    """Einen Waechter streng gegen die Whitelist pruefen und normalisieren.

    Dies ist die einzige Stelle, die entscheidet, was ein gueltiger Waechter
    ist -- egal ob er aus dem Formular, aus der Vorlage oder aus der
    Freitext-Deutung des LLM kommt. Nur bekannte Typen und Felder, Zahlen
    plausibel. Unbekannte Felder werden verworfen (nicht uebernommen), damit
    nichts Unerwartetes in die Konfig gelangt.
    """
    if not isinstance(roh, dict):
        raise AlarmError("Waechter muss ein Objekt sein")

    typ = str(roh.get("typ") or "").strip().lower()
    if typ not in TYPEN:
        raise AlarmError(f"unbekannter Typ {typ!r} (unterstuetzt: {', '.join(TYPEN)})")

    wid = str(roh.get("id") or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", wid):
        # Ohne gueltige id eine aus dem Titel ableiten (Kleinbuchstaben, -, _).
        basis = re.sub(r"[^a-z0-9]+", "-", str(roh.get("titel") or typ).lower()).strip("-")
        wid = (basis or typ)[:48] or typ

    titel = str(roh.get("titel") or "").strip()[:120]
    if not titel:
        raise AlarmError("Titel fehlt")

    # Pro Typ: (Default-Intervall, Mindestintervall, Default-Entprellung,
    # braucht_schwelle). Lokale Bedingungen kurz (~30 s = fast Echtzeit),
    # Preis hart gedrosselt (>= 30 min). Siehe TYP_REGISTRY fuer die Pruef-Logik.
    vorgabe = _TYP_DEFAULTS[typ]

    # Intervall jetzt in Sekunden; alte Konfigs mit "intervall_min" uebernehmen.
    if roh.get("intervall_sek") is not None:
        intervall = int(_zahl(roh.get("intervall_sek"), "Intervall"))
    elif roh.get("intervall_min") is not None:
        intervall = int(_zahl(roh.get("intervall_min"), "Intervall") * 60)
    else:
        intervall = vorgabe["intervall"]
    intervall = max(max(INTERVALL_MIN_SEK, vorgabe["min_intervall"]),
                    min(INTERVALL_MAX_SEK, intervall))

    # Schwelle nur bei Typen, die eine brauchen (Preis, Ressource).
    schwelle = 0.0
    if vorgabe["braucht_schwelle"]:
        schwelle = _zahl(roh.get("schwelle"), "Schwelle")
        obergrenze = 100 if typ == "ressource" else SCHWELLE_MAX
        if not (0 < schwelle <= obergrenze):
            raise AlarmError(f"Schwelle muss eine Zahl zwischen 0 und {obergrenze} sein")

    # Melde-Kanaele (Aktion): push und/oder voice; Default push.
    kanaele = [k for k in (roh.get("kanaele") or _kanaele_aus_aktion(roh.get("aktion"))) if k in KANAELE]
    if not kanaele:
        kanaele = ["push"]

    # Entprellung: erst nach N aufeinanderfolgenden Verletzungen melden
    # (gegen Flattern, v. a. bei Ressourcen).
    entprellung = int(_zahl(roh.get("entprellung", vorgabe["entprellung"]), "Entprellung"))
    entprellung = max(1, min(20, entprellung))

    parameter = _validiere_parameter(typ, roh.get("parameter") or {})

    # KI-Gegenpruefung ist nur beim Such-Preis sinnvoll; Default: an bei Suche,
    # aus bei fester Produkt-URL (die ist bereits punktgenau).
    produkt_url = typ == "preis" and _ist_produktseite(parameter.get("url", ""))
    ki_default = typ == "preis" and not produkt_url
    ki = bool(roh.get("ki_gegenpruefung", ki_default)) if typ == "preis" else False

    return {
        "id": wid,
        "typ": typ,
        "titel": titel,
        "aktiv": bool(roh.get("aktiv", True)),
        "intervall_sek": intervall,
        "schwelle": round(schwelle, 2),
        "entprellung": entprellung,
        "kanaele": kanaele,
        "ki_gegenpruefung": ki,
        # Beim Tippen auf die Push-Benachrichtigung zur Angebots-/Produktseite
        # springen statt die App zu oeffnen (pro Alarm anhakbar, nur Preis).
        "bei_tipp_link_oeffnen": bool(roh.get("bei_tipp_link_oeffnen", False)),
        "parameter": parameter,
    }


def _kanaele_aus_aktion(aktion) -> list[str]:
    """Rueckwaerts-kompatibel: aus dem alten Feld ``aktion`` die Kanalliste
    ableiten (frueher gab es nur {"typ":"push"})."""
    if isinstance(aktion, dict) and aktion.get("typ") in KANAELE:
        return [aktion["typ"]]
    return []


def _validiere_parameter(typ: str, p: dict) -> dict:
    """Typ-spezifische Parameter pruefen -- nur erlaubte Felder uebernehmen.
    Jeder Typ hat hier genau einen Zweig; neue Typen = ein weiterer Zweig."""
    if not isinstance(p, dict):
        raise AlarmError("parameter muss ein Objekt sein")

    if typ == "preis":
        suchbegriff = str(p.get("suchbegriff") or "").strip()[:120]
        url = str(p.get("url") or "").strip()
        if url:
            # Eine direkt angegebene Produkt-URL darf nur auf einen erlaubten
            # Shop zeigen (Whitelist) -- nie ein beliebiges Ziel.
            if not (url.startswith("https://") and _host_erlaubt(url)):
                raise AlarmError("URL nur als https auf amazon.de oder geizhals.de erlaubt")
        if not suchbegriff and not url:
            raise AlarmError("Preis-Waechter braucht einen Suchbegriff oder eine URL")
        quellen = [q for q in (p.get("quellen") or ["amazon", "geizhals"])
                   if q in PREIS_QUELLEN]
        if not quellen:
            raise AlarmError(f"quellen: nur {', '.join(PREIS_QUELLEN)} erlaubt")
        preis_min = _zahl(p.get("preis_min", 1), "preis_min")
        preis_max = _zahl(p.get("preis_max", SCHWELLE_MAX), "preis_max")
        if preis_min < 0 or preis_max <= preis_min:
            raise AlarmError("preis_min/preis_max unplausibel")
        roh_tokens = p.get("titel_muss_enthalten")
        if isinstance(roh_tokens, str):
            roh_tokens = roh_tokens.split()
        if roh_tokens:
            tokens = [str(t).strip().lower()[:40] for t in roh_tokens if str(t).strip()][:10]
        else:
            tokens = _default_tokens(suchbegriff)
        return {"suchbegriff": suchbegriff, "url": url, "quellen": quellen,
                "preis_min": round(preis_min, 2), "preis_max": round(preis_max, 2),
                "titel_muss_enthalten": tokens, "waehrung": "EUR"}

    if typ == "dienst_offline":
        # Nur ein (Docker-)Dienstname -- keine beliebigen Befehle moeglich.
        dienst = str(p.get("dienst") or "").strip()[:64]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", dienst):
            raise AlarmError("dienst_offline: Feld 'dienst' = ein Container-/Dienstname")
        return {"dienst": dienst}

    if typ == "ressource":
        messwert = str(p.get("messwert") or "").strip().lower()
        if messwert not in RESSOURCEN:
            raise AlarmError(f"ressource: messwert muss {', '.join(RESSOURCEN)} sein")
        ziel = str(p.get("ziel") or "").strip()[:64]  # nur fuer 'platte' (Label/Pfad)
        return {"messwert": messwert, "ziel": ziel}

    if typ == "systemd_fehler":
        # Optionale Ignorier-Liste bekannter, unkritischer Units.
        ign = p.get("ignoriere") or []
        if isinstance(ign, str):
            ign = ign.split()
        ignoriere = [str(u).strip()[:80] for u in ign if str(u).strip()][:30]
        return {"ignoriere": ignoriere}

    raise AlarmError(f"keine Parameter-Regeln fuer Typ {typ}")  # pragma: no cover


def waechter_speichern(liste) -> dict:
    """Komplette Waechter-Liste validiert speichern (ersetzt die Konfig).
    Doppelte ids werden abgewiesen (eindeutige Zuordnung im Zustand)."""
    if not isinstance(liste, list):
        raise AlarmError("waechter muss eine Liste sein")
    geprueft, ids = [], set()
    for roh in liste:
        w = validiere_waechter(roh)
        if w["id"] in ids:
            raise AlarmError(f"doppelte id: {w['id']}")
        ids.add(w["id"])
        geprueft.append(w)
    with _lock:
        _schreib_json(KONFIG_DATEI, {"waechter": geprueft})
    return {"waechter": geprueft}


# --- Zustand (Laufzeitwerte, getrennt von der Konfig) ------------------------
def _state_laden() -> dict:
    s = _lies_json(STATE_DATEI, {})
    if not isinstance(s, dict):
        s = {}
    s.setdefault("waechter", {})
    return s


def _state_speichern(state: dict) -> None:
    state["updated"] = _jetzt_iso()
    _schreib_json(STATE_DATEI, state, 0o644)


# --- Preis-Ermittlung --------------------------------------------------------
# Deutsche Preise: "1.799,00" -> 1799.00; "659,90" -> 659.90. Tausenderpunkt
# optional, Cent-Teil mit Komma. Bewusst eng gefasst, damit nicht jede Zahl auf
# der Seite (Artikelnummern, Mengen) als Preis gelesen wird.
_PREIS_RE = re.compile(r"(\d{1,3}(?:\.\d{3})*|\d+),(\d{2})")


def _preis_aus_text(text: str) -> float | None:
    g = _PREIS_RE.search(text)
    if not g:
        return None
    return float(g.group(1).replace(".", "") + "." + g.group(2))


def _abrufen(url: str, timeout: int = 25) -> tuple[int, str]:
    """Seite mit generischem Browser-UA laden. Rueckgabe (HTTP-Status, Text).
    Nie eine Ausnahme nach oben werfen -- ein nicht erreichbarer Shop ist
    "nicht lesbar", kein Programmfehler und erst recht kein Alarm."""
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "de-DE,de;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            roh = r.read(3_000_000)  # Deckel gegen Riesen-Seiten
            return r.status, roh.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001 -- Timeout, DNS, TLS ... alles "nicht lesbar"
        return 0, f"__fehler__:{e}"


# --- Titel-Matching (gegen falsche Suchtreffer) ------------------------------
def _default_tokens(suchbegriff: str) -> list[str]:
    """Pflicht-Tokens aus dem Suchbegriff ableiten (z. B. "RTX 5060 Ti 16GB" ->
    ["rtx", "5060", "ti", "16gb"]). Eine blanke Zahl direkt vor einer
    Speichereinheit wird zusammengezogen ("16" + "gb" -> "16gb"), damit das
    Fenster "16 GB"/"16GB"/"16G" sauber trifft. Sehr generische Woerter fallen
    raus, weil sie nicht unterscheiden."""
    worte = re.findall(r"[a-z0-9]+", (suchbegriff or "").lower())
    tokens: list[str] = []
    i = 0
    while i < len(worte):
        w = worte[i]
        if w.isdigit() and i + 1 < len(worte) and worte[i + 1] in ("gb", "tb", "mb", "g"):
            tokens.append(w + "gb")  # Einheit auf "gb" normalisieren
            i += 2
            continue
        tokens.append(w)
        i += 1
    tokens = [t for t in tokens if t not in ("grafikkarte", "gpu", "karte", "der", "die", "das")]
    return tokens[:10]


def _token_pattern(token: str) -> re.Pattern:
    """Ein Pflicht-Token in ein robustes Suchmuster uebersetzen.
      - "16gb"/"16g" -> 16, dann optional Leer und g mit optionalem b
        (trifft "16 GB", "16GB", "16G"); naechstes Zeichen keine Ziffer/Buchstabe.
      - reine Zahl ("5060") -> genau diese Zahl, nicht Teil einer groesseren.
      - kurzes Wort ("ti") -> mit Wortgrenze, damit es nicht in "Titan",
        "Multi" o. ae. steckt.
      - sonst Wortgrenze um das Token."""
    m = re.fullmatch(r"(\d+)\s*g[b]?", token)
    if m:
        # 16 -> "16", optional Leer, "g", optional "b", dann Wortgrenze:
        # trifft "16 GB", "16GB", "16G", aber nicht "16 Gaming".
        return re.compile(rf"(?<!\d){m.group(1)}\s*gb?\b", re.IGNORECASE)
    if token.isdigit():
        return re.compile(rf"(?<!\d){token}(?!\d)", re.IGNORECASE)
    if token.isalpha() and len(token) <= 3:
        return re.compile(rf"(?<![a-z]){re.escape(token)}(?![a-z])", re.IGNORECASE)
    return re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)


def _titel_passt(titel: str, tokens: list[str]) -> bool:
    """True, wenn der Produkttitel ALLE Pflicht-Tokens enthaelt. Ohne Tokens
    (z. B. reine Produktseite) gilt alles als passend."""
    if not tokens:
        return True
    return all(_token_pattern(t).search(titel or "") for t in tokens)


def _text(html_fragment: str) -> str:
    """HTML-Fragment zu reinem Text: Tags weg, Entities aufloesen, Leerraum
    zusammenfassen -- fuer die Titel-Extraktion."""
    import html as _html
    t = re.sub(r"<[^>]+>", " ", html_fragment)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


# --- Amazon: Suchtreffer (Titel + Preis je Karte) ----------------------------
def _amazon_titel(card: str) -> str:
    """Produkttitel aus einer Amazon-Trefferkarte lesen (mehrere Varianten)."""
    m = re.search(r"<h2\b[^>]*>(.*?)</h2>", card, re.DOTALL)
    if m:
        t = _text(m.group(1))
        if len(t) >= 6:
            return t
    m = re.search(r'<h2\b[^>]*aria-label="([^"]+)"', card)
    if m:
        return _text(m.group(1))
    m = re.search(r'a-size-(?:medium|base-plus)[^>]*>([^<]{8,200})</span>', card)
    return _text(m.group(1)) if m else ""


def _erster_preis(card: str) -> float | None:
    """Ersten (aktuellen) Preis einer Karte lesen -- a-offscreen, sonst whole/fraction."""
    m = re.search(r'a-offscreen">\s*([0-9.]+,[0-9]{2})', card)
    if m:
        return _preis_aus_text(m.group(1))
    m = re.search(r'a-price-whole">\s*([0-9.]+)[^<]*</span><span[^>]*a-price-fraction">\s*([0-9]{2})', card)
    if m:
        try:
            return float(m.group(1).replace(".", "") + "." + m.group(2))
        except ValueError:
            return None
    return None


def _amazon_suchtreffer(html: str) -> list[dict]:
    """Amazon-Suchseite in Treffer {titel, preis, link} zerlegen.
    Jede Trefferkarte ist an ihrer ``data-asin`` erkennbar; der Abschnitt bis
    zur naechsten ASIN enthaelt Titel und Preis dieses Artikels."""
    treffer: list[dict] = []
    marks = list(re.finditer(r'data-asin="([A-Z0-9]{10})"', html))
    gesehen: set[str] = set()
    for i, m in enumerate(marks):
        asin = m.group(1)
        if asin in gesehen:
            continue
        card = html[m.start():(marks[i + 1].start() if i + 1 < len(marks) else len(html))]
        titel, preis = _amazon_titel(card), _erster_preis(card)
        if titel and preis is not None:
            gesehen.add(asin)
            treffer.append({"titel": titel, "preis": preis,
                            "link": f"https://www.amazon.de/dp/{asin}"})
    return treffer


def _amazon_produktpreise(html: str) -> list[float]:
    """Preise einer Amazon-Produktseite (kein Titel-Filter noetig -- die Seite
    IST schon das richtige Produkt). a-offscreen deckt Buy-Box/Angebot ab."""
    return [p for p in (_preis_aus_text(x) for x in
                        re.findall(r'a-offscreen">\s*([0-9.]+,[0-9]{2})', html)) if p]


# --- Geizhals: Treffer (best-effort; derzeit meist HTTP 403) ------------------
def _geizhals_suchtreffer(html: str) -> list[dict]:
    """Geizhals-Listing in Treffer {titel, preis, link} zerlegen.
    Ohne stabile, oeffentlich abrufbare Markup-Garantie (Geizhals liefert vom
    Server derzeit 403) bewusst defensiv: der Text kurz VOR jedem Preis dient als
    Titel-Kontext fuer das Pflicht-Token-Matching. Findet sich nichts, bleibt es
    bei "kein Treffer" -- lieber nichts melden als falsch."""
    treffer: list[dict] = []
    for m in re.finditer(r'(?:gh_price[^>]*>|"price"\s*:\s*")[^0-9]*([0-9.]+,[0-9]{2})', html):
        p = _preis_aus_text(m.group(1))
        if p is None:
            continue
        kontext = _text(html[max(0, m.start() - 800):m.start()])
        treffer.append({"titel": kontext[-200:], "preis": p, "link": None})
    return treffer


def _geizhals_produktpreise(html: str) -> list[float]:
    """Preise einer Geizhals-Produktseite (kein Titel-Filter)."""
    preise = [p for p in (_preis_aus_text(x) for x in
                          re.findall(r'(?:€|&euro;|EUR)\s*([0-9.]+,[0-9]{2})|([0-9.]+,[0-9]{2})\s*(?:€|&euro;|EUR)', html)) if p]
    return preise


def _bot_blockade(html: str) -> bool:
    """Heuristik: 200er-Seite, die in Wahrheit ein Captcha/Block ist."""
    t = html.lower()
    return any(s in t for s in ("captcha", "automated access", "zur bestätigung",
                                "roboter", "api-services-support", "enter the characters"))


def _ist_produktseite(url: str) -> bool:
    """Zeigt die URL punktgenau auf ein Produkt (statt auf eine Suche)?
    Dann wird kein Titel-Filter gebraucht -- die Seite IST das Produkt."""
    u = (url or "").lower()
    if not u:
        return False
    # Suchseiten erkennbar an s?k= (Amazon) bzw. ?fs= (Geizhals).
    if "?k=" in u or "/s?" in u or "?fs=" in u or "fs=" in u:
        return False
    return "/dp/" in u or "/gp/" in u or bool(re.search(r"geizhals\.(de|eu)/a\d", u))


def _quelle_pruefen(quelle: str, parameter: dict) -> dict:
    """Eine Quelle abrufen und den niedrigsten *streng passenden* Preis bestimmen.

    Zwei Wege:
      - Feste Produkt-URL (punktgenau): Preis direkt von der Produktseite, ohne
        Titel-Filter (die Seite ist bereits das richtige Produkt).
      - Suche (ungenau): Treffer werden per Pflicht-Token am Produkttitel streng
        gefiltert; nur unter den passenden wird der niedrigste plausible Preis
        genommen. Passt keiner -> "nicht lesbar" (KEIN Alarm).

    Ehrlichkeit vor Fehlalarm: Bei Block/Captcha, HTTP-Fehler oder ohne streng
    passenden Treffer gilt die Quelle als "nicht lesbar" (``ok: False``).
    """
    suchbegriff = parameter.get("suchbegriff", "")
    url = parameter.get("url", "")
    preis_min = float(parameter.get("preis_min", 1))
    preis_max = float(parameter.get("preis_max", SCHWELLE_MAX))
    tokens = parameter.get("titel_muss_enthalten") or _default_tokens(suchbegriff)
    produktseite = _ist_produktseite(url)

    if quelle == "amazon":
        ziel = url or f"https://www.amazon.de/s?k={quote_plus(suchbegriff)}"
    elif quelle == "geizhals":
        ziel = url or f"https://geizhals.de/?fs={quote_plus(suchbegriff)}&hloc=de"
    else:  # pragma: no cover -- durch Whitelist ausgeschlossen
        return {"quelle": quelle, "ok": False, "grund": "unbekannte Quelle"}

    status, html = _abrufen(ziel)
    if status != 200 or not html or html.startswith("__fehler__:"):
        grund = f"HTTP {status}" if status else "nicht erreichbar"
        return {"quelle": quelle, "ok": False, "grund": grund, "url": ziel}
    if _bot_blockade(html):
        return {"quelle": quelle, "ok": False, "grund": "Block/Captcha (nicht lesbar)", "url": ziel}

    # --- Produktseite: punktgenau, kein Titel-Filter ---
    if produktseite:
        preise = (_amazon_produktpreise(html) if quelle == "amazon" else _geizhals_produktpreise(html))
        plausible = [p for p in preise if preis_min <= p <= preis_max]
        if not plausible:
            grund = "kein Preis im Plausibilitaetsfenster" if preise else "kein Preis gefunden"
            return {"quelle": quelle, "ok": False, "grund": grund, "url": ziel, "modus": "produkt-url"}
        return {"quelle": quelle, "ok": True, "preis": round(min(plausible), 2),
                "treffer": len(plausible), "url": ziel, "angebot_url": ziel,
                "modus": "produkt-url"}

    # --- Suche: streng ueber den Produkttitel filtern ---
    alle = (_amazon_suchtreffer(html) if quelle == "amazon" else _geizhals_suchtreffer(html))
    passend = [t for t in alle
               if preis_min <= t["preis"] <= preis_max and _titel_passt(t["titel"], tokens)]
    if not passend:
        if not alle:
            grund = "keine Treffer gelesen"
        else:
            im_fenster = [t for t in alle if preis_min <= t["preis"] <= preis_max]
            grund = ("kein streng passender Treffer (Titel-Filter)" if im_fenster
                     else "kein Preis im Plausibilitaetsfenster")
        return {"quelle": quelle, "ok": False, "grund": grund, "url": ziel,
                "gefunden": len(alle)}
    bester = min(passend, key=lambda t: t["preis"])
    return {"quelle": quelle, "ok": True, "preis": round(bester["preis"], 2),
            "treffer": len(passend), "url": ziel, "angebot_url": bester.get("link"),
            "titel": bester["titel"], "modus": "suche"}


def preis_ermitteln(parameter: dict) -> dict:
    """Ueber alle konfigurierten Quellen den niedrigsten streng passenden Preis.

    Rueckgabe:
      {"lesbar": bool, "preis": float|None, "quelle": str|None, "link": str|None,
       "detail": [...]}
    """
    detail = [_quelle_pruefen(q, parameter)
              for q in parameter.get("quellen", ["amazon", "geizhals"])]
    lesbare = [d for d in detail if d.get("ok")]
    if not lesbare:
        return {"lesbar": False, "preis": None, "quelle": None, "link": None, "detail": detail}
    beste = min(lesbare, key=lambda d: d["preis"])
    # Bester Link zum gewonnenen Angebot: konkreter Treffer-Link, sonst die
    # abgerufene Such-/Produkt-URL der Gewinner-Quelle.
    link = beste.get("angebot_url") or beste.get("url")
    return {"lesbar": True, "preis": beste["preis"], "quelle": beste["quelle"],
            "link": link, "detail": detail}


# --- Lokale Pruefungen (dienst_offline, ressource, systemd_fehler) -----------
# Jede Pruef-Funktion liefert dasselbe Format, damit Auswertung, Entprellung
# und Meldung fuer alle Typen gleich laufen:
#   {"lesbar": bool, "verletzt": bool, "wert": ..., "text": "<Meldungstext>"}
# "lesbar" False = Messung nicht moeglich -> es wird NIE gemeldet (kein
# Fehlalarm). Ein neuer Typ = eine solche Funktion + Eintrag in TYP_REGISTRY
# + Zweig in _validiere_parameter + Eintrag in TYPEN/_TYP_DEFAULTS.
HA_URL = "http://127.0.0.1:8123"
HA_TOKEN_DATEI = REPO_ROOT / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"
_cpu_vorher = None  # (gesamt, leerlauf) der letzten CPU-Messung


def _lauf(cmd: list[str], timeout: int = 8) -> tuple[int | None, str]:
    """Festes Kommando ohne Shell ausfuehren; (None, "") wenn nicht moeglich."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return None, ""


def _pruefe_dienst_offline(w: dict) -> dict:
    """Laeuft der benannte Container bzw. systemd-Dienst?"""
    name = w["parameter"]["dienst"]
    rc, out = _lauf(["docker", "inspect", "-f", "{{.State.Running}}", name])
    if rc == 0:
        laeuft = out == "true"
        return {"lesbar": True, "verletzt": not laeuft,
                "wert": "läuft" if laeuft else "gestoppt",
                "text": f"Dienst „{name}“ läuft nicht (Container gestoppt)"}
    # Kein Container dieses Namens -> als systemd-Dienst pruefen.
    rc, out = _lauf(["systemctl", "show", "-p", "LoadState", "-p", "ActiveState", "--value", name])
    if rc is None or not out:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    zeilen = out.splitlines() + ["", ""]
    geladen, aktiv = zeilen[0].strip(), zeilen[1].strip()
    if geladen == "not-found":
        return {"lesbar": True, "verletzt": True, "wert": "nicht gefunden",
                "text": f"Dienst „{name}“ nicht gefunden (weder Container noch systemd-Dienst)"}
    ok = aktiv in ("active", "activating", "reloading")
    return {"lesbar": True, "verletzt": not ok, "wert": aktiv,
            "text": f"Dienst „{name}“ läuft nicht (Zustand: {aktiv})"}


def _cpu_prozent() -> float | None:
    """CPU-Auslastung seit der letzten Messung (Dauerdienst) bzw. ueber 0,5 s."""
    global _cpu_vorher

    def lese() -> tuple[int, int]:
        werte = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
        return sum(werte), werte[3] + (werte[4] if len(werte) > 4 else 0)

    try:
        jetzt = lese()
        if _cpu_vorher is None:
            time.sleep(0.5)
            vor, jetzt = jetzt, lese()
        else:
            vor = _cpu_vorher
        _cpu_vorher = jetzt
    except (OSError, ValueError, IndexError):
        return None
    gesamt, leer = jetzt[0] - vor[0], jetzt[1] - vor[1]
    return round(100 * (1 - leer / gesamt), 1) if gesamt > 0 else None


def _ram_prozent() -> float | None:
    try:
        info = {z.split(":")[0]: int(z.split()[1]) for z in Path("/proc/meminfo").read_text().splitlines() if ":" in z}
        return round(100 * (1 - info["MemAvailable"] / info["MemTotal"]), 1)
    except (OSError, KeyError, ValueError, ZeroDivisionError):
        return None


def _gpu_prozent() -> float | None:
    rc, out = _lauf(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"])
    try:
        return float(out.splitlines()[0]) if rc == 0 and out else None
    except ValueError:
        return None


def _platte_prozent(pfad: str) -> float | None:
    try:
        u = shutil.disk_usage(pfad or "/")
        return round(100 * u.used / u.total, 1)
    except (OSError, ZeroDivisionError):
        return None


def _pruefe_ressource(w: dict) -> dict:
    """CPU/RAM/GPU/Platte in Prozent gegen die Schwelle (melden wenn darueber)."""
    p = w["parameter"]
    messwert = p["messwert"]
    wert = {"cpu": _cpu_prozent, "ram": _ram_prozent, "gpu": _gpu_prozent,
            "platte": lambda: _platte_prozent(p.get("ziel", ""))}[messwert]()
    if wert is None:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    name = {"cpu": "CPU", "ram": "Arbeitsspeicher", "gpu": "GPU",
            "platte": f"Platte {p.get('ziel') or '/'}"}[messwert]
    return {"lesbar": True, "verletzt": wert >= w["schwelle"], "wert": wert,
            "text": f"{name} bei {wert:.0f} % (Schwelle {w['schwelle']:.0f} %)"}


def _pruefe_systemd_fehler(w: dict) -> dict:
    """Gibt es fehlgeschlagene systemd-Units (ausser den ignorierten)?"""
    rc, out = _lauf(["systemctl", "--failed", "--no-legend", "--plain"])
    if rc is None:
        return {"lesbar": False, "verletzt": False, "wert": None, "text": ""}
    ignoriere = set(w["parameter"].get("ignoriere") or [])
    units = [z.split()[0] for z in out.splitlines() if z.strip()]
    units = [u for u in units if u not in ignoriere]
    mehr = f" (+{len(units) - 3} weitere)" if len(units) > 3 else ""
    return {"lesbar": True, "verletzt": bool(units), "wert": len(units),
            "text": f"{len(units)} fehlgeschlagene Dienste: {', '.join(units[:3])}{mehr}"}


def _ki_bestaetigt(w: dict, angebotstitel: str, preis: float) -> bool:
    """KI-Gegenpruefung eines Such-Treffers (dritte Schutzstufe nach Titel-
    Filter und Plausibilitaetsfenster). Das Modell antwortet nur ja/nein --
    es steuert keine URL und keine Aktion. Fail-safe: bei Unsicherheit,
    Fehler oder nicht erreichbarem Modell gilt "nein" (lieber ein Angebot
    verpasst als ein Fehlalarm)."""
    system = ("Du pruefst einen Preisalarm-Treffer und antwortest NUR mit JSON "
              '{"passt": true|false, "grund": "<kurz>"}. passt=true nur, wenn der '
              "Angebotstitel eindeutig genau das gesuchte Produkt selbst ist (kein "
              "Zubehoer, kein Bundle, keine andere Variante oder Speichergroesse) "
              "und der Preis dafuer nicht offensichtlich unplausibel ist.")
    gesucht = w["parameter"].get("suchbegriff") or w["titel"]
    nutzer = f"Gesucht: {gesucht}\nAngebotstitel: {angebotstitel[:300]}\nPreis: {preis:.2f} EUR"
    try:
        return _llm_frage(system, nutzer).get("passt") is True
    except Exception as exc:  # noqa: BLE001 -- jede Stoerung zaehlt als "nicht bestaetigt"
        sys.stderr.write(f"[alarme] KI-Gegenpruefung nicht moeglich: {str(exc)[:120]}\n")
        return False


def _pruefe_preis(w: dict) -> dict:
    """Preis lesen (Titel-Filter + Plausibilitaet), optional KI-Gegenpruefung."""
    erg = preis_ermitteln(w["parameter"])
    res = {"lesbar": erg["lesbar"], "verletzt": False, "wert": erg["preis"], "text": "",
           "quelle": erg["quelle"], "link": erg.get("link"), "detail": erg["detail"], "ki": None}
    if not erg["lesbar"] or erg["preis"] is None:
        return res
    quelle_schoen = {"amazon": "Amazon", "geizhals": "Geizhals"}.get(erg["quelle"], erg["quelle"])
    res["text"] = f"{w['titel']} für {erg['preis']:.2f} € — {quelle_schoen}"
    res["verletzt"] = erg["preis"] <= w["schwelle"]
    if res["verletzt"] and w.get("ki_gegenpruefung"):
        gewinner = next((d for d in erg["detail"] if d.get("ok") and d.get("preis") == erg["preis"]), {})
        # Nur Such-Treffer sind mehrdeutig; eine Produktseite ist punktgenau.
        if gewinner.get("modus") == "suche" and gewinner.get("titel"):
            bestaetigt = _ki_bestaetigt(w, gewinner["titel"], erg["preis"])
            res["ki"] = "bestätigt" if bestaetigt else "nicht bestätigt"
            res["verletzt"] = bestaetigt
    return res


TYP_REGISTRY = {
    "preis": _pruefe_preis,
    "dienst_offline": _pruefe_dienst_offline,
    "ressource": _pruefe_ressource,
    "systemd_fehler": _pruefe_systemd_fehler,
}
_MELDE_TITEL = {"preis": "Preisalarm", "dienst_offline": "Dienst ausgefallen",
                "ressource": "Ressourcen-Alarm", "systemd_fehler": "Dienstfehler"}


# --- Melde-Kanaele (push, voice) ---------------------------------------------
def voice_bereit() -> bool:
    ziel = str(_lies_json(VOICE_KONFIG, {}).get("ziel") or "")
    return bool(re.fullmatch(r"(assist_satellite|media_player)\.[a-z0-9_]+", ziel))


def _voice_ansage(text: str) -> dict:
    """Ansage ueber Home Assistant. Ziel steht in der nicht versionierten Datei
    config/mnemo/zugaenge/alarme-stimme.json: {"ziel": "assist_satellite.…"
    oder "media_player.…", "tts": "tts.piper"}. Ein Sprach-Satellit bekommt
    assist_satellite.announce, ein Lautsprecher tts.speak."""
    k = _lies_json(VOICE_KONFIG, {})
    ziel = str(k.get("ziel") or "")
    if not re.fullmatch(r"(assist_satellite|media_player)\.[a-z0-9_]+", ziel):
        return {"ok": False, "grund": "kein Lautsprecher konfiguriert (alarme-stimme.json)"}
    tts = str(k.get("tts") or "tts.piper")
    if not re.fullmatch(r"tts\.[a-z0-9_]+", tts):
        return {"ok": False, "grund": "tts-Angabe ungueltig"}
    if ziel.startswith("assist_satellite."):
        dienst, daten = "assist_satellite/announce", {"entity_id": ziel, "message": text}
    else:
        dienst, daten = "tts/speak", {"entity_id": tts, "media_player_entity_id": ziel, "message": text}
    try:
        token = HA_TOKEN_DATEI.read_text().strip()
        req = urllib.request.Request(
            f"{HA_URL}/api/services/{dienst}", data=json.dumps(daten).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return {"ok": r.status in (200, 201)}
    except (OSError, urllib.error.URLError) as exc:
        return {"ok": False, "grund": str(exc)[:120]}


def _melden(waechter: dict, text: str, tipp_url: str | None) -> dict:
    """Ueber die gewaehlten Kanaele melden. Fail-safe: scheitert die Ansage
    und war Push nicht ohnehin gewaehlt, geht die Meldung ersatzweise als Push
    raus -- eine Meldung geht nie still verloren, nichts stuerzt ab.

    ``tipp_url`` (bereits whitelist-geprueft) landet als ``url`` im Push: Der
    Service Worker oeffnet fremde Links in neuem Fenster, sonst die App-Seite.
    """
    titel = _MELDE_TITEL.get(waechter["typ"], "Alarm")
    kanaele = waechter.get("kanaele") or ["push"]
    ergebnis: dict = {}

    def push() -> dict:
        return push_notify.send_all(titel, text, url=(tipp_url or "/alarme"),
                                    tag=f"alarm:{waechter['id']}", urgency="high")

    if "push" in kanaele:
        ergebnis["push"] = push()
    if "voice" in kanaele:
        gesprochen = f"{titel}: {text}".replace("€", "Euro").replace("—", ",").replace("%", "Prozent")
        ergebnis["voice"] = _voice_ansage(gesprochen)
        if not ergebnis["voice"].get("ok") and "push" not in kanaele:
            ergebnis["push_ersatz"] = push()
    return ergebnis


# --- Auswertung eines Waechters ----------------------------------------------
def _ein_waechter(waechter: dict, state: dict, jetzt: float, *,
                  erzwingen: bool = False) -> bool:
    """Einen Waechter auswerten und ggf. melden; True, wenn er faellig war.
    ``erzwingen`` ignoriert das Pruefintervall (fuer "jetzt pruefen")."""
    st = state["waechter"].setdefault(waechter["id"], {})

    # Der Dauerdienst taktet alle paar Sekunden; jeder Waechter hat sein
    # eigenes Intervall (lokal kurz = fast Echtzeit, Preis hart gedrosselt).
    if not erzwingen and (jetzt - st.get("letzter_check_epoch", 0)) < waechter["intervall_sek"]:
        return False

    res = TYP_REGISTRY[waechter["typ"]](waechter)
    st.update({"letzter_check": _jetzt_iso(), "letzter_check_epoch": jetzt,
               "lesbar": res["lesbar"], "wert": res.get("wert"),
               "text": res.get("text", ""), "ki": res.get("ki")})
    if waechter["typ"] == "preis":  # Anzeige-Felder der Preis-Karte
        st.update({"letzter_preis": res.get("wert"), "letzte_quelle": res.get("quelle"),
                   "angebot_url": res.get("link"), "quellen_detail": res.get("detail", [])})

    # Soll beim Tippen auf die Benachrichtigung der Angebotslink aufgehen?
    # Nur wenn angehakt UND ein whitelist-gepruefter Link vorliegt.
    tipp_url = None
    if waechter["typ"] == "preis" and waechter.get("bei_tipp_link_oeffnen"):
        kandidat = res.get("link") or waechter["parameter"].get("url") or None
        if kandidat and _tipp_url_ok(kandidat):
            tipp_url = kandidat

    # Kernregeln: nie bei "nicht lesbar" melden; Entprellung (N Verletzungen
    # in Folge, gegen Flattern); Dedupe (erst wieder melden, wenn die Bedingung
    # zwischendurch weg war oder der Cooldown abgelaufen ist).
    if res["lesbar"] and res["verletzt"]:
        st["verletzt_folge"] = st.get("verletzt_folge", 0) + 1
        cooldown_vorbei = (jetzt - st.get("zuletzt_gemeldet_epoch", 0)) >= COOLDOWN_STUNDEN * 3600
        if st["verletzt_folge"] >= waechter.get("entprellung", 1) and (not st.get("ausgeloest") or cooldown_vorbei):
            st["letzte_meldung"] = _melden(waechter, res["text"], tipp_url)
            st["ausgeloest"] = True
            st["zuletzt_gemeldet"] = _jetzt_iso()
            st["zuletzt_gemeldet_epoch"] = jetzt
    elif res["lesbar"]:
        st["verletzt_folge"] = 0
        st["ausgeloest"] = False  # Bedingung weg -> Waechter wieder "scharf"
    return True


def pruefe_alle(erzwingen: bool = False) -> dict:
    """Alle aktiven, faelligen Waechter pruefen (Dauerdienst bzw. "jetzt pruefen")."""
    konfig = konfig_laden()
    with _lock:
        state = _state_laden()
        jetzt = time.time()
        geprueft = 0
        for w in konfig["waechter"]:
            if not w.get("aktiv"):
                continue
            try:
                validiert = validiere_waechter(w)
            except AlarmError as exc:
                sys.stderr.write(f"[alarme] Waechter uebersprungen ({w.get('id')}): {exc}\n")
                continue
            try:
                geprueft += bool(_ein_waechter(validiert, state, jetzt, erzwingen=erzwingen))
            except Exception as exc:  # noqa: BLE001 -- ein Waechter darf die anderen nicht stoppen
                sys.stderr.write(f"[alarme] Pruefung fehlgeschlagen ({w.get('id')}): {str(exc)[:160]}\n")
        if geprueft:  # nur schreiben, wenn sich etwas getan hat (Dienst taktet oft)
            _state_speichern(state)
    return {"geprueft": geprueft, "waechter_gesamt": len(konfig["waechter"])}


def dienst_schleife() -> None:
    """Dauerdienst (mnemosyneum-alarme.service): alle DIENST_TAKT_SEK schauen,
    welche Waechter faellig sind. Die Konfig wird jedes Mal frisch gelesen --
    Aenderungen aus der Kachel greifen ohne Neustart."""
    sys.stderr.write(f"[alarme] Dauerdienst gestartet (Takt {DIENST_TAKT_SEK}s)\n")
    while True:
        try:
            pruefe_alle()
        except Exception as exc:  # noqa: BLE001 -- der Dienst laeuft immer weiter
            sys.stderr.write(f"[alarme] Durchlauf fehlgeschlagen: {str(exc)[:200]}\n")
        time.sleep(DIENST_TAKT_SEK)


# --- Status fuer die Oberflaeche ---------------------------------------------
def status() -> dict:
    """Konfiguration + Laufzeitzustand + Push-/Sprach-Lage fuer die Kachel-Seite."""
    konfig = konfig_laden()
    state = _state_laden()
    abos = len(push_notify.load_subscriptions())
    waechter = []
    for w in konfig["waechter"]:
        try:  # normalisiert anzeigen (alte Konfigs: intervall_min/aktion)
            w = validiere_waechter(w)
        except AlarmError:
            pass
        st = state["waechter"].get(w.get("id"), {})
        waechter.append({**w, "zustand": {
            "letzter_check": st.get("letzter_check"),
            "letzter_preis": st.get("letzter_preis"),
            "letzte_quelle": st.get("letzte_quelle"),
            "lesbar": st.get("lesbar"),
            "wert": st.get("wert"),
            "text": st.get("text"),
            "ki": st.get("ki"),
            "angebot_url": st.get("angebot_url"),
            "ausgeloest": st.get("ausgeloest", False),
            "zuletzt_gemeldet": st.get("zuletzt_gemeldet"),
            "quellen_detail": st.get("quellen_detail", []),
        }})
    return {"waechter": waechter, "typen": list(TYPEN), "quellen": list(PREIS_QUELLEN),
            "kanaele": list(KANAELE), "ressourcen": list(RESSOURCEN),
            "voice_bereit": voice_bereit(), "push_abos": abos, "jetzt": _jetzt_iso()}


# --- Freitext -> Waechter (lokales/externes LLM, streng validiert) -----------
_LLM_SYSTEM = (
    "Du wandelst eine deutsche Alarm-Regel in GENAU EINEN strukturierten "
    "Waechter um und antwortest NUR mit JSON (keine Erklaerung). Erlaubte Typen: "
    "1) Preis faellt unter einen Wert: "
    '{"typ":"preis","titel":"<kurzer Name>","schwelle":<Euro>,'
    '"parameter":{"suchbegriff":"<Produkt>","quellen":["amazon","geizhals"],'
    '"preis_min":<Zahl>,"preis_max":<Zahl>}} '
    "(preis_min/preis_max = grobes Plausibilitaetsfenster, z. B. Haelfte und Dreifaches der Schwelle). "
    "2) Ein Container/Dienst laeuft nicht: "
    '{"typ":"dienst_offline","titel":"<Name>","parameter":{"dienst":"<Container- oder Dienstname>"}} '
    "3) Auslastung ueber einem Prozentwert (messwert = cpu, ram, gpu oder platte; "
    "bei platte optional ziel = Pfad): "
    '{"typ":"ressource","titel":"<Name>","schwelle":<Prozent>,"parameter":{"messwert":"platte","ziel":"/"}} '
    "4) Irgendein systemd-Dienst ist fehlgeschlagen: "
    '{"typ":"systemd_fehler","titel":"<Name>","parameter":{}} '
    'Zusaetzlich immer "aktiv":true und "kanaele": ["push"] fuer eine Benachrichtigung, '
    '["voice"] fuer eine gesprochene Ansage, oder beides. '
    "Laesst sich die Regel mit keinem dieser Typen abbilden, antworte "
    '{"fehler":"nicht abbildbar"}.'
)


def _externes_llm_aktiv_fuer_ask() -> dict | None:
    """Externe LLM-Konfig lesen, falls aktiv und fuer die Ask-API freigegeben."""
    k = _lies_json(EXTLLM_KONFIG, {})
    nf = (k.get("nutzen_fuer") or {})
    if k.get("aktiv") and nf.get("ask_api", True) and k.get("base_url") and k.get("api_key") and k.get("modell"):
        return k
    return None


def _llm_json(freitext: str) -> dict:
    """Freitext-Regel ans LLM geben (Deutung zu einem Waechter)."""
    return _llm_frage(_LLM_SYSTEM, f"Regel: {freitext.strip()[:500]}")


def _llm_frage(system: str, nutzer: str) -> dict:
    """System- und Nutzertext ans LLM geben und das (strikte) JSON zurueckliefern.

    Bevorzugt das externe LLM, wenn es aktiv ist (wie die Ask-API); sonst der
    lokale Ollama (qwen3:8b). Beide bekommen denselben Prompt; die Rueckgabe
    wird anschliessend serverseitig hart validiert -- das LLM darf also nur
    *vorschlagen*, niemals etwas erzwingen.
    """
    extern = _externes_llm_aktiv_fuer_ask()
    if extern:
        body = json.dumps({
            "model": extern["modell"],
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": nutzer}],
            "temperature": 0, "max_tokens": 400,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        req = urllib.request.Request(
            extern["base_url"].rstrip("/") + "/chat/completions", data=body,
            headers={"Authorization": f"Bearer {extern['api_key']}",
                     "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            antwort = json.loads(r.read().decode("utf-8"))
        inhalt = antwort["choices"][0]["message"]["content"]
    else:
        # Lokaler Ollama auf dem Host (die Job API laeuft auf dem Host).
        body = json.dumps({
            "model": "qwen3:8b",
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": nutzer}],
            "format": "json", "think": False, "stream": False,
            "options": {"temperature": 0},
        }).encode("utf-8")
        req = urllib.request.Request("http://localhost:11434/api/chat", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            antwort = json.loads(r.read().decode("utf-8"))
        inhalt = antwort["message"]["content"]
    # Das Modell liefert JSON; zur Sicherheit das erste {...} herausschneiden.
    inhalt = inhalt.strip()
    g = re.search(r"\{.*\}", inhalt, re.DOTALL)
    return json.loads(g.group(0) if g else inhalt)


def freitext_deuten(freitext: str) -> dict:
    """Freitext-Regel deuten und als validierten Waechter zurueckgeben.

    WICHTIG: Es wird NICHTS gespeichert. Die Oberflaeche zeigt die Deutung,
    der Nutzer bestaetigt (oder bearbeitet) sie und speichert erst dann ueber
    den normalen Speichern-Weg -- eine Fehldeutung legt so nie still einen
    falschen Alarm an.
    """
    freitext = (freitext or "").strip()
    if not freitext:
        raise AlarmError("Bitte eine Regel eingeben")
    try:
        roh = _llm_json(freitext)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AlarmError("Das KI-Modell ist gerade nicht erreichbar: "
                         + str(exc)[:120]) from exc
    except (ValueError, KeyError, IndexError) as exc:
        raise AlarmError("Die Antwort des Modells war nicht lesbar: "
                         + str(exc)[:120]) from exc

    if not isinstance(roh, dict) or roh.get("fehler") or not roh.get("typ"):
        raise AlarmError(
            "Daraus konnte ich keinen Alarm bilden. Unterstuetzt werden: Preis, "
            "Dienst laeuft nicht, Auslastung (CPU/RAM/GPU/Platte) und fehlgeschlagene "
            "Dienste, z. B. „Wenn RTX 5060 Ti 16GB unter 600 € dann benachrichtige "
            "mich“ oder „Wenn die Platte ueber 90 % voll ist, sag es mir“.")
    # Harte Validierung gegen die Whitelist -- gleiche Regeln wie beim Formular.
    try:
        waechter = validiere_waechter(roh)
    except AlarmError as exc:
        raise AlarmError(f"So ist die Regel nicht umsetzbar: {exc}") from exc
    return {"waechter": waechter, "deutung": _deutung_text(waechter)}


def _deutung_text(w: dict) -> str:
    """Kurzer, verstaendlicher Satz der Deutung -- zum Bestaetigen anzeigen."""
    wie = " + ".join({"push": "Benachrichtigung", "voice": "Ansage"}.get(k, k) for k in w["kanaele"])
    p = w["parameter"]
    if w["typ"] == "preis":
        quellen = " + ".join({"amazon": "Amazon", "geizhals": "Geizhals"}.get(q, q)
                             for q in p["quellen"])
        return (f"Typ Preis, Suche „{p['suchbegriff'] or p.get('url', '')}“, "
                f"Schwelle {w['schwelle']:.0f} €, Quelle {quellen}, Meldung per {wie}")
    if w["typ"] == "dienst_offline":
        return f"Typ Dienst läuft nicht, Dienst „{p['dienst']}“, Meldung per {wie}"
    if w["typ"] == "ressource":
        ziel = f" {p['ziel']}" if p.get("ziel") else ""
        return (f"Typ Auslastung, {p['messwert'].upper()}{ziel} über "
                f"{w['schwelle']:.0f} %, Meldung per {wie}")
    return f"Typ fehlgeschlagene Dienste, Meldung per {wie}"


# --- CLI (Test / manueller Lauf) ---------------------------------------------
def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "pruefen":
        print(json.dumps(pruefe_alle(erzwingen="--jetzt" in argv), ensure_ascii=False))
        return 0
    if cmd == "dienst":
        dienst_schleife()
        return 0
    if cmd == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "preis" and len(argv) > 2:
        # Schneller Realtest: alarme_manager.py preis "RTX 5060 Ti 16GB" [min] [max]
        p = {"suchbegriff": argv[2], "quellen": list(PREIS_QUELLEN),
             "preis_min": float(argv[3]) if len(argv) > 3 else 1,
             "preis_max": float(argv[4]) if len(argv) > 4 else SCHWELLE_MAX}
        print(json.dumps(preis_ermitteln(p), ensure_ascii=False, indent=2))
        return 0
    if cmd == "deuten" and len(argv) > 2:
        try:
            print(json.dumps(freitext_deuten(" ".join(argv[2:])), ensure_ascii=False, indent=2))
        except AlarmError as exc:
            print("Fehler:", exc)
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
