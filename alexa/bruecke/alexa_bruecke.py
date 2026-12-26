#!/usr/bin/env python3
"""Alexa bridge: a custom Alexa skill talks directly to Mnemosyneum (ADR-0114).

WHAT IT DOES
  An Alexa skill with its own HTTPS endpoint ("Provision your own") sends
  every utterance here as JSON. The bridge checks that the request really
  comes from Amazon and from our own skill, queries the knowledge base
  (scripts/rag/core.py) and returns a short spoken answer.
  No AWS, no Lambda function, no publication: a skill in development
  mode runs on all Echo devices of the owner's Amazon account.

HOW IT RUNS
  systemd service mnemo-alexa-bruecke.service, on 127.0.0.1 only (port from
  the configuration, default 5075), as an unprivileged throwaway user
  (DynamicUser). Amazon reaches it through an HTTPS forwarder, e.g. your
  own webspace with a tunnel -- the server itself needs no port
  forwarding (wiki "Sprache über Alexa").

CONFIGURATION
  config/mnemo/alexa.json (not in Git, template alexa.example.json).
  systemd passes it in as a "credential" ($CREDENTIALS_DIRECTORY), so the
  unprivileged service never has to open the root-only file itself.
  Without skill_id the bridge accepts nothing at all.
  Optional "home_assistant": {"url": …, "token": …} -- questions and
  commands then go to Home Assistant's built-in voice assistant first
  (Assist), see _beantworten().

SECURITY -- every request must pass ALL checks (Amazon requirement
"Verify that the request was sent by Alexa"), otherwise 400/403:
  1. Certificate URL: https://s3.amazonaws.com/echo.api/echo-api-cert-….pem
  2. Certificate: valid, issued for echo-api.amazon.com, chain up to
     a trusted root (openssl verify against the system store)
  3. Signature (header Signature-256) over the unmodified body
  4. Timestamp at most 150 s old -- against replay
  5. applicationId = our own skill ID -- otherwise any foreign skill could ask
  Plus overload protection: size and time limit per connection, at most
  MAX_GLEICHZEITIG requests, failed certificate downloads are remembered.

TIME LIMIT
  Alexa waits about 8 s. The answer is computed in the background; if it is
  not ready after "zeitbudget_s", Alexa says "sag einfach weiter", the
  session stays open and the next "weiter" fetches the answer.

PRIVACY
  Private knowledge objects (ADR-0106) are not used by default --
  Alexa speaks out loud in the room. Questions and answers are never logged.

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

# --- Constants -------------------------------------------------------------------------------
KONFIG_DATEI = REPO / "config" / "mnemo" / "alexa.json"
MAX_ALTER_S = 150                 # Amazon requirement: maximum age of a request
MAX_RUMPF_BYTES = 64 * 1024       # real Alexa requests are a few KB
VERBINDUNG_TIMEOUT_S = 15         # a connection held open longer is closed
MAX_GLEICHZEITIG = 8              # a household never needs more parallel requests
SITZUNG_AUFHEBEN_S = 600          # how long a background answer waits for "weiter"
ZERT_NEU_LADEN_S = 3600           # reload the Amazon certificate at most hourly

# Amazon's certificate URLs have exactly this form; only those are fetched.
# Stricter than the minimum requirement, so forged requests cannot make the
# server download arbitrary files from s3.amazonaws.com.
ZERT_PFAD_MUSTER = re.compile(r"^/echo\.api/[A-Za-z0-9._-]+\.pem$")

# Question words as "carriers": for free-form questions (AMAZON.SearchQuery)
# Amazon requires a word BEFORE the slot in the voice model and delivers only the rest.
# Hence one intent per question word (Frage_<key>), and the bridge
# reassembles the question: "was" + "ist das Mnemosyneum".
# This list is the single source; alexa/skill-package/erzeugen.py reads it.
TRAEGER = {
    "was": "was", "wie": "wie", "wer": "wer", "wo": "wo", "wann": "wann", "warum": "warum",
    "wieso": "wieso", "weshalb": "weshalb", "welche": "welche", "welcher": "welcher",
    "welches": "welches", "wieviel": "wie viel", "erzaehl": "erzähl", "erklaer": "erklär",
    "kannst": "kannst", "gibt": "gibt", "ist": "ist", "sind": "sind", "hat": "hat",
    "habe": "habe", "frage": "",    # "frage …", "sag mir …": carrier phrase without meaning of its own
    # "Alexa, frage Mnemo nach der Temperatur im Bad": without "nach" this ended
    # up as "not understood" (test 2026-11-14). Stays part of the question; Home
    # Assistant knows the short form ("[nach] [der] temperatur im {area}").
    "nach": "nach",
    # Alexa swallows the "nach" in "frage Mnemo nach der Temperatur …" as a
    # conjunction -- the skill receives "der Temperatur …". So questions may
    # also start with an article; the article is dropped, Home Assistant
    # understands "temperatur im {area}" (test 2026-11-14).
    "artikel": "",
    # Commands for Home Assistant ("schalte das Licht im Wohnzimmer ein")
    "schalte": "schalte", "mach": "mach", "stelle": "stelle", "dimme": "dimme", "setze": "setze",
    "aktiviere": "aktiviere", "deaktiviere": "deaktiviere",
    # Custom voice commands (e.g. "drucke den Kalender"): the mapping to the
    # command to run is kept privately in sprachbefehle.json (see below).
    "drucke": "drucke", "druck": "druck",
}

# With these words it is clear: a command to the house. If Home Assistant
# can't find the device, its message is read out ("kein Licht im Bad gefunden")
# instead of asking the knowledge base, which knows nothing useful about it.
BEFEHLSWOERTER = {"schalte", "mach", "stelle", "dimme", "setze", "aktiviere", "deaktiviere"}
HA_TIMEOUT_S = 4                  # Assist answers in milliseconds; longer means: stuck
BEREICHE_NEU_LADEN_S = 600        # fetch room names from Home Assistant at most every 10 min

# Word beginnings that mark a question as a "house question" (together with
# the command words and the room names from Home Assistant). Needed because
# Assist itself is no usable switch: it answers "Wer ist Albert Einstein?"
# with "Keins" and reports the same error for knowledge questions as for house
# questions (tested 2026-11-14). Word beginnings, so "Lichter" matches "licht".
HAUSWOERTER = (
    "licht", "lampe", "leuchte", "temperatur", "warm", "kalt", "grad", "heiz", "thermostat",
    "feucht", "luftfeucht", "steckdose", "schalter", "rollladen", "rollo", "jalousie", "fenster",
    "tür", "garage", "sensor", "ventilator", "lüft", "klima", "strom", "verbrauch", "fernseher",
)


# --- Configuration ---------------------------------------------------------------------------
def konfig() -> dict:
    """Settings with defaults. Under systemd the file lives in the
    credentials folder (only this service can read it), otherwise in the repo."""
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


# --- Verify the request is genuine -------------------------------------------------------------
class Ungueltig(Exception):
    """The request does not provably come from Alexa or from our own skill."""


_gepruefte_zertifikate: dict[str, tuple[x509.Certificate, float]] = {}   # URL -> (certificate, valid until)
_fehlgeschlagene_adressen: dict[str, float] = {}                          # URL -> do not retry until
_zertifikat_sperre = threading.Lock()


def _url_pruefen(url: str) -> None:
    """Check 1: only Amazon's own certificate URLs are allowed."""
    teile = urlsplit(url)
    # resolve ".." in the path, otherwise "/echo.api/../fremd.pem" would pass
    pfad = os.path.normpath(teile.path) if teile.path else ""
    ist_amazon = (teile.scheme.lower() == "https"
                  and (teile.hostname or "").lower() == "s3.amazonaws.com"
                  and teile.port in (None, 443)
                  and pfad.startswith("/echo.api/"))
    if not ist_amazon:
        raise Ungueltig("Zertifikats-Adresse")


