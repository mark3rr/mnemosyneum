#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D from photos: proof of isolation (ADR-0119)
# -----------------------------------------------------------------------------
# File    : scripts/3d-aus-fotos/isolation-check.py
# Usage   : sudo scripts/3d-aus-fotos/isolation-check.py [--spur MARKE] [--json]
# Model   : scripts/dienst/dienst-isolation-check.py (ADR-0108)
#
# Uploaded photos are third-party data (AGENTS.md). This script checks that
# the separation is actually SET UP that way -- not just intended:
#
#   A User           mnemo-3d: UID 64030, no login, no home, no groups
#   B Workspace      auftraege/ 0700 and mnemo-3d only, outside the repo
#   C Containers     running; no network, user 64030, file system read-
#                    only, no capabilities, no-new-privileges, not
#                    privileged, only the allowed mount points
#   D Sandbox live   probe INSIDE the container: repo/disks invisible, only /arbeit
#                    writable, no network interface except "lo"
#   E Separation     workspace in no backup job, no pipeline/
#                    wiki/package configuration; package contains no jobs/weights
#   F Trace (optional, --spur MARKER) after a test job: the marker (e.g.
#                    in the name and metadata of a test photo) appears
#                    nowhere outside the workspace, the photos are deleted
#
# Exit 0 = all green.
# =============================================================================
from __future__ import annotations

import argparse
import grp
import json
import os
import pwd
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASIS = Path(os.environ.get("MNEMO_3D_DIR", "/var/lib/mnemo-3d"))
AUFTRAEGE = BASIS / "auftraege"
DIENST_ID = 64030
CONTAINER = ("mnemo-3d-schnell", "mnemo-3d-genau")
# Allowed mount points per container: target -> (source ends with, writable)
ERLAUBT = {
    "/arbeit": (str(AUFTRAEGE), True),
    "/modelle": (str(BASIS / "modelle"), False),
    "/app": ("services/ki/3d-aus-fotos/worker", False),
}

ergebnisse: list[dict] = []


def melden(gruppe: str, pruefung: str, ok: bool, info: str = "") -> None:
    ergebnisse.append({"gruppe": gruppe, "pruefung": pruefung, "ok": bool(ok), "info": info})


def run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


# --- A User ------------------------------------------------------------------
def pruefe_benutzer() -> None:
    try:
        pw = pwd.getpwnam("mnemo-3d")
    except KeyError:
        melden("A", "Systembenutzer mnemo-3d vorhanden", False, "scripts/3d-aus-fotos/einrichten.sh ausführen")
        return
    melden("A", "Systembenutzer mnemo-3d mit UID 64030", pw.pw_uid == DIENST_ID == pw.pw_gid, f"uid {pw.pw_uid}")
    melden("A", "keine Anmeldung möglich", pw.pw_shell in ("/usr/sbin/nologin", "/bin/false", "/sbin/nologin"), pw.pw_shell)
    melden("A", "kein Home-Verzeichnis", not Path(pw.pw_dir).exists(), pw.pw_dir)
    gruppen = [g.gr_name for g in grp.getgrall() if "mnemo-3d" in g.gr_mem]
    melden("A", "in keiner weiteren Gruppe", not gruppen, ", ".join(gruppen) or "nur eigene")


# --- B Workspace -------------------------------------------------------------
def pruefe_arbeitsbereich() -> None:
    if not AUFTRAEGE.is_dir():
        melden("B", "Auftragsordner vorhanden", False, str(AUFTRAEGE))
        return
    st = AUFTRAEGE.stat()
    melden("B", "Auftragsordner 0700", stat.S_IMODE(st.st_mode) == 0o700, oct(stat.S_IMODE(st.st_mode)))
    melden("B", "Auftragsordner gehört mnemo-3d", st.st_uid == DIENST_ID, f"uid {st.st_uid}")
    innen = str(AUFTRAEGE.resolve()).startswith(str(REPO.resolve()) + "/")
    melden("B", "außerhalb des Repos", not innen, str(AUFTRAEGE.resolve()))
    offen = [p.name for p in AUFTRAEGE.iterdir()
             if p.is_dir() and stat.S_IMODE(p.stat().st_mode) & 0o077]
    melden("B", "Auftragsordner nur für den Besitzer", not offen, ", ".join(offen[:3]) or "alle 0700")


