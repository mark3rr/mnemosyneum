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
#   werkstatt.py weiter <projekt>      continue after a review hint was written (by the owner)
#   werkstatt.py status <projekt>      print the status JSON
# Claude (planner and reviewer) runs headless with Read/Write/Edit only, in its own folder
# under /srv/mnemo-ki/werkstatt-claude/ -- no shell, no network tools, nothing else to write.
# Budget per project (werkstatt.json "budget", defaults below); when the review budget is
# used up, the run waits for a hint from the owner (page /werkstatt).
# Push (web push to the owner's devices): project done, waiting for a hint, planning or
# acceptance failed, unexpected error.
# State: generated/werkstatt/<projekt>/status.json (read by the Job API / tile later),
#        review requests and hints next to it.
# =============================================================================
import json
import os
import re
import subprocess
import sys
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
    p = zustand_pfad(projekt)
    p.parent.mkdir(parents=True, exist_ok=True)
    z["aktualisiert"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    p.write_text(json.dumps(z, ensure_ascii=False, indent=2))


def log(z: dict, text: str) -> None:
    print(text, flush=True)
    z.setdefault("protokoll", []).append(f"{time.strftime('%H:%M:%S')} {text}")


def melden(z: dict, titel: str, text: str, dringend: bool = False) -> None:
    """Push to the owner's devices (web push, scripts/jobs/push_notify.py) for the moments
    that need attention or end a project: done, waiting for a hint, failed. Never breaks the run."""
    try:
        sys.path.insert(0, str(REPO / "scripts" / "jobs"))
        import push_notify
        ergebnis = push_notify.send_all(titel[:80], text[:180], url="/werkstatt",
                                        tag=f"werkstatt-{z.get('projekt', '')}", urgency="high" if dringend else "normal")
        log(z, f"Push: {titel} ({ergebnis.get('sent', 0)} Gerät(e))")
    except Exception as exc:  # noqa: BLE001 -- no push setup on this installation
        log(z, f"Push nicht gesendet: {exc.__class__.__name__}")


# --- Acceptance tests ------------------------------------------------------------------
def abnahme_lauf(arbeitsordner: Path, muster: str = "") -> tuple:
    """Runs the acceptance in the sandbox; returns (rc, output, passed names, failed (name, error))."""
    probe = AGENT_BASIS / "home" / "werkstatt-probe"
    subprocess.run(["rm", "-rf", str(probe)], check=False)
    subprocess.run(["cp", "-r", str(arbeitsordner), str(probe)], check=True)
    subprocess.run(["rm", "-rf", str(probe / ".git")], check=False)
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
        if f.name in ("VERTRAG.md", "abnahme.test.mjs"):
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
    for name in plan.get("vendor", []):          # prepared bundles/examples, e.g. "pkijs"
        subprocess.run(["cp", "-r", str(VENDOR_QUELLE / name) + "/.", str(ordner / "vendor")], check=False)
    subprocess.run(["chown", "-R", "mnemo-ki:mnemo-ki", str(ordner)], check=True)
    return ordner


# --- One coder run -----------------------------------------------------------------------
def coder(projekt: str, auftrag: Path, muster: str) -> str:
    umgebung = dict(os.environ, MNEMO_AGENT_PROJEKT=projekt, MNEMO_AGENT_SCHRITTE=str(SCHRITTE),
                    MNEMO_AGENT_ABNAHME_MUSTER=muster)
    r = subprocess.run([str(REPO / "scripts" / "agents" / "lokal.sh"), str(auftrag), "supervised"],
                       cwd=REPO, env=umgebung, capture_output=True, text=True)
    return r.stdout + r.stderr


def teil_gruen(ausgabe: str) -> bool:
    return bool(re.search(r"^Teilauftrag \(.*\): grün$", ausgabe, re.M))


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
    return r.returncode == 0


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
3. werkstatt.json – {"titel", "vendor": [], "teile": [{"name","muster","auftrag"}]}; muster ist
   ein regulärer Ausdruck wie "^Rechnen:" und trifft GENAU die Fälle dieses Teils (jeder Fall
   gehört zu genau einem Teil); Teile in Reihenfolge, Oberfläche zuletzt; 2–4 Teile.
4. teil-1.md … – je Teil ein kurzer Auftrag: Ziel-Befehl mit --test-name-pattern, Dateien,
   kleine Schritte, Hinweise auf Fallen. Kein fertiger Code.

Die Abnahme wird danach automatisch geprüft (Syntax; im leeren Projekt muss jeder Fall rot sein,
mit eigener Meldung, nicht mit Absturz; Muster eindeutig). Ende mit einer Zeile Zusammenfassung."""

REVIEW_AUFTRAG = """Du bist der REVIEWER der Mnemosyneum-Projektwerkstatt. Das lokale Modell steckt bei einem
Teil fest. Lies REVIEW.md (rote Fälle mit Meldungen), den Projektcode in projekt/ und die Abnahme
in projekt/abnahme/. Finde die Ursache(n) und schreibe sie nach HINWEIS.md: kurz, je Ursache Datei
und Zeile, was falsch ist und was stattdessen zu tun ist – KEINEN fertigen Code, höchstens einen
Ausdruck. Ist die Abnahme selbst falsch (unerfüllbar), schreibe stattdessen ABNAHME-FEHLER.md mit
der Begründung. Ändere sonst nichts."""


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
        if not claude(ordner, auftrag, z, "planer"):
            return False
        ziel.mkdir(parents=True, exist_ok=True)
        for f in ordner.glob("*"):
            if f.is_file() and (f.name in ("VERTRAG.md", "abnahme.test.mjs", "werkstatt.json") or re.fullmatch(r"teil-\d+\.md", f.name)):
                subprocess.run(["cp", str(f), str(ziel / f.name)], check=True)
        if not (ziel / "abnahme.test.mjs").exists() or not (ziel / "werkstatt.json").exists():
            log(z, "Planer hat abnahme.test.mjs oder werkstatt.json nicht geliefert")
            return False
        z["phase"] = "Abnahme prüfen"
        speichern(projekt, z)
        anfang = len(z.get("protokoll", []))
        if abnahme_pruefen(projekt, z):
            return True
        befund = "\n".join(z["protokoll"][anfang:])
        auftrag = (PLANER_AUFTRAG + "\n\nDeine erste Fassung liegt hier im Ordner. Die automatische Prüfung meldet:\n"
                   + befund + "\nKorrigiere die Dateien.")


def review(projekt: str, teil: str, rot_text: str, z: dict) -> str:
    """Claude looks at the stuck part; returns the hint text ('' if no budget/answer)."""
    nr = z.get("claude_review_aufrufe", 0) + 1
    ordner = CLAUDE_ORDNER / f"review-{projekt}-{nr}"
    subprocess.run(["rm", "-rf", str(ordner)], check=False)
    ordner.mkdir(parents=True)
    subprocess.run(["cp", "-r", str(AGENT_BASIS / "ausgabe" / projekt), str(ordner / "projekt")], check=True)
    subprocess.run(["rm", "-rf", str(ordner / "projekt" / ".git"), str(ordner / "projekt" / "vendor")], check=False)
    (ordner / "REVIEW.md").write_text(f"# Review: {projekt}, Teil {teil}\n\n{rot_text}\n")
    if not claude(ordner, REVIEW_AUFTRAG, z, "review"):
        return ""
    if (ordner / "ABNAHME-FEHLER.md").exists():
        log(z, "Reviewer hält die Abnahme für fehlerhaft -- Prüfung durch den Nutzer nötig")
        return ""
    return (ordner / "HINWEIS.md").read_text() if (ordner / "HINWEIS.md").exists() else ""


# --- Flow ------------------------------------------------------------------------------
def teile_abarbeiten(projekt: str, z: dict) -> int:
    quelle = ABNAHME_WURZEL / projekt
    plan = json.loads((quelle / "werkstatt.json").read_text())
    ordner = AGENT_BASIS / "ausgabe" / projekt
    zdir = ZUSTAND_WURZEL / projekt
    for i, teil in enumerate(plan["teile"]):
        tz = z.setdefault("teile", {}).setdefault(teil["name"], {"stand": "offen", "laeufe": 0})
        if tz["stand"] == "grün":
            continue
        auftrag = quelle / teil["auftrag"]
        hinweis = zdir / f"hinweis-{teil['name']}.md"
        while True:
            text = auftrag.read_text()
            if tz.get("rueckmeldung"):
                text += "\n\n## Prüfung von außen nach dem letzten Lauf\n\n" + tz["rueckmeldung"]
            if hinweis.exists():
                text += "\n\n## Hinweis des Reviewers\n\n" + hinweis.read_text()
            brief = zdir / f"brief-{teil['name']}-{tz['laeufe'] + 1}.md"
            brief.write_text(text)
            tz["laeufe"] += 1
            tz["stand"] = "läuft"
            z["phase"] = f"Teil {i + 1}/{len(plan['teile'])}: {teil['name']} (Lauf {tz['laeufe']})"
            speichern(projekt, z)
            t = time.time()
            aus = coder(projekt, brief, teil["muster"])
            (zdir / f"lauf-{teil['name']}-{tz['laeufe']}.log").write_text(aus)
            if teil_gruen(aus):
                tz["stand"] = "grün"
                tz.pop("rueckmeldung", None)
                log(z, f"Teil {teil['name']}: grün nach {tz['laeufe']} Lauf/Läufen ({time.time() - t:.0f}s)")
                speichern(projekt, z)
                break
            _, _, gruen, rot = abnahme_lauf(ordner, teil["muster"])
            rueck = "\n".join(f"- {n}: {e[:200]}" for n, e in rot[:FEHLER_ZEILEN])
            log(z, f"Teil {teil['name']}: Lauf {tz['laeufe']} nicht grün ({len(gruen)} grün, {len(rot)} rot)")
            # Stuck: same failures as before, or the automatic rounds are used up -> reviewer.
            gleich = tz.get("rueckmeldung") == rueck
            tz["rueckmeldung"] = rueck
            auto = tz.get("auto", 0) + 1
            tz["auto"] = auto
            if gleich or auto > AUTO_RUNDEN:
                _, aus_voll, _, _ = abnahme_lauf(ordner, teil["muster"])
                text = review(projekt, teil["name"], fehlerbloecke(aus_voll), z)
                if text:
                    hinweis.write_text(text)
                    tz["auto"] = 0
                    log(z, f"Teil {teil['name']}: Hinweis des Reviewers erhalten, weiter")
                    speichern(projekt, z)
                    continue
                anfrage = zdir / f"review-{teil['name']}-{tz['laeufe']}.md"
                anfrage.write_text(f"# Review-Anfrage: {projekt}, Teil {teil['name']}\n\n"
                                   f"Rote Fälle:\n{rueck}\n\nProjektordner: {ordner}\n"
                                   f"Antwort (kurzer Hinweis mit Datei/Zeile, keinen Code schreiben): {hinweis}\n")
                tz["stand"] = "wartet auf Review"
                tz["auto"] = 0
                z["phase"] = f"wartet auf Review: Teil {teil['name']}"
                melden(z, f"Werkstatt „{projekt}“ wartet auf dich",
                       f"Teil {teil['name']} steckt fest -- bitte einen kurzen Hinweis geben.", dringend=True)
                z["claude_review_anfragen"] = z.get("claude_review_anfragen", 0) + 1
                log(z, f"Teil {teil['name']}: festgefahren -- Review-Anfrage {anfrage.name}")
                speichern(projekt, z)
                return 3
            speichern(projekt, z)
    z["phase"] = "fertig"
    rc, _, gruen, rot = abnahme_lauf(ordner)
    log(z, f"Gesamte Abnahme: {len(gruen)} grün, {len(rot)} rot")
    if rot:
        melden(z, f"Werkstatt „{projekt}“: Abnahme nicht grün", f"{len(gruen)} grün, {len(rot)} rot -- nicht veröffentlicht.", dringend=True)
    else:
        melden(z, f"Werkstatt „{projekt}“ fertig", f"Alle {len(gruen)} Tests grün -- Ergebnis und ZIP auf der Seite.")
    z["ergebnis"] = {"gruen": len(gruen), "rot": len(rot),
                     "veroeffentlicht": str(AGENT_BASIS / "veroeffentlicht" / projekt) if not rot else ""}
    speichern(projekt, z)
    return 0 if not rot else 1


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("planen", "start", "weiter", "status"):
        print(__doc__ or "werkstatt.py start|weiter|status <projekt>")
        return 2
    befehl, projekt = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", projekt):
        print("ungültiger Projektname"); return 2
    if befehl == "status":
        print(json.dumps(laden(projekt), ensure_ascii=False, indent=2)); return 0
    z = laden(projekt) if befehl in ("weiter", "planen") else {}
    z.setdefault("projekt", projekt)
    z.setdefault("start", time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    z.setdefault("budget", dict(BUDGET))
    if befehl == "planen":
        if not planen(projekt, z):
            z["phase"] = "Planung gescheitert -- Protokoll ansehen"
            melden(z, f"Werkstatt „{projekt}“: Planung gescheitert", "Claude konnte keine prüfbare Abnahme liefern -- Wunsch genauer fassen.", dringend=True)
            speichern(projekt, z)
            return 4
        projekt_anlegen(projekt, json.loads((ABNAHME_WURZEL / projekt / "werkstatt.json").read_text()))
        return teile_abarbeiten(projekt, z)
    if befehl == "start":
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
                tz["stand"] = "offen"
                z["claude_review_antworten"] = z.get("claude_review_antworten", 0) + 1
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
