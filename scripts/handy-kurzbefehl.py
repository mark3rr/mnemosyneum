#!/usr/bin/env python3
"""Send a notification to the phone whose tap starts an iOS shortcut.

What for: some things only the phone itself can do (e.g. read Apple's Reminders
      and print them). The server can't start the shortcut secretly,
      but it can nudge: it sends a notification via the Home Assistant app;
      a tap on it runs the named shortcut.
Where: on the server, typically as the command of a custom voice command
      (config/mnemo/zugaenge/sprachbefehle.json, see scripts/rag/sprachbefehle.py):
        {"stichwoerter": ["druck", "einkauf"],
         "befehl": ["python3", "scripts/handy-kurzbefehl.py",
                    "--geraet", "mobile_app_<name>", "--kurzbefehl", "<name of the shortcut>",
                    "--text", "Tippen, um den Einkaufszettel zu drucken"],
         "antwort": "Ich habe es an dein Handy geschickt."}
Requirement: Home Assistant app on the iPhone (service notify.mobile_app_…),
      HA token in config/mnemo/zugaenge/ (default: ha-kameras.secret).
Only this tool is in the package; device name and shortcut are kept privately in
the voice command file.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HA_URL = "http://127.0.0.1:8123"
TOKEN_DATEI = REPO / "config" / "mnemo" / "zugaenge" / "ha-kameras.secret"


def main() -> int:
    ap = argparse.ArgumentParser(description="Handy-Mitteilung, die beim Antippen einen Kurzbefehl startet")
    ap.add_argument("--geraet", required=True, help="notify-Dienst der HA-App, z. B. mobile_app_meiniphone")
    ap.add_argument("--kurzbefehl", required=True, help="Name des iOS-Kurzbefehls, genau wie in der App")
    ap.add_argument("--titel", default="Mnemosyneum")
    ap.add_argument("--text", default="Tippen, um den Kurzbefehl zu starten")
    ap.add_argument("--ha-url", default=HA_URL)
    ap.add_argument("--token-datei", default=str(TOKEN_DATEI))
    a = ap.parse_args()
    # The device name becomes part of the service address -> fixed character set.
    if not re.fullmatch(r"mobile_app_[a-z0-9_]+", a.geraet):
        print("--geraet muss wie mobile_app_<name> aussehen", file=sys.stderr)
        return 2
    daten = {"title": a.titel, "message": a.text,
             # The HA app starts the shortcut on tap (field "shortcut").
             "data": {"shortcut": {"name": a.kurzbefehl}}}
    try:
        token = Path(a.token_datei).read_text().strip()
        req = urllib.request.Request(
            f"{a.ha_url.rstrip('/')}/api/services/notify/{a.geraet}", data=json.dumps(daten).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            print(f"Mitteilung an {a.geraet} geschickt (HTTP {r.status})")
            return 0
    except (OSError, urllib.error.URLError) as exc:
        print(f"Mitteilung fehlgeschlagen: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
