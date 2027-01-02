#!/usr/bin/env python3
"""Web Push for the Mnemosyneum app (PWA, ADR-0105).

Skeleton without a third-party service account: the server signs with a locally
generated VAPID key pair (RFC 8292) and encrypts every message
end-to-end for the respective device (RFC 8291, aes128gcm). Delivery goes
through the browser's push service (iPhone: web.push.apple.com, from iOS 16.4
and only for web apps added to the home screen).

Only dependency: python3-cryptography (Debian package). Deliberately no
pywebpush -- it would pull in three more modules not packaged in Debian
(http_ece, py_vapid, requests variants); the two RFCs are small.

Files (not in Git, see .gitignore):
  config/mnemo/push/vapid.json          VAPID key pair (0600)
  config/mnemo/push/subscriptions.json  device subscriptions (endpoint + device key)
  generated/push/watch-state.json       what has already been reported

This module only delivers. WHETHER and WHERE a service reports is decided in
mitteilungen.py (ADR-0216). Watched here (background thread in job_api.py, watch_loop()):
  - sprint/task finished or failed (generated/mnemo-jobs/*/status.json)
  - backup run failed (generated/backup/state.json)
  - a reminder-list proposal waits for the owner's yes (config/mnemo/erinnerungen/listen.json,
    ADR-0173). Announced here and not where the proposal is made: the chat tool makes it
    inside the Open WebUI container, which cannot read the subscriptions (0600, root).

CLI:
  push_notify.py genkeys        generate a key pair (if none exists yet)
  push_notify.py pubkey         print the public key
  push_notify.py list           list subscriptions
  push_notify.py test [Text]    test message to all subscriptions
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
import struct
import sys
import threading
import time
import urllib.error
import urllib.request

import klartext  # ADR-0160: plain-language push texts (same folder)
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mnemo_name  # noqa: E402  -- ADR-0226: freely chosen name of this installation
from sprache import t  # noqa: E402  -- ADR-0149: messages German/English per request

REPO_ROOT = Path("/Mnemosyneum")
PUSH_DIR = REPO_ROOT / "config" / "mnemo" / "push"
VAPID_FILE = PUSH_DIR / "vapid.json"
SUBS_FILE = PUSH_DIR / "subscriptions.json"
STATE_FILE = REPO_ROOT / "generated" / "push" / "watch-state.json"
JOBS_DIR = REPO_ROOT / "generated" / "mnemo-jobs"
BACKUP_STATE_FILE = REPO_ROOT / "generated" / "backup" / "state.json"
ERINNERUNGEN_FILE = REPO_ROOT / "config" / "mnemo" / "erinnerungen" / "listen.json"
VORSCHLAEGE_FILE = REPO_ROOT / "config" / "mnemo" / "vorschlaege.json"
# ADR-0231: what breaks silently. On 2026-12-30 Open WebUI switched the knowledge filter off by
# itself, on 2026-12-31 the Claude sign-in ran out; both were noticed only days later, by accident.
CLAUDE_LOGIN_FILE = Path.home() / ".claude" / ".credentials.json"
CHAT_DB = REPO_ROOT / "services" / "ki" / "openwebui" / "data" / "webui.db"
CHAT_FILTER = "mnemosyneum_rag"
LOGIN_WARNT_TAGE = 3

# "sub" claim in the VAPID token: contact for the push service. Apple requires
# a mailto: or https: address; deliberately not a real email address.
VAPID_SUBJECT = "https://mnemosyneum.fritz.box/"
WATCH_INTERVAL_S = 20
MAX_SUBSCRIPTIONS = 50

_lock = threading.Lock()


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(text: str) -> bytes:
    text = (text or "").strip()
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, mode)
    tmp.replace(path)


# --- Keys --------------------------------------------------------------------
def _ec():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec


def _pub_bytes(pub) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def generate_keys(force: bool = False) -> dict:
    """Create the VAPID key pair locally (only if none exists yet)."""
    with _lock:
        existing = _read_json(VAPID_FILE, None)
        if existing and not force:
            return existing
        ec = _ec()
        priv = ec.generate_private_key(ec.SECP256R1())
        d = priv.private_numbers().private_value.to_bytes(32, "big")
        data = {"private_key": _b64u(d), "public_key": _b64u(_pub_bytes(priv.public_key())),
                "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        PUSH_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(PUSH_DIR, 0o700)
        _write_json(VAPID_FILE, data)
        return data


def public_key() -> str:
    return generate_keys()["public_key"]


def _private_key():
    ec = _ec()
    d = int.from_bytes(_b64u_dec(generate_keys()["private_key"]), "big")
    return ec.derive_private_key(d, ec.SECP256R1())


# --- Subscriptions -----------------------------------------------------------
def load_subscriptions() -> list[dict]:
    return _read_json(SUBS_FILE, [])


def add_subscription(sub: dict, label: str = "", client_id: str = "") -> dict:
    endpoint = (sub or {}).get("endpoint", "")
    keys = (sub or {}).get("keys") or {}
    u = urlparse(endpoint)
    if u.scheme != "https" or not u.netloc:
        raise ValueError(t("ungültiges Abo: endpoint muss eine https-Adresse sein", "invalid subscription: endpoint must be an https address"))
    try:
        if len(_b64u_dec(keys.get("p256dh", ""))) != 65 or len(_b64u_dec(keys.get("auth", ""))) != 16:
            raise ValueError
    except ValueError:
        raise ValueError(t("ungültiges Abo: keys.p256dh/keys.auth fehlen oder falsch", "invalid subscription: keys.p256dh/keys.auth missing or wrong")) from None
    entry = {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
             "label": (label or "")[:80], "client_id": client_id,
             "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with _lock:
        subs = [s for s in load_subscriptions() if s.get("endpoint") != endpoint]
        if len(subs) >= MAX_SUBSCRIPTIONS:
            raise ValueError(t(f"zu viele Abos (max. {MAX_SUBSCRIPTIONS})", f"too many subscriptions (max. {MAX_SUBSCRIPTIONS})"))
        subs.append(entry)
        _write_json(SUBS_FILE, subs)
    return entry


def remove_subscription(endpoint: str) -> bool:
    with _lock:
        subs = load_subscriptions()
        keep = [s for s in subs if s.get("endpoint") != endpoint]
        if len(keep) != len(subs):
            _write_json(SUBS_FILE, keep)
        return len(keep) != len(subs)


def public_subscriptions() -> list[dict]:
    """Without device keys, endpoint shortened -- for the interface."""
    return [{"host": urlparse(s["endpoint"]).netloc, "endpoint_tail": s["endpoint"][-12:],
             "label": s.get("label", ""), "created": s.get("created")} for s in load_subscriptions()]


# --- RFC 8291 ----------------------------------------------------------------
def _hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def encrypt(payload: bytes, p256dh: str, auth: str, *, _as_priv=None, _salt: bytes | None = None) -> bytes:
    """Encrypt a message for one device (Content-Encoding: aes128gcm, one record)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    ec = _ec()
    ua_pub_raw = _b64u_dec(p256dh)
    auth_secret = _b64u_dec(auth)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub_raw)
    as_priv = _as_priv or ec.generate_private_key(ec.SECP256R1())
    as_pub_raw = _pub_bytes(as_priv.public_key())
    ecdh = as_priv.exchange(ec.ECDH(), ua_pub)
    ikm = _hkdf(auth_secret, ecdh, b"WebPush: info\x00" + ua_pub_raw + as_pub_raw, 32)
    salt = _salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    rs = 4096
    if len(payload) + 1 + 16 > rs:
        raise ValueError(t("Nachricht zu groß für einen Datensatz", "message too large for one record"))
    ct = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack(">IB", rs, len(as_pub_raw)) + as_pub_raw + ct