def _pem_kette_zerlegen(pem: bytes) -> list[x509.Certificate]:
    """Split a PEM file with several certificates into single certificates.
    (load_pem_x509_certificates only exists from cryptography 39; Debian 12 has 38.)"""
    anfang, ende = b"-----BEGIN CERTIFICATE-----", b"-----END CERTIFICATE-----"
    bloecke = [anfang + teil.split(ende)[0] + ende + b"\n" for teil in pem.split(anfang)[1:]]
    return [x509.load_pem_x509_certificate(block) for block in bloecke]


def _als_utc(zeitpunkt: datetime) -> datetime:
    return zeitpunkt.replace(tzinfo=timezone.utc)


def _kette_pruefen(kette: list[x509.Certificate]) -> None:
    """Check 2: valid, for echo-api.amazon.com, chain up to a root."""
    blatt = kette[0]
    jetzt = datetime.now(timezone.utc)
    if not _als_utc(blatt.not_valid_before) <= jetzt <= _als_utc(blatt.not_valid_after):
        raise Ungueltig("Zertifikat abgelaufen")
    namen = blatt.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if "echo-api.amazon.com" not in namen.get_values_for_type(x509.DNSName):
        raise Ungueltig("Zertifikat nicht für echo-api.amazon.com")
    # openssl checks the chain of trust against the system's root certificates --
    # better proven than an implementation of our own.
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
    """Verified Amazon certificate for the URL. Cached, and failed URLs
    are not fetched again for an hour -- so nobody can make the server
    download files with forged requests."""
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
    """The skill ID is in the context; older requests carry it only in the session."""
    aus_kontext = daten.get("context", {}).get("System", {}).get("application", {}).get("applicationId")
    aus_sitzung = daten.get("session", {}).get("application", {}).get("applicationId")
    return aus_kontext or aus_sitzung


