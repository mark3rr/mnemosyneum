#!/usr/bin/env python3
# =============================================================================
# werkstatt.py -- "Projektwerkstatt": drives a project from the planner's
# acceptance tests to a published, green result with the local coder
# -----------------------------------------------------------------------------
# Roles (ADR-0141 addendum 2026-12-13):
#   planner  (Claude, later a large local model) writes, once per project:
#            scripts/agents/abnahme/<projekt>/VERTRAG.md + abnahme.test.mjs
#            scripts/agents/abnahme/<projekt>/werkstatt.json  (the parts)
#            scripts/agents/abnahme/<projekt>/teil-<n>.md      (one brief per part)
#   coder    (local qwen3-coder via scripts/agents/lokal.sh, sandboxed) builds part
#            by part; this script feeds failing test output back automatically.
#   reviewer (Claude, only when stuck): gets a short review request, answers with a
#            hint file; the coder continues with that hint.
# No reference solution: the acceptance tests are checked without one (syntax, the
# oracle commands run, every case red in the empty project with its own message).
#
# Usage (root, on the server; the Job API starts these as transient units):
#   werkstatt.py planen <projekt>      Claude plans from generated/werkstatt/<projekt>/wunsch.md,
#                                      then the acceptance is checked and the parts run (start)
#   werkstatt.py start  <projekt>      check the acceptance, then run all parts
#   werkstatt.py weiter <projekt>      continue: after a hint of the owner, a stop or a restart
#   werkstatt.py aendern <projekt>     work on an existing project (ADR-0230): Claude turns
#                                      generated/werkstatt/<projekt>/aenderung.md into new
#                                      acceptance cases, only the parts they turn red are built
#   werkstatt.py version <projekt> <nr>  take an earlier finished version again
#   werkstatt.py status <projekt>      print the status JSON
# Claude (planner and reviewer) runs headless with Read/Write/Edit only, in its own folder
# under /srv/mnemo-ki/werkstatt-claude/ -- no shell, no network tools, nothing else to write.
# Budget per project and per change (werkstatt.json "budget", defaults below); when the review
# budget is used up, the run waits for a hint from the owner (page /werkstatt).
# Every finished state is kept as a version (versionen/<nr>), and the published result stays
# as it was until a change is completely green -- a change can never cost what already works.
# Look check: a project with a web page also gets abnahme/_optik/optik.test.mjs (fixed style
# rules in Chromium) and a last part "optik" -- the functional tests never checked the look.
# Push (web push to the owner's devices): project done, waiting for a hint, planning or
# acceptance failed, unexpected error.
# State: generated/werkstatt/<projekt>/status.json (read by the Job API / tile later),
#        review requests, hints and versions next to it.
# Tests: python3 -B scripts/agents/test_werkstatt.py
# =============================================================================
import json
import os
import re
import hashlib
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ABNAHME_WURZEL = REPO / "scripts" / "agents" / "abnahme"
ZUSTAND_WURZEL = REPO / "generated" / "werkstatt"
AGENT_BASIS = Path("/srv/mnemo-ki")
VENDOR_QUELLE = REPO / "scripts" / "agents" / "vendor"
AUTO_RUNDEN = 2            # automatic retries per part with the failing test output
SCHRITTE = 80              # step limit per coder run
FEHLER_ZEILEN = 30         # failing-test lines fed back to the coder
CLAUDE_ORDNER = AGENT_BASIS / "werkstatt-claude"
CLAUDE_ZEIT = 1800         # seconds per Claude call
BUDGET = {"planer": 2, "review": 3}   # Claude calls per project (planning incl. one repair)
BEISPIEL = "subnetz"       # a finished project whose acceptance serves as the pattern
VERSIONEN = 10             # finished versions kept per project
# Two GPUs (2026-12-13): GPU 1 (coding instance, 127.0.0.1:11437 via CODER_ZIEL) is always a
# slot; GPU 0 (chat instance, 11434) only when its free memory holds the coder model, i.e.
# no chat model is loaded -- and the coder lets go of it one minute after its last turn.
# GPU 1 (coding instance, default gate target) is always a slot. GPU 0 (chat instance) only
# when its VRAM holds the coder model, i.e. no chat model is loaded. The CPU is a THIRD slot
# for a further independent part when both GPUs are taken -- it is 5-10x slower (measured
# 2026-12-13: 13.6 tok/s) and uses all cores, so it is gated on free RAM and load, runs in
# its own on-demand Ollama (no GPU) and is torn down at the end.
GPU0_PORT = 11434
GPU0_FREI_MB = 20800       # qwen3-coder:30b with 32k context needs ~20.5 GB
GPU_HALTEN = "1m"          # free the GPU 0 / CPU model shortly after a run
CPU_PORT = 11440
CPU_CONTAINER = "ollama-werkstatt-cpu"
CPU_RAM_FREI_MB = 24000    # free RAM the coder model needs on the CPU, plus headroom
CPU_LAST_PRO_KERN = 0.6    # 1-min load per core below this, so the server stays responsive
CODER_FALLBACK_BILD = "ollama/ollama@sha256:0ff452f6a4c3c5bb4ab063a1db190b261d5834741a519189ed5301d50e4434d1"
SLOT_NAME = {1: "GPU 1", 0: "GPU 0", -1: "CPU"}
_sperre = threading.RLock()  # status and log are shared by the part threads
_cpu_sperre = threading.Lock()
_cpu_eigen = False           # this process started the CPU instance -> only then it may stop it
_review_sperre = threading.Lock()  # one Claude review at a time (shared budget), without blocking the log

SANDBOX = ["systemd-run", "--quiet", "--collect", "--wait", "--pipe", "-p", "User=mnemo-ki", "-p", "Group=mnemo-ki",
           "-p", "PrivateNetwork=yes", "-p", "PrivateTmp=yes", "-p", "PrivateDevices=yes", "-p", "ProtectSystem=strict",
           "-p", "ProtectHome=yes", "-p", "NoNewPrivileges=yes", "-p", "TemporaryFileSystem=/srv",
           "-p", "BindPaths=/srv/mnemo-ki", "-p", "InaccessiblePaths=/Mnemosyneum", "-p", "MemoryMax=4G",
           "-p", "Environment=HOME=/srv/mnemo-ki/home"]


# --- State ----------------------------------------------------------------------------
def zustand_pfad(projekt: str) -> Path:
    return ZUSTAND_WURZEL / projekt / "status.json"


def laden(projekt: str) -> dict:
    p = zustand_pfad(projekt)
    return json.loads(p.read_text()) if p.exists() else {}


def speichern(projekt: str, z: dict) -> None:
    with _sperre:
        _speichern(projekt, z)


