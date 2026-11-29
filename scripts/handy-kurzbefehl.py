#!/usr/bin/env python3
"""Mitteilung ans Handy schicken, deren Antippen einen iOS-Kurzbefehl startet.

Wozu: Manche Dinge kann nur das Handy selbst (z. B. Apples Erinnerungen lesen
      und ausdrucken). Der Server kann den Kurzbefehl nicht heimlich starten,
      aber anstoßen: Er schickt über die Home-Assistant-App eine Mitteilung;
      ein Tipp darauf führt den genannten Kurzbefehl aus.
Wo:   Auf dem Server, typischerweise als Kommando eines eigenen Sprachbefehls
      (config/mnemo/zugaenge/sprachbefehle.json, siehe scripts/rag/sprachbefehle.py):
        {"stichwoerter": ["druck", "einkauf"],
         "befehl": ["python3", "scripts/handy-kurzbefehl.py",
                    "--geraet", "mobile_app_<name>", "--kurzbefehl", "<Name des Kurzbefehls>",
                    "--text", "Tippen, um den Einkaufszettel zu drucken"],
         "antwort": "Ich habe es an dein Handy geschickt."}
Voraussetzung: Home-Assistant-App auf dem iPhone (Dienst notify.mobile_app_…),
      HA-Token in config/mnemo/zugaenge/ (Standard: ha-kameras.secret).
Im Paket ist nur dieses Werkzeug; Gerätename und Kurzbefehl stehen privat in
der Sprachbefehl-Datei.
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
    # Der Gerätename wird Teil der Dienst-Adresse -> fester Zeichensatz.
    if not re.fullmatch(r"mobile_app_[a-z0-9_]+", a.geraet):
        print("--geraet muss wie mobile_app_<name> aussehen", file=sys.stderr)
        return 2
    daten = {"title": a.titel, "message": a.text,
             # Die HA-App startet beim Antippen den Kurzbefehl (Feld "shortcut").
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