def echtheit_pruefen(kopfzeilen: dict, rumpf: bytes, daten: dict, eigene_skill_id: str) -> None:
    """All five checks; raises Ungueltig at the first mismatch.
    kopfzeilen: names in lower case."""
    if not eigene_skill_id:
        raise Ungueltig("keine Skill-ID konfiguriert")
    zert_url = kopfzeilen.get("signaturecertchainurl", "")
    signatur = kopfzeilen.get("signature-256", "")
    if not zert_url or not signatur:
        raise Ungueltig("Signatur fehlt")
    # checks 1-3: fetch/verify the certificate, then the signature over the raw body
    try:
        oeffentlicher_schluessel = _zertifikat(zert_url).public_key()
        oeffentlicher_schluessel.verify(base64.b64decode(signatur), rumpf, padding.PKCS1v15(), hashes.SHA256())
    except Ungueltig:
        raise
    except Exception as fehler:  # noqa: BLE001 -- any cryptography mismatch means: invalid
        raise Ungueltig(f"Signatur ({type(fehler).__name__})") from fehler
    # check 4: fresh?
    gesendet = datetime.fromisoformat(daten.get("request", {}).get("timestamp", "").replace("Z", "+00:00"))
    if abs((datetime.now(timezone.utc) - gesendet).total_seconds()) > MAX_ALTER_S:
        raise Ungueltig("Zeitstempel")
    # check 5: our own skill?
    if _skill_id_der_anfrage(daten) != eigene_skill_id:
        raise Ungueltig("fremder Skill")


# --- Produce answers -------------------------------------------------------------------------
_rechner = ThreadPoolExecutor(max_workers=2)        # the GPU only handles one answer quickly anyway
_offene_antworten: dict[str, tuple[Future, float]] = {}   # session -> (background answer, start time)


def ganze_saetze(text: str) -> str:
    """Trim to the last complete sentence. Otherwise the length limit (max_tokens)
    cuts off mid-sentence ("Im Gegensatz zu …", first test
    2026-11-14). Without a recognizable sentence end the text stays unchanged."""
    text = text.strip()
    if not text or text[-1] in ".!?":
        return text
    letztes_satzende = max(text.rfind(zeichen) for zeichen in (". ", "! ", "? "))
    return text[:letztes_satzende + 1] if letztes_satzende > 0 else text