def _speichern(projekt: str, z: dict) -> None:
    p = zustand_pfad(projekt)
    p.parent.mkdir(parents=True, exist_ok=True)
    z["aktualisiert"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    p.write_text(json.dumps(z, ensure_ascii=False, indent=2))


def log(z: dict, text: str) -> None:
    with _sperre:
        print(text, flush=True)
        z.setdefault("protokoll", []).append(f"{time.strftime('%H:%M:%S')} {text}")


def melden(z: dict, titel: str, text: str, dringend: bool = False) -> None:
    """Push to the owner's devices (scripts/jobs/mitteilungen.py) for the moments
    that need attention or end a project: done, waiting for a hint, failed. Never breaks the run."""
    try:
        sys.path.insert(0, str(REPO / "scripts" / "jobs"))
        import mitteilungen
        ergebnis = mitteilungen.senden("werkstatt", titel[:80], text[:180], url="/werkstatt",
                                        tag=f"werkstatt-{z.get('projekt', '')}", urgency="high" if dringend else "normal")
        log(z, f"Push: {titel} ({ergebnis.get('sent', 0)} Weg(e))")
    except Exception as exc:  # noqa: BLE001 -- no push setup on this installation
        log(z, f"Push nicht gesendet: {exc.__class__.__name__}")


# --- Acceptance tests ------------------------------------------------------------------
def abnahme_lauf(arbeitsordner: Path, muster: str = "") -> tuple:
    """Runs the acceptance in the sandbox; returns (rc, output, passed names, failed (name, error))."""
    # One folder per project copy: parts are checked at the same time, a shared one mixed them up.
    probe = AGENT_BASIS / "home" / f"werkstatt-probe-{arbeitsordner.name}"
    subprocess.run(["rm", "-rf", str(probe)], check=False)
    subprocess.run(["cp", "-r", str(arbeitsordner), str(probe)], check=True)
    subprocess.run(["rm", "-rf", str(probe / ".git")], check=False)
    # The acceptance always comes from the repository (the main project has no abnahme/,
    # a part copy might have a changed one): "<projekt>--<teil>" -> <projekt>.
    quelle = ABNAHME_WURZEL / arbeitsordner.name.split("--")[0]
    if (quelle / "abnahme.test.mjs").exists():
        (probe / "abnahme").mkdir(exist_ok=True)
        for f in quelle.glob("*"):
            if f.suffix in (".md", ".mjs"):
                subprocess.run(["cp", str(f), str(probe / "abnahme" / f.name)], check=True)
    subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(probe)], check=True)
    cmd = ["timeout", "600", "node", "--experimental-global-webcrypto", "--test"]
    if muster:
        cmd.append(f"--test-name-pattern={muster}")
    r = subprocess.run(SANDBOX + [f"--working-directory={probe}"] + cmd + ["abnahme/abnahme.test.mjs"],
                       capture_output=True, text=True)
    subprocess.run(["rm", "-rf", str(probe)], check=False)
    aus = r.stdout + r.stderr
    gruen = [n for n in re.findall(r"^ok \d+ - (.*)$", aus, re.M) if "# SKIP" not in n]
    rot = []
    for block in re.split(r"\n(?=not ok \d+ - |ok \d+ - )", aus):
        m = re.match(r"not ok \d+ - (.*)", block)
        if m:
            fehler = re.search(r"^\s+error: (.*)$", block, re.M)
            rot.append((m.group(1), fehler.group(1).strip("'\"") if fehler else "(keine Meldung)"))
    return r.returncode, aus, gruen, rot


def fehlerbloecke(aus: str, grenze: int = 6000) -> str:
    """The TAP blocks of the failing cases (error, expected/actual, location) for the reviewer."""
    bloecke = [b.split("stack:")[0] for b in re.split(r"\n(?=not ok \d+ - |ok \d+ - )", aus) if b.startswith("not ok")]
    return "\n".join(bloecke)[:grenze]


def abnahme_pruefen(projekt: str, z: dict) -> bool:
    """Checks the planner's acceptance WITHOUT a reference solution."""
    quelle = ABNAHME_WURZEL / projekt
    leer = AGENT_BASIS / "home" / f"werkstatt-leer-{projekt}"
    subprocess.run(["rm", "-rf", str(leer)], check=False)
    (leer / "abnahme").mkdir(parents=True)
    for f in quelle.glob("*"):
        if f.suffix in (".md", ".mjs"):
            subprocess.run(["cp", str(f), str(leer / "abnahme" / f.name)], check=True)
    syntax = subprocess.run(["node", "--check", str(quelle / "abnahme.test.mjs")], capture_output=True, text=True)
    if syntax.returncode:
        log(z, "Abnahme: Syntaxfehler -- " + syntax.stderr.strip().splitlines()[-1])
        return False
    rc, aus, gruen, rot = abnahme_lauf(leer)
    subprocess.run(["rm", "-rf", str(leer)], check=False)
    # A case must fail with the test's own short message, not with a crash of the test code.
    absturz = [(n, e) for n, e in rot
               if len(e) > 200 or re.search(r"is not defined|Cannot find package|SyntaxError|is not a function|ENOENT", e)]
    ok = not gruen and len(rot) >= 5 and not absturz
    # Every case must belong to exactly ONE part (2026-12-13: the pattern "IPv4" also caught
    # "Oberfläche: IPv4 …", so part 1 could never turn green). Patterns are regexes as in
    # node --test-name-pattern.
    plan = json.loads((quelle / "werkstatt.json").read_text())
    for name, _ in rot:
        teile = [t["name"] for t in plan["teile"] if re.search(t["muster"], name)]
        if len(teile) != 1:
            ok = False
            log(z, f"  Fall gehört zu {len(teile)} Teilen {teile} statt zu genau einem: {name}")
    log(z, f"Abnahme geprüft (ohne Referenz): {len(rot)} Fälle rot im leeren Projekt, {len(gruen)} grün"
           f"{' -- OK' if ok else ' -- NICHT OK'}")
    for name in gruen:
        log(z, f"  grün ohne Lösung (prüft nichts?): {name}")
    for name, e in absturz:
        log(z, f"  Aufbaufehler statt eigener Meldung: {name}: {e[:160]}")
    return ok


# --- Project folder ---------------------------------------------------------------------
def projekt_anlegen(projekt: str, plan: dict) -> Path:
    ordner = AGENT_BASIS / "ausgabe" / projekt
    ordner.mkdir(parents=True, exist_ok=True)
    # Shared scaffold BEFORE any part runs: every .js is an ES module. Lesson of 2026-12-13
    # ("farben"): one part wrote CommonJS, a parallel part then added package.json with
    # "type": "module" and broke it. Files no part owns are set here, not by a part.
    paket = ordner / "package.json"
    if not paket.exists():
        paket.write_text('{\n  "type": "module"\n}\n')
    for name in plan.get("vendor", []):          # prepared bundles/examples, e.g. "pkijs"
        subprocess.run(["cp", "-r", str(VENDOR_QUELLE / name) + "/.", str(ordner / "vendor")], check=False)
    subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(ordner)], check=True)
    return ordner


# --- One coder run -----------------------------------------------------------------------
def coder(projekt: str, auftrag: Path, muster: str, kopie: str = "", gpu: int = 1) -> str:
    """One lokal.sh run. With `kopie`, the part works in its own copy of the project and is not
    published by itself; gpu=0 sends the gate to the chat instance and releases it quickly."""
    umgebung = dict(os.environ, MNEMO_AGENT_PROJEKT=kopie or projekt, MNEMO_AGENT_SCHRITTE=str(SCHRITTE),
                    MNEMO_AGENT_ABNAHME_MUSTER=muster, MNEMO_AGENT_ABNAHME_VON=projekt)
    if kopie:
        umgebung["MNEMO_AGENT_NICHT_VEROEFFENTLICHEN"] = "1"
    if gpu == 0:
        umgebung.update(MNEMO_AGENT_OLLAMA=str(GPU0_PORT), MNEMO_AGENT_HALTEN=GPU_HALTEN)
    elif gpu == -1:
        umgebung.update(MNEMO_AGENT_OLLAMA=str(CPU_PORT), MNEMO_AGENT_HALTEN=GPU_HALTEN)
    r = subprocess.run([str(REPO / "scripts" / "agents" / "lokal.sh"), str(auftrag), "supervised"],
                       cwd=REPO, env=umgebung, capture_output=True, text=True)
    return r.stdout + r.stderr


def teil_gruen(ausgabe: str) -> bool:
    return bool(re.search(r"^Teilauftrag \(.*\): grün$", ausgabe, re.M))


