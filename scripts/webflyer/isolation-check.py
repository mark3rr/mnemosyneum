#!/usr/bin/env python3
"""Proof that customer flyers stay sealed off (ADR-0142, AGENTS.md "Fremde Daten").

Usage: sudo python3 scripts/webflyer/isolation-check.py      (exit 1 on any failure)

Checks:
  1. Work area /var/lib/mnemo-webflyer: owner mnemo-webflyer, mode 0700,
     outside the repository.
  2. No backup job and no knowledge source points into the work area.
  3. Inside the real worker sandbox (same unit properties the manager uses):
     no network, repository and data disks invisible, other projects invisible,
     only the own project writable, the Ollama gate is the only way out.
  4. ADR-0145: the sites' passwords (.zugang) are root-only and invisible in the
     sandbox; the coder chat's Job API client may only use the webflyer routes.
  5. ADR-0146: customers' webspace logins (.kunden) are root-only, invisible in the
     sandbox and not in the repository's own connection files.
"""
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "jobs"))
import webflyer_manager as wm  # noqa: E402  -- same sandbox definition as in production

fails = 0


def check(ok: bool, label: str) -> None:
    global fails
    print(("OK    " if ok else "FEHLER ") + label)
    fails += not ok


# --- 1. Work area --------------------------------------------------------------
st = wm.BASE.stat()
check(pwd.getpwuid(st.st_uid).pw_name == wm.USER, f"{wm.BASE} gehört {wm.USER}")
check(stat.S_IMODE(st.st_mode) == 0o700, f"{wm.BASE} hat Rechte 0700")
check(REPO not in wm.BASE.resolve().parents, "Arbeitsbereich liegt außerhalb des Repositorys")

# --- 2. Backups and knowledge ----------------------------------------------------
jobs = json.loads((REPO / "config" / "mnemo" / "backup" / "jobs.json").read_text() or "{}")
pfade = [s.get("path", "") for j in (jobs.values() if isinstance(jobs, dict) else []) for s in j.get("sources") or []]
pfade += [j.get("local_target", "") for j in (jobs.values() if isinstance(jobs, dict) else [])]
check(not any(p and (str(wm.BASE).startswith(p.rstrip("/") + "/") or p.startswith(str(wm.BASE))) for p in pfade),
      "kein Backup-Job erfasst den Arbeitsbereich")
quellen = [json.loads(f.read_text()).get("uri", "") for f in (REPO / "knowledge" / "sources").glob("*.json")]
check(not any(str(wm.BASE) in q for q in quellen), "keine Wissensquelle zeigt in den Arbeitsbereich")

# --- 3. Sandbox probe --------------------------------------------------------------
PROBE = r'''
import os, socket, sys
own, other, repo = sys.argv[1], sys.argv[2], sys.argv[3]
def test(fn):
    try:
        fn(); return True
    except Exception:
        return False
print("NETZ", test(lambda: socket.create_connection(("1.1.1.1", 443), timeout=3)))
print("LOCALHOST", test(lambda: socket.create_connection(("127.0.0.1", 6333), timeout=3)))
print("REPO", test(lambda: os.listdir(repo)))
print("DATENPLATTEN", any(d.startswith("dev-disk") for d in os.listdir("/srv")))
print("ANDERES_PROJEKT", test(lambda: os.listdir(other)))
print("EIGENES_PROJEKT", test(lambda: open(os.path.join(own, "probe"), "w").write("x")))
print("ZUGANG", test(lambda: os.listdir(sys.argv[4])))
print("KUNDEN", test(lambda: os.listdir(sys.argv[5])))
'''
uid = pwd.getpwnam(wm.USER).pw_uid
own, other = wm.BASE / "probe000000000000", wm.BASE / "probe111111111111"
for d in (own, other):
    d.mkdir(mode=0o700, exist_ok=True)
    os.chown(d, uid, uid)
try:
    shutil.rmtree(wm.BASE / ".bin", ignore_errors=True)
    shutil.copytree(wm.WORKER_SRC, wm.BASE / ".bin", ignore=shutil.ignore_patterns("__pycache__"))
    (wm.BASE / ".bin" / "probe.py").write_text(PROBE)
    cmd = wm._sandbox_cmd(own.name, own / ".ollama.sock", [str(own), str(other), str(REPO), str(wm.ACCESS_DIR), str(wm.CUSTOMER_DIR)])
    cmd[cmd.index(f"{wm.BASE}/.bin/worker.py")] = f"{wm.BASE}/.bin/probe.py"
    out = dict(l.split(" ", 1) for l in subprocess.run(cmd, capture_output=True, text=True).stdout.split("\n") if " " in l)
    check(out.get("NETZ") == "False", "Sandbox: kein Internet")
    check(out.get("LOCALHOST") == "False", "Sandbox: localhost (Qdrant) gesperrt")
    check(out.get("REPO") == "False", "Sandbox: Repository unsichtbar")
    check(out.get("DATENPLATTEN") == "False", "Sandbox: Datenplatten unsichtbar")
    check(out.get("ANDERES_PROJEKT") == "False", "Sandbox: andere Projekte unsichtbar")
    check(out.get("EIGENES_PROJEKT") == "True", "Sandbox: eigenes Projekt beschreibbar")
    check(out.get("ZUGANG") == "False", "Sandbox: Passwörter der Websites (.zugang) unsichtbar")
    check(out.get("KUNDEN") == "False", "Sandbox: Webspace-Zugänge der Kunden (.kunden) unsichtbar")
finally:
    for d in (own, other):
        shutil.rmtree(d, ignore_errors=True)
    (wm.BASE / ".bin" / "probe.py").unlink(missing_ok=True)

# --- 4. Passwords and the coder chat's key -------------------------------------
if wm.ACCESS_DIR.exists():
    st = wm.ACCESS_DIR.stat()
    check(st.st_uid == 0 and stat.S_IMODE(st.st_mode) == 0o700, f"{wm.ACCESS_DIR}: root, 0700")
clients = json.loads((REPO / "config" / "mnemo" / "job-api-clients.json").read_text() or "{}")
tool = clients.get("openwebui-webflyer")
if tool:
    check(tool.get("scopes") == ["webflyer"], "Coder-Chat-Schlüssel darf nur /v1/webflyer")

# --- 5. Customers' webspace logins ---------------------------------------------
if wm.CUSTOMER_DIR.exists():
    st = wm.CUSTOMER_DIR.stat()
    check(st.st_uid == 0 and stat.S_IMODE(st.st_mode) == 0o700, f"{wm.CUSTOMER_DIR}: root, 0700")
eigene = json.loads((REPO / "config" / "mnemo" / "backup" / "connections.json").read_text() or "{}")
check(not any(c.startswith("kunde-") for c in eigene), "keine Kunden-Zugänge in config/mnemo/backup/connections.json")
check(not list((REPO / "config" / "mnemo" / "backup" / "secrets").glob("conn-kunde-*")), "keine Kunden-Passwörter unter config/mnemo/backup/secrets")

print(f"\n{fails} Fehler")
sys.exit(1 if fails else 0)