# Filler words at the start that are just Alexa politeness ("frage nach der
# Temperatur …"). Assist understands the sentence without them; with them it took
# "luftfeuchtigkeit im badezimmer" for a room name (test 2026-11-14).
FUELLWOERTER_ANFANG = re.compile(r"^(?:(?:frage|frag|sag mir|ich möchte wissen|bitte)\s+)+", re.IGNORECASE)


def fuer_assist(frage: str) -> str:
    """Prepare the sentence for Home Assistant: leading filler words removed."""
    return FUELLWOERTER_ANFANG.sub("", frage.strip()) or frage


def _home_assistant_fragen(frage: str, ha: dict) -> tuple[str, str] | None:
    """Pass a sentence to Home Assistant's built-in voice assistant (Assist).
    Returns (response type, spoken text) or None if Home
    Assistant is not set up or not reachable.
    Response types: "action_done" (switched), "query_answer" (state
    queried), "error" (not understood / device not found).
    Deliberately the built-in agent (conversation.home_assistant), not the
    default agent -- that could be the Mnemosyneum knowledge base itself."""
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
    except Exception:  # noqa: BLE001 -- without Home Assistant, continue with the knowledge base
        return None


_bereiche_zwischenspeicher: dict = {"namen": [], "geladen": 0.0}


def _bereiche(ha: dict) -> list[str]:
    """Room names from Home Assistant (lower case), refreshed every 10 min --
    so new rooms are recognized without changing the bridge."""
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
    except Exception:  # noqa: BLE001 -- then without room names (house/command words still apply)
        pass
    return _bereiche_zwischenspeicher["namen"]


def ist_hausfrage(frage: str, fragewort: str, bereiche: list[str]) -> bool:
    """Is it about the home? Command word, room name or device word in the question."""
    if fragewort in BEFEHLSWOERTER:
        return True
    text = frage.lower()
    if any(bereich in text for bereich in bereiche):
        return True
    return any(wort.startswith(HAUSWOERTER) for wort in re.findall(r"\w+", text))


# --- Custom voice commands (generic; the concrete mapping is private) --------
# Allows triggering a stored command by voice. The mapping
# keywords -> command lives in a PRIVATE file that does not belong in the
# installation package: config/mnemo/zugaenge/sprachbefehle.json. Format
# (a list of entries):
#   [{"stichwoerter": ["<word1>", "<word2>"],   # all must occur
#     "befehl": ["python3", "scripts/<your-script>.py"],
#     "antwort": "Erledigt."}]
# For this, the first word (e.g. "drucke") must be a carrier in the Alexa
# voice model (TRAEGER above, then erzeugen.py). That way the capability stays
# in the package, the concrete (private) commands do not.
SPRACHBEFEHLE_DATEI = REPO / "config" / "mnemo" / "zugaenge" / "sprachbefehle.json"


def _eigene_befehle() -> list[dict]:
    try:
        return json.loads(SPRACHBEFEHLE_DATEI.read_text())
    except (OSError, ValueError):
        return []


def _passender_befehl(frage: str) -> dict | None:
    """First custom command whose keywords all appear in the question."""
    text = frage.lower()
    for b in _eigene_befehle():
        woerter = [w.lower() for w in b.get("stichwoerter", [])]
        if woerter and all(w in text for w in woerter):
            return b
    return None


def _befehl_ausfuehren(b: dict) -> None:
    """Run a stored command in the background; only log errors
    (a technical message is never read out in the room)."""
    try:
        subprocess.run(b["befehl"], cwd=str(REPO), capture_output=True, timeout=b.get("timeout_s", 30))
    except Exception as exc:  # noqa: BLE001
        print(f"[alexa] Eigener Befehl fehlgeschlagen: {type(exc).__name__}", flush=True)