# --- Look check for web pages ------------------------------------------------------------
OPTIK_QUELLE = ABNAHME_WURZEL / "_optik" / "optik.test.mjs"
OPTIK_AUFTRAG = """# Teil optik: Aussehen im Mnemosyneum-Stil

Die Funktion ist fertig und grün – ändere NUR `style.css` und in `index.html` höchstens
`class`-Attribute, umschließende `<section>`/`<div>` und den `<meta name="viewport">`.
IDs, Namen und Texte der Elemente bleiben unverändert (die Funktionstests prüfen sie weiter).

ZIEL: die Fälle „Optik:“ grün (`abnahme/optik.test.mjs`, feste Regeln):

    node --experimental-global-webcrypto --test --test-name-pattern="^Optik:" abnahme/abnahme.test.mjs

Stil: Hintergrund `#060912`; Abschnitte als Karten (`background: rgba(16,24,44,.72)`,
`border: 1px solid rgba(120,160,255,.18)`, `border-radius: 14px`, `padding: 16px`);
Text `#e6ecff`, gedämpft `#8593b8`; Akzent Cyan `#48e0ff`, Violett `#9b7bff`
(Überschrift mit Farbverlauf und `background-clip: text`, Knöpfe mit Rand/Verlauf in den
Akzentfarben, Radius 8px); Eingabefelder dunkel `#0b1222` mit Linie; Schrift `system-ui,
sans-serif`, Werte in Monospace; Fehler `#fb7185`. Unter 600px alles untereinander, nichts
breiter als der Bildschirm (`max-width: 100%`, `box-sizing: border-box`).
"""


