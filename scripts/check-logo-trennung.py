#!/usr/bin/env python3
"""Proof that pictures on the logo page stay sealed off (ADR-0153, AGENTS.md "Fremde Daten").

Usage: sudo python3 scripts/check-logo-trennung.py      (exit 1 on any failure)

An uploaded picture can be a customer's logo, so the logo page follows the
third-party data rule. Checks:
  1. Work area /var/lib/mnemo-logo: root, mode 0700 (projects too), outside
     the repository; nothing older than the deletion deadline.
  2. No backup job and no knowledge source points into the work area.
  3. The vectorizer sandbox (same unit properties logo_manager uses): no
     network, work area and secret files unreadable, system read-only.
  4. The chat tool's Job API client may only use the logo routes; paired app
     keys (logo-…) likewise (ADR-0154).
  5. No sketch left in ComfyUI's input folder (the bridge deletes it after use).
"""
import json
import stat
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "jobs"))
import logo_manager as lm  # noqa: E402  -- same paths and sandbox as in production

fails = 0


def check(ok: bool, label: str) -> None:
    global fails
    print(("OK    " if ok else "FEHLER ") + label)
    fails += not ok


# --- 1. Work area --------------------------------------------------------------
basis = lm.BASIS
if basis.exists():
    st = basis.stat()
    check(st.st_uid == 0 and stat.S_IMODE(st.st_mode) == 0o700, f"{basis}: root, 0700")
    projekte = [p for p in basis.iterdir() if p.is_dir()]
    check(all(stat.S_IMODE(p.stat().st_mode) == 0o700 for p in projekte), f"{len(projekte)} Projektordner mit 0700")
    grenze = time.time() - lm.FRIST_TAGE * 86400 - 86400   # one day of slack: deletion runs on use
    check(all(p.stat().st_mtime >= grenze for p in projekte), f"nichts älter als {lm.FRIST_TAGE} Tage")
else:
    print(f"HINWEIS {basis} gibt es noch nicht (noch kein Logo angelegt)")
check(not str(basis.resolve()).startswith(str(REPO)), "Arbeitsbereich liegt außerhalb des Repositorys")

# --- 2. Backups and knowledge ----------------------------------------------------
jobs = json.loads((REPO / "config" / "mnemo" / "backup" / "jobs.json").read_text() or "{}")
pfade = [s.get("path", "") for j in (jobs.values() if isinstance(jobs, dict) else []) for s in j.get("sources") or []]
check(not any(p and (str(basis).startswith(p.rstrip("/")) or p.startswith(str(basis))) for p in pfade),
      "kein Backup-Job sichert den Arbeitsbereich")
quellen = [json.loads(f.read_text()).get("uri", "") for f in (REPO / "knowledge" / "sources").glob("*.json")]
check(not any(str(basis) in q for q in quellen), "keine Wissensquelle zeigt auf den Arbeitsbereich")

# --- 3. Vectorizer sandbox ---------------------------------------------------------
PROBE = r"""
import socket, pathlib
def darf(f):
    try: f(); return "JA"
    except Exception: return "nein"
print("netz", darf(lambda: socket.create_connection(("1.1.1.1", 53), timeout=3)))
print("arbeitsbereich", darf(lambda: list(pathlib.Path("%s").iterdir())))
print("schluessel", darf(lambda: pathlib.Path("%s").read_bytes()))
print("schreiben", darf(lambda: pathlib.Path("/opt/mnemo-vektor/probe").write_text("x")))
""" % (basis, REPO / "config" / "mnemo" / "job-api-clients.json")
r = subprocess.run(lm.SANDBOX + [lm.VEKTOR_PYTHON, "-I", "-c", PROBE], capture_output=True, text=True, timeout=60)
antwort = dict(z.split() for z in r.stdout.splitlines() if len(z.split()) == 2)
check(r.returncode == 0 and antwort.get("netz") == "nein", "Sandbox: kein Netz")
check(antwort.get("arbeitsbereich") == "nein", "Sandbox: Arbeitsbereich (andere Projekte) unlesbar")
check(antwort.get("schluessel") == "nein", "Sandbox: API-Schlüsseldatei unlesbar")
check(antwort.get("schreiben") == "nein", "Sandbox: System schreibgeschützt")

# --- 4. Chat tool key ---------------------------------------------------------------
clients = json.loads((REPO / "config" / "mnemo" / "job-api-clients.json").read_text())
eintrag = clients.get("openwebui-logo")
check(eintrag is None or eintrag.get("scopes") == ["logo"], "Schlüssel des Chat-Werkzeugs darf nur /v1/logo")
apps = {k: v for k, v in clients.items() if k.startswith("logo-")}
# App pairing was removed (ADR-0168): no "logo-..." app keys may be left behind.
check(not apps, f"keine App-Schlüssel aus der früheren Kopplung ({len(apps)} gefunden)")

# --- 5. Sketches in ComfyUI's input folder ------------------------------------------
sys.path.insert(0, str(REPO / "scripts" / "rag"))
import image_server  # noqa: E402  -- same folder as in production
alt = [f for f in image_server.INPUT_DIR.glob("*-skizze.png") if f.stat().st_mtime < time.time() - 900]
check(not alt, "keine liegengebliebene Skizze im ComfyUI-Eingangsordner")

print("\n" + ("Alles getrennt." if not fails else f"{fails} Prüfung(en) fehlgeschlagen."))
sys.exit(1 if fails else 0)