def _beantworten(frage: str, fragewort: str, cfg: dict) -> str:
    """Who answers?
      - custom voice command (sprachbefehle.json) -> run the command
      - house question (see ist_hausfrage) -> Home Assistant, whose answer always
        counts -- even "kein Sensor gefunden". Otherwise the knowledge base would
        read out old values from documents ("22 Grad", first test 2026-11-14).
      - everything else                 -> knowledge base
    Without Home Assistant set up, everything goes to the knowledge base."""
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
    """One question to the knowledge base. Keep it short: less knowledge in the prompt
    and a length limit make the answer fast enough for Alexa."""
    try:
        # kurz=True: shared short-answer setting of all voice paths (core.KURZ). Alexa keeps
        # the lower length limit: it waits only about 8 s, the other devices much longer.
        ergebnis = core.answer(frage, spoken=True, include_private=privat, kurz=True, max_tokens=130)
        return ganze_saetze(ergebnis["answer"]) or "Dazu habe ich keine Antwort gefunden."
    except Exception:  # noqa: BLE001 -- a technical error message is never read out in the room
        return "Entschuldige, gerade kann ich die Wissensbasis nicht erreichen."


def _sprechen(text: str, sitzung_offen: bool = True, nachfrage: str = "Noch eine Frage?") -> dict:
    """Answer in Alexa's format. With an open session Alexa keeps listening afterwards."""
    antwort = {"outputSpeech": {"type": "PlainText", "text": text[:7000]},
               "shouldEndSession": not sitzung_offen}
    if sitzung_offen:
        antwort["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": nachfrage}}
    return {"version": "1.0", "response": antwort}


def _antwort_abholen(sitzung: str, wartezeit_s: float) -> dict:
    """Wait for the background answer -- at most wartezeit_s, then "weiter"."""
    zukunft, _ = _offene_antworten[sitzung]
    try:
        text = zukunft.result(timeout=wartezeit_s)
    except TimeoutError:
        return _sprechen("Ich brauche noch einen Moment. Sag einfach weiter.",
                         nachfrage="Sag weiter, dann erzähle ich es dir.")
    _offene_antworten.pop(sitzung, None)
    # Home Assistant messages sometimes end without a period -- otherwise it sounds run-on
    satz = text if text.rstrip()[-1:] in (".", "!", "?") else text.rstrip() + "."
    return _sprechen(satz + " Noch eine Frage?")


def _alte_sitzungen_vergessen() -> None:
    grenze = time.time() - SITZUNG_AUFHEBEN_S
    for sitzung in [s for s, (_, start) in _offene_antworten.items() if start < grenze]:
        _offene_antworten.pop(sitzung, None)


def verarbeiten(daten: dict, cfg: dict) -> dict:
    """Answer one verified Alexa request (launch, question, continue, help, stop)."""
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
    # Log only the name of the recognized intent (e.g. "Frage_nach"),
    # never the content -- enough to see whether Alexa uses the voice model.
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
    # Usually AMAZON.FallbackIntent: no entry in the voice model matched -- so
    # say what a question must start with, instead of just "not understood".
    return _sprechen("Das habe ich nicht verstanden. Beginne die Frage mit was, wie, wer oder nach, "
                     "zum Beispiel: wie warm ist es im Badezimmer. Oder steuere mit schalte oder mach.")


# --- HTTP interface --------------------------------------------------------------------------
_plaetze = threading.BoundedSemaphore(MAX_GLEICHZEITIG)


class AlexaHandler(BaseHTTPRequestHandler):
    server_version = "mnemo-alexa"
    timeout = VERBINDUNG_TIMEOUT_S          # close slow or hanging connections

    def do_POST(self) -> None:  # noqa: N802 -- name required by http.server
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
        # reachability test for wiki/troubleshooting; reveals nothing but "running"
        self._senden(200, {"status": "ok", "dienst": "mnemo-alexa-bruecke"})

    def _senden(self, status: int, daten: dict) -> None:
        roh = json.dumps(daten, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json;charset=UTF-8")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def log_message(self, fmt: str, *args) -> None:
        # only events ("accepted/rejected"), never questions or answers
        print("[alexa] " + fmt % args, flush=True)



def main() -> int:
    cfg = konfig()
    if not cfg["skill_id"]:
        print("[alexa] keine skill_id konfiguriert -- die Brücke nimmt nichts an", flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", cfg["port"]), AlexaHandler)
    server.daemon_threads = True    # hanging connections don't block shutdown
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
