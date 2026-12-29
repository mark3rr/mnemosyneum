#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum
# -----------------------------------------------------------------------------
# File        : scripts/jobs/terminal_relay_poller.py
# Purpose     : Away-access for the Mnemo-Terminal WITHOUT a port forwarding or
#               DynDNS (ADR-0209). The webspace runs a tiny ciphertext relay
#               (services/website/app/TerminalRelay.php); this poller is the
#               home side. It only ever connects OUTBOUND to the webspace:
#                 1. fetch pending (encrypted) questions   GET  api/terminal/offen
#                 2. decrypt, answer via the LOCAL terminal route (reuses all of
#                    _ask_kurz: Home Assistant first, then the knowledge RAG)
#                 3. encrypt the answer, post it back      POST api/terminal/antwort/<id>
#               Zero-knowledge: question and answer are AES-256-GCM encrypted
#               with a key shared only between the Cardputer and this host; the
#               webspace stores and forwards ciphertext only (data isolation).
# Runs as     : mnemo-terminal-relay.service (host, long-running, restart).
# Config      : config/mnemo/service-webspace.json (gitignored, 0600) --
#               public_url, worker_token, terminal_enc_key. The local terminal
#               API key comes from config/mnemo/job-api-clients.json.
#               A locked terminal (ADR-0217) gets "locked" as its answer.
# Decision    : ADR-0209, ADR-0217 (each request only once, lock).
# =============================================================================
from __future__ import annotations

import base64
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from pathlib import Path

import terminal_zustand

REPO = Path(__file__).resolve().parents[2]
WEBSPACE_CFG = REPO / "config" / "mnemo" / "service-webspace.json"
GESEHEN = REPO / "config" / "mnemo" / "terminal-gesehen.txt"   # nonces, one per line; never delete
LOCAL = "http://127.0.0.1:5070"                            # local job-api (host)

POLL_SECONDS = 1.5            # pickup cadence; the small screen tolerates ~1-2 s
HTTP_TIMEOUT = 140           # answering and speaking a long answer; the device waits 150 s
# Voice answer inlined full quality (the device buffers it on SD, not in RAM,
# since firmware 1.0.27). The only guard is that the answer JSON must stay well
# under the relay's own ciphertext cap (MAX_CT_AUDIO = 3 MiB after AES-GCM +
# base64 ≈ 4/3) -- otherwise the relay would reject the answer and the device
# would never get one. On exceed we drop the audio and return text only.
MAX_ANTWORT_JSON = 2_300_000
ANTWORTEN_MAX = 8            # answers kept for a repeated request (a spoken one is up to 3 MB)


# --- Configuration -----------------------------------------------------------

