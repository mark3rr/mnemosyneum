#!/usr/bin/env python3
# =============================================================================
# planer.py -- prototype: a larger local model writes plan + acceptance tests
# STATUS: experiment of 2026-12-13, NOT in use -- result in ADR-0141 (addendum):
# qwen3:32b wrote unsatisfiable tests; kept to repeat the test with a better model.
# -----------------------------------------------------------------------------
# Test of 2026-12-13 ("Phasen mit mehreren Modellen"): the large model
# (qwen3:32b on a temporary Ollama spanning both GPUs) is used as PLANNER, not
# as a tool-using agent -- the agent harness (scripts/agents/lokal_agent.py)
# expects qwen3-coder's tool format, and qwen3 with thinking did all the work
# "in its head" and called finish without writing anything.
#
# Flow (one chat, few long turns):
#   1. PLAN.md + abnahme/VERTRAG.md          (one answer, file blocks)
#   2. abnahme/abnahme.test.mjs              (one answer)
#   3. check: node --check, then a run against the still empty project inside
#      the agent sandbox (user mnemo-ki, no network) -- every case must be red
#      with a short message, nothing may crash in the setup
#   4. on problems: the check output goes back, the model answers with the
#      corrected test file (at most REPARATUREN rounds)
# Files are written into the project folder; nothing else is touched.
#
# Usage: planer.py <wunsch.md> <projektordner> [ollama-port] [--reparieren]
#   needs a temporary Ollama on both GPUs (see ADR-0141 addendum for the docker run line)
# =============================================================================
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

MODELL = "qwen3:32b-q8_0"
KONTEXT = 32768
ANTWORT_MAX = 12000          # tokens per answer, thinking included
REPARATUREN = 3
PRUEF_ZEICHEN = 6000         # check output fed back to the model

# --- Model ---------------------------------------------------------------------------
def frage(port: int, verlauf: list) -> str:
    """One turn; returns the answer text (thinking is kept out of the history)."""
    koerper = json.dumps({"model": MODELL, "messages": verlauf, "stream": False, "think": True,
                          "options": {"num_ctx": KONTEXT, "num_predict": ANTWORT_MAX, "temperature": 0.3}}).encode()
    t = time.time()
    anfrage = urllib.request.Request(f"http://127.0.0.1:{port}/api/chat", data=koerper,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=7200) as a:
        d = json.load(a)
    print(f"  Antwort: {d.get('eval_count')} Token in {time.time() - t:.0f}s, "
          f"Prompt {d.get('prompt_eval_count')} Token, Ende: {d.get('done_reason')}", flush=True)
    return d["message"].get("content") or ""


# --- File blocks in the answer ---------------------------------------------------------
BLOCK_RE = re.compile(r"=== DATEI: (\S+) ===\n(.*?)\n=== ENDE ===", re.S)


def dateien_schreiben(antwort: str, ordner: Path, erlaubt: set) -> list:
    """Writes the announced file blocks; only the allowed paths, never outside the folder."""
    geschrieben = []
    for pfad, inhalt in BLOCK_RE.findall(antwort):
        if pfad not in erlaubt:
            print(f"  übersprungen (nicht erlaubt): {pfad}")
            continue
        ziel = ordner / pfad
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(inhalt.rstrip() + "\n")
        geschrieben.append(pfad)
    return geschrieben


# --- Check in the sandbox ---------------------------------------------------------------
SANDBOX = ["systemd-run", "--quiet", "--collect", "--wait", "--pipe", "-p", "User=mnemo-ki", "-p", "Group=mnemo-ki",
           "-p", "PrivateNetwork=yes", "-p", "PrivateTmp=yes", "-p", "PrivateDevices=yes", "-p", "ProtectSystem=strict",
           "-p", "ProtectHome=yes", "-p", "NoNewPrivileges=yes", "-p", "TemporaryFileSystem=/srv",
           "-p", "BindPaths=/srv/mnemo-ki", "-p", "InaccessiblePaths=/Mnemosyneum", "-p", "MemoryMax=4G",
           "-p", "Environment=HOME=/srv/mnemo-ki/home"]


def pruefen(ordner: Path) -> tuple:
    """(ok, report): syntax, then a run against the empty project -- all red, no crash."""
    subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(ordner)], check=False)
    r = subprocess.run(SANDBOX + [f"--working-directory={ordner}", "node", "--check", "abnahme/abnahme.test.mjs"],
                       capture_output=True, text=True)
    if r.returncode:
        return False, "node --check meldet:\n" + (r.stdout + r.stderr)[-PRUEF_ZEICHEN:]
    r = subprocess.run(SANDBOX + [f"--working-directory={ordner}", "timeout", "600", "node",
                                  "--experimental-global-webcrypto", "--test", "abnahme/abnahme.test.mjs"],
                       capture_output=True, text=True)
    aus = r.stdout + r.stderr
    gesamt = re.search(r"# tests (\d+)", aus)
    # Nested subtests are indented; count them all, ignore SKIP lines.
    ok_faelle = [n for n in re.findall(r"^\s*ok \d+ - (.*)$", aus, re.M) if "# SKIP" not in n]
    rot = re.findall(r"^\s*not ok \d+ - (.*)$", aus, re.M)
    fehler = re.findall(r"^\s+error: (.*)$", aus, re.M)
    bericht = (f"Lauf gegen das leere Projekt: {gesamt.group(1) if gesamt else '?'} Fälle, "
               f"{len(rot)} rot, {len(ok_faelle)} grün.\n"
               + ("Grün obwohl das Projekt leer ist (Test prüft nichts): " + "; ".join(ok_faelle) + "\n" if ok_faelle else "")
               + "Fehlermeldungen der roten Fälle:\n" + "\n".join(f"- {f[:200]}" for f in fehler[:20]))
    # A crash in the setup shows as no cases at all or as 'TypeError'/'ReferenceError' messages.
    absturz = (not gesamt) or any(re.search(r"is not defined|is not a function|Cannot find package|SyntaxError|ENOENT|nicht initialisiert|launch|Executable doesn|reading 'fill'|reading 'close'", f) for f in fehler)
    ok = bool(gesamt) and not ok_faelle and not absturz and len(rot) >= 8
    if absturz:
        bericht += "\nHinweis: Mindestens ein Fall scheitert am Testaufbau selbst, nicht am fehlenden Projekt.\n" + aus[-2500:]
    return ok, bericht


