#!/usr/bin/env python3
"""Flash ESP32/ESP8266 devices with ESPHome -- only after the owner approves.

Part of the local agent (ADR-0141, ADR-0144). The agent itself can never
flash: inside its sandbox it only writes a *request* (an ESPHome YAML plus the
target). This root-only tool queues the request, notifies the owner by push,
and flashes it once the owner approves (CLI or the /esphome page of the Job API).

Usage (as root):
  flash.py liste                         open and finished requests
  flash.py zeigen ID                     YAML, target and ESPHome validation
  flash.py freigeben ID [--ja]           compile and upload (asks unless --ja)
  flash.py ablehnen ID                   reject, the request is deleted
  flash.py geraete                       USB serial ports that may be flashed
  flash.py einreihen DIR [--quelle Q]    queue all requests in DIR (lokal.sh)
  flash.py neu DATEI ZIEL                queue a request by hand

Targets: an IP address or hostname (OTA, the device already runs ESPHome)
or "usb:<name>" with a name from /dev/serial/by-id (first flash by cable).

Safety, and why:
  - USB ports used by other services are refused. The Zigbee coordinator sits
    on a USB serial port too (/dev/ttyUSB0 on this server, 2026-12-05);
    flashing it by mistake would take down the whole Zigbee network.
  - Wi-Fi passwords etc. stay in /etc/mnemosyneum/esphome-secrets.yaml (root,
    0600, referenced with !secret). The agent never sees them.
  - ESPHome runs in its pinned container: no capabilities, the request folder
    read-only, only the build cache writable. Host network is needed for OTA
    in the home network and for the one-time toolchain download.

Depends on: Docker, image pinned in ESPHOME_IMAGE, scripts/jobs/push_notify.py
(optional, for the push message).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "jobs"))
from sprache import gespeichert, t  # noqa: E402 -- ADR-0149: messages German/English per request

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[2]
BASE = Path(os.environ.get("MNEMO_ESPHOME_DIR", "/var/lib/mnemo-esphome"))
QUEUE = BASE / "anfragen"
BUILD = BASE / "build"            # PlatformIO toolchains + build output (~1-2 GB)
SECRETS = Path("/etc/mnemosyneum/esphome-secrets.yaml")
ZIGBEE_CONFIG = REPO / "services/smarthome/zigbee2mqtt/data/configuration.yaml"
# 2026.11.2 "stable", pinned by digest so a request flashes the same way tomorrow.
ESPHOME_IMAGE = ("ghcr.io/esphome/esphome@sha256:"
                 "1898bdecfa289519a5a345178f33a10b9d90fee0600d85349660733098bd1e70")
CONTAINER_UID = 64041              # unprivileged owner of the build cache
FLASH_TIMEOUT = 1800               # first compile downloads the toolchain
MAX_YAML_BYTES = 64_000            # a device config is a few KB; more = mistake
KEEP_DONE_DAYS = 30                # finished requests are kept this long for the log

ID_RE = re.compile(r"^[0-9a-f]{12}$")
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$")


# --- Requests ----------------------------------------------------------------
def _meta(rid: str) -> dict:
    return json.loads((QUEUE / rid / "anfrage.json").read_text())


def _save_meta(rid: str, meta: dict) -> None:
    (QUEUE / rid / "anfrage.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))


def _check_id(rid: str) -> str:
    if not ID_RE.match(rid or "") or not (QUEUE / rid).is_dir():
        raise SystemExit(t(f"flash: keine Anfrage {rid!r}", f"flash: no request {rid!r}"))
    return rid


def queue_request(yaml_text: str, target: str, source: str, note: str = "") -> str:
    """Validate the target, store YAML + metadata, send a push. Returns the id."""
    target = target.strip()
    _resolve_target(target)                       # refuse bad targets right away
    if len(yaml_text.encode()) > MAX_YAML_BYTES or "esphome:" not in yaml_text:
        raise SystemExit(t("flash: das ist keine ESPHome-Konfiguration (Abschnitt esphome: fehlt)", "flash: this is not an ESPHome configuration (section esphome: missing)"))
    rid = uuid.uuid4().hex[:12]
    d = QUEUE / rid
    d.mkdir(parents=True, mode=0o700)
    (d / "geraet.yaml").write_text(yaml_text)
    name = (re.search(r"^\s*name:\s*['\"]?([\w-]+)", yaml_text, re.M) or [None, "?"])[1]
    _save_meta(rid, {"id": rid, "name": name, "ziel": target, "quelle": source, "hinweis": note[:500],
                     "status": "offen", "angelegt": time.strftime("%Y-%m-%d %H:%M:%S")})
    _push(f"ESP flashen? ({name})", f"Ziel {target}. Freigeben unter /esphome oder: mnemo esp freigeben {rid}")
    return rid


def list_requests() -> list[dict]:
    if not QUEUE.is_dir():
        return []
    out = []
    for d in sorted(QUEUE.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            out.append(_meta(d.name))
        except (OSError, ValueError):
            continue
    return out


def cleanup() -> None:
    """Drop finished requests after KEEP_DONE_DAYS (open ones stay until decided)."""
    limit = time.time() - KEEP_DONE_DAYS * 86400
    for m in list_requests():
        d = QUEUE / m["id"]
        if m.get("status") != "offen" and d.stat().st_mtime < limit:
            shutil.rmtree(d, ignore_errors=True)


# --- Targets -----------------------------------------------------------------
def _busy_ports() -> set[str]:
    """Real device paths other services use -- never flash these."""
    busy = set()
    try:
        m = re.search(r"^\s*port:\s*(\S+)", ZIGBEE_CONFIG.read_text(), re.M)
        if m:
            busy.add(os.path.realpath(m.group(1)))
    except OSError:
        pass
    # Belt and braces: anything that names itself a Zigbee/Thread radio.
    for p in Path("/dev/serial/by-id").glob("*"):
        if re.search(r"zigbee|thread|zbt|conbee|skyconnect", p.name, re.I):
            busy.add(os.path.realpath(p))
    return busy


def usb_ports() -> list[dict]:
    busy = _busy_ports()
    return [{"name": p.name, "geraet": os.path.realpath(p), "gesperrt": os.path.realpath(p) in busy}
            for p in sorted(Path("/dev/serial/by-id").glob("*"))]


def _resolve_target(target: str) -> tuple[str, str]:
    """('ota', host) or ('usb', /dev/...). Raises SystemExit if not allowed."""
    if target.startswith("usb:"):
        name = target[4:]
        p = Path("/dev/serial/by-id") / name
        if "/" in name or not p.exists():
            raise SystemExit(t(f"flash: USB-Gerät {name!r} nicht gefunden (flash.py geraete)", f"flash: USB device {name!r} not found (flash.py geraete)"))
        real = os.path.realpath(p)
        if real in _busy_ports():
            raise SystemExit(t(f"flash: {name} wird von einem anderen Dienst benutzt (Zigbee) -- gesperrt", f"flash: {name} is used by another service (Zigbee) -- blocked"))
        return "usb", real
    if not HOST_RE.match(target):
        raise SystemExit(t(f"flash: ungültiges Ziel {target!r} (IP, Hostname oder usb:<name>)", f"flash: invalid target {target!r} (IP, host name or usb:<name>)"))
    return "ota", target


# --- ESPHome in its container -------------------------------------------------
def _esphome(rid: str, args: list[str], device: str | None = None, timeout: int = FLASH_TIMEOUT):
    """Run ESPHome on the request's YAML. Copies the YAML into the build cache
    because ESPHome writes .esphome/ next to the config file."""
    BUILD.mkdir(parents=True, exist_ok=True)
    work = BUILD / "config"
    work.mkdir(exist_ok=True)
    shutil.copy(QUEUE / rid / "geraet.yaml", work / f"{rid}.yaml")
    if SECRETS.exists():
        shutil.copy(SECRETS, work / "secrets.yaml")
        os.chmod(work / "secrets.yaml", 0o600)
    else:
        (work / "secrets.yaml").unlink(missing_ok=True)
    subprocess.run(["chown", "-R", f"{CONTAINER_UID}:{CONTAINER_UID}", str(BUILD)], check=True)
    cmd = ["docker", "run", "--rm", "--network", "host", "--user", f"{CONTAINER_UID}:{CONTAINER_UID}",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
           "-e", "HOME=/build", "-e", "PLATFORMIO_CORE_DIR=/build/platformio",
           # The image expects its configs in /config (it creates /config/.esphome).
           "-v", f"{BUILD}:/build", "-v", f"{work}:/config", "-w", "/config"]
    if device:  # dialout access for the one serial port, nothing else
        cmd += ["--device", device, "--group-add", str(os.stat(device).st_gid)]
    cmd += [ESPHOME_IMAGE, *args]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    finally:
        (work / "secrets.yaml").unlink(missing_ok=True)   # secrets only exist during a run


def validate(rid: str) -> tuple[bool, str]:
    r = _esphome(rid, ["config", f"{rid}.yaml"], timeout=300)
    text = (r.stdout + r.stderr)
    # Never show secret values: ESPHome prints the resolved config.
    text = re.sub(r"(password|ssid|key|token)(\s*:\s*)\S+", r"\1\2***", text, flags=re.I)
    return r.returncode == 0, text[-4000:]


def flash(rid: str) -> tuple[bool, str]:
    meta = _meta(rid)
    kind, where = _resolve_target(meta["ziel"])   # checked again: ports change
    meta.update(status="läuft", gestartet=time.strftime("%Y-%m-%d %H:%M:%S"))
    _save_meta(rid, meta)
    r = _esphome(rid, ["run", f"{rid}.yaml", "--no-logs", "--device", where],
                 device=where if kind == "usb" else None)
    log = (r.stdout + r.stderr)[-20000:]
    (QUEUE / rid / "flash.log").write_text(log)
    ok = r.returncode == 0
    meta.update(status="geflasht" if ok else "fehlgeschlagen", beendet=time.strftime("%Y-%m-%d %H:%M:%S"))
    _save_meta(rid, meta)
    _push(f"ESP {'geflasht' if ok else 'Flashen fehlgeschlagen'} ({meta['name']})", f"Ziel {meta['ziel']}")
    return ok, log[-3000:]


def reject(rid: str) -> None:
    shutil.rmtree(QUEUE / rid)


def _push(title: str, text: str) -> None:
    try:
        sys.path.insert(0, str(REPO / "scripts" / "jobs"))
        import push_notify
        push_notify.send_all(title, text, url="/esphome", tag="esphome")
    except Exception:  # noqa: BLE001 -- without push set up, the CLI still works
        pass


# --- CLI ---------------------------------------------------------------------
def main() -> int:
    if os.geteuid() != 0:
        print("flash: bitte als root (sudo) ausführen", file=sys.stderr)
        return 1
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("liste")
    sub.add_parser("geraete")
    for name in ("zeigen", "ablehnen"):
        sub.add_parser(name).add_argument("id")
    p = sub.add_parser("freigeben"); p.add_argument("id"); p.add_argument("--ja", action="store_true")
    p = sub.add_parser("einreihen"); p.add_argument("dir"); p.add_argument("--quelle", default="lokaler Agent")
    p = sub.add_parser("neu"); p.add_argument("datei"); p.add_argument("ziel")
    a = ap.parse_args()
    QUEUE.mkdir(parents=True, exist_ok=True, mode=0o700)

    if a.cmd == "liste":
        cleanup()
        for m in list_requests():
            print(f"{m['id']}  {m['status']:<14} {m['name']:<20} {m['ziel']:<28} {m['angelegt']}  ({m['quelle']})")
        return 0
    if a.cmd == "geraete":
        for u in usb_ports():
            print(f"usb:{u['name']}  -> {u['geraet']}" + ("   GESPERRT (anderer Dienst)" if u["gesperrt"] else ""))
        return 0
    if a.cmd == "einreihen":
        # The agent's request folder: <n>.json = {"datei": "x.yaml", "ziel": ..., "hinweis": ...}
        d = Path(a.dir)
        for req in sorted(d.glob("*.json")):
            try:
                r = json.loads(req.read_text())
                yaml_file = (d / Path(r["datei"]).name)
                rid = queue_request(yaml_file.read_text(), r["ziel"], a.quelle, r.get("hinweis", ""))
                print(f"Flash-Anfrage {rid} ({r['ziel']}) wartet auf Freigabe: mnemo esp zeigen {rid}")
            except (OSError, ValueError, KeyError, SystemExit) as exc:
                print(f"Flash-Anfrage {req.name} verworfen: {exc}")
        return 0
    if a.cmd == "neu":
        rid = queue_request(Path(a.datei).read_text(), a.ziel, "von Hand")
        print(f"Flash-Anfrage {rid} angelegt")
        return 0

    rid = _check_id(a.id)
    if a.cmd == "zeigen":
        m = _meta(rid)
        print(json.dumps(m, ensure_ascii=False, indent=2))
        print("\n--- geraet.yaml ---\n" + (QUEUE / rid / "geraet.yaml").read_text())
        ok, text = validate(rid)
        print(f"--- ESPHome-Prüfung: {'OK' if ok else 'FEHLER'} ---\n{text if not ok else ''}")
        return 0 if ok else 1
    if a.cmd == "ablehnen":
        reject(rid)
        print("abgelehnt und gelöscht")
        return 0
    if a.cmd == "freigeben":
        m = _meta(rid)
        if m["status"] not in ("offen", "fehlgeschlagen"):
            raise SystemExit(t(f"flash: Anfrage ist {m['status']}", f"flash: request is {gespeichert(m['status'])}"))
        if not a.ja and input(f"{m['name']} nach {m['ziel']} flashen? Zum Bestätigen 'ja' tippen: ").strip() != "ja":
            print("nicht geflasht")
            return 1
        ok, tail = flash(rid)
        print(tail)
        print("geflasht" if ok else "FEHLGESCHLAGEN -- Protokoll: " + str(QUEUE / rid / "flash.log"))
        return 0 if ok else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
