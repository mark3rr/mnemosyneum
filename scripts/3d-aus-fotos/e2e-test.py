#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- 3D from photos: end-to-end test via the Job API (ADR-0119)
# -----------------------------------------------------------------------------
# File    : scripts/3d-aus-fotos/e2e-test.py
# Usage   : sudo scripts/3d-aus-fotos/e2e-test.py --modus schnell --fotos bild.png
#           sudo scripts/3d-aus-fotos/e2e-test.py --modus genau --ordner ./fotos/
#           option --spur: test marker in the name + PNG text field of the first photo;
#           then isolation-check.py --spur MARKER (the marker must appear nowhere)
# Requires: running Job API (127.0.0.1:5070), administrator key from
#           config/mnemo/job-api-clients.json (hence sudo), standard library only
#
# Follows exactly the path of the page /3d: create a job, upload photos one by one,
# start, poll progress, fetch a ticket, download GLB/OBJ ZIP and
# check them (glTF signature, ZIP readable), delete the job. Additionally the
# protection: without key 401, wrong format 415, foreign ticket 401.
# =============================================================================
from __future__ import annotations

import argparse
import io
import json
import secrets
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
API = "http://127.0.0.1:5070/v1"


def admin_schluessel() -> str:
    clients = json.loads((REPO / "config" / "mnemo" / "job-api-clients.json").read_text())
    return next(c["key"] for c in clients.values() if c.get("enabled", True) and not c.get("scopes"))


def aufruf(pfad: str, methode="GET", daten: bytes | None = None, schluessel: str | None = None,
           typ="application/json") -> tuple[int, bytes]:
    kopf = {"Content-Type": typ}
    if schluessel:
        kopf["X-Mnemo-Api-Key"] = schluessel
    anfrage = urllib.request.Request(API + pfad, data=daten, method=methode, headers=kopf)
    try:
        with urllib.request.urlopen(anfrage, timeout=120) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def png_mit_marke(roh: bytes, marke: str) -> bytes:
    """Put a tEXt chunk with the test marker after the IHDR chunk of a PNG."""
    inhalt = b"Comment\x00" + marke.encode()
    block = struct.pack(">I", len(inhalt)) + b"tEXt" + inhalt + struct.pack(">I", zlib.crc32(b"tEXt" + inhalt))
    ende_ihdr = 8 + 4 + 4 + 13 + 4
    return roh[:ende_ihdr] + block + roh[ende_ihdr:]


def pruefe(bedingung: bool, text: str) -> None:
    print(f"  {'✓' if bedingung else '✗'} {text}", flush=True)
    if not bedingung:
        sys.exit(1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Ende-zu-Ende-Test 3D aus Fotos")
    ap.add_argument("--modus", choices=("schnell", "genau"), required=True)
    ap.add_argument("--fotos", nargs="*", type=Path, default=[])
    ap.add_argument("--ordner", type=Path)
    ap.add_argument("--spur", action="store_true", help="Testmarke einschleusen und danach suchen")
    ap.add_argument("--behalten", action="store_true", help="Auftrag am Ende nicht löschen")
    a = ap.parse_args()
    fotos = list(a.fotos) + (sorted(p for p in a.ordner.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
                             if a.ordner else [])
    if not fotos:
        ap.error("keine Fotos angegeben")
    key = admin_schluessel()
    marke = "spur" + secrets.token_hex(6) if a.spur else ""

    print("Absicherung:")
    code, _ = aufruf("/3d")
    pruefe(code == 401, f"ohne Schlüssel abgewiesen ({code})")

    print(f"Auftrag ({a.modus}, {len(fotos)} Foto(s)):")
    code, roh = aufruf("/3d", "POST", json.dumps({"modus": a.modus, "name": f"E2E {marke or 'Test'}"}).encode(), key)
    pruefe(code == 201, f"angelegt ({code})")
    auftrag = json.loads(roh)["id"]
    code, _ = aufruf(f"/3d/{auftrag}/foto", "POST", b"GIF89a-kein-erlaubtes-format", key, "application/octet-stream")
    pruefe(code == 415, f"falsches Format abgewiesen ({code})")
    for i, f in enumerate(fotos):
        daten = f.read_bytes()
        if marke and i == 0 and daten.startswith(b"\x89PNG"):
            daten = png_mit_marke(daten, marke)
        code, roh = aufruf(f"/3d/{auftrag}/foto", "POST", daten, key, "application/octet-stream")
        if code != 200:
            pruefe(False, f"Foto {i + 1} hochladen: {code} {roh[:120]!r}")
    pruefe(True, f"{len(fotos)} Foto(s) hochgeladen")
    code, _ = aufruf(f"/3d/{auftrag}/start", "POST", b"{}", key)
    pruefe(code == 200, f"gestartet ({code})")

    beginn, letzter = time.time(), ""
    while True:
        code, roh = aufruf(f"/3d/{auftrag}", schluessel=key)
        st = json.loads(roh)
        zeile = f"{st.get('status')} {st.get('fortschritt')}% {st.get('schritt')}"
        if zeile != letzter:
            print(f"    {time.time() - beginn:6.0f} s  {zeile}", flush=True)
            letzter = zeile
        if st.get("status") in ("fertig", "fehler", "abgebrochen"):
            break
        time.sleep(3)
    pruefe(st["status"] == "fertig", f"fertig nach {time.time() - beginn:.0f} s ({st.get('meldung') or st.get('geraet')})")
    print("    Kennzahlen:", json.dumps({k: st.get(k) for k in ("geraet", "dauer_s", "eckpunkte", "flaechen",
                                                             "glb_bytes", "fotos_genutzt", "hinweise")}, ensure_ascii=False))

    print("Ergebnis:")
    code, _ = aufruf(f"/3d/{auftrag}/modell.glb?ticket=falsch")
    pruefe(code == 401, f"ungültiges Ticket abgewiesen ({code})")
    ticket = json.loads(aufruf("/3d/ticket", schluessel=key)[1])["ticket"]
    code, glb = aufruf(f"/3d/{auftrag}/modell.glb?ticket={ticket}")
    pruefe(code == 200 and glb[:4] == b"glTF", f"GLB per Ticket geladen, glTF-Kennung ({len(glb) // 1024} KB)")
    code, z = aufruf(f"/3d/{auftrag}/modell.obj.zip?ticket={ticket}&download=1")
    namen = zipfile.ZipFile(io.BytesIO(z)).namelist() if code == 200 else []
    pruefe(any(n.endswith(".obj") for n in namen), f"OBJ-ZIP geladen: {', '.join(namen)}")
    ziel = Path("/tmp") / f"3d-e2e-{a.modus}.glb"
    ziel.write_bytes(glb)
    print(f"    GLB zur Ansicht: {ziel}")

    if a.spur:
        print("Spur:")
        r = subprocess.run([sys.executable, str(REPO / "scripts" / "3d-aus-fotos" / "isolation-check.py"), "--spur", marke])
        pruefe(r.returncode == 0, f"isolation-check.py --spur {marke}")
    if not a.behalten:
        code, roh = aufruf(f"/3d/{auftrag}/loeschen", "POST", b"{}", key)
        pruefe(code == 200 and json.loads(roh).get("geloescht"), "Auftrag gelöscht")
        code, _ = aufruf(f"/3d/{auftrag}", schluessel=key)
        pruefe(code == 404, f"danach nicht mehr abrufbar ({code})")
    print("E2E bestanden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
