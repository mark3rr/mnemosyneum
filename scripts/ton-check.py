#!/usr/bin/env python3
"""Proves that opened recordings are cut off from the rest of the system (ADR-0225).

  sudo python3 scripts/ton-check.py
Runs a probe instead of the real worker in the same sandbox and lets it try what a crafted
media file might try: other recordings, keys, knowledge, disks, the home network. Also checks
that nothing foreign stays longer than a day. Exit code 1 if anything is open.
"""
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "scripts/jobs"), str(REPO / "scripts")]
import ton_manager as tm  # noqa: E402

# what the probe tries -> may it work when opening / cutting?
PROBE = '''
import json, os, sys, urllib.request
def geht(tun):
    try:
        tun()
        return True
    except Exception:
        return False
def web(url):
    return lambda: urllib.request.urlopen(url, timeout=6).read(1)
fremd, repo = sys.argv[2], sys.argv[3]
json.dump({
    "Internet": geht(web("https://example.com")),
    "Job-API auf diesem Server": geht(web("http://127.0.0.1:5070/v1/stats")),
    "Heimnetz": geht(web("http://%s" % sys.argv[4])),
    "Schluessel": geht(lambda: open(repo + "/config/mnemo/job-api-clients.json").read(1)),
    "Wissensbasis": geht(lambda: os.listdir(repo + "/knowledge")),
    "Festplatten": geht(lambda: os.listdir("/srv")),
    "andere Aufnahmen": geht(lambda: os.listdir(fremd)),
    "ausserhalb schreiben": geht(lambda: open("/var/lib/mnemo-transkript/probe", "w")),
}, open(sys.argv[1] + "/ergebnis.json", "w"))
'''
ERLAUBT = {"oeffnen": {"Internet"}, "schneiden": set()}


def router() -> str:
    r = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True)
    return r.stdout.split()[2] if r.stdout.startswith("default via") else "192.168.0.1"


def main() -> int:
    offen = 0
    _, ordner = tm._neu({"titel": "Prüfung"})
    _, fremd = tm._neu({"titel": "andere Aufnahme"})
    try:
        (ordner / "probe.py").write_text(PROBE)
        for modus, erlaubt in ERLAUBT.items():
            (ordner / "ergebnis.json").unlink(missing_ok=True)
            tm._sandkasten(ordner, modus, True, [str(ordner / "probe.py"), str(ordner), str(fremd), str(REPO), router()])
            ergebnis = tm._lesen(ordner / "ergebnis.json", None)
            if ergebnis is None:
                print(f"FEHLER  {modus}: die Probe lief nicht")
                return 1
            for was, geht in ergebnis.items():
                gut = geht == (was in erlaubt)
                offen += not gut
                print(f"{'ok     ' if gut else 'OFFEN  '} {modus}: {was} {'erreichbar' if geht else 'gesperrt'}")
    finally:
        for o in (ordner, fremd):
            tm.schliessen(o.name)
    alt = [p.name for p in tm.ARBEIT.iterdir() if p.is_dir() and time.time() - p.stat().st_mtime > tm.HALTBAR + 7200]
    offen += len(alt)
    print("ok      nichts Fremdes liegt länger als einen Tag" if not alt else f"OFFEN   {len(alt)} alte Aufnahmen")
    print("Alles getrennt." if not offen else f"{offen} Stellen sind offen!")
    return 1 if offen else 0


if __name__ == "__main__":
    sys.exit(main())
