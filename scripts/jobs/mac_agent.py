"""Mac agent ("Nemo für den Mac"): server side of the macOS app (ADR-0172).

Imported by scripts/jobs/job_api.py (routes /v1/mac..., page /mac, tile "Mac-Agent").

Why a Mac agent: with Advanced Data Protection for iCloud (ADR-0095) no server can
read iCloud data -- only the owner's own Apple devices hold the keys. The Mac can,
so it becomes the hands of the Mnemosyneum on the Apple side. The thinking stays
on the server (Nemo, local model); the Mac only runs tools from a fixed list.

How the two talk (the Mac never opens a port):
  POST /v1/mac/melden    the app, every ~30 s: version, tools, state ->
                         answer: queued jobs for it (and marks them "laeuft")
  POST /v1/mac/ergebnis/<id>  the app: {ok, ausgabe} for one job
  GET  /v1/mac           admins: online state, tools, recent jobs (page /mac)
  POST /v1/mac/auftrag   admins (later Nemo): {werkzeug, parameter} -> queued
  POST /v1/mac/schluessel  admins: new key with scope "mac" (shown once)
Only tools in WERKZEUGE are accepted here; the app checks its own list again.

State: config/mnemo/mac-agent/zustand.json (own data, no third-party data). Job
output is stored shortened (MAX_AUSGABE) -- file names from iCloud Drive may be
private, so the page shows it only to administrators and nothing goes into logs.
"""
from __future__ import annotations

import json
import os
import re
import fcntl
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

from sprache import t  # ADR-0149: messages German/English
import musik_import    # ADR-0224: purchased music, piece by piece into the own collection
import erinnerungen    # ADR-0178: the Mac is the autonomous executor for its reminder lists
import verlauf         # ADR-0179: shared limit for histories/messages, with clear

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
ORDNER = REPO / "config" / "mnemo" / "mac-agent"
ZUSTAND = ORDNER / "zustand.json"
CLIENT_ID = "mac-agent"            # one Mac for now; a new key replaces the old one
ONLINE_SEKUNDEN = 120              # no report for this long -> shown as offline (app reports every ~30 s)
AUFTRAG_TIMEOUT = 6 * 3600         # a job "laeuft" longer than this is shown as lost (Mac asleep, app quit)
# Anzahl der behaltenen Auftrags-/Nachrichten-Einträge: jetzt eine gemeinsame,
# einstellbare Grenze (verlauf.grenze(), ADR-0179) statt fester Zahlen hier.
MAX_AUSGABE = 20_000               # characters of a tool's output that are stored
MAX_NACHRICHTEN_TEXT = 2_000       # characters of one message

# The tools the server may ask for. "aendert": the tool changes something on the
# Mac or in the owner's data -- such jobs need an administrator (later: approval
# when Nemo asks for them).
WERKZEUGE = {
    "icloud_sync": {"titel": "iCloud Drive abgleichen", "titel_en": "Sync iCloud Drive", "aendert": False},
    "status": {"titel": "Zustand melden", "titel_en": "Report state", "aendert": False},
    # Photos library -> Immich (owner's wish 2026-12-07). Adds pictures, deletes
    # nothing; only when switched on for this installation (fotos_setzen).
    "fotos_sync": {"titel": "Fotos nach Immich übertragen", "titel_en": "Transfer photos to Immich", "aendert": False},
    # iMessage-Versand (ADR-0197): Apple hat keine Server-API, iMessage geht nur
    # vom Mac. Der Server reiht {ziel, text} ein, die Mac-App sendet via Messages
    # (osascript). "aendert": True -- es verlässt das Gerät. Bis die Mac-App das
    # Werkzeug kennt, bleibt der Auftrag einfach "wartet" (meldet es nicht).
    "imessage": {"titel": "iMessage senden", "titel_en": "Send iMessage", "aendert": True},
    # Apple-Notes-Export (ADR-0206): ein Rezept als Notiz im Ordner "Rezepte"
    # ablegen. Apple Notes hat keine Server-API -> nur vom Mac (AppleScript/osascript).
    # Der Server reiht {ordner, titel, text} ein; bis die Mac-App das Werkzeug
    # kennt, bleibt der Auftrag "wartet".
    "notiz": {"titel": "Notiz in Apple Notes anlegen", "titel_en": "Create note in Apple Notes", "aendert": True},
    # Apple-Notes LESEN (ADR-0206): den Ordner "Rezepte" einlesen, damit Fragen
    # aus Chat/Sprache/Terminal die vorhandenen Rezepte finden. Nur lesen, kein
    # Parameter; die App meldet das Ergebnis an POST /v1/mac/rezepte.
    "rezepte_lesen": {"titel": "Rezepte aus Notizen lesen", "titel_en": "Read recipes from Notes", "aendert": False},
    # Songs bought in the iTunes Store (ADR-0224): the app downloads a small package and
    # sends it here; the next package is queued by itself (_musik_anlegen). Adds downloads
    # to the Music app, deletes nothing.
    "musik_kaeufe": {"titel": "Gekaufte Musik laden", "titel_en": "Fetch purchased music", "aendert": False},
}
IMMICH_CONTAINER = "immich-server"   # its /data mount = where uploads land (free space shown on /mac)
_URL = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?(/[\w./-]*)?$")