# --- C Containers ------------------------------------------------------------
def pruefe_container() -> None:
    for name in CONTAINER:
        r = run(["docker", "inspect", name])
        if r.returncode != 0:
            melden("C", f"{name} vorhanden", False, "nicht gestartet")
            continue
        info = json.loads(r.stdout)[0]
        hc = info["HostConfig"]
        melden("C", f"{name} läuft", info["State"]["Running"], info["State"]["Status"])
        melden("C", f"{name} ohne Netzwerk", hc.get("NetworkMode") == "none", hc.get("NetworkMode"))
        melden("C", f"{name} Benutzer 64030", info["Config"].get("User") == f"{DIENST_ID}:{DIENST_ID}", info["Config"].get("User"))
        melden("C", f"{name} Dateisystem schreibgeschützt", hc.get("ReadonlyRootfs") is True)
        melden("C", f"{name} alle Fähigkeiten entzogen", (hc.get("CapDrop") or []) == ["ALL"] and not hc.get("CapAdd"),
               str(hc.get("CapDrop")))
        melden("C", f"{name} no-new-privileges", any("no-new-privileges" in s for s in hc.get("SecurityOpt") or []))
        melden("C", f"{name} nicht privilegiert", hc.get("Privileged") is False)
        falsch = []
        for m in info.get("Mounts", []):
            ziel = m.get("Destination")
            erwartet = ERLAUBT.get(ziel)
            if not erwartet or not m.get("Source", "").endswith(erwartet[0]) or (m.get("RW") and not erwartet[1]):
                falsch.append(f"{ziel}<-{m.get('Source')}{' rw' if m.get('RW') else ''}")
        melden("C", f"{name} nur erlaubte Einhängepunkte", not falsch, "; ".join(falsch) or
               ", ".join(sorted(m["Destination"] for m in info.get("Mounts", []))))


# --- D Sandbox live ----------------------------------------------------------
PROBE = r"""
import os, json
def schreibbar(p):
    try:
        f = os.path.join(p, ".probe-%d" % os.getpid()); open(f, "w").close(); os.remove(f); return True
    except OSError:
        return False
print(json.dumps({
  "uid": os.getuid(),
  "netz": sorted(os.listdir("/sys/class/net")),
  # Host data can only appear through a mount, so look at the mount table, not
  # at folder contents: the Ubuntu 24.04 base image ships /home/ubuntu with the
  # /etc/skel dotfiles, which the old "folder not empty" test took for a leak
  # (2026-12-06). Field 5 of mountinfo is the mount point.
  "repo_sichtbar": os.path.exists("/Mnemosyneum") or any(
      ziel == wurzel or ziel.startswith(wurzel + "/")
      for ziel in (zeile.split()[4] for zeile in open("/proc/self/mountinfo"))
      for wurzel in ("/srv", "/home", "/mnt", "/media", "/Mnemosyneum")),
  "docker_socket": os.path.exists("/var/run/docker.sock"),
  "schreibbar": {p: schreibbar(p) for p in ("/", "/app", "/arbeit", "/etc", "/opt", "/modelle") if os.path.isdir(p)},
}))
"""


def pruefe_sandbox() -> None:
    for name in CONTAINER:
        r = run(["docker", "exec", name, "python3", "-c", PROBE], timeout=60)
        if r.returncode != 0:
            melden("D", f"{name} Probe", False, (r.stderr or r.stdout).strip()[:100])
            continue
        p = json.loads(r.stdout.strip().splitlines()[-1])
        melden("D", f"{name} läuft als 64030", p["uid"] == DIENST_ID, str(p["uid"]))
        melden("D", f"{name} nur Schnittstelle lo", p["netz"] == ["lo"], ", ".join(p["netz"]))
        melden("D", f"{name} Repo/Platten/Home unsichtbar", not p["repo_sichtbar"])
        melden("D", f"{name} kein Docker-Socket", not p["docker_socket"])
        sw = p["schreibbar"]
        melden("D", f"{name} nur /arbeit beschreibbar",
               sw.get("/arbeit") is True and not any(v for k, v in sw.items() if k != "/arbeit"),
               ", ".join(k for k, v in sw.items() if v))