def optik_ergaenzen(projekt: str, z: dict) -> None:
    """A project with a web page gets the look check: the test file next to its acceptance,
    imported by abnahme.test.mjs, and a last part "optik" after all other parts."""
    d = ABNAHME_WURZEL / projekt
    test_datei = d / "abnahme.test.mjs"
    if not test_datei.exists() or "index.html" not in test_datei.read_text() or not OPTIK_QUELLE.exists():
        return
    subprocess.run(["cp", str(OPTIK_QUELLE), str(d / "optik.test.mjs")], check=True)
    if 'import "./optik.test.mjs"' not in test_datei.read_text():
        with test_datei.open("a") as f:
            f.write('\n// Look check of the Projektwerkstatt (ADR-0175), added by werkstatt.py\nimport "./optik.test.mjs";\n')
    plan = json.loads((d / "werkstatt.json").read_text())
    andere = [t for t in plan["teile"] if t["name"] != "optik"]
    optik = next((t for t in plan["teile"] if t["name"] == "optik"), None)
    if optik and optik.get("nach") == [t["name"] for t in andere]:
        return
    if not optik:
        optik = {"name": "optik", "muster": "^Optik:", "auftrag": "teil-optik.md"}
        (d / "teil-optik.md").write_text(OPTIK_AUFTRAG)
        log(z, "Optik-Prüfung ergänzt (Teil optik)")
    # A change may add a part: the look is always checked after all others.
    plan["teile"] = andere + [{**optik, "nach": [t["name"] for t in andere]}]
    (d / "werkstatt.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2))


# --- Claude as planner and reviewer -----------------------------------------------------
def claude(ordner: Path, auftrag: str, z: dict, rolle: str) -> bool:
    """One headless Claude call in `ordner`: Read/Write/Edit only, no shell, no web."""
    budget = z.get("budget", BUDGET)
    zaehler = f"claude_{rolle}_aufrufe"
    if z.get(zaehler, 0) >= budget.get(rolle, 0):
        log(z, f"Claude-Budget für {rolle} aufgebraucht ({budget.get(rolle, 0)})")
        return False
    z[zaehler] = z.get(zaehler, 0) + 1
    t = time.time()
    r = subprocess.run(["claude", "-p", auftrag, "--permission-mode", "acceptEdits",
                        "--allowedTools", "Read,Write,Edit,Glob,Grep",
                        "--disallowedTools", "Bash,WebFetch,WebSearch,Task,NotebookEdit"],
                       cwd=ordner, capture_output=True, text=True, timeout=CLAUDE_ZEIT)
    (ordner / f"claude-{rolle}-{z[zaehler]}.log").write_text(r.stdout + "\n" + r.stderr)
    log(z, f"Claude {rolle} (Aufruf {z[zaehler]}): {time.time() - t:.0f}s, rc {r.returncode}")
    if r.returncode and re.search(r"claude auth login|/login|not logged in|authentication|OAuth|\b401\b", r.stdout + r.stderr, re.I):
        z["grund"] = "Claude ist auf dem Server abgemeldet. Dort einmal „claude auth login“ ausführen, dann noch einmal starten."
    return r.returncode == 0


# 2026-12-30: a wish that could not be built was silently replaced by a different tool, and the
# owner would have waited an hour for something they never asked for.
NICHT_MOEGLICH = """Lässt sich der Wunsch hier nicht bauen (braucht z. B. das Internet oder fremde, geschützte Inhalte),
baue NICHT stattdessen etwas anderes. Schreibe nur NICHT-MOEGLICH.md: in zwei bis vier kurzen
Sätzen für Laien, in der Du-Form, warum es nicht geht und was stattdessen möglich wäre."""

PLANER_AUFTRAG = """Du bist der PLANER der Mnemosyneum-Projektwerkstatt (ADR-0141). Ein kleines lokales
Modell (qwen3-coder:30b, ohne Netz, ohne npm) setzt dein Projekt später Teil für Teil um. Es kann
nur, was du klar festlegst; deine Tests entscheiden allein, ob es fertig ist. Du schreibst KEINE
Lösung und keine Referenzlösung.

Lies WUNSCH.md (der Wunsch des Nutzers) und das Muster unter BEISPIEL/ (ein fertiges, bewährtes
Projekt: VERTRAG.md, abnahme.test.mjs, werkstatt.json, teil-*.md). Schreibe in DIESEN Ordner:

1. VERTRAG.md – Dateien, Exporte mit exakten Datenformen, Fehlerverhalten, für eine Webseite
   feste Element-IDs (Abschnitt „Die Webseite“), Fallen.
2. abnahme.test.mjs – node:test, Node 18, aufgerufen mit `node --experimental-global-webcrypto
   --test abnahme/abnahme.test.mjs` (Arbeitsverzeichnis = Projektordner). Regeln:
   - ein echtes Orakel (python3-Standardbibliothek, openssl, node-Bordmittel) rechnet die
     Sollwerte; zufällige Eingaben je Lauf; KEINE Byte-Vergleiche bei Zufall/Kryptografie;
   - Projektmodule erst IM Test laden (wie im Beispiel `modul()`), damit ein fehlendes Modul
     jeden Fall mit EINER kurzen Zeile rot macht; kurze assert-Meldungen;
   - Webseiten-Tests wie im Beispiel (playwright-core unter /opt/mnemosyneum-node, Chromium
     /usr/bin/chromium, eigener node:http-Server auf 127.0.0.1);
   - Testnamen beginnen mit dem Präfix ihres Teils, z. B. „Rechnen: …“, „Oberfläche: …“.
3. werkstatt.json – {"titel", "vendor": [], "teile": [{"name","muster","auftrag","nach"}]}; muster
   ist ein regulärer Ausdruck wie "^Rechnen:" und trifft GENAU die Fälle dieses Teils (jeder Fall
   gehört zu genau einem Teil); "nach" = Liste der Teile, deren Dateien dieser Teil braucht.
   Teile ohne gegenseitige Abhängigkeit ("nach": []) laufen gleichzeitig auf zwei GPUs – schneide
   die Teile deshalb möglichst unabhängig (eigene Dateien, keine gemeinsam geänderte Datei);
   die Oberfläche kommt zuletzt und nennt alle Teile, die sie benutzt. 2–4 Teile.
   Alle .js-Dateien sind ES-Module (`export`); die Werkstatt legt package.json mit
   "type": "module" vorab an – kein Teil soll gemeinsame Dateien wie package.json ändern.
4. teil-1.md … – je Teil ein kurzer Auftrag: Ziel-Befehl mit --test-name-pattern, Dateien,
   kleine Schritte, Hinweise auf Fallen. Kein fertiger Code.

Die Abnahme wird danach automatisch geprüft (Syntax; im leeren Projekt muss jeder Fall rot sein,
mit eigener Meldung, nicht mit Absturz; Muster eindeutig). Ende mit einer Zeile Zusammenfassung.

""" + NICHT_MOEGLICH

REVIEW_AUFTRAG = """Du bist der REVIEWER der Mnemosyneum-Projektwerkstatt. Das lokale Modell steckt bei einem
Teil fest. Lies REVIEW.md (rote Fälle mit Meldungen), den Projektcode in projekt/ und die Abnahme
in projekt/abnahme/. Finde die Ursache(n) und schreibe sie nach HINWEIS.md: kurz, je Ursache Datei
und Zeile, was falsch ist und was stattdessen zu tun ist – KEINEN fertigen Code, höchstens einen
Ausdruck. Ist die Abnahme selbst falsch (unerfüllbar), schreibe stattdessen ABNAHME-FEHLER.md mit
der Begründung. Ändere sonst nichts."""


AENDERUNG_AUFTRAG = """Du bist der PLANER der Mnemosyneum-Projektwerkstatt (ADR-0141, ADR-0230). Das Projekt in projekt/
gibt es schon, der Nutzer möchte daran weiterarbeiten. Ein kleines lokales Modell (qwen3-coder:30b,
ohne Netz, ohne npm) setzt die Änderung um; deine Tests entscheiden allein, ob sie fertig ist. Du
schreibst KEINE Lösung und änderst nichts in projekt/.

Lies AENDERUNG.md (das ist neu gewünscht), WUNSCH.md (der erste Wunsch und frühere Änderungen), den Code in
projekt/ und die bisherige Abnahme in abnahme/. Ändere dann die Dateien in abnahme/ an Ort und Stelle:

1. VERTRAG.md – ergänze oder ändere nur, was die Änderung betrifft.
2. abnahme.test.mjs – neue Fälle für die Änderung, im Stil der vorhandenen. Mindestens ein Fall muss am
   JETZIGEN Code rot sein, sonst wird nichts gebaut. Das gilt auch für reines Aussehen: dann im Browser
   prüfen (getComputedStyle, getBoundingClientRect). Vorhandene Fälle bleiben. Nur wenn die Änderung
   einem Fall widerspricht, passe ihn an oder streiche ihn. Die letzte Zeile mit dem Import von
   optik.test.mjs bleibt stehen.
3. werkstatt.json – die Teile bleiben. Ein neuer Teil nur, wenn er eigene Dateien bekommt; "muster" ist
   ein regulärer Ausdruck wie "^Rechnen:", jeder Fall gehört zu genau einem Teil. Gebaut werden genau die
   Teile, von denen am jetzigen Code ein Fall rot ist, alle anderen bleiben unberührt.
4. teil-<n>.md – für jeden betroffenen Teil den Auftrag NEU schreiben, nur für diese Änderung: Ziel-Befehl
   mit --test-name-pattern, welche vorhandenen Dateien und Stellen zu ändern sind, kleine Schritte,
   Fallen. Immer dazuschreiben: vorhandenen Code behalten und gezielt ändern, nicht neu schreiben.

optik.test.mjs, teil-optik.md und der Teil „optik“ gehören der Werkstatt, ändere sie nicht.

Die Abnahme wird danach automatisch geprüft (Syntax; im leeren Projekt ist jeder Fall rot, mit eigener
Meldung statt Absturz; Muster eindeutig; am jetzigen Code mindestens ein Fall rot). Ende mit einer Zeile
Zusammenfassung.

""" + NICHT_MOEGLICH


def nicht_moeglich(ordner: Path, z: dict) -> bool:
    """The planner explains why a wish cannot be built here -- shown to the owner as it is."""
    datei = ordner / "NICHT-MOEGLICH.md"
    if not datei.exists():
        return False
    z["grund"] = re.sub(r"^#.*\n+", "", datei.read_text()).strip()[:1200]
    log(z, "Planer: so nicht umsetzbar")
    return True


def planen(projekt: str, z: dict) -> bool:
    """Claude writes the plan; the acceptance check decides; one repair round."""
    wunsch = ZUSTAND_WURZEL / projekt / "wunsch.md"
    ordner = CLAUDE_ORDNER / f"plan-{projekt}"
    subprocess.run(["rm", "-rf", str(ordner)], check=False)
    (ordner / "BEISPIEL").mkdir(parents=True)
    subprocess.run(["cp", str(wunsch), str(ordner / "WUNSCH.md")], check=True)
    for f in (ABNAHME_WURZEL / BEISPIEL).glob("*"):
        subprocess.run(["cp", str(f), str(ordner / "BEISPIEL" / f.name)], check=True)
    ziel = ABNAHME_WURZEL / projekt
    auftrag = PLANER_AUFTRAG
    while True:
        z["phase"] = "Claude plant"
        speichern(projekt, z)
        if not claude(ordner, auftrag, z, "planer") or nicht_moeglich(ordner, z):
            return False
        ziel.mkdir(parents=True, exist_ok=True)
        for f in ordner.glob("*"):
            if f.is_file() and (f.name in ("VERTRAG.md", "abnahme.test.mjs", "werkstatt.json") or re.fullmatch(r"teil-\d+\.md", f.name)):
                subprocess.run(["cp", str(f), str(ziel / f.name)], check=True)
        if not (ziel / "abnahme.test.mjs").exists() or not (ziel / "werkstatt.json").exists():
            log(z, "Planer hat abnahme.test.mjs oder werkstatt.json nicht geliefert")
            return False
        optik_ergaenzen(projekt, z)
        z["phase"] = "Abnahme prüfen"
        speichern(projekt, z)
        anfang = len(z.get("protokoll", []))
        if abnahme_pruefen(projekt, z):
            return True
        befund = "\n".join(z["protokoll"][anfang:])
        auftrag = (PLANER_AUFTRAG + "\n\nDeine erste Fassung liegt hier im Ordner. Die automatische Prüfung meldet:\n"
                   + befund + "\nKorrigiere die Dateien.")


# --- Working on an existing project (ADR-0230) ------------------------------------------
def spiegeln(von: Path, nach: Path, *ohne: str) -> None:
    """Makes `nach` an exact copy of `von`, without links (the coder writes these folders).
    --checksum: by default rsync skips a file of the same size and second, although it differs."""
    nach.mkdir(parents=True, exist_ok=True)
    subprocess.run(["rsync", "-a", "--checksum", "--no-links", "--delete"] + [x for o in ohne for x in ("--exclude", o)] + [f"{von}/", f"{nach}/"], check=True)


def version_anlegen(projekt: str, z: dict, text: str) -> None:
    """Keeps the finished state (code and acceptance) as a version one can return to."""
    liste = z.setdefault("versionen", [])
    nr = max([v["nr"] for v in liste], default=0) + 1
    ziel = ZUSTAND_WURZEL / projekt / "versionen" / str(nr)
    spiegeln(AGENT_BASIS / "ausgabe" / projekt, ziel / "projekt", ".git", "abnahme")
    spiegeln(ABNAHME_WURZEL / projekt, ziel / "abnahme")
    liste.append({"nr": nr, "text": text.strip()[:300], "zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    z["version"] = nr
    for alt in liste[:-VERSIONEN]:
        subprocess.run(["rm", "-rf", str(ZUSTAND_WURZEL / projekt / "versionen" / str(alt["nr"]))], check=False)
    z["versionen"] = liste[-VERSIONEN:]


def version_nehmen(projekt: str, z: dict, nr: int) -> int:
    """Takes an earlier finished version again. The others stay, so this can be undone, too."""
    quelle = ZUSTAND_WURZEL / projekt / "versionen" / str(nr)
    if not any(v["nr"] == nr for v in z.get("versionen", [])) or not (quelle / "projekt").is_dir():
        log(z, f"Fassung {nr} gibt es nicht")
        return 2
    ordner = AGENT_BASIS / "ausgabe" / projekt
    spiegeln(quelle / "projekt", ordner, ".git")
    subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(ordner)], check=True)
    spiegeln(quelle / "abnahme", ABNAHME_WURZEL / projekt)
    neue_runde(projekt, z)
    alt = z.get("teile", {})
    z["teile"] = {t["name"]: {"stand": "grün", "laeufe": alt.get(t["name"], {}).get("laeufe", 0)}
                  for t in json.loads((ABNAHME_WURZEL / projekt / "werkstatt.json").read_text())["teile"]}
    z["version"] = nr
    log(z, f"Fassung {nr} übernommen")
    return abschliessen(projekt, z, still=True)


def neue_runde(projekt: str, z: dict) -> None:
    """Clears what belonged to the last round: hints and feedback would mislead the coder now.
    The number of Claude calls so far is kept, the budget starts again."""
    for h in (ZUSTAND_WURZEL / projekt).glob("hinweis-*.md"):
        h.unlink()
    z["claude_frueher"] = z.get("claude_frueher", 0) + z.pop("claude_planer_aufrufe", 0) + z.pop("claude_review_aufrufe", 0)
    for feld in ("aenderung", "entwurf", "grund", "ergebnis"):
        z.pop(feld, None)


def abnahme_zurueck(projekt: str, z: dict) -> bool:
    """Puts the acceptance back when the planning of a change did not succeed or was interrupted.
    The code was not touched yet, so the project is again exactly what it was."""
    sicherung = ZUSTAND_WURZEL / projekt / "abnahme-vorher"
    if not sicherung.is_dir():
        return False
    spiegeln(sicherung, ABNAHME_WURZEL / projekt)
    subprocess.run(["rm", "-rf", str(sicherung)], check=False)
    vorher = z.pop("vorher", {})
    z.update(vorher)
    if z.get("aenderung"):
        z["entwurf"] = z.pop("aenderung")          # the page offers the text again
    return True


def teile_einteilen(projekt: str, z: dict, rot: list) -> None:
    """The acceptance decides what is built: only parts with a red case at the present code."""
    alt, neu = z.get("teile", {}), {}
    for t in json.loads((ABNAHME_WURZEL / projekt / "werkstatt.json").read_text())["teile"]:
        betroffen = any(re.search(t["muster"], name) for name, _ in rot)
        neu[t["name"]] = {"stand": "offen" if betroffen else "grün", "laeufe": alt.get(t["name"], {}).get("laeufe", 0)}
    z["teile"] = neu
    log(z, "Gebaut wird: " + ", ".join(n for n, tz in neu.items() if tz["stand"] == "offen")
           + (" · bleibt: " + ", ".join(n for n, tz in neu.items() if tz["stand"] == "grün") if any(tz["stand"] == "grün" for tz in neu.values()) else ""))


def aenderung_planen(projekt: str, z: dict) -> bool:
    """Claude turns the wish into acceptance cases; accepted only if they test the change."""
    quelle, haupt, zdir = ABNAHME_WURZEL / projekt, AGENT_BASIS / "ausgabe" / projekt, ZUSTAND_WURZEL / projekt
    ordner = CLAUDE_ORDNER / f"aendern-{projekt}"
    subprocess.run(["rm", "-rf", str(ordner)], check=False)
    ordner.mkdir(parents=True)
    (ordner / "AENDERUNG.md").write_text(z["aenderung"] + "\n")
    wunsch = zdir / "wunsch.md"                        # the first projects were started without one
    (ordner / "WUNSCH.md").write_text(wunsch.read_text() if wunsch.exists() else f"(nicht aufgeschrieben, siehe abnahme/VERTRAG.md: {projekt})\n")
    spiegeln(haupt, ordner / "projekt", ".git", "abnahme", "vendor")
    spiegeln(quelle, ordner / "abnahme")
    alte_faelle = set(re.findall(r"\btest\(\s*[\"'`]([^\"'`]+)", (quelle / "abnahme.test.mjs").read_text()))
    auftrag = AENDERUNG_AUFTRAG
    while True:
        z["phase"] = "Claude plant die Änderung"
        speichern(projekt, z)
        if not claude(ordner, auftrag, z, "planer") or nicht_moeglich(ordner, z):
            return False
        for f in (ordner / "abnahme").glob("*"):
            if f.is_file() and (f.name in ("VERTRAG.md", "abnahme.test.mjs", "werkstatt.json") or re.fullmatch(r"teil-\d+\.md", f.name)):
                subprocess.run(["cp", str(f), str(quelle / f.name)], check=True)
        anfang = len(z.get("protokoll", []))
        z["phase"] = "Abnahme prüfen"
        speichern(projekt, z)
        try:
            optik_ergaenzen(projekt, z)
            if abnahme_pruefen(projekt, z):
                rot = abnahme_lauf(haupt)[3]
                if rot:
                    weg = alte_faelle - set(re.findall(r"\btest\(\s*[\"'`]([^\"'`]+)", (quelle / "abnahme.test.mjs").read_text()))
                    if weg:
                        log(z, "Entfallene oder umbenannte Fälle: " + ", ".join(sorted(weg)))
                    teile_einteilen(projekt, z, rot)
                    return True
                log(z, "  Am jetzigen Code ist kein Fall rot: Die Änderung wird von keinem Fall geprüft")
        except (ValueError, KeyError, TypeError) as exc:      # broken werkstatt.json
            log(z, f"  werkstatt.json ist nicht lesbar: {exc}")
        auftrag = (AENDERUNG_AUFTRAG + "\n\nDeine erste Fassung liegt schon in abnahme/. Die automatische Prüfung meldet:\n"
                   + "\n".join(z["protokoll"][anfang:]) + "\nKorrigiere die Dateien.")


def aendern(projekt: str, z: dict) -> int:
    """Works on an existing project. Until the change is planned nothing is touched, until it is
    green the published result stays; every finished state is a version."""
    zdir, quelle = ZUSTAND_WURZEL / projekt, ABNAHME_WURZEL / projekt
    text = (zdir / "aenderung.md").read_text().strip()
    fertig = {k: z[k] for k in ("ergebnis", "phase", "teile") if k in z}
    gruen = z.get("ergebnis", {}).get("rot") == 0
    neue_runde(projekt, z)
    log(z, "Änderung: " + text.replace("\n", " ")[:200])
    if not fertig.get("teile") or not (quelle / "werkstatt.json").exists():
        # Never planned successfully: the text makes the wish more precise, planning starts afresh.
        with (zdir / "wunsch.md").open("a") as f:
            f.write(f"\n{text}\n")
        return neu_planen(projekt, z)
    if gruen and not z.get("versionen"):               # projects from before there were versions
        version_anlegen(projekt, z, "Erste Fassung")
    z["aenderung"] = text
    z["vorher"] = fertig
    spiegeln(quelle, zdir / "abnahme-vorher")
    try:
        geplant = aenderung_planen(projekt, z)
    except Exception:
        abnahme_zurueck(projekt, z)
        speichern(projekt, z)
        raise
    if not geplant:
        abnahme_zurueck(projekt, z)
        if z.get("grund"):
            z["phase"] = "so nicht möglich" if "abgemeldet" not in z["grund"] else "Änderung nicht geplant"
        else:
            z["phase"] = "Änderung nicht geplant"
            z["grund"] = "Claude konnte die Änderung nicht in prüfbare Fälle fassen. Beschreibe sie genauer, am besten mit einem Beispiel."
        melden(z, f"Werkstatt „{projekt}“: Änderung nicht übernommen", z["grund"], dringend=True)
        speichern(projekt, z)
        return 4
    subprocess.run(["rm", "-rf", str(zdir / "abnahme-vorher")], check=False)
    z.pop("vorher", None)
    with (zdir / "wunsch.md").open("a") as f:
        f.write(f"\n## Änderung vom {time.strftime('%d.%m.%Y')}\n\n{text}\n")
    return teile_abarbeiten(projekt, z)


def review(projekt: str, teil: str, rot_text: str, z: dict, projektordner: Path = None) -> str:
    """Claude looks at the stuck part; returns the hint text ('' if no budget/answer)."""
    nr = z.get("claude_review_aufrufe", 0) + 1
    ordner = CLAUDE_ORDNER / f"review-{projekt}-{nr}"
    subprocess.run(["rm", "-rf", str(ordner)], check=False)
    ordner.mkdir(parents=True)
    subprocess.run(["cp", "-r", str(projektordner or AGENT_BASIS / "ausgabe" / projekt), str(ordner / "projekt")], check=True)
    subprocess.run(["rm", "-rf", str(ordner / "projekt" / ".git"), str(ordner / "projekt" / "vendor")], check=False)
    (ordner / "REVIEW.md").write_text(f"# Review: {projekt}, Teil {teil}\n\n{rot_text}\n")
    if not claude(ordner, REVIEW_AUFTRAG, z, "review"):
        return ""
    if (ordner / "ABNAHME-FEHLER.md").exists():
        log(z, "Reviewer hält die Abnahme für fehlerhaft -- Prüfung durch den Nutzer nötig")
        return ""
    return (ordner / "HINWEIS.md").read_text() if (ordner / "HINWEIS.md").exists() else ""


# --- Flow ------------------------------------------------------------------------------
# --- Parts, in parallel where the plan allows it --------------------------------------
def slot_name(g) -> str:
    return SLOT_NAME.get(g, str(g))


def gpu_frei_mb(idx: int) -> int:
    r = subprocess.run(["nvidia-smi", "--id=%d" % idx, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True)
    try:
        return int(r.stdout.strip())
    except ValueError:
        return 0


def ram_frei_mb() -> int:
    try:
        for zeile in open("/proc/meminfo"):
            if zeile.startswith("MemAvailable:"):
                return int(zeile.split()[1]) // 1024
    except OSError:
        pass
    return 0


def cpu_frei() -> bool:
    """Enough free RAM for the coder model and the server not already busy."""
    try:
        last = os.getloadavg()[0] / (os.cpu_count() or 1)
    except OSError:
        last = 1.0
    return ram_frei_mb() >= CPU_RAM_FREI_MB and last < CPU_LAST_PRO_KERN


def cpu_instanz(an: bool, z: dict) -> bool:
    """Starts/stops the on-demand CPU Ollama (no GPU). Returns True when it serves."""
    global _cpu_eigen
    with _cpu_sperre:
        if not an:
            if _cpu_eigen:
                subprocess.run(["docker", "rm", "-f", CPU_CONTAINER], capture_output=True)
                _cpu_eigen = False
            return False
        laeuft = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", CPU_CONTAINER],
                                capture_output=True, text=True).stdout.strip() == "true"
        if laeuft:
            return True
        bild = subprocess.run(["docker", "inspect", "-f", "{{.Config.Image}}", "ollama-coder"],
                              capture_output=True, text=True).stdout.strip() or CODER_FALLBACK_BILD
        subprocess.run(["docker", "rm", "-f", CPU_CONTAINER], capture_output=True)
        # No --gpus -> CPU only; same model store (shared like ollama / ollama-coder).
        r = subprocess.run(["docker", "run", "-d", "--name", CPU_CONTAINER,
                            "-e", "OLLAMA_HOST=0.0.0.0:11434", "-e", "CUDA_VISIBLE_DEVICES=",
                            "-e", "OLLAMA_KEEP_ALIVE=" + GPU_HALTEN,
                            "-v", "/Mnemosyneum/services/ki/ollama:/root/.ollama",
                            "-p", "127.0.0.1:%d:11434" % CPU_PORT, bild], capture_output=True, text=True)
        if r.returncode:
            log(z, "CPU-Instanz startet nicht: " + r.stderr.strip()[-200:])
            return False
        _cpu_eigen = True
        for _ in range(30):
            time.sleep(1)
            if subprocess.run(["curl", "-s", "-m", "2", "http://127.0.0.1:%d/api/version" % CPU_PORT],
                              capture_output=True).returncode == 0:
                log(z, "CPU-Instanz bereit (dritter Bauplatz)")
                return True
        return True


def slot_waehlen(belegt: set, offen_uebrig: int, z: dict) -> int:
    """Picks a free build slot: GPU 1, then GPU 0 (no chat model), then the CPU -- the CPU only
    when at least one more independent part still waits and RAM/load allow it."""
    # GPU 1 is the coding instance; the coder model lives there, so it is always a slot
    # (a run reuses the resident model). Only GPU 0 must be free of a chat model.
    if 1 not in belegt:
        return 1
    if 0 not in belegt and gpu_frei_mb(0) >= GPU0_FREI_MB:
        return 0
    if -1 not in belegt and offen_uebrig > 0 and cpu_frei() and cpu_instanz(True, z):
        return -1
    return None


def _abbild(ordner: Path) -> dict:
    """sha256 of every project file (without .git and abnahme/) -- to find a part's own changes."""
    ergebnis = {}
    for f in ordner.rglob("*"):
        rel = f.relative_to(ordner).as_posix()
        if f.is_file() and not f.is_symlink() and not rel.startswith((".git/", "abnahme/")):
            ergebnis[rel] = hashlib.sha256(f.read_bytes()).hexdigest()
    return ergebnis


def kopie_anlegen(projekt: str, teil: str) -> tuple:
    """Fresh copy of the current project for one part; returns (name, snapshot)."""
    name = f"{projekt}--{teil}"
    haupt, ziel = AGENT_BASIS / "ausgabe" / projekt, AGENT_BASIS / "ausgabe" / name
    subprocess.run(["rm", "-rf", str(ziel)], check=False)
    subprocess.run(["rsync", "-a", "--no-links", "--exclude", ".git", f"{haupt}/", f"{ziel}/"], check=True)
    subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(ziel)], check=True)
    return name, _abbild(ziel)


