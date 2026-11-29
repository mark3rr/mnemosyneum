#!/usr/bin/env python3
"""Alexa-Brücke: ein eigener Alexa-Skill spricht direkt mit Mnemosyneum (ADR-0114).

WAS SIE TUT
  Ein Alexa-Skill mit eigenem HTTPS-Endpunkt ("Provision your own") schickt
  jede Äußerung als JSON hierher. Die Brücke prüft, ob die Anfrage wirklich
  von Amazon und vom eigenen Skill stammt, fragt die Wissensbasis
  (scripts/rag/core.py) und gibt eine kurze, gesprochene Antwort zurück.
  Kein AWS, keine Lambda-Funktion, keine Veröffentlichung: ein Skill im
  Entwicklungsmodus läuft auf allen Echo-Geräten des eigenen Amazon-Kontos.

WIE SIE LÄUFT
  systemd-Dienst mnemo-alexa-bruecke.service, nur auf 127.0.0.1 (Port aus der
  Konfiguration, Standard 5075), als rechteloser Wegwerf-Benutzer
  (DynamicUser). Amazon erreicht sie über einen HTTPS-Weiterleiter, z. B. den
  eigenen Webspace mit einem Tunnel -- der Server selbst braucht keine
  Portfreigabe (Wiki "Sprache über Alexa").

KONFIGURATION
  config/mnemo/alexa.json (nicht in Git, Vorlage alexa.example.json).
  systemd reicht sie als "Credential" herein ($CREDENTIALS_DIRECTORY), damit
  der rechtelose Dienst die nur für root lesbare Datei nicht selbst öffnen muss.
  Ohne skill_id nimmt die Brücke grundsätzlich nichts an.
  Optional "home_assistant": {"url": …, "token": …} -- dann gehen Fragen und
  Befehle zuerst an den eingebauten Sprachassistenten von Home Assistant
  (Assist), siehe _beantworten().

SICHERHEIT -- jede Anfrage muss ALLE Prüfungen bestehen (Amazon-Vorgabe
"Verify that the request was sent by Alexa"), sonst 400/403:
  1. Zertifikats-Adresse: https://s3.amazonaws.com/echo.api/echo-api-cert-….pem
  2. Zertifikat: gültig, ausgestellt für echo-api.amazon.com, Kette bis zu
     einer vertrauenswürdigen Wurzel (openssl verify gegen den Systemspeicher)
  3. Signatur (Kopfzeile Signature-256) über den unveränderten Inhalt
  4. Zeitstempel höchstens 150 s alt -- gegen erneutes Einspielen
  5. applicationId = eigene Skill-ID -- sonst könnte jeder fremde Skill fragen
  Dazu Schutz gegen Überlastung: Größen- und Zeitlimit je Verbindung, höchstens
  MAX_GLEICHZEITIG Anfragen, fehlgeschlagene Zertifikats-Abrufe werden gemerkt.

ZEITLIMIT
  Alexa wartet etwa 8 s. Die Antwort wird im Hintergrund berechnet; ist sie
  nach "zeitbudget_s" nicht fertig, sagt Alexa "sag einfach weiter", die
  Sitzung bleibt offen und das nächste "weiter" holt die Antwort ab.

DATENSCHUTZ
  Private Wissensobjekte (ADR-0106) werden standardmäßig nicht verwendet --
  Alexa spricht laut im Raum. Fragen und Antworten landen in keinem Protokoll.

TESTS
  python3 -m unittest alexa/bruecke/test_alexa_bruecke.py
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import Encoding

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
from rag import core  # noqa: E402

# --- Feste Werte -----------------------------------------------------------------------------
KONFIG_DATEI = REPO / "config" / "mnemo" / "alexa.json"
MAX_ALTER_S = 150                 # Amazon-Vorgabe: so alt darf eine Anfrage höchstens sein
MAX_RUMPF_BYTES = 64 * 1024       # echte Alexa-Anfragen sind wenige KB groß
VERBINDUNG_TIMEOUT_S = 15         # hält jemand eine Verbindung offen, wird sie getrennt
MAX_GLEICHZEITIG = 8              # mehr parallele Anfragen braucht ein Haushalt nie
SITZUNG_AUFHEBEN_S = 600          # so lange wartet eine Hintergrund-Antwort auf "weiter"
ZERT_NEU_LADEN_S = 3600           # Amazon-Zertifikat höchstens stündlich neu laden

# Amazons Zertifikats-Adressen haben genau diese Form; nur sie werden abgerufen.
# Strenger als die Mindestvorgabe, damit gefälschte Anfragen den Server nicht
# beliebige Dateien von s3.amazonaws.com laden lassen können.
ZERT_PFAD_MUSTER = re.compile(r"^/echo\.api/[A-Za-z0-9._-]+\.pem$")

# Fragewörter als "Träger": Für freie Fragen (AMAZON.SearchQuery) verlangt
# Amazon im Sprachmodell ein Wort VOR dem Platzhalter und liefert nur den Rest.
# Deshalb gibt es je Fragewort einen eigenen Intent (Frage_<schlüssel>), und
# die Brücke setzt die Frage wieder zusammen: "was" + "ist das Mnemosyneum".
# Diese Liste ist die einzige Quelle; alexa/skill-package/erzeugen.py liest sie.
TRAEGER = {
    "was": "was", "wie": "wie", "wer": "wer", "wo": "wo", "wann": "wann", "warum": "warum",
    "wieso": "wieso", "weshalb": "weshalb", "welche": "welche", "welcher": "welcher",
    "welches": "welches", "wieviel": "wie viel", "erzaehl": "erzähl", "erklaer": "erklär",
    "kannst": "kannst", "gibt": "gibt", "ist": "ist", "sind": "sind", "hat": "hat",
    "habe": "habe", "frage": "",    # "frage …", "sag mir …": Trägerphrase ohne eigene Bedeutung
    # "Alexa, frage Mnemo nach der Temperatur im Bad": ohne "nach" landete das
    # bei "nicht verstanden" (Test 14.11.2026). Bleibt Teil der Frage, Home
    # Assistant kennt die Kurzform ("[nach] [der] temperatur im {area}").
    "nach": "nach",
    # Alexa schluckt das "nach" in "frage Mnemo nach der Temperatur …" als
    # Bindewort -- beim Skill kommt "der Temperatur …" an. Deshalb dürfen Fragen
    # auch mit einem Artikel beginnen; der Artikel fällt weg, Home Assistant
    # versteht "temperatur im {area}" (Test 14.11.2026).
    "artikel": "",
    # Befehle für Home Assistant ("schalte das Licht im Wohnzimmer ein")
    "schalte": "schalte", "mach": "mach", "stelle": "stelle", "dimme": "dimme", "setze": "setze",
    "aktiviere": "aktiviere", "deaktiviere": "deaktiviere",
    # Eigene Sprachbefehle (z. B. "drucke den Kalender"): die Zuordnung zum
    # auszuführenden Kommando steht privat in sprachbefehle.json (siehe unten).
    "drucke": "drucke", "druck": "druck",
}

# Bei diesen Wörtern ist klar: ein Befehl ans Haus. Findet Home Assistant das
# Gerät nicht, wird sein Hinweis vorgelesen ("kein Licht im Bad gefunden")
# statt die Wissensbasis zu befragen, die dazu nichts Sinnvolles weiß.
BEFEHLSWOERTER = {"schalte", "mach", "stelle", "dimme", "setze", "aktiviere", "deaktiviere"}
HA_TIMEOUT_S = 4                  # Assist antwortet in Millisekunden; länger heißt: hängt
BEREICHE_NEU_LADEN_S = 600        # Raumnamen aus Home Assistant höchstens alle 10 min holen

# Wortanfänge, an denen eine Frage als "Hausfrage" erkannt wird (zusammen mit
# den Befehlswörtern und den Raumnamen aus Home Assistant). Nötig, weil Assist
# selbst keine brauchbare Weiche ist: er antwortet auf "Wer ist Albert Einstein?"
# mit "Keins" und meldet für Wissensfragen denselben Fehler wie für Hausfragen
# (getestet 14.11.2026). Wortanfänge, damit "Lichter" zu "licht" passt.
HAUSWOERTER = (
    "licht", "lampe", "leuchte", "temperatur", "warm", "kalt", "grad", "heiz", "thermostat",
    "feucht", "luftfeucht", "steckdose", "schalter", "rollladen", "rollo", "jalousie", "fenster",
    "tür", "garage", "sensor", "ventilator", "lüft", "klima", "strom", "verbrauch", "fernseher",
)


# --- Konfiguration ---------------------------------------------------------------------------
def konfig() -> dict:
    """Einstellungen mit Standardwerten. Unter systemd liegt die Datei im
    Credentials-Ordner (nur dieser Dienst kann sie lesen), sonst im Repo."""
    ordner = os.environ.get("CREDENTIALS_DIRECTORY")
    datei = Path(ordner) / "alexa.json" if ordner else KONFIG_DATEI
    try:
        roh = json.loads(datei.read_text())
    except (OSError, ValueError):
        roh = {}
    return {
        "skill_id": roh.get("skill_id", ""),
        "port": int(roh.get("port", 5075)),
        "privat": bool(roh.get("privat", False)),
        "zeitbudget_s": float(roh.get("zeitbudget_s", 6.0)),
        "home_assistant": roh.get("home_assistant") or {},
    }


# --- Echtheit der Anfrage prüfen ---------------------------------------------------------------
class Ungueltig(Exception):
    """Die Anfrage stammt nicht nachweislich von Alexa bzw. vom eigenen Skill."""


_gepruefte_zertifikate: dict[str, tuple[x509.Certificate, float]] = {}   # Adresse -> (Zertifikat, gültig bis)
_fehlgeschlagene_adressen: dict[str, float] = {}                          # Adresse -> nicht erneut versuchen bis
_zertifikat_sperre = threading.Lock()


def _url_pruefen(url: str) -> None:
    """Prüfung 1: Nur Amazons eigene Zertifikats-Adressen sind erlaubt."""
    teile = urlsplit(url)
    # ".." im Pfad auflösen, sonst käme "/echo.api/../fremd.pem" durch
    pfad = os.path.normpath(teile.path) if teile.path else ""
    ist_amazon = (teile.scheme.lower() == "https"
                  and (teile.hostname or "").lower() == "s3.amazonaws.com"
                  and teile.port in (None, 443)
                  and pfad.startswith("/echo.api/"))
    if not ist_amazon:
        raise Ungueltig("Zertifikats-Adresse")


def _pem_kette_zerlegen(pem: bytes) -> list[x509.Certificate]:
    """PEM-Datei mit mehreren Zertifikaten in Einzelzertifikate zerlegen.
    (load_pem_x509_certificates gibt es erst ab cryptography 39, Debian 12 hat 38.)"""
    anfang, ende = b"-----BEGIN CERTIFICATE-----", b"-----END CERTIFICATE-----"
    bloecke = [anfang + teil.split(ende)[0] + ende + b"\n" for teil in pem.split(anfang)[1:]]
    return [x509.load_pem_x509_certificate(block) for block in bloecke]


def _als_utc(zeitpunkt: datetime) -> datetime:
    return zeitpunkt.replace(tzinfo=timezone.utc)


def _kette_pruefen(kette: list[x509.Certificate]) -> None:
    """Prüfung 2: gültig, für echo-api.amazon.com, Kette bis zu einer Wurzel."""
    blatt = kette[0]
    jetzt = datetime.now(timezone.utc)
    if not _als_utc(blatt.not_valid_before) <= jetzt <= _als_utc(blatt.not_valid_after):
        raise Ungueltig("Zertifikat abgelaufen")
    namen = blatt.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if "echo-api.amazon.com" not in namen.get_values_for_type(x509.DNSName):
        raise Ungueltig("Zertifikat nicht für echo-api.amazon.com")
    # Die Vertrauenskette prüft openssl gegen die Wurzelzertifikate des Systems --
    # das ist erprobter als eine eigene Implementierung.
    with tempfile.TemporaryDirectory() as tmp:
        blatt_datei, zwischen_datei = Path(tmp) / "blatt.pem", Path(tmp) / "zwischen.pem"
        blatt_datei.write_bytes(blatt.public_bytes(Encoding.PEM))
        zwischen_datei.write_bytes(b"".join(z.public_bytes(Encoding.PEM) for z in kette[1:]))
        ergebnis = subprocess.run(["openssl", "verify", "-CApath", "/etc/ssl/certs",
                                   "-untrusted", str(zwischen_datei), str(blatt_datei)],
                                  capture_output=True, text=True, timeout=10)
    if ergebnis.returncode != 0:
        raise Ungueltig("Zertifikatskette")


def _zertifikat(url: str) -> x509.Certificate:
    """Geprüftes Amazon-Zertifikat zur Adresse. Wird zwischengespeichert, und
    fehlgeschlagene Adressen werden eine Stunde lang nicht erneut abgerufen --
    so kann niemand den Server mit gefälschten Anfragen Dateien laden lassen."""
    with _zertifikat_sperre:
        gemerkt = _gepruefte_zertifikate.get(url)
        if gemerkt and gemerkt[1] > time.time():
            return gemerkt[0]
        if _fehlgeschlagene_adressen.get(url, 0) > time.time():
            raise Ungueltig("Zertifikats-Adresse schlug kürzlich fehl")
    _url_pruefen(url)
    if not ZERT_PFAD_MUSTER.match(urlsplit(url).path):
        raise Ungueltig("Zertifikats-Dateiname")
    try:
        with urllib.request.urlopen(url, timeout=5) as antwort:
            kette = _pem_kette_zerlegen(antwort.read(64 * 1024))
        if not kette:
            raise Ungueltig("keine Zertifikate")
        _kette_pruefen(kette)
    except Exception:
        with _zertifikat_sperre:
            _fehlgeschlagene_adressen[url] = time.time() + ZERT_NEU_LADEN_S
        raise
    gueltig_bis = min(time.time() + ZERT_NEU_LADEN_S, _als_utc(kette[0].not_valid_after).timestamp())
    with _zertifikat_sperre:
        _gepruefte_zertifikate[url] = (kette[0], gueltig_bis)
    return kette[0]


def _skill_id_der_anfrage(daten: dict) -> str | None:
    """Die Skill-ID steht im Kontext, bei älteren Anfragen nur in der Sitzung."""
    aus_kontext = daten.get("context", {}).get("System", {}).get("application", {}).get("applicationId")
    aus_sitzung = daten.get("session", {}).get("application", {}).get("applicationId")
    return aus_kontext or aus_sitzung


def echtheit_pruefen(kopfzeilen: dict, rumpf: bytes, daten: dict, eigene_skill_id: str) -> None:
    """Alle fünf Prüfungen; wirft Ungueltig bei der ersten Abweichung.
    kopfzeilen: Namen in Kleinbuchstaben."""
    if not eigene_skill_id:
        raise Ungueltig("keine Skill-ID konfiguriert")
    zert_url = kopfzeilen.get("signaturecertchainurl", "")
    signatur = kopfzeilen.get("signature-256", "")
    if not zert_url or not signatur:
        raise Ungueltig("Signatur fehlt")
    # Prüfung 1-3: Zertifikat holen/prüfen, dann die Signatur über den Rohinhalt
    try:
        oeffentlicher_schluessel = _zertifikat(zert_url).public_key()
        oeffentlicher_schluessel.verify(base64.b64decode(signatur), rumpf, padding.PKCS1v15(), hashes.SHA256())
    except Ungueltig:
        raise
    except Exception as fehler:  # noqa: BLE001 -- jede Abweichung bei der Kryptografie heißt: ungültig
        raise Ungueltig(f"Signatur ({type(fehler).__name__})") from fehler
    # Prüfung 4: frisch?
    gesendet = datetime.fromisoformat(daten.get("request", {}).get("timestamp", "").replace("Z", "+00:00"))
    if abs((datetime.now(timezone.utc) - gesendet).total_seconds()) > MAX_ALTER_S:
        raise Ungueltig("Zeitstempel")
    # Prüfung 5: der eigene Skill?
    if _skill_id_der_anfrage(daten) != eigene_skill_id:
        raise Ungueltig("fremder Skill")


# --- Antworten erzeugen ---------------------------------------------------------------------
_rechner = ThreadPoolExecutor(max_workers=2)        # die Grafikkarte schafft ohnehin nur eine Antwort zügig
_offene_antworten: dict[str, tuple[Future, float]] = {}   # Sitzung -> (Antwort im Hintergrund, Startzeit)


def ganze_saetze(text: str) -> str:
    """Auf den letzten vollständigen Satz kürzen. Die Längengrenze (max_tokens)
    schneidet sonst mitten im Satz ab ("Im Gegensatz zu …", erster Test
    14.11.2026). Ohne erkennbares Satzende bleibt der Text unverändert."""
    text = text.strip()
    if not text or text[-1] in ".!?":
        return text
    letztes_satzende = max(text.rfind(zeichen) for zeichen in (". ", "! ", "? "))
    return text[:letztes_satzende + 1] if letztes_satzende > 0 else text


# Füllwörter am Satzanfang, die nur Alexa-Höflichkeit sind ("frage nach der
# Temperatur …"). Assist versteht den Satz ohne sie; mit ihnen hielt er
# "luftfeuchtigkeit im badezimmer" für einen Raumnamen (Test 14.11.2026).
FUELLWOERTER_ANFANG = re.compile(r"^(?:(?:frage|frag|sag mir|ich möchte wissen|bitte)\s+)+", re.IGNORECASE)


def fuer_assist(frage: str) -> str:
    """Satz für Home Assistant aufbereiten: Füllwörter vorn weg."""
    return FUELLWOERTER_ANFANG.sub("", frage.strip()) or frage


def _home_assistant_fragen(frage: str, ha: dict) -> tuple[str, str] | None:
    """Satz an den eingebauten Sprachassistenten von Home Assistant (Assist)
    geben. Liefert (Antwortart, gesprochener Text) oder None, wenn Home
    Assistant nicht eingerichtet oder nicht erreichbar ist.
    Antwortarten: "action_done" (geschaltet), "query_answer" (Zustand
    abgefragt), "error" (nicht verstanden / Gerät nicht gefunden).
    Bewusst der eingebaute Agent (conversation.home_assistant), nicht der
    Standard-Agent -- der könnte die Mnemosyneum-Wissensbasis selbst sein."""
    if not ha.get("url") or not ha.get("token"):
        return None
    anfrage = urllib.request.Request(
        ha["url"].rstrip("/") + "/api/conversation/process", method="POST",
        data=json.dumps({"text": fuer_assist(frage), "language": "de",
                         "agent_id": "conversation.home_assistant"}).encode(),
        headers={"Authorization": f"Bearer {ha['token']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=HA_TIMEOUT_S) as antwort:
            ergebnis = json.load(antwort)["response"]
        return ergebnis["response_type"], ergebnis["speech"]["plain"]["speech"]
    except Exception:  # noqa: BLE001 -- ohne Home Assistant weiter mit der Wissensbasis
        return None


_bereiche_zwischenspeicher: dict = {"namen": [], "geladen": 0.0}


def _bereiche(ha: dict) -> list[str]:
    """Raumnamen aus Home Assistant (klein geschrieben), alle 10 min neu --
    so werden neue Räume ohne Änderung an der Brücke erkannt."""
    if time.time() - _bereiche_zwischenspeicher["geladen"] < BEREICHE_NEU_LADEN_S:
        return _bereiche_zwischenspeicher["namen"]
    anfrage = urllib.request.Request(
        ha["url"].rstrip("/") + "/api/template", method="POST",
        data=json.dumps({"template": "{{ areas() | map('area_name') | join('|') }}"}).encode(),
        headers={"Authorization": f"Bearer {ha['token']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=HA_TIMEOUT_S) as antwort:
            namen = [n.strip().lower() for n in antwort.read().decode().split("|") if n.strip()]
        _bereiche_zwischenspeicher.update(namen=namen, geladen=time.time())
    except Exception:  # noqa: BLE001 -- dann eben ohne Raumnamen (Haus-/Befehlswörter greifen weiter)
        pass
    return _bereiche_zwischenspeicher["namen"]


def ist_hausfrage(frage: str, fragewort: str, bereiche: list[str]) -> bool:
    """Geht es ums Zuhause? Befehlswort, Raumname oder Gerätewort in der Frage."""
    if fragewort in BEFEHLSWOERTER:
        return True
    text = frage.lower()
    if any(bereich in text for bereich in bereiche):
        return True
    return any(wort.startswith(HAUSWOERTER) for wort in re.findall(r"\w+", text))


# --- Eigene Sprachbefehle (generisch; die konkrete Zuordnung ist privat) -----
# Erlaubt, per Sprache ein hinterlegtes Kommando auszulösen. Die Zuordnung
# Stichwörter -> Kommando steht in einer PRIVATEN Datei, die nicht ins
# Installationspaket gehört: config/mnemo/zugaenge/sprachbefehle.json. Format
# (eine Liste von Einträgen):
#   [{"stichwoerter": ["<wort1>", "<wort2>"],   # alle müssen vorkommen
#     "befehl": ["python3", "scripts/<dein-skript>.py"],
#     "antwort": "Erledigt."}]
# Dafür muss das Anfangswort (z. B. "drucke") im Alexa-Sprachmodell als
# Träger stehen (TRAEGER oben, dann erzeugen.py). So bleibt die Möglichkeit im
# Paket, die konkreten (privaten) Befehle nicht.
SPRACHBEFEHLE_DATEI = REPO / "config" / "mnemo" / "zugaenge" / "sprachbefehle.json"


def _eigene_befehle() -> list[dict]:
    try:
        return json.loads(SPRACHBEFEHLE_DATEI.read_text())
    except (OSError, ValueError):
        return []


def _passender_befehl(frage: str) -> dict | None:
    """Erster eigener Befehl, dessen Stichwörter alle in der Frage vorkommen."""
    text = frage.lower()
    for b in _eigene_befehle():
        woerter = [w.lower() for w in b.get("stichwoerter", [])]
        if woerter and all(w in text for w in woerter):
            return b
    return None


def _befehl_ausfuehren(b: dict) -> None:
    """Hinterlegtes Kommando im Hintergrund ausführen; Fehler nur protokollieren
    (im Raum wird nie eine technische Meldung vorgelesen)."""
    try:
        subprocess.run(b["befehl"], cwd=str(REPO), capture_output=True, timeout=b.get("timeout_s", 30))
    except Exception as exc:  # noqa: BLE001
        print(f"[alexa] Eigener Befehl fehlgeschlagen: {type(exc).__name__}", flush=True)


def _beantworten(frage: str, fragewort: str, cfg: dict) -> str:
    """Wer antwortet?
      - eigener Sprachbefehl (sprachbefehle.json) -> Kommando ausführen
      - Hausfrage (siehe ist_hausfrage) -> Home Assistant, dessen Antwort gilt
        immer -- auch "kein Sensor gefunden". Die Wissensbasis würde sonst alte
        Werte aus Dokumenten vorlesen ("22 Grad", erster Test 14.11.2026).
      - alles andere                    -> Wissensbasis
    Ohne eingerichtetes Home Assistant geht alles an die Wissensbasis."""
    befehl = _passender_befehl(frage)
    if befehl:
        threading.Thread(target=_befehl_ausfuehren, args=(befehl,), daemon=True).start()
        return befehl.get("antwort", "Erledigt.")
    ha = cfg.get("home_assistant") or {}
    if ha.get("url") and ha.get("token") and ist_hausfrage(frage, fragewort, _bereiche(ha)):
        assist = _home_assistant_fragen(frage, ha)
        if assist is None:
            return "Home Assistant ist gerade nicht erreichbar."
        return assist[1]
    return _frage_beantworten(frage, cfg["privat"])


def _frage_beantworten(frage: str, privat: bool) -> str:
    """Eine Frage an die Wissensbasis. Kurz halten: weniger Wissen im Prompt
    und eine Längengrenze machen die Antwort schnell genug für Alexa."""
    try:
        # kurz=True: gemeinsame Kurzantwort-Einstellung aller Sprachwege (core.KURZ)
        ergebnis = core.answer(frage, spoken=True, include_private=privat, kurz=True)
        return ganze_saetze(ergebnis["answer"]) or "Dazu habe ich keine Antwort gefunden."
    except Exception:  # noqa: BLE001 -- im Raum wird nie eine technische Fehlermeldung vorgelesen
        return "Entschuldige, gerade kann ich die Wissensbasis nicht erreichen."


def _sprechen(text: str, sitzung_offen: bool = True, nachfrage: str = "Noch eine Frage?") -> dict:
    """Antwort im Alexa-Format. Bei offener Sitzung hört Alexa danach weiter zu."""
    antwort = {"outputSpeech": {"type": "PlainText", "text": text[:7000]},
               "shouldEndSession": not sitzung_offen}
    if sitzung_offen:
        antwort["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": nachfrage}}
    return {"version": "1.0", "response": antwort}


def _antwort_abholen(sitzung: str, wartezeit_s: float) -> dict:
    """Auf die Hintergrund-Antwort warten -- höchstens wartezeit_s, dann "weiter"."""
    zukunft, _ = _offene_antworten[sitzung]
    try:
        text = zukunft.result(timeout=wartezeit_s)
    except TimeoutError:
        return _sprechen("Ich brauche noch einen Moment. Sag einfach weiter.",
                         nachfrage="Sag weiter, dann erzähle ich es dir.")
    _offene_antworten.pop(sitzung, None)
    # Home-Assistant-Meldungen enden teils ohne Punkt -- sonst klingt es wie ein Satz
    satz = text if text.rstrip()[-1:] in (".", "!", "?") else text.rstrip() + "."
    return _sprechen(satz + " Noch eine Frage?")


def _alte_sitzungen_vergessen() -> None:
    grenze = time.time() - SITZUNG_AUFHEBEN_S
    for sitzung in [s for s, (_, start) in _offene_antworten.items() if start < grenze]:
        _offene_antworten.pop(sitzung, None)


def verarbeiten(daten: dict, cfg: dict) -> dict:
    """Eine geprüfte Alexa-Anfrage beantworten (Start, Frage, weiter, Hilfe, Stopp)."""
    anfrage = daten.get("request", {})
    art = anfrage.get("type")
    sitzung = daten.get("session", {}).get("sessionId", "")
    _alte_sitzungen_vergessen()

    if art == "LaunchRequest":
        return _sprechen("Hallo, hier ist Mnemosyneum. Was möchtest du wissen?", nachfrage="Frag mich einfach etwas.")
    if art == "SessionEndedRequest":
        _offene_antworten.pop(sitzung, None)
        return {"version": "1.0", "response": {}}
    if art != "IntentRequest":
        return _sprechen("Das habe ich nicht verstanden.", sitzung_offen=False)

    intent = anfrage.get("intent", {})
    name = intent.get("name", "")
    # Nur den Namen der erkannten Absicht protokollieren (z. B. "Frage_nach"),
    # nie den Inhalt -- reicht, um zu sehen, ob Alexa das Sprachmodell nutzt.
    print(f"[alexa] Absicht: {name}", flush=True)
    if name in ("AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NoIntent"):
        _offene_antworten.pop(sitzung, None)
        return _sprechen("Bis bald.", sitzung_offen=False)
    if name == "AMAZON.HelpIntent":
        return _sprechen("Frag mich etwas aus deiner Wissensbasis, zum Beispiel: was ist das Mnemosyneum. "
                         "Oder steuere dein Zuhause: schalte das Licht im Wohnzimmer ein.")
    if name in ("WeiterIntent", "AMAZON.YesIntent", "AMAZON.ResumeIntent"):
        if sitzung in _offene_antworten:
            return _antwort_abholen(sitzung, cfg["zeitbudget_s"])
        return _sprechen("Was möchtest du wissen?")
    if name.startswith("Frage_"):
        rest = (intent.get("slots", {}).get("frage", {}) or {}).get("value", "").strip()
        if not rest:
            return _sprechen("Ich habe die Frage nicht verstanden. Bitte noch einmal.")
        fragewort = TRAEGER.get(name.removeprefix("Frage_"), "")
        frage = f"{fragewort} {rest}".strip()
        _offene_antworten[sitzung] = (_rechner.submit(_beantworten, frage, fragewort, cfg), time.time())
        return _antwort_abholen(sitzung, cfg["zeitbudget_s"])
    # Meist AMAZON.FallbackIntent: kein Eintrag im Sprachmodell passte -- also
    # sagen, womit eine Frage beginnen muss, statt nur "nicht verstanden".
    return _sprechen("Das habe ich nicht verstanden. Beginne die Frage mit was, wie, wer oder nach, "
                     "zum Beispiel: wie warm ist es im Badezimmer. Oder steuere mit schalte oder mach.")


# --- HTTP-Schnittstelle ---------------------------------------------------------------------
_plaetze = threading.BoundedSemaphore(MAX_GLEICHZEITIG)


class AlexaHandler(BaseHTTPRequestHandler):
    server_version = "mnemo-alexa"
    timeout = VERBINDUNG_TIMEOUT_S          # langsame oder hängende Verbindungen trennen

    def do_POST(self) -> None:  # noqa: N802 -- Name von http.server vorgegeben
        if not _plaetze.acquire(blocking=False):
            return self._senden(503, {"fehler": "ausgelastet"})
        try:
            self._anfrage_bearbeiten()
        finally:
            _plaetze.release()

    def _anfrage_bearbeiten(self) -> None:
        laenge = int(self.headers.get("Content-Length") or 0)
        if not 0 < laenge <= MAX_RUMPF_BYTES:
            return self._senden(400, {"fehler": "Rumpf"})
        rumpf = self.rfile.read(laenge)
        cfg = konfig()
        try:
            daten = json.loads(rumpf)
            kopfzeilen = {name.lower(): wert for name, wert in self.headers.items()}
            echtheit_pruefen(kopfzeilen, rumpf, daten, cfg["skill_id"])
        except Ungueltig as grund:
            self.log_message("abgewiesen: %s", grund)
            return self._senden(403, {"fehler": "nicht von Alexa"})
        except (ValueError, KeyError, AttributeError):
            return self._senden(400, {"fehler": "ungültig"})
        self._senden(200, verarbeiten(daten, cfg))

    def do_GET(self) -> None:  # noqa: N802
        # Erreichbarkeitstest für Wiki/Fehlersuche; verrät nichts außer "läuft"
        self._senden(200, {"status": "ok", "dienst": "mnemo-alexa-bruecke"})

    def _senden(self, status: int, daten: dict) -> None:
        roh = json.dumps(daten, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json;charset=UTF-8")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def log_message(self, fmt: str, *args) -> None:
        # Nur Ereignisse ("angenommen/abgewiesen"), nie Fragen oder Antworten
        print("[alexa] " + fmt % args, flush=True)



def main() -> int:
    cfg = konfig()
    if not cfg["skill_id"]:
        print("[alexa] keine skill_id konfiguriert -- die Brücke nimmt nichts an", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", cfg["port"]), AlexaHandler)
    server.daemon_threads = True    # hängende Verbindungen blockieren das Beenden nicht
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