# File transfer (iCloud Drive -> server): rsync over SSH to this account, forced
# to rrsync on the chosen target folder -- no shell, no other folder.
SSH_KONTO = "apple-connector"
RRSYNC = "/usr/bin/rrsync"
SSH_GRUPPE = "_ssh"                # OpenMediaVault's sshd only lets members of root/_ssh in
ZIEL_STANDARD = "iCloud-Drive"     # sub-folder suggested in the chosen area
_SSH_SCHLUESSEL = re.compile(r"^(ssh-ed25519|ecdsa-sha2-nistp256) [A-Za-z0-9+/=]{40,800}( [\w@.:-]{1,80})?$")
_UNTERORDNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,60}$")

# Runs without anyone (owner's wish 2026-12-08: "the agent should do it itself"):
# the server queues the scheduled tools itself, the app runs them when the Mac is
# awake, failures and long silence end up as push messages -- no Claude session
# and no hand-started step in the daily operation.
ZEITPLAN_STANDARD = {"icloud_sync": 3, "fotos_sync": 4, "rezepte_lesen": 5}   # hour of the day; None = off
WAECHTER_TAGE = 3                  # no successful run for this many days -> push
WAECHTER_INTERVALL = 3600          # seconds between watchdog checks

# Thread- UND prozessübergreifende Sperre für zustand.json. Nötig, seit nicht nur
# die Job-API einreiht (Heartbeat/Auftrag), sondern auch der eigenständige
# Morgenbriefing-Dienst Mac-Aufträge anlegt (iMessage-Kanal, ADR-0197). Ein reiner
# threading.Lock schützt nur innerhalb eines Prozesses -> hier zusätzlich fcntl.flock
# auf eine Sperrdatei. Alle `with _lock:`-Stellen (Lesen→Ändern→Schreiben) werden so
# unverändert auch zwischen Prozessen serialisiert. Fällt flock aus, greift wenigstens
# der Thread-Lock.
class _ProzessSperre:
    def __init__(self, sperrdatei: Path):
        self._thread = threading.Lock()
        self._pfad = sperrdatei
        self._fh = None

    def __enter__(self):
        self._thread.acquire()
        try:
            self._pfad.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            self._fh = open(self._pfad, "a+")  # noqa: SIM115 -- im __exit__ geschlossen
            fcntl.flock(self._fh, fcntl.LOCK_EX)
        except OSError:
            if self._fh is not None:
                self._fh.close()
            self._fh = None  # ohne Datei-Lock bleibt der Thread-Lock
        return self

    def __exit__(self, *_):
        if self._fh is not None:
            try:
                fcntl.flock(self._fh, fcntl.LOCK_UN)
                self._fh.close()
            except OSError:
                pass
            self._fh = None
        self._thread.release()


_lock = _ProzessSperre(ORDNER / ".zustand.lock")


class MacFehler(Exception):
    def __init__(self, text: str, code: int = 400):
        super().__init__(text)
        self.code = code


# --- State file --------------------------------------------------------------
def _laden() -> dict:
    try:
        return json.loads(ZUSTAND.read_text())
    except (OSError, ValueError):
        return {"mac": {}, "auftraege": []}