def zurueckfuehren(projekt: str, kopie: str, vorher: dict) -> list:
    """Applies the part's own changes to the main project. Returns conflicting paths (another
    part changed the same file meanwhile) -- then nothing is applied."""
    haupt, quelle = AGENT_BASIS / "ausgabe" / projekt, AGENT_BASIS / "ausgabe" / kopie
    with _sperre:
        nachher, jetzt = _abbild(quelle), _abbild(haupt)
        geaendert = [r for r, h in nachher.items() if vorher.get(r) != h]
        geloescht = [r for r in vorher if r not in nachher]
        konflikt = [r for r in geaendert + geloescht if jetzt.get(r) != vorher.get(r)]
        if konflikt:
            return konflikt
        for r in geaendert:
            (haupt / r).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["cp", str(quelle / r), str(haupt / r)], check=True)
        for r in geloescht:
            (haupt / r).unlink(missing_ok=True)
        subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(haupt)], check=True)
    return []


def teil_bauen(projekt: str, teil: dict, gpu: int, z: dict) -> str:
    """Builds one part until green ('grün'), or 'review' when it waits for the owner."""
    quelle = ABNAHME_WURZEL / projekt
    zdir = ZUSTAND_WURZEL / projekt
    tz = z["teile"][teil["name"]]
    auftrag = quelle / teil["auftrag"]
    hinweis = zdir / f"hinweis-{teil['name']}.md"
    while True:
        kopie, vorher = kopie_anlegen(projekt, teil["name"])
        ordner = AGENT_BASIS / "ausgabe" / kopie
        text = auftrag.read_text()
        if tz.get("rueckmeldung"):
            text += "\n\n## Prüfung von außen nach dem letzten Lauf\n\n" + tz["rueckmeldung"]
        if hinweis.exists():
            text += "\n\n## Hinweis des Reviewers\n\n" + hinweis.read_text()
        with _sperre:
            tz["laeufe"] += 1
            tz["stand"] = "läuft"
            tz["gpu"] = gpu
            brief = zdir / f"brief-{teil['name']}-{tz['laeufe']}.md"
            brief.write_text(text)
            speichern(projekt, z)
        t = time.time()
        aus = coder(projekt, brief, teil["muster"], kopie=kopie, gpu=gpu)
        (zdir / f"lauf-{teil['name']}-{tz['laeufe']}.log").write_text(aus)
        if teil_gruen(aus):
            konflikt = zurueckfuehren(projekt, kopie, vorher)
            if konflikt:
                log(z, f"Teil {teil['name']}: grün, aber {', '.join(konflikt[:5])} hat ein anderer Teil "
                       f"inzwischen geändert -- neuer Lauf auf dem aktuellen Stand")
                continue
            with _sperre:
                tz["stand"] = "grün"
                tz.pop("rueckmeldung", None)
            log(z, f"Teil {teil['name']}: grün nach {tz['laeufe']} Lauf/Läufen auf GPU {gpu} ({time.time() - t:.0f}s)")
            speichern(projekt, z)
            return "grün"
        # Same scope as lokal.sh's check: this part's cases AND those of parts already green
        # (a part may break them, e.g. by a shared file) -- otherwise the coder and the
        # reviewer see "nothing red" while lokal.sh says not green.
        plan_teile = json.loads((quelle / "werkstatt.json").read_text())["teile"]
        muster = [teil["muster"]] + [t["muster"] for t in plan_teile if z["teile"].get(t["name"], {}).get("stand") == "grün"]
        _, aus_voll, gruen_alle, rot_alle = abnahme_lauf(ordner)
        gruen = [n for n in gruen_alle if any(re.search(m, n) for m in muster)]
        rot = [(n, e) for n, e in rot_alle if any(re.search(m, n) for m in muster)]
        rueck = "\n".join(f"- {n}: {e[:200]}" for n, e in rot[:FEHLER_ZEILEN])
        log(z, f"Teil {teil['name']}: Lauf {tz['laeufe']} auf GPU {gpu} nicht grün ({len(gruen)} grün, {len(rot)} rot)")
        # Stuck: same failures as before, or the automatic rounds are used up -> reviewer.
        gleich = tz.get("rueckmeldung") == rueck
        tz["rueckmeldung"] = rueck
        tz["auto"] = tz.get("auto", 0) + 1
        if gleich or tz["auto"] > AUTO_RUNDEN:
            with _review_sperre:
                hinweis_text = review(projekt, teil["name"], fehlerbloecke(aus_voll), z, ordner)
            if hinweis_text:
                hinweis.write_text(hinweis_text)
                tz["auto"] = 0
                log(z, f"Teil {teil['name']}: Hinweis des Reviewers erhalten, weiter")
                speichern(projekt, z)
                continue
            anfrage = zdir / f"review-{teil['name']}-{tz['laeufe']}.md"
            anfrage.write_text(f"# Review-Anfrage: {projekt}, Teil {teil['name']}\n\n"
                               f"Rote Fälle:\n{rueck}\n\nProjektordner: {ordner}\n"
                               f"Antwort (kurzer Hinweis mit Datei/Zeile, keinen Code schreiben): {hinweis}\n")
            with _sperre:
                tz["stand"] = "wartet auf Review"
                tz["auto"] = 0
                z["claude_review_anfragen"] = z.get("claude_review_anfragen", 0) + 1
            melden(z, f"Werkstatt „{projekt}“ wartet auf dich",
                   f"Teil {teil['name']} steckt fest -- bitte einen kurzen Hinweis geben.", dringend=True)
            log(z, f"Teil {teil['name']}: festgefahren -- Review-Anfrage {anfrage.name}")
            speichern(projekt, z)
            return "review"
        speichern(projekt, z)