# --- RFC 8292 ----------------------------------------------------------------
def vapid_header(endpoint: str, exp_s: int = 12 * 3600) -> str:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    ec = _ec()
    u = urlparse(endpoint)
    header = _b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = _b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + exp_s,
                               "sub": VAPID_SUBJECT}, separators=(",", ":")).encode())
    signing_input = f"{header}.{claims}".encode()
    r, s = decode_dss_signature(_private_key().sign(signing_input, ec.ECDSA(hashes.SHA256())))
    jwt = f"{header}.{claims}.{_b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
    return f"vapid t={jwt}, k={public_key()}"


# --- Sending -----------------------------------------------------------------
def send_one(sub: dict, message: dict, ttl: int = 86400, urgency: str = "normal") -> int:
    """Send one message to one subscription; returns the push service's HTTP status."""
    body = encrypt(json.dumps(message, ensure_ascii=False).encode("utf-8"),
                   sub["keys"]["p256dh"], sub["keys"]["auth"])
    req = urllib.request.Request(sub["endpoint"], data=body, method="POST", headers={
        "TTL": str(ttl), "Urgency": urgency, "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream", "Authorization": vapid_header(sub["endpoint"]),
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def geraet_id(sub: dict) -> str:
    """Short, stable name of a subscription for settings and the page (the endpoint is a secret)."""
    return hashlib.sha256(sub["endpoint"].encode()).hexdigest()[:10]


def send_all(title: str, body: str, url: str = "/", tag: str = "", urgency: str = "normal",
             geraete: set | None = None) -> dict:
    """Send to every subscription, or only to those in ``geraete`` (geraet_id). Expired ones
    (404/410) are removed. Services use mitteilungen.senden() instead (ADR-0216): only that
    respects the owner's settings."""
    msg = {"title": mnemo_name.ersetzen(title), "body": mnemo_name.ersetzen(body), "url": url, "tag": tag or None}
    result = {"sent": 0, "removed": 0, "failed": 0}
    subs = load_subscriptions()
    # A device that signed in again has a new id. If none of the chosen ones exists any more,
    # every device gets the message instead of nobody.
    gewaehlt = [s for s in subs if geraete is None or geraet_id(s) in geraete] or subs
    for sub in gewaehlt:
        try:
            status = send_one(sub, msg, urgency=urgency)
        except Exception as exc:  # noqa: BLE001 -- one broken subscription must not block the others
            sys.stderr.write(f"[push] {urlparse(sub.get('endpoint', '')).netloc}: {exc}\n")
            result["failed"] += 1
            continue
        if status in (200, 201, 202):
            result["sent"] += 1
        elif status in (404, 410):
            remove_subscription(sub["endpoint"])
            result["removed"] += 1
        else:
            sys.stderr.write(f"[push] {urlparse(sub['endpoint']).netloc}: HTTP {status}\n")
            result["failed"] += 1
    return result


# --- Watcher -----------------------------------------------------------------
def _job_events(seen: dict) -> list[tuple[str, dict]]:
    out = []
    for f in JOBS_DIR.glob("*/status.json"):
        st = _read_json(f, None)
        if not isinstance(st, dict):
            continue
        status = st.get("status")
        if status not in ("FINISHED", "FAILED"):
            continue
        key = f"job:{st.get('id') or f.parent.name}"
        mark = f"{status}@{st.get('finished_at')}"
        if seen.get(key) != mark:
            out.append((key, {"mark": mark, "status": status, "title": st.get("title") or f.parent.name,
                              "type": st.get("type") or "Job", "id": st.get("id") or f.parent.name}))
    return out


def _backup_events(seen: dict) -> list[tuple[str, dict]]:
    out = []
    state = _read_json(BACKUP_STATE_FILE, {})
    for jid, st in (state.items() if isinstance(state, dict) else []):
        if not isinstance(st, dict) or st.get("status") != "failed":
            continue
        key = f"backup:{jid}"
        mark = f"failed@{st.get('finished')}"
        if seen.get(key) != mark:
            out.append((key, {"mark": mark, "id": jid, "error": st.get("error") or ""}))
    return out


def _erinnerung_events(seen: dict) -> list[tuple[str, dict]]:
    """Open proposals for the shared reminder lists (erinnerungen.py), one event each."""
    daten = _read_json(ERINNERUNGEN_FILE, {})
    out = []
    # ADR-0178: lists the Mac manages are applied autonomously -- no "confirm with Ja"
    # push for those (the app does not show them either).
    mac_listen = set(daten.get("mac_listen", ["KI-Aufgaben"])) if isinstance(daten, dict) else set()
    for e in (daten.get("schreiben", []) if isinstance(daten, dict) else []):
        if not isinstance(e, dict) or e.get("status") != "offen":
            continue
        if e.get("liste") in mac_listen:
            continue
        key = f"erinnerung:{e.get('id')}"
        if seen.get(key) != "offen":
            out.append((key, {"mark": "offen", "liste": e.get("liste", ""), "titel": e.get("titel", ""),
                              "aktion": e.get("aktion", "")}))
    return out


def _vorschlag_events(seen: dict) -> list[tuple[str, dict]]:
    """Open proposals from the chat (vorschlaege.py, ADR-0213), by kind only."""
    from hinweise import ARTEN
    offen = _read_json(VORSCHLAEGE_FILE, {}).get("offen", [])
    return [(f"vorschlag:{v['id']}", {"mark": "offen", "text": ARTEN.get(v.get("werkzeug"), "Ein Vorschlag wartet auf dein Ja")})
            for v in offen if seen.get(f"vorschlag:{v['id']}") != "offen"]


def _wartung_events(seen: dict) -> list[tuple[str, dict]]:
    """The Claude sign-in runs out soon, or the chat lost its knowledge base."""
    out = []
    login = (_read_json(CLAUDE_LOGIN_FILE, {}) or {}).get("claudeAiOauth") or {}
    ablauf = (login.get("refreshTokenExpiresAt") or 0) / 1000
    if ablauf and ablauf - time.time() < LOGIN_WARNT_TAGE * 86400:
        wann = time.strftime("%d.%m. um %H:%M Uhr", time.localtime(ablauf))
        vorbei = ablauf < time.time()
        out.append(("wartung:claude" + ("-weg" if vorbei else ""), {"mark": str(int(ablauf)),
                    "titel": "Claude ist abgemeldet" if vorbei else "Claude-Anmeldung läuft bald ab",
                    "text": ("Abgelaufen am " if vorbei else "Gültig bis ") + wann + ". Am Server im Terminal eingeben: claude auth login"}))
    try:
        with sqlite3.connect(f"file:{CHAT_DB}?mode=ro", uri=True, timeout=2) as db:
            filter_an = db.execute("SELECT is_active, updated_at FROM function WHERE id = ?", (CHAT_FILTER,)).fetchone()
    except sqlite3.Error:                              # no Open WebUI here, or it is just writing
        filter_an = None
    if filter_an and not filter_an[0]:
        out.append(("wartung:chat", {"mark": str(filter_an[1]), "titel": "Der Chat kennt deine Wissensbasis gerade nicht",
                    "text": "Open WebUI hat den Mnemosyneum-Filter abgeschaltet. Am Server: scripts/openwebui_seed_config.py"}))
    return [(k, e) for k, e in out if seen.get(k) != e["mark"]]


def check_once(notify: bool = True) -> list[str]:
    """Find new events, report and remember them. notify=False: only remember (first run)."""
    from mitteilungen import senden   # here, because mitteilungen.py imports this module
    state = _read_json(STATE_FILE, None)
    first_run = state is None
    seen = (state or {}).get("seen", {})
    sent = []
    for key, ev in _job_events(seen) + _backup_events(seen) + _erinnerung_events(seen) + _vorschlag_events(seen) + _wartung_events(seen):
        if notify and not first_run:
            if key.startswith("erinnerung:"):
                was = "Hinzufügen" if ev["aktion"] == "hinzufuegen" else "Abhaken"
                senden("erinnerungen", f"Vorschlag für „{ev['liste']}“"[:80],
                       f"{was}: {ev['titel']} -- in der App mit Ja bestätigen.", url="/", tag=key)
            elif key.startswith("wartung:"):
                senden("wartung", ev["titel"], ev["text"], url="/", tag=key, urgency="high")
            elif key.startswith("vorschlag:"):
                senden("vorschlaege", "Vorschlag aus dem Chat", ev["text"], url="/", tag=key)
            elif key.startswith("job:"):
                ok = ev["status"] == "FINISHED"
                kind = "Sprint" if ev["type"] == "sprint" else "Auftrag" if ev["type"] == "task" else "Job"
                senden("auftraege", f"{kind} {'fertig' if ok else 'fehlgeschlagen'}: {ev['title']}"[:80],
                         "Ergebnis und Bericht auf der Job-Seite." if ok else
                         "Der Auftrag ist abgebrochen. Antippen für das Protokoll.",
                         url="/jobs", tag=key, urgency="normal" if ok else "high")
            else:
                titel, text = klartext.backup(ev["id"], ev["error"])   # ADR-0160: job name + plain reason
                senden("backup", titel, text, url="/backup", tag=key, urgency="high")
            sent.append(key)
        seen[key] = ev["mark"]
    if first_run or sent or len(seen) != len((state or {}).get("seen", {})):
        _write_json(STATE_FILE, {"seen": seen, "updated": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, 0o644)
    return sent


def watch_loop(interval: int = WATCH_INTERVAL_S) -> None:
    """Endless loop for the Job API's background thread."""
    import mitteilungen
    while True:
        try:
            check_once()
            mitteilungen.nachholen()     # what waited for the end of the quiet hours
        except Exception as exc:  # noqa: BLE001
            sys.stderr.write(f"[push] Beobachter: {exc}\n")
        time.sleep(interval)


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "genkeys":
        had = VAPID_FILE.exists()
        generate_keys()
        print(("vorhanden: " if had else "erzeugt: ") + str(VAPID_FILE))
        return 0
    if cmd == "pubkey":
        print(public_key())
        return 0
    if cmd == "list":
        for s in public_subscriptions():
            print(f"{s['created']}  {s['host']:<28} …{s['endpoint_tail']}  {s['label']}")
        return 0
    if cmd == "test":
        text = " ".join(argv[2:]) or "Testnachricht vom Mnemosyneum"
        print(json.dumps(send_all("Mnemosyneum", text, url="/", tag="test")))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