def _speichern(daten: dict) -> None:
    ORDNER.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = ZUSTAND.with_suffix(".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(ZUSTAND)


def _verloren_markieren(daten: dict) -> None:
    """Jobs the Mac took but never answered (asleep, app quit) are marked lost."""
    jetzt = time.time()
    for a in daten["auftraege"]:
        if a["status"] == "laeuft" and jetzt - a.get("abgeholt", jetzt) > AUFTRAG_TIMEOUT:
            a.update(status="verloren", fertig=jetzt)


# --- For the Mac app -----------------------------------------------------------
def melden(bericht: dict) -> dict:
    """Heartbeat of the app; returns the queued jobs, now marked as running."""
    werkzeuge = [w for w in (bericht.get("werkzeuge") or []) if isinstance(w, str)][:50]
    with _lock:
        daten = _laden()
        daten["mac"] = {
            "zuletzt": time.time(),
            "version": str(bericht.get("version") or "")[:40],
            "rechner": str(bericht.get("rechner") or "")[:60],
            "werkzeuge": werkzeuge,
            # Free-form state of the app (last sync, counts) -- only small values
            "zustand": {str(k)[:40]: str(v)[:200] for k, v in (bericht.get("zustand") or {}).items()}
                       if isinstance(bericht.get("zustand"), dict) else {},
        }
        _verloren_markieren(daten)
        _zeitplan_anlegen(daten, werkzeuge)
        _musik_anlegen(daten, werkzeuge)
        offen = [a for a in daten["auftraege"] if a["status"] == "wartet" and a["werkzeug"] in werkzeuge]
        for a in offen:
            a.update(status="laeuft", abgeholt=time.time())
        zugestellt = _zustellen(daten)
        _speichern(daten)
    ssh = daten.get("ssh") or {}
    return {"auftraege": [{"id": a["id"], "werkzeug": a["werkzeug"], "parameter": a.get("parameter") or {}}
                          for a in offen],
            "intervall": 30,
            # What the app needs for the transfer. The target path itself stays on the
            # server: rrsync roots every path there, the app writes relative to ".".
            "uebertragung": {"bereit": bool(ssh.get("freigegeben") and daten.get("ziel")),
                             "benutzer": SSH_KONTO, "ssh_gemeldet": bool(ssh.get("schluessel"))},
            # Photos: "" address = this server on port 2443 (Immich behind the proxy)
            "fotos": _fotos(daten),
            "icloud": _icloud(daten),
            # ADR-0178: reminder lists the Mac manages + the changes it should apply now.
            "erinnerungen": _erinnerungen_block(),
            # Messages from the administrators, delivered once (see _zustellen)
            "nachrichten": zugestellt}


def _erinnerungen_block() -> dict:
    """What the Mac app needs for the reminder sync on this poll: whether the path
    is on, which lists it manages, and the pending changes for those lists. The Mac
    reads the lists (EventKit), applies these changes and reports back via
    POST /v1/mac/erinnerungen -- see erinnerungen_melden()."""
    k = erinnerungen.mac_konfig()
    if not k["aktiv"]:
        return {"aktiv": False}
    return {"aktiv": True, "listen": k["listen"],
            "offen": [{"id": e["id"], "liste": e["liste"], "titel": e["titel"], "aktion": e["aktion"]}
                      for e in erinnerungen.offene_aenderungen("mac")]}


def erinnerungen_melden(bericht: dict) -> dict:
    """The Mac app reports after its reminder sync: the current content of each
    managed list (snapshot) and the result of every change it applied. We reuse the
    shared store (erinnerungen.py), so the chat and the overview see one picture."""
    n_listen = n_erg = 0
    for l in (bericht.get("listen") or [])[:50]:
        name = str(l.get("name", "")).strip()
        if name:
            erinnerungen.snapshot(name, l.get("eintraege") or [])
            n_listen += 1
    for e in (bericht.get("ergebnisse") or [])[:200]:
        eid = str(e.get("id", ""))
        if re.fullmatch(r"[0-9a-f]{12}", eid):
            try:
                erinnerungen.ergebnis(eid, bool(e.get("ok")), str(e.get("grund", "")))
                n_erg += 1
            except erinnerungen.ErinnerungFehler:
                pass   # an unknown/already-answered change is simply skipped
    # The Mac also reports the names of all its reminder lists, so the page can
    # offer them as one-click checkboxes (read-only -- nothing is synced until picked).
    if "verfuegbar" in bericht:
        erinnerungen.verfuegbare_setzen(bericht.get("verfuegbar") or [])
    with _lock:
        daten = _laden()
        daten.setdefault("mac", {}).setdefault("zustand", {})["erinnerungen"] = time.strftime("%H:%M")
        _speichern(daten)
    return {"listen": n_listen, "ergebnisse": n_erg}


def ergebnis(auftrag_id: str, ok: bool, ausgabe: str) -> dict:
    with _lock:
        daten = _laden()
        a = next((x for x in daten["auftraege"] if x["id"] == auftrag_id), None)
        if not a:
            raise MacFehler(t("Unbekannter Auftrag", "unknown job"), 404)
        a.update(status="fertig" if ok else "fehler", fertig=time.time(), ausgabe=str(ausgabe or "")[:MAX_AUSGABE])
        if ok:
            daten.setdefault("zuletzt_ok", {})[a["werkzeug"]] = time.time()
        _speichern(daten)
    # ADR-0206: after a recipe note was created, read the folder back so the new
    # recipe is answerable right away (only if none is already waiting).
    # Other note folders are never read back.
    if ok and a.get("werkzeug") == "notiz" and (a.get("parameter") or {}).get("ordner", "Rezepte") == "Rezepte":
        try:
            auftrag("rezepte_lesen", None, "auto-nach-notiz")
        except Exception:  # noqa: BLE001 -- best effort; the daily run covers it anyway
            pass
    if ok and a.get("werkzeug") == "musik_kaeufe" and (meldung := musik_import.fertig_text()):
        _melden(*meldung)
    if not ok:
        # Only the tool's name and the first line of the error -- the output may name private files.
        _melden(f"Mac: {WERKZEUGE.get(a['werkzeug'], {}).get('titel', a['werkzeug'])} fehlgeschlagen",
                (str(ausgabe or "").strip().splitlines() or ["ohne Meldung"])[0][:140] + " · Antippen für Details.")
    return {"id": auftrag_id, "status": a["status"]}


# --- Schedule, push, watchdog ----------------------------------------------------------
def _zeitplan(daten: dict) -> dict:
    return {**ZEITPLAN_STANDARD, **(daten.get("zeitplan") or {})}


def _aktiv(daten: dict, werkzeug: str) -> bool:
    """A scheduled tool runs only when it is set up on this installation."""
    if werkzeug == "icloud_sync":
        return bool(daten.get("ziel") and (daten.get("ssh") or {}).get("freigegeben"))
    if werkzeug == "fotos_sync":
        return bool((daten.get("fotos") or {}).get("aktiv"))
    if werkzeug == "rezepte_lesen":
        return True   # read-only, needs no setup beyond the app offering the tool
    return False


def _zeitplan_anlegen(daten: dict, werkzeuge: list) -> None:
    """Queue today's scheduled run of each tool once its hour has come. A Mac
    that was asleep at that hour gets it on its next report (catch-up)."""
    heute, stunde = time.strftime("%Y-%m-%d"), time.localtime().tm_hour
    gelaufen = daten.setdefault("zeitplan_gelaufen", {})
    for werkzeug, um in _zeitplan(daten).items():
        if um is None or werkzeug not in werkzeuge or not _aktiv(daten, werkzeug):
            continue
        if stunde < um or gelaufen.get(werkzeug) == heute:
            continue
        if any(a["werkzeug"] == werkzeug and a["status"] in ("wartet", "laeuft") for a in daten["auftraege"]):
            continue
        daten["auftraege"] = verlauf.kappen(daten["auftraege"] + [{"id": secrets.token_hex(6), "werkzeug": werkzeug, "parameter": {},
                                                    "status": "wartet", "angelegt": time.time(), "von": "zeitplan"}])
        gelaufen[werkzeug] = heute


def _musik_anlegen(daten: dict, werkzeuge: list) -> None:
    """Queue the next small package of purchased songs once the previous one is done (ADR-0224)."""
    if "musik_kaeufe" not in werkzeuge:
        return
    bisher = [a for a in daten["auftraege"] if a["werkzeug"] == "musik_kaeufe"]
    for a in bisher:
        if a["status"] == "laeuft" and musik_import.haengt(a):
            a.update(status="verloren", fertig=time.time())
    if any(a["status"] in ("wartet", "laeuft") for a in bisher):
        return
    if musik_import.faellig(bisher[-1] if bisher else None):
        daten["auftraege"] = verlauf.kappen(daten["auftraege"] + [{"id": secrets.token_hex(6), "werkzeug": "musik_kaeufe", "parameter": {},
                                                    "status": "wartet", "angelegt": time.time(), "von": "zeitplan"}])


def zeitplan_setzen(plan: dict) -> dict:
    """{werkzeug: hour 0-23 or None} for the scheduled tools."""
    neu = {}
    for werkzeug in ZEITPLAN_STANDARD:
        wert = (plan or {}).get(werkzeug, ZEITPLAN_STANDARD[werkzeug])
        if wert is not None:
            wert = int(wert)
            if not 0 <= wert <= 23:
                raise MacFehler(t("Uhrzeit: volle Stunde 0-23", "time: full hour 0-23"))
        neu[werkzeug] = wert
    with _lock:
        daten = _laden()
        daten["zeitplan"] = neu
        _speichern(daten)
    return neu


def _melden(titel: str, text: str) -> None:
    """Push to the owner's devices; a missing push setup must never break the agent."""
    try:
        import mitteilungen
        mitteilungen.senden("mac", titel, text, url="/mac", tag="mac-agent")
    except Exception:  # noqa: BLE001
        pass


def waechter_einmal() -> None:
    """Push once a day per tool when a set-up tool has had no successful run for
    WAECHTER_TAGE days (Mac closed for days, app not running, permission lost)."""
    with _lock:
        daten = _laden()
        heute = time.strftime("%Y-%m-%d")
        gemeldet = daten.setdefault("waechter_gemeldet", {})
        faellig = []
        for werkzeug in ZEITPLAN_STANDARD:
            if not _aktiv(daten, werkzeug) or _zeitplan(daten).get(werkzeug) is None:
                continue
            zuletzt = (daten.get("zuletzt_ok") or {}).get(werkzeug) or daten.get("eingerichtet", {}).get(werkzeug)
            if zuletzt is None:
                daten.setdefault("eingerichtet", {})[werkzeug] = time.time()   # grace period starts now
                continue
            if time.time() - zuletzt > WAECHTER_TAGE * 86400 and gemeldet.get(werkzeug) != heute:
                gemeldet[werkzeug] = heute
                faellig.append(werkzeug)
        _speichern(daten)
    for werkzeug in faellig:
        _melden(f"Mac: {WERKZEUGE[werkzeug]['titel']} seit {WAECHTER_TAGE} Tagen nicht gelaufen",
                "Ist der Mac zugeklappt oder die Mnemosyneum-App beendet? Antippen für den Zustand.")


def waechter_schleife() -> None:
    """Background thread of the Job API (started in job_api.main)."""
    while True:
        time.sleep(WAECHTER_INTERVALL)
        try:
            waechter_einmal()
        except Exception:  # noqa: BLE001 -- the watchdog must never die
            pass


# --- Target folder and SSH key (choosable per installation) ------------------------
def _bereiche() -> list[str]:
    """Areas the target may lie in: the installation's allowed local targets
    from the backup page (Archive, Private, ... on this server)."""
    import backup_manager
    return backup_manager.load_settings().get("pull_target_roots") or []


def ziel_optionen() -> list[dict]:
    """Each allowed area with its free space, for the choice on the page."""
    out = []
    for b in _bereiche():
        try:
            frei = shutil.disk_usage(b).free
        except OSError:
            continue
        out.append({"bereich": b, "name": Path(b).name, "frei_gb": round(frei / 1e9)})
    return out


def ziel_setzen(bereich: str, unterordner: str) -> dict:
    """Choose where the Mac's files land: <area>/<sub-folder>. Created for the
    transfer account; the SSH access is pointed at it (if a key is approved)."""
    import backup_manager
    unterordner = (unterordner or ZIEL_STANDARD).strip().strip("/")
    if not _UNTERORDNER.match(unterordner):
        raise MacFehler(t("Ordnername: Buchstaben, Ziffern, Leerzeichen, . _ -", "folder name: letters, digits, space, . _ -"))
    if bereich not in _bereiche():
        raise MacFehler(t("Dieser Bereich ist nicht erlaubt", "this area is not allowed"))
    ziel = backup_manager.check_local_path(os.path.join(bereich, unterordner), _bereiche(), "Ziel")
    Path(ziel).mkdir(parents=True, exist_ok=True)
    # Owner: the transfer account; group "users" + setgid, so the owner's SMB
    # user can read (and tidy up) what arrives.
    shutil.chown(ziel, SSH_KONTO, "users")
    os.chmod(ziel, 0o2775)
    # Default ACL: whatever arrives is group-writable for "users", whatever the
    # Mac's rsync does with permissions -- macOS ships openrsync, which has no
    # --chmod (found 2026-12-08), so the server takes care of it.
    for args in (["-R", "-m"], ["-R", "-d", "-m"]):
        subprocess.run(["setfacl", *args, "g::rwX,o::rX", ziel], capture_output=True, check=False)
    # The area itself may be closed to everyone but its owner (OpenMediaVault puts
    # such an ACL on shared folders: "Private" had group::--- and the first real
    # run failed with "Permission denied", 2026-12-08). The transfer account only
    # gets the right to pass through (--x): it cannot list or read the area, only
    # reach the target inside it.
    subprocess.run(["setfacl", "-m", f"u:{SSH_KONTO}:--x", bereich], capture_output=True, check=False)
    with _lock:
        daten = _laden()
        daten["ziel"] = ziel
        _speichern(daten)
    if daten.get("ssh", {}).get("freigegeben"):
        _ssh_einrichten(daten["ssh"]["schluessel"], ziel)
    return {"ziel": ziel}


def ssh_melden(schluessel: str) -> dict:
    """The app sends the public part of its own SSH key; an administrator
    approves it on the page before it can write anything."""
    schluessel = " ".join(str(schluessel or "").split())
    if not _SSH_SCHLUESSEL.match(schluessel):
        raise MacFehler(t("Kein gültiger öffentlicher SSH-Schlüssel (ed25519)", "not a valid public SSH key (ed25519)"))
    with _lock:
        daten = _laden()
        alt = daten.get("ssh", {})
        if alt.get("schluessel") != schluessel:          # a new key always needs a new approval
            daten["ssh"] = {"schluessel": schluessel, "freigegeben": False, "gemeldet": time.time()}
            _speichern(daten)
    return {"freigegeben": daten["ssh"].get("freigegeben", False)}


def ssh_freigeben() -> dict:
    with _lock:
        daten = _laden()
        ssh = daten.get("ssh") or {}
        if not ssh.get("schluessel"):
            raise MacFehler(t("Die App hat noch keinen SSH-Schlüssel gemeldet", "the app has not reported an SSH key yet"))
        if not daten.get("ziel"):
            raise MacFehler(t("Erst den Zielordner wählen", "choose the target folder first"))
        ssh["freigegeben"] = True
        _speichern(daten)
    _ssh_einrichten(ssh["schluessel"], daten["ziel"])
    return {"freigegeben": True, "ziel": daten["ziel"]}


def _ssh_einrichten(schluessel: str, ziel: str) -> None:
    """authorized_keys of the transfer account: exactly this key, forced to
    rrsync write-only on the target (restrict = no terminal, no forwarding).
    The account needs a real shell for the forced command and membership in
    _ssh; nologin made every login fail before."""
    home = Path(f"/home/{SSH_KONTO}")
    (home / ".ssh").mkdir(mode=0o700, exist_ok=True)
    zeile = f'restrict,command="{RRSYNC} -wo {ziel}" {schluessel}\n'
    datei = home / ".ssh" / "authorized_keys"
    datei.write_text(zeile)
    for pfad in (home / ".ssh", datei):
        shutil.chown(pfad, SSH_KONTO, SSH_KONTO)
    datei.chmod(0o600)
    subprocess.run(["usermod", "-s", "/bin/sh", "-aG", SSH_GRUPPE, SSH_KONTO], check=True, capture_output=True)


# --- iCloud Drive: folders left out (choosable per installation) -----------------------
# e.g. "Videos" (films and a series, copied once into Jellyfin instead, 2026-12-08).
def _icloud(daten: dict) -> dict:
    return {"ausschliessen": [], **(daten.get("icloud") or {})}


def icloud_setzen(ausschliessen: list) -> dict:
    """Top-level iCloud Drive folders the app leaves out of icloud_sync."""
    liste = []
    for name in ausschliessen if isinstance(ausschliessen, list) else []:
        name = str(name).strip().strip("/")
        if name and _UNTERORDNER.match(name) and name not in liste:
            liste.append(name)
    with _lock:
        daten = _laden()
        daten["icloud"] = {"ausschliessen": liste[:50]}
        _speichern(daten)
    return _icloud(daten)


# --- Photos -> Immich (choosable per installation) -----------------------------------
# The Mac exports unmodified originals (same bytes the Immich iPhone app uploads,
# so Immich's own checksum check skips what is already there) and uploads them
# through the Immich API. The Immich API key belongs to the person and stays in
# the Mac's keychain -- the server only says WHERE (address, album) and whether
# it is allowed at all. Nothing is deleted in Immich or on the Mac.
def _fotos(daten: dict) -> dict:
    return {"aktiv": False, "immich_url": "", "album": "", **(daten.get("fotos") or {})}


def fotos_setzen(aktiv: bool, immich_url: str, album: str) -> dict:
    immich_url = (immich_url or "").strip().rstrip("/")
    if immich_url and not _URL.match(immich_url):
        raise MacFehler(t("Immich-Adresse: https://host[:port]", "Immich address: https://host[:port]"))
    album = " ".join(str(album or "").split())[:80]
    with _lock:
        daten = _laden()
        daten["fotos"] = {"aktiv": bool(aktiv), "immich_url": immich_url, "album": album}
        _speichern(daten)
    return _fotos(daten)


def immich_platz_gb() -> int | None:
    """Free space where Immich stores uploads (its /data mount), or None."""
    r = subprocess.run(["docker", "inspect", IMMICH_CONTAINER, "--format",
                        '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}'],
                       capture_output=True, text=True, timeout=10)
    quelle = r.stdout.strip()
    if r.returncode != 0 or not quelle:
        return None
    try:
        return round(shutil.disk_usage(quelle).free / 1e9)
    except OSError:
        return None


# --- For administrators (page /mac, later Nemo) ------------------------------------
def auftrag(werkzeug: str, parameter: dict | None = None, von: str = "") -> dict:
    if werkzeug not in WERKZEUGE:
        raise MacFehler(t(f"Unbekanntes Werkzeug: {werkzeug}", f"unknown tool: {werkzeug}"))
    if werkzeug == "fotos_sync" and not _fotos(_laden())["aktiv"]:
        raise MacFehler(t("Fotos nach Immich ist auf dieser Installation nicht eingeschaltet", "photos to Immich is not switched on for this installation"))
    if werkzeug == "musik_kaeufe" and not musik_import.uebersicht()["aktiv"]:
        raise MacFehler(t("Gekaufte Musik laden ist nicht eingeschaltet", "fetching purchased music is not switched on"))
    eintrag = {"id": secrets.token_hex(6), "werkzeug": werkzeug,
               "parameter": parameter if isinstance(parameter, dict) else {},
               "status": "wartet", "angelegt": time.time(), "von": str(von)[:40]}
    with _lock:
        daten = _laden()
        daten["auftraege"] = verlauf.kappen(daten["auftraege"] + [eintrag])
        _speichern(daten)
    return eintrag


def _zustellen(daten: dict) -> list:
    """Server messages not yet handed to the app; marked delivered as they are returned.
    Called under _lock inside melden(), so each message reaches the Mac exactly once."""
    offen = [n for n in daten.get("nachrichten", []) if n["richtung"] == "server" and not n.get("zugestellt")]
    for n in offen:
        n["zugestellt"] = time.time()
    return [{"id": n["id"], "text": n["text"], "zeit": n["zeit"]} for n in offen]


def nachricht(text: str, richtung: str) -> dict:
    """Message between the administrators and the Mac app (ADR-0172, Nachrichtenkanal).
    richtung "server" = from an administrator to the app, "mac" = from the app to the server.
    Plain text only; the page /mac shows both directions."""
    text = str(text or "").strip()[:MAX_NACHRICHTEN_TEXT]
    if not text:
        raise MacFehler(t("Leere Nachricht", "empty message"))
    if richtung not in ("server", "mac"):
        raise MacFehler(t("Unbekannte Richtung", "unknown direction"))
    eintrag = {"id": secrets.token_hex(6), "richtung": richtung, "text": text, "zeit": time.time()}
    with _lock:
        daten = _laden()
        daten.setdefault("nachrichten", []).append(eintrag)
        daten["nachrichten"] = verlauf.kappen(daten["nachrichten"])
        _speichern(daten)
    return eintrag


def nachrichten_leeren() -> dict:
    """ADR-0179: den Mac-Nachrichtenkanal leeren (Verwalter, mit Rückfrage auf der Seite)."""
    with _lock:
        daten = _laden()
        n = len(daten.get("nachrichten", []))
        daten["nachrichten"] = []
        _speichern(daten)
    return {"entfernt": n}


def auftraege_leeren() -> dict:
    """ADR-0179: den Auftrags-Verlauf leeren -- laufende/wartende Aufträge bleiben,
    nur die erledigten/fehlgeschlagenen werden entfernt."""
    with _lock:
        daten = _laden()
        alle = daten.get("auftraege", [])
        behalten = [a for a in alle if a.get("status") in ("wartet", "laeuft")]
        daten["auftraege"] = behalten
        _speichern(daten)
    return {"entfernt": len(alle) - len(behalten)}


def nachricht_loeschen(eintrag_id: str) -> dict:
    """ADR-0180: eine einzelne Mac-Nachricht löschen (Papierkorb je Zeile auf /mac)."""
    with _lock:
        daten = _laden()
        behalten = [n for n in daten.get("nachrichten", []) if n.get("id") != eintrag_id]
        entfernt = len(daten.get("nachrichten", [])) - len(behalten)
        if entfernt:
            daten["nachrichten"] = behalten
            _speichern(daten)
    return {"entfernt": entfernt}


def auftrag_loeschen(eintrag_id: str) -> dict:
    """ADR-0180: einen einzelnen Auftrag aus dem Verlauf löschen (Papierkorb je Zeile)."""
    with _lock:
        daten = _laden()
        behalten = [a for a in daten.get("auftraege", []) if a.get("id") != eintrag_id]
        entfernt = len(daten.get("auftraege", [])) - len(behalten)
        if entfernt:
            daten["auftraege"] = behalten
            _speichern(daten)
    return {"entfernt": entfernt}


def uebersicht() -> dict:
    with _lock:
        daten = _laden()
        _verloren_markieren(daten)
    mac = daten.get("mac") or {}
    ssh = daten.get("ssh") or {}
    return {"online": time.time() - mac.get("zuletzt", 0) < ONLINE_SEKUNDEN, "mac": mac,
            "werkzeuge": WERKZEUGE, "auftraege": list(reversed(daten["auftraege"][-30:])),
            "ziel": daten.get("ziel", ""), "ziel_optionen": ziel_optionen(), "ziel_standard": ZIEL_STANDARD,
            "nachrichten": list(reversed(daten.get("nachrichten", [])[-30:])),
            "ssh": {"gemeldet": bool(ssh.get("schluessel")), "freigegeben": bool(ssh.get("freigegeben")),
                    "fingerabdruck": ssh.get("schluessel", "")[-24:]},
            "fotos": {**_fotos(daten), "platz_gb": immich_platz_gb()},
            "icloud": _icloud(daten),
            "musik": musik_import.uebersicht(),
            "erinnerungen": erinnerungen.mac_konfig(),   # ADR-0178: per-list routing + switch
            "verlauf_grenze": verlauf.grenze(),          # ADR-0179: shared limit for histories/messages
            "zeitplan": _zeitplan(daten), "zuletzt_ok": daten.get("zuletzt_ok") or {}}


def schluessel_neu(anlegen, entfernen, binden) -> dict:
    """New key with scope "mac" for the app, replacing the old one.
    anlegen/entfernen/binden are job_api._add_user/_remove_user/_bind_message_address (the key file lives there)."""
    entfernen(CLIENT_ID)
    # "nachrichten": the app's message view (ADR-0173); binds only the address "mac", see binden().
    eintrag = anlegen(CLIENT_ID, "Mac-Agent", ["mac", "nachrichten"])
    binden(CLIENT_ID, "mac")
    return {"schluessel": eintrag["key"], "id": CLIENT_ID}