def _teil_thread(projekt: str, teil: dict, gpu: int, z: dict, ergebnis: dict) -> None:
    """Thread body: an unexpected error stops this part (and is reported), not the others."""
    try:
        ergebnis[teil["name"]] = teil_bauen(projekt, teil, gpu, z)
    except Exception as exc:  # noqa: BLE001
        ergebnis[teil["name"]] = "fehler"
        with _sperre:
            z["teile"][teil["name"]]["stand"] = "Fehler"
        log(z, f"Teil {teil['name']}: Abbruch {exc!r}")
        melden(z, f"Werkstatt „{projekt}“: Fehler in Teil {teil['name']}", f"{exc.__class__.__name__}: {exc}"[:180], dringend=True)


def teile_abarbeiten(projekt: str, z: dict) -> int:
    """Runs the parts: a part starts when the parts it depends on ("nach", default: all
    earlier parts) are green and a GPU is free -- so independent parts run on both GPUs."""
    plan = json.loads((ABNAHME_WURZEL / projekt / "werkstatt.json").read_text())
    teile = plan["teile"]
    namen = [t["name"] for t in teile]
    for i, t in enumerate(teile):
        z.setdefault("teile", {}).setdefault(t["name"], {"stand": "offen", "laeufe": 0})
        t.setdefault("nach", namen[:i])
    laufend = {}    # part name -> (thread, gpu)
    ergebnis = {}
    while True:
        for name, (th, _) in list(laufend.items()):
            if not th.is_alive():
                del laufend[name]
        offen = [t for t in teile if z["teile"][t["name"]]["stand"] in ("offen", "läuft") and t["name"] not in laufend
                 and t["name"] not in ergebnis]
        bereit = [t for t in offen if all(z["teile"][n]["stand"] == "grün" for n in t["nach"])]
        wartet = any(v == "review" for v in ergebnis.values())
        for t in bereit if not wartet else []:
            belegt = {g for _, g in laufend.values()}
            # offen_uebrig: ready parts not yet running except this one -> only then is the CPU worth it.
            offen_uebrig = len([x for x in bereit if x["name"] not in laufend and x["name"] != t["name"]])
            gpu = slot_waehlen(belegt, offen_uebrig, z)
            if gpu is None:
                break
            th = threading.Thread(target=_teil_thread, args=(projekt, t, gpu, z, ergebnis), daemon=True)
            laufend[t["name"]] = (th, gpu)
            th.start()
            time.sleep(5)   # lokal.sh run ids and the GPU-0 check need a moment
        with _sperre:
            z["phase"] = ("läuft: " + ", ".join(f"{n} ({slot_name(g)})" for n, (_, g) in laufend.items())) if laufend else z.get("phase", "")
            speichern(projekt, z)
        if not laufend:
            if all(z["teile"][n]["stand"] == "grün" for n in namen):
                break
            if wartet or not bereit:
                warten = [n for n in namen if z["teile"][n]["stand"] == "wartet auf Review"]
                z["phase"] = f"wartet auf Review: Teil {', '.join(warten)}" if warten else "angehalten -- Protokoll ansehen"
                speichern(projekt, z)
                cpu_instanz(False, z)
                return 3
        time.sleep(10)
    cpu_instanz(False, z)
    return abschliessen(projekt, z)