# --- E Separation ------------------------------------------------------------
def pruefe_trennung() -> None:
    marke = str(BASIS)
    jobs_datei = REPO / "config" / "mnemo" / "backup" / "jobs.json"
    try:
        jobs = json.loads(jobs_datei.read_text()) if jobs_datei.exists() else {}
    except ValueError:
        jobs = {}
    treffer = []
    for jid, job in (jobs.items() if isinstance(jobs, dict) else []):
        for q in [job.get("source")] + list(job.get("sources") or []):
            q = (q or {}).get("path") if isinstance(q, dict) else q
            if q and (marke + "/").startswith(str(q).rstrip("/") + "/"):
                treffer.append(f"{jid}:{q}")
    melden("E", "in keinem Backup-Job", not treffer, ", ".join(treffer) or f"{len(jobs)} Jobs geprüft")
    dateien = [REPO / "scripts" / "knowledge-pipeline-run.sh", REPO / "config" / "mnemo" / "wiki-publisher.yml",
               REPO / "scripts" / "install" / "build-release.sh", REPO / "scripts" / "jobs" / "backup_manager.py",
               *sorted((REPO / "services" / "system" / "backup").glob("*.service")),
               *sorted((REPO / "workflows").glob("*.json")), *sorted((REPO / "knowledge" / "sources").glob("*.json"))]
    gefunden = [str(p.relative_to(REPO)) for p in dateien if p.exists() and "mnemo-3d" in p.read_text(errors="replace")]
    melden("E", "in keiner Pipeline-/Wiki-/Backup-/Paket-Konfiguration", not gefunden,
           ", ".join(gefunden[:3]) or f"{len(dateien)} Dateien")
    clean = REPO / "generated" / "release" / "mnemosyneum-clean"
    if clean.exists():
        gross = run(["find", str(clean), "-path", "*/.git", "-prune", "-o", "-type", "f",
                     "(", "-name", "*.ckpt", "-o", "-name", "*.onnx", "-o", "-name", "auftrag.json", ")", "-print"]).stdout.strip()
        melden("E", "Paket ohne Modellgewichte/Aufträge", not gross, gross[:100])


# --- F Trace -----------------------------------------------------------------
def pruefe_spur(marke: str) -> None:
    orte = [str(REPO), "/tmp", "/var/log", "/root", "/home"]
    r = run(["grep", "-rIl", "--exclude-dir=.git", "--exclude-dir=node_modules", "-F", marke, *orte], timeout=600)
    treffer = [z for z in r.stdout.splitlines() if not z.startswith(str(BASIS))]
    melden("F", "Marke außerhalb des Arbeitsbereichs nicht zu finden", not treffer, "; ".join(treffer[:3]) or "nirgends")
    j = run(["journalctl", "--since", "-1 day", "--no-pager", "-q", "-g", marke])
    melden("F", "Marke nicht im Journal", marke not in j.stdout)
    for name in CONTAINER:
        logs = run(["docker", "logs", name])
        melden("F", f"Marke nicht in den Protokollen von {name}", marke not in logs.stdout + logs.stderr)
    rohe = sorted(str(p) for p in AUFTRAEGE.glob("*/fotos/*"))
    laufend = [p for p in rohe if json.loads((Path(p).parents[1] / "status.json").read_text()).get("status")
               in ("hochladen", "wartend", "laeuft")] if rohe else []
    melden("F", "keine Fotos abgeschlossener Aufträge mehr vorhanden", len(rohe) == len(laufend),
           f"{len(rohe) - len(laufend)} übrig" if len(rohe) != len(laufend) else "alle gelöscht")


def main() -> int:
    ap = argparse.ArgumentParser(description="Nachweis der Abkapselung von '3D aus Fotos' (ADR-0119)")
    ap.add_argument("--spur", help="Testmarke, die außerhalb des Arbeitsbereichs nicht auftauchen darf")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if os.geteuid() != 0:
        print("bitte mit sudo ausführen", file=sys.stderr)
        return 2
    pruefe_benutzer()
    pruefe_arbeitsbereich()
    pruefe_container()
    pruefe_sandbox()
    pruefe_trennung()
    if a.spur:
        pruefe_spur(a.spur)
    gut = sum(e["ok"] for e in ergebnisse)
    if a.json:
        print(json.dumps({"ok": gut == len(ergebnisse), "gut": gut, "gesamt": len(ergebnisse), "pruefungen": ergebnisse},
                         ensure_ascii=False, indent=1))
    else:
        for e in ergebnisse:
            print(f"  {'✓' if e['ok'] else '✗'} [{e['gruppe']}] {e['pruefung']}" + (f"  ({e['info']})" if e["info"] else ""))
        print(f"\n{gut}/{len(ergebnisse)} Prüfungen bestanden")
    return 0 if gut == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