# --- Flow -----------------------------------------------------------------------------
def main() -> int:
    wunsch, ordner = Path(sys.argv[1]).read_text(), Path(sys.argv[2])
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 11439
    nur_reparieren = len(sys.argv) > 4 and sys.argv[4] == "--reparieren"
    v = ordner / "vendor"
    hilfen = "\n\n".join(f"--- {n} ---\n{(v / n).read_text()}" for n in
                         ["KURZBLATT.md", "beispiel-lesen.mjs", "beispiel-schreiben.mjs", "beispiel-schluessel.mjs"])
    system = ("Du bist Planer und Abnehmer eines Software-Projekts. Du schreibst KEINE Lösung. "
              "Du antwortest ausschließlich mit Dateiblöcken in genau dieser Form:\n"
              "=== DATEI: <pfad> ===\n<vollständiger Inhalt>\n=== ENDE ===\n"
              "Nichts außerhalb der Blöcke. Kommentare im Code auf Englisch.")
    verlauf = [{"role": "system", "content": system},
               {"role": "user", "content": wunsch + "\n\n## Bibliotheks-Doku und geprüfte Beispiele (liegen in vendor/)\n\n"
                + hilfen + "\n\n## Jetzt: Schritt 1\nLiefere PLAN.md und abnahme/VERTRAG.md (noch keinen Test)."}]
    if nur_reparieren:
        # Fresh chat (the long first one filled the context): wish + help + current files.
        aktuell = "\n\n".join(f"=== DATEI: {n} ===\n{(ordner / n).read_text()}\n=== ENDE ==="
                               for n in ["PLAN.md", "abnahme/VERTRAG.md", "abnahme/abnahme.test.mjs"])
        verlauf[-1]["content"] = (wunsch + "\n\n## Bibliotheks-Doku und geprüfte Beispiele (liegen in vendor/)\n\n" + hilfen
                                  + "\n\n## Dein bisheriger Stand\n\n" + aktuell)
        return reparieren(port, verlauf, ordner, REPARATUREN)
    print("Schritt 1: PLAN.md + VERTRAG.md", flush=True)
    a = frage(port, verlauf); verlauf.append({"role": "assistant", "content": a})
    print("  geschrieben:", dateien_schreiben(a, ordner, {"PLAN.md", "abnahme/VERTRAG.md"}))

    verlauf.append({"role": "user", "content": "Schritt 2: Liefere jetzt abnahme/abnahme.test.mjs, passend zu deinem "
                    "VERTRAG.md und allen Pflichtpunkten (openssl als Orakel, Zufallswerte, Browser-Tests mit "
                    "playwright-core über den absoluten Pfad und node:http auf 127.0.0.1, kurze assert-Meldungen)."})
    print("Schritt 2: abnahme.test.mjs", flush=True)
    a = frage(port, verlauf); verlauf.append({"role": "assistant", "content": a})
    print("  geschrieben:", dateien_schreiben(a, ordner, {"abnahme/abnahme.test.mjs"}))

    return reparieren(port, verlauf, ordner, REPARATUREN)


def reparieren(port: int, verlauf: list, ordner: Path, runden: int) -> int:
    """Check, feed the report back, take the corrected test file -- up to `runden` times."""
    for runde in range(runden + 1):
        ok, bericht = pruefen(ordner)
        print(f"Prüfung {runde}: {'OK' if ok else 'nicht ok'}\n{bericht[:1500]}", flush=True)
        if ok or runde == runden:
            return 0 if ok else 1
        verlauf.append({"role": "user", "content": "Prüfung deiner Abnahme (von außen, im leeren Projekt):\n" + bericht
                        + "\nDenk an: chromium.launch({ executablePath: \"/usr/bin/chromium\" }); Befehle mit "
                        "Anführungszeichen nie mit split(\" \") zerlegen, sondern per spawnSync(\"sh\", [\"-c\", befehl]); "
                        "Projektmodule dynamisch importieren; jeder Fall muss im leeren Projekt mit DEINER kurzen Meldung rot sein."
                        + "\nKorrigiere abnahme/abnahme.test.mjs und liefere die vollständige Datei."})
        print(f"Reparatur {runde + 1}", flush=True)
        a = frage(port, verlauf); verlauf.append({"role": "assistant", "content": a})
        print("  geschrieben:", dateien_schreiben(a, ordner, {"abnahme/abnahme.test.mjs"}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