def abschliessen(projekt: str, z: dict, still: bool = False) -> int:
    """Whole acceptance on the main project; publish like lokal.sh does (green only, without
    .git, abnahme/ and symlinks, plus a ZIP) and keep the state as a version.
    `still`: an earlier version was taken again -- no push, and it is a version already."""
    ordner = AGENT_BASIS / "ausgabe" / projekt
    z["phase"] = "fertig"
    rc, _, gruen, rot = abnahme_lauf(ordner)
    log(z, f"Gesamte Abnahme: {len(gruen)} grün, {len(rot)} rot")
    if not rot:
        live = AGENT_BASIS / "veroeffentlicht" / projekt
        live.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rsync", "-a", "--checksum", "--no-links", "--delete", "--exclude", ".git", "--exclude", "abnahme",
                        "--exclude", f"{projekt}.zip", f"{ordner}/", f"{live}/"], check=True)
        subprocess.run(["python3", "-c", "import os,sys,zipfile;n=sys.argv[1];z=zipfile.ZipFile(n+'.zip.tmp','w',zipfile.ZIP_DEFLATED)\n"
                        "for r,d,fs in os.walk('.'):\n d.sort()\n for f in sorted(fs):\n  p=os.path.normpath(os.path.join(r,f))\n"
                        "  if not p.startswith(n+'.zip'): z.write(p,os.path.join(n,p))\nz.close();os.replace(n+'.zip.tmp',n+'.zip')", projekt],
                       cwd=live, check=True)
        aenderung = z.pop("aenderung", "")
        if aenderung or not z.get("versionen"):
            version_anlegen(projekt, z, aenderung or "Erste Fassung")
        if not still:
            melden(z, f"Werkstatt „{projekt}“ fertig", f"Alle {len(gruen)} Tests grün -- Ergebnis und ZIP auf der Seite.")
    else:
        z["phase"] = "Abnahme nicht grün"
        melden(z, f"Werkstatt „{projekt}“: Abnahme nicht grün", f"{len(gruen)} grün, {len(rot)} rot -- nicht veröffentlicht.", dringend=True)
    z["ergebnis"] = {"gruen": len(gruen), "rot": len(rot),
                     "veroeffentlicht": str(AGENT_BASIS / "veroeffentlicht" / projekt) if not rot else ""}
    speichern(projekt, z)
    return 0 if not rot else 1