def _load():
    """Return (api_base, worker_token, enc_key_bytes, local_key) or None if the
    relay is not configured -- the service then idles instead of erroring."""
    try:
        cfg = json.loads(WEBSPACE_CFG.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    public = (cfg.get("public_url") or "").rstrip("/")
    worker = cfg.get("worker_token") or ""
    enc_b64 = cfg.get("terminal_enc_key") or ""
    if not public or not worker or not enc_b64:
        return None
    try:
        enc = base64.b64decode(enc_b64)
    except (ValueError, TypeError):
        return None
    if len(enc) != 32:                       # AES-256 needs exactly 32 bytes
        return None
    local_key = _local_terminal_key()
    if not local_key:
        return None
    return f"{public}/api/terminal", worker, enc, local_key


def _local_terminal_key() -> str:
    """The key of the local job-api client with the 'terminal' scope -- used to
    call the local terminal route, so the relay reuses the exact same answering
    logic."""
    c = terminal_zustand.client()
    return (c[1].get("key") or "") if c else ""


# --- Replay protection (ADR-0217) ----------------------------------------------
# Whoever controls the webspace cannot read a request, but could store it and hand it
# in again ("turn the light on"). Every request carries a random nonce that AES-GCM
# protects against changes, so a request is carried out only once per nonce -- forever.

def _schon_gesehen() -> set[str]:
    """All nonces seen so far; read once, afterwards kept in RAM (_gesehen)."""
    try:
        return set(GESEHEN.read_text().split())
    except FileNotFoundError:
        return set()


_gesehen: set[str] | None = None
# nonce -> encrypted answer. The device sends the same request again if the connection
# broke; it then gets the same answer and nothing is carried out twice.
_antworten: OrderedDict[str, str] = OrderedDict()


def _merken(nonce: str) -> None:
    """Written to disk BEFORE the request is carried out. If that fails, the error
    propagates and nothing is carried out: better no answer than no protection."""
    neu = not GESEHEN.exists()
    with open(GESEHEN, "a") as f:
        f.write(nonce + "\n")
        f.flush()
        os.fsync(f.fileno())
    if neu:
        os.chmod(GESEHEN, 0o600)
    _gesehen.add(nonce)


# --- Encryption (AES-256-GCM, compatible with the ESP32 mbedtls side) ---------
# Blob layout, base64: nonce(12) || ciphertext || tag(16).

def _aesgcm(enc_key: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(enc_key)


def _entschluesseln(enc_key: bytes, blob_b64: str) -> bytes:
    """Return the raw plaintext bytes. Text ops decode UTF-8 afterwards; the
    'sprache' op keeps the bytes (they are the WAV)."""
    roh = base64.b64decode(blob_b64)
    nonce, rest = roh[:12], roh[12:]
    return _aesgcm(enc_key).decrypt(nonce, rest, None)


def _verschluesseln(enc_key: bytes, text: str) -> str:
    nonce = os.urandom(12)
    ct = _aesgcm(enc_key).encrypt(nonce, text.encode("utf-8"), None)
    return base64.b64encode(nonce + ct).decode("ascii")


# --- HTTP helpers -------------------------------------------------------------

def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        return json.loads(r.read() or b"{}")


def _post(url: str, token: str, body: dict) -> None:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        r.read()


def _local_get(path: str, key: str | None = None) -> dict:
    h = {"X-Mnemo-Api-Key": key} if key else {}
    req = urllib.request.Request(LOCAL + path, headers=h)
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        return json.loads(r.read() or b"{}")


def _local_post(path: str, key: str, body: dict) -> dict:
    req = urllib.request.Request(
        LOCAL + path, data=json.dumps(body).encode(),
        headers={"X-Mnemo-Api-Key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        return json.loads(r.read() or b"{}")


def _antwort_fuer(art: str, klartext: str, local_key: str) -> str:
    """Run the requested operation via the LOCAL routes (identical to what the
    Cardputer gets at home) and return the answer plaintext for re-encryption.
    frage  -> the answer text; einkaufen/status -> a JSON string."""
    if art == "frage":
        # HA first, then RAG -- never 500. Answer plaintext is the text.
        return (_local_post("/v1/terminal/frage", local_key, {"text": klartext}).get("antwort") or "").strip()
    if art == "einkaufen":
        wunsch = {}
        try:
            wunsch = json.loads(klartext) if klartext.strip() else {}
        except (ValueError, TypeError):
            wunsch = {}
        titel = (wunsch.get("titel") or "").strip() if isinstance(wunsch, dict) else ""
        if titel:                                  # suggest a new item (confirmed in the iPhone app)
            return json.dumps(_local_post("/v1/terminal/einkaufen", local_key, {"titel": titel}), ensure_ascii=False)
        return json.dumps(_local_get("/v1/terminal/einkaufen", local_key), ensure_ascii=False)   # read the list
    if art == "status":
        # {"was": "hinweise"} asks for the notices instead. It shares this operation, so
        # the webspace needs no change and does not see what was asked.
        try:
            wunsch = json.loads(klartext) if klartext.strip() else {}
        except ValueError:
            wunsch = {}
        if isinstance(wunsch, dict) and wunsch.get("was") == "hinweise":
            return json.dumps(_local_get("/v1/terminal/hinweise", local_key), ensure_ascii=False)
        if isinstance(wunsch, dict) and wunsch.get("was") == "termine":       # ADR-0229
            return json.dumps(_local_get("/v1/terminal/termine", local_key), ensure_ascii=False)
        if isinstance(wunsch, dict) and wunsch.get("was") == "notiz":
            return json.dumps(_local_post("/v1/terminal/notiz", local_key, {"id": wunsch.get("id"), "text": wunsch.get("text")}), ensure_ascii=False)
        if isinstance(wunsch, dict) and wunsch.get("was") == "listen":
            return json.dumps(_local_get("/v1/terminal/listen", local_key), ensure_ascii=False)
        if isinstance(wunsch, dict) and wunsch.get("was") == "liste":
            return json.dumps(_local_post("/v1/terminal/liste", local_key, {k: wunsch.get(k) for k in ("id", "liste", "titel", "aktion")}), ensure_ascii=False)
        # Server status, key-less like the dashboard (/v1/stats = /api/stats).
        return json.dumps(_local_get("/v1/stats"), ensure_ascii=False)
    return json.dumps({"fehler": "unbekannte Operation"}, ensure_ascii=False)


def _sprache_payload(frage: str, antwort: str, wav: bytes, privat: bool = False) -> str:
    """Build the answer plaintext. Inline the answer WAV as-is while the JSON
    stays under the relay's ciphertext budget; otherwise return text only (so a
    very long answer never exceeds the relay cap and silently fails)."""
    mit_wav = json.dumps({"frage": frage, "antwort": antwort, "privat": privat,
                          "wav": base64.b64encode(wav).decode("ascii")}, ensure_ascii=False)
    if len(mit_wav.encode("utf-8")) <= MAX_ANTWORT_JSON:
        return mit_wav
    return json.dumps({"frage": frage, "antwort": antwort, "privat": privat}, ensure_ascii=False)


def _antwort_sprache(local_key: str, wav: bytes) -> str:
    """op 'sprache': the plaintext is the raw WAV. Send it to the local voice
    route (?stimme=1 -> answer WAV in the body, transcript/answer in headers),
    and return the answer plaintext JSON {frage, antwort, wav?} for encryption."""
    req = urllib.request.Request(
        LOCAL + "/v1/terminal/sprache?stimme=1", data=wav, method="POST",
        headers={"X-Mnemo-Api-Key": local_key, "Content-Type": "audio/wav"})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
            ctype = r.headers.get("Content-Type", "")
            body = r.read()
            if ctype.startswith("audio/"):      # ?stimme answer: WAV body + headers
                return _sprache_payload(
                    urllib.parse.unquote(r.headers.get("X-Frage", "")),
                    urllib.parse.unquote(r.headers.get("X-Antwort", "")),
                    body, r.headers.get("X-Privat") == "1")
            d = json.loads(body or b"{}")        # no voice available -> text only
            return json.dumps({"frage": d.get("frage", ""), "antwort": d.get("antwort", ""), "privat": bool(d.get("privat"))},
                              ensure_ascii=False)
    except urllib.error.HTTPError as e:          # the local route localises its errors
        try:
            msg = json.loads(e.read() or b"{}").get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            msg = ""
        return json.dumps({"frage": "", "antwort": msg or "Aufnahme nicht verarbeitbar."},
                          ensure_ascii=False)


# --- Main loop ----------------------------------------------------------------

def _hinweis(art: str, text: str) -> str:
    """A short message in the shape the device expects for this operation."""
    if art == "frage":
        return text
    return json.dumps({"frage": "", "antwort": text} if art == "sprache" else {"fehler": text}, ensure_ascii=False)


def _ausfuehren(art: str, klar: bytes, local_key: str) -> str:
    """Carry out one request and return the answer in plain text."""
    if terminal_zustand.gesperrt():
        return _hinweis(art, "Dieses Terminal ist gesperrt.")
    try:
        if art == "sprache":
            return _antwort_sprache(local_key, klar)                 # klar = WAV bytes
        return _antwort_fuer(art, klar.decode("utf-8"), local_key) or "Keine Antwort."
    except Exception as exc:  # noqa: BLE001 -- one bad job must not block the others
        return _hinweis(art, "Konnte gerade nicht antworten." if art == "frage" else str(exc)[:120])


def _antwort_chiffrat(art: str, c: str, enc: bytes, local_key: str) -> str | None:
    """Encrypted answer for one encrypted request; None if it is not from the device."""
    global _gesehen
    try:
        klar = _entschluesseln(enc, c)
        nonce = base64.b64decode(c)[:12].hex()
    except Exception:  # noqa: BLE001 -- a corrupt/foreign blob must not stall the loop
        return None
    if _gesehen is None:
        _gesehen = _schon_gesehen()
    if nonce in _gesehen:
        return _antworten.get(nonce) or _verschluesseln(enc, _hinweis(art, "Diese Anfrage wurde schon beantwortet."))
    _merken(nonce)
    terminal_zustand.kontakt("relais")
    antwort = _verschluesseln(enc, _ausfuehren(art, klar, local_key))
    _antworten[nonce] = antwort
    while len(_antworten) > ANTWORTEN_MAX:
        _antworten.popitem(last=False)
    return antwort


def _runde(api: str, worker: str, enc: bytes, local_key: str) -> None:
    for eintrag in _get(f"{api}/offen", worker).get("offen") or []:
        rid, c = eintrag.get("id") or "", eintrag.get("c") or ""
        antwort = _antwort_chiffrat(eintrag.get("art") or "frage", c, enc, local_key) if rid and c else None
        if antwort is not None:
            _post(f"{api}/antwort/{rid}", worker, {"c": antwort})


def main() -> int:
    # TLS verification stays on (the webspace has a public certificate); this is
    # only here to make an explicit, auditable default.
    ssl.create_default_context()
    while True:
        cfg = _load()
        if cfg is None:
            # Not configured yet (no enc key / token): idle quietly, re-check later.
            time.sleep(30)
            continue
        try:
            _runde(*cfg)
        except Exception as exc:  # noqa: BLE001 -- transient network/webspace errors: keep polling
            print(f"terminal-relay: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