def neu_planen(projekt: str, z: dict) -> int:
    if not planen(projekt, z):
        z["phase"] = "so nicht möglich" if z.get("grund") and "abgemeldet" not in z["grund"] else "Planung gescheitert"
        z.setdefault("grund", "Claude konnte den Wunsch nicht in prüfbare Fälle fassen. Beschreibe ihn genauer, am besten mit einem Beispiel.")
        melden(z, f"Werkstatt „{projekt}“: {z['phase']}", z["grund"], dringend=True)
        speichern(projekt, z)
        return 4
    projekt_anlegen(projekt, json.loads((ABNAHME_WURZEL / projekt / "werkstatt.json").read_text()))
    return teile_abarbeiten(projekt, z)


def anhalten(projekt: str) -> None:
    """The owner (or a server shutdown) stops the run: note it, so the page can offer to continue."""
    z = laden(projekt)
    if abnahme_zurueck(projekt, z):
        z["phase"] = "Änderung angehalten"
        z["grund"] = "Die bisherige Fassung gilt weiter."
    else:
        z["phase"] = "angehalten"
        for tz in z.get("teile", {}).values():
            if tz["stand"] == "läuft":
                tz["stand"] = "offen"
    log(z, "Angehalten")
    speichern(projekt, z)


def _sigterm(projekt: str) -> None:
    """Runs in the main thread. The lock is kept until the end: a part thread that notices its
    coder was stopped, too, must not write its old state over ours."""
    cpu_instanz(False, {})
    with _sperre:
        anhalten(projekt)
        os._exit(0)


def main() -> int:
    if len(sys.argv) != (4 if sys.argv[1:2] == ["version"] else 3) or sys.argv[1] not in ("planen", "start", "weiter", "aendern", "version", "status"):
        print("werkstatt.py planen|start|weiter|aendern|status <projekt> · version <projekt> <nr>")
        return 2
    befehl, projekt = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", projekt):
        print("ungültiger Projektname"); return 2
    if befehl == "status":
        print(json.dumps(laden(projekt), ensure_ascii=False, indent=2)); return 0
    signal.signal(signal.SIGTERM, lambda *_: _sigterm(projekt))
    z = laden(projekt) if befehl != "start" else {}
    z.setdefault("projekt", projekt)
    z.setdefault("start", time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    z.setdefault("budget", dict(BUDGET))
    abnahme_zurueck(projekt, z)                        # planning was cut off, e.g. by a power failure
    if befehl == "version":
        return version_nehmen(projekt, z, int(sys.argv[3]))
    if befehl == "aendern":
        return aendern(projekt, z)
    z.pop("grund", None)
    if befehl == "planen" or (befehl == "weiter" and not z.get("teile")):
        return neu_planen(projekt, z)
    if befehl == "start":
        optik_ergaenzen(projekt, z)
        plan = json.loads((ABNAHME_WURZEL / projekt / "werkstatt.json").read_text())
        z["phase"] = "Abnahme prüfen"
        speichern(projekt, z)
        if not abnahme_pruefen(projekt, z):
            z["phase"] = "Abnahme nicht in Ordnung -- zurück an den Planer"
            melden(z, f"Werkstatt „{projekt}“: Abnahme nicht in Ordnung", "Die Prüfung der Abnahme ist fehlgeschlagen -- Protokoll ansehen.", dringend=True)
            speichern(projekt, z)
            return 4
        projekt_anlegen(projekt, plan)
    else:
        for tz in z.get("teile", {}).values():
            if tz["stand"] == "wartet auf Review":
                z["claude_review_antworten"] = z.get("claude_review_antworten", 0) + 1
            if tz["stand"] in ("wartet auf Review", "Fehler"):
                tz["stand"] = "offen"
    return teile_abarbeiten(projekt, z)


def main_mit_meldung() -> int:
    """main(), but an unexpected error still reaches the owner (and the status page)."""
    try:
        return main()
    except Exception as exc:  # noqa: BLE001
        projekt = sys.argv[2] if len(sys.argv) > 2 else "?"
        z = laden(projekt) if re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", projekt) else {"projekt": projekt}
        z["phase"] = f"Fehler: {exc.__class__.__name__} -- Protokoll ansehen"
        log(z, f"Abbruch: {exc!r}")
        melden(z, f"Werkstatt „{projekt}“: Fehler", f"{exc.__class__.__name__}: {exc}"[:180], dringend=True)
        if z.get("projekt") != "?":
            speichern(projekt, z)
        raise


if __name__ == "__main__":
    sys.exit(main_mit_meldung())
