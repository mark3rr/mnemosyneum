#!/usr/bin/env python3
"""Local coding agent: qwen3-coder on Ollama with tools (ADR-0141).

Runs INSIDE the sandbox started by scripts/agents/lokal.sh -- as user
mnemo-ki, without any network, in a fresh copy of the repository. The only
way out is a Unix socket that passes POST /api/chat to Ollama
(scripts/agents/lokal_proxy.py). Stdlib only.

Usage (called by lokal.sh, not by hand):
  lokal_agent.py --brief FILE --workspace DIR --socket SOCK [--model M] [--max-steps N]

Why our own tool-call parser: Ollama 0.17.7 does not turn qwen3-coder's tool
calls into structured "tool_calls" (tested 2026-12-02: the model writes
"<function=run><parameter=command>...</parameter></function>" into the text).
So the tools are described in exactly that format and parsed here -- the
agent then does not depend on Ollama's chat templates at all.
"""
import argparse
import concurrent.futures
import http.client
import ipaddress
import json
import os
import difflib
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

# --- Configuration -----------------------------------------------------------
MODEL = "qwen3-coder:30b"
NUM_CTX = 32768            # default window; --num-ctx for bigger models (ADR-0138)
# On the 24-GB L4 (KV cache q8_0): qwen3-coder:30b fits 32768. qwen2.5-coder:32b,
# measured 2026-12-12 with "ollama ps": 8192 = 100 % GPU, 11.6 tok/s; 10240 = 3 % CPU;
# 12288 = 4 % CPU, 7.9 tok/s. Above 8192 layers spill to the CPU and it slows down.
MAX_STEPS = 40             # hard limit of model turns per brief
RUN_TIMEOUT = 180          # seconds per shell command
MAX_RESULT_CHARS = 6000    # tool output fed back to the model per call
COPY_HINT = ("Zum Übernehmen von vorhandenem Code nicht abtippen, sondern kopieren: "
             "run mit cp, sed -n 'A,Bp' datei > neu oder git show REV:datei > neu")
MAX_HISTORY_CHARS = 80000  # at NUM_CTX 32768; scaled with --num-ctx (~2.4 characters per token)
REPEAT_LIMIT = 3           # identical tool call this often in a row -> nudge, then stop
SAME_FAILURE_LIMIT = 3     # the same failing run output this often -> nudge to fix the code
# Cap per answer. Without it qwen3-coder once generated endlessly (2026-12-12, CSR editor
# test, step 8: no answer after 600 s, GPU busy until the instance was restarted); a
# file of a few hundred lines fits easily.
NUM_PREDICT = 8192
CHAT_TIMEOUT = 900         # seconds per model turn; 8192 tokens take about 3 minutes
CHAT_RETRIES = 1           # a failed turn is retried once, then the run ends cleanly

# The first paragraph depends on the mode: a copy of the repository, or an own
# project folder (lokal.sh MNEMO_AGENT_PROJEKT) that has no AGENTS.md.
INTRO_REPO = """Du bist ein lokaler Coding-Agent für das Projekt Mnemosyneum.
Du arbeitest in einer Kopie des Repositorys (aktuelles Verzeichnis). Du hast
kein Netzwerk. Halte dich an AGENTS.md des Projekts (Kommentare im Code auf
Englisch, Kopfkommentar, saubere kleine Änderungen)."""
INTRO_PROJEKT = """Du bist ein lokaler Coding-Agent. Du arbeitest im eigenen Projektordner
„{name}“ (aktuelles Verzeichnis, eigene Git-Historie); das restliche System
siehst du nicht. Du hast kein Netzwerk: alles, was das Projekt braucht und
nicht schon im Ordner liegt (z. B. unter vendor/), musst du selbst schreiben --
npm install, pip install und CDN-Links gehen nicht. Der Ordner kann direkt als
Webseite ausgeliefert werden: nur relative Pfade, keine Geheimnisse ablegen.
Kommentare im Code auf Englisch, jede Datei mit kurzem Kopfkommentar.
Liegt ein Ordner abnahme/ im Projekt, lies ZUERST abnahme/VERTRAG.md und
abnahme/abnahme.test.mjs (und ein Kurzblatt dort): sie legen fest, was fertig
heißt. Du kannst sie nicht ändern; geprüft wird die Originalfassung. Selbst
ausführen: run: node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs
Arbeite Test für Test ab und führe die Abnahme nach jeder Änderung aus.
Bibliotheken: Rate keine Klassen- oder Funktionsnamen. Sieh nach, was ein Modul
wirklich exportiert, z. B. run: node -e "import('./vendor/x.mjs').then(m => console.log(Object.keys(m).join(' ')))".
Tests: schreibe sie mit node:test und node:assert (import test from 'node:test')
-- ein fehlgeschlagener Test endet dann mit Exit-Code ungleich 0, und nur der
zählt. Schlägt ein Test fehl, lies, in welcher Datei und Zeile der Fehler
entsteht, und ändere DORT den Code, nicht den Test."""

SYSTEM_PROMPT = """{intro}

Werkzeuge rufst du so auf (genau dieses Format, mehrere nacheinander erlaubt):
<function=NAME>
<parameter=PARAMETER>
Wert
</parameter>
</function>

Werkzeuge:
- list_dir(path): Verzeichnis auflisten.
- read_file(path, start, lines): Datei lesen; start/lines optional (Zeilennummer ab 1).
- search(pattern, path): Text suchen (grep -rn, Regex); path optional.
- write_file(path, content): Datei komplett schreiben -- für NEUE Dateien. Bestehende
  größere Dateien änderst du mit replace; ein Neuschreiben wird abgelehnt, wenn es
  Exporte verliert oder den Großteil der Datei ersetzt.
- replace(path, old, new): genau eine Textstelle ersetzen; old muss exakt einmal vorkommen.
- run(command): Shell-Befehl im Repository ausführen (z. B. Tests, python3 -c ...).
- scan_netz(ports): (nur Stufe „netz“) Heimnetz nach offenen TCP-Ports
  durchsuchen, ports kommagetrennt, z. B. "6053,80".
- finish(summary): Auftrag beenden. summary = kurze deutsche Zusammenfassung
  für den Commit und den Bericht (was geändert, was getestet).
  Im eigenen Projektordner führt finish vorher die Abnahme (abnahme/) und
  test/*.test.mjs selbst aus und lehnt bei roten Tests ab -- behaupte keinen
  Erfolg, den die Tests nicht zeigen.

Netzwerk (nur in der Stufe „netz“, sonst gibt es keins): Geräte im Heimnetz
findest du mit dem Werkzeug scan_netz(ports), z. B. ports="6053,80" für
ESPHome. Kein root, kein sudo, kein ping. Der Server selbst, localhost und das
Internet sind gesperrt.

Arbeitsweise: erst lesen und verstehen, dann gezielt ändern, dann prüfen
(Syntax, Tests). Erfinde keine Dateien oder Funktionen, die du nicht gesehen
hast. Wenn etwas nicht geht, sag es in finish ehrlich.
Code, den es schon gibt (andere Datei, älterer git-Stand), übernimmst du mit
run per cp oder git show REV:datei > neu -- nie aus dem Gedächtnis abtippen.
Schreibe große Dateien lieber in mehreren kleineren Dateien als in einer
riesigen: ältere Dateiinhalte werden aus deinem Gedächtnis gekürzt, lies sie
bei Bedarf mit read_file neu."""

CALL_RE = re.compile(r"<function=([\w-]+)>(.*?)</function>", re.S)
PARAM_RE = re.compile(r"<parameter=([\w-]+)>\n?(.*?)\n?</parameter>", re.S)


# --- Talking to Ollama through the Unix socket -------------------------------
class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost", timeout=CHAT_TIMEOUT)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def chat(sock_path: str, model: str, messages: list, num_ctx: int = NUM_CTX, keep_alive: str = "") -> dict:
    """One model turn. Returns Ollama's answer (message plus token counts).
    keep_alive (e.g. "1m"): on the chat GPU the coder model should not stay loaded
    after the run, so the chat model gets its memory back quickly (Projektwerkstatt)."""
    anfrage = {"model": model, "messages": messages, "stream": False,
               "options": {"num_ctx": num_ctx, "temperature": 0.2,
                           "num_predict": min(NUM_PREDICT, num_ctx // 3)}}
    if keep_alive:
        anfrage["keep_alive"] = keep_alive
    body = json.dumps(anfrage)
    conn = UnixHTTPConnection(sock_path)
    conn.request("POST", "/api/chat", body, {"Content-Type": "application/json", "Connection": "close"})
    resp = conn.getresponse()
    data = resp.read()
    if resp.status != 200:
        raise RuntimeError(f"Ollama {resp.status}: {data[:200]!r}")
    return json.loads(data)


# --- Tools (all paths stay inside the workspace) -----------------------------
# Failure marks in test output -- the same list lokal.sh checks after the run.
FAIL_MARKS = re.compile(r"✗|❌|FAIL|not ok|AssertionError|Error:")
FINISH_REJECT_LIMIT = 2    # finish refused this often because of red tests, then accepted
REWRITE_MIN_LINES = 60     # write_file over an existing file this long ...
REWRITE_MAX_SHARE = 0.5    # ... that changes more than this share of its lines is refused once
EXPORT_RE = re.compile(r"export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)"
                       r"|export\s*\{([^}]*)\}")


def exports(js: str) -> set[str]:
    """Names a JS module exports (named exports, export {a, b as c} incl. re-exports)."""
    names = set()
    for m in EXPORT_RE.finditer(js):
        if m.group(1):
            names.add(m.group(1))
        else:
            for teil in m.group(2).split(","):
                teil = teil.strip()
                if teil:
                    names.add(teil.split(" as ")[-1].strip())
    return names


class Tools:
    def __init__(self, workspace: Path, projekt: bool = False, abnahme: str = "", muster: str = ""):
        self.ws = workspace.resolve()
        self.summary = None
        self.projekt = projekt
        self.abnahme = abnahme        # the client's acceptance test (root-owned, outside the project)
        self.muster = muster          # partial brief: only acceptance tests whose name matches
        self.finish_rejected = 0
        self.rewrite_warned: set[str] = set()   # files whose big rewrite was refused once

    def own_tests(self) -> tuple[bool, str]:
        """Runs the acceptance test and test/*.test.mjs|js like lokal.sh does after the run."""
        files = sorted(p for pat in ("*.test.mjs", "*.test.js") for p in (self.ws / "test").glob(pat))
        if not files and not self.abnahme:
            return False, "keine Tests unter test/*.test.mjs gefunden"
        ok, report = True, []
        if self.abnahme:
            try:
                muster = [f"--test-name-pattern={self.muster}"] if self.muster else []
                r = subprocess.run(["node", "--experimental-global-webcrypto", "--test", *muster, self.abnahme], cwd=self.ws,
                                   capture_output=True, text=True, timeout=RUN_TIMEOUT)
                out, rc = r.stdout + r.stderr, r.returncode
            except subprocess.TimeoutExpired:
                out, rc = f"Zeitlimit {RUN_TIMEOUT}s", 124
            ok &= rc == 0
            # Only the failing tests: the passing ones would fill the history.
            failing = [b for b in re.split(r"\n(?=(?:not )?ok \d+ )", out) if b.startswith("not ok")]
            report.append(f"--- Abnahme (abnahme/abnahme.test.mjs{', nur: ' + self.muster if self.muster else ''}): exit {rc}"
                          + (f", {len(failing)} fehlgeschlagen:\n" + "\n".join(x[:700] for x in failing[:6]) if rc else ", alle bestanden")
                          + ("" if failing or not rc else "\n" + out[-1500:]))
        for f in files:
            try:
                r = subprocess.run(["node", "--experimental-global-webcrypto", str(f)], cwd=self.ws,
                                   capture_output=True, text=True, timeout=RUN_TIMEOUT)
                out, rc = r.stdout + r.stderr, r.returncode
            except subprocess.TimeoutExpired:
                out, rc = f"Zeitlimit {RUN_TIMEOUT}s", 124
            bad = rc != 0 or bool(FAIL_MARKS.search(out))
            ok &= not bad
            report.append(f"--- node {f.relative_to(self.ws)}: exit {rc}{' FEHLER' if bad else ''}\n{out[-1500:]}")
        return ok, "\n".join(report)

    def _path(self, p: str) -> Path:
        full = (self.ws / (p or ".")).resolve()
        if full != self.ws and self.ws not in full.parents:
            raise ValueError(f"Pfad außerhalb des Arbeitsbereichs: {p}")
        return full

    def list_dir(self, path="."):
        d = self._path(path)
        return "\n".join(sorted((e.name + ("/" if e.is_dir() else "")) for e in d.iterdir() if e.name != ".git"))

    def read_file(self, path, start="1", lines="400"):
        text = self._path(path).read_text(errors="replace").splitlines()
        a = max(1, int(start or 1)); b = a - 1 + int(lines or 400)
        return "\n".join(f"{i}\t{l}" for i, l in enumerate(text[a - 1:b], a)) + (
            f"\n[... {len(text) - b} weitere Zeilen; mit start={b + 1} weiterlesen. {COPY_HINT}]"
            if len(text) > b else "")

    def search(self, pattern, path="."):
        r = subprocess.run(["grep", "-rnI", "--exclude-dir=.git", "-E", pattern, str(self._path(path))],
                           capture_output=True, text=True, timeout=60)
        return (r.stdout.replace(str(self.ws) + "/", "") or "(keine Treffer)")

    def write_file(self, path, content):
        f = self._path(path)
        if self.projekt and f.is_file():
            einwand = self._umschreiben_pruefen(path, f.read_text(errors="replace"), content)
            if einwand:
                return einwand
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content if content.endswith("\n") else content + "\n")
        return f"geschrieben: {path} ({len(content)} Zeichen)"

    def _umschreiben_pruefen(self, path, alt: str, neu: str) -> "str | None":
        """Guards green code against whole-file rewrites (project mode).

        Lauf 8b/8c (2026-12-13): for a small fix the model rewrote csr.js with
        write_file (a 187-line diff), and each time the other, already green half
        broke. Two checks: exports that exist now must still exist (or be
        re-exported), and a large existing file is not rewritten mostly anew
        without one explicit second attempt."""
        weg = sorted(exports(alt) - exports(neu)) if "export *" not in neu else []
        if weg:
            return (f"ABGELEHNT, nichts geschrieben: {path} würde die Exporte {', '.join(weg)} verlieren. "
                    "Ändere bestehenden Code mit replace, oder lege neuen Code in eine eigene Datei "
                    "und exportiere ihn zusätzlich.")
        a, n = alt.splitlines(), neu.splitlines()
        # Only rewrites of similar size: shrinking to re-exports (exports kept, checked above)
        # is the wanted split into one file per part.
        if len(a) >= REWRITE_MIN_LINES and len(n) >= len(a) // 2 and path not in self.rewrite_warned:
            gleich = sum(b.size for b in difflib.SequenceMatcher(None, a, n, autojunk=False).get_matching_blocks())
            if gleich < len(a) * (1 - REWRITE_MAX_SHARE):
                self.rewrite_warned.add(path)
                return (f"ABGELEHNT, nichts geschrieben: {path} hat {len(a)} Zeilen, davon blieben nur {gleich} "
                        "unverändert. Ganze Dateien neu zu schreiben macht schon grüne Teile kaputt. "
                        "Ändere gezielt mit replace (eine Stelle pro Aufruf) oder lege die neue Teilfunktion "
                        "in eine eigene Datei. Wenn das Neuschreiben wirklich nötig ist, rufe write_file "
                        "für diese Datei noch einmal auf.")
        return None

    def replace(self, path, old, new):
        f = self._path(path)
        s = f.read_text()
        n = s.count(old)
        if n != 1:
            return f"FEHLER: Textstelle kommt {n}x vor (muss genau 1x sein) -- nichts geändert"
        f.write_text(s.replace(old, new))
        return f"ersetzt in {path}"

    def run(self, command):
        r = subprocess.run(["bash", "-c", command], cwd=self.ws, capture_output=True, text=True, timeout=RUN_TIMEOUT)
        return f"exit {r.returncode}\n{r.stdout}{r.stderr}"

    def scan_netz(self, ports="6053,80"):
        """TCP connect scan of the home subnet (level "netz" only).

        Own tool instead of nmap: without root and raw sockets nmap needs
        --unprivileged -n, and the model kept getting that wrong (first run
        2026-12-02: plain nmap, ping, even sudo). The subnet comes from
        lokal.sh (MNEMO_AGENT_NETZ); the sandbox decides what is reachable."""
        net = os.environ.get("MNEMO_AGENT_NETZ")
        if not net:
            return "FEHLER: kein Netzwerk in dieser Stufe (nur Stufe netz)"
        port_list = [int(p) for p in str(ports).replace(" ", "").split(",") if p.isdigit()][:10]

        def probe(target):
            host, port = target
            try:
                with socket.create_connection((host, port), timeout=0.6):
                    return target
            except OSError:
                return None

        targets = [(str(h), p) for h in ipaddress.ip_network(net, strict=False).hosts() for p in port_list]
        with concurrent.futures.ThreadPoolExecutor(max_workers=128) as pool:
            found = [t for t in pool.map(probe, targets) if t]
        by_host: dict[str, list[int]] = {}
        for host, port in found:
            by_host.setdefault(host, []).append(port)
        return "\n".join(f"{h}: offen {', '.join(map(str, ps))}" for h, ps in sorted(
            by_host.items(), key=lambda kv: ipaddress.ip_address(kv[0]))) or "keine offenen Ports gefunden"

    def finish(self, summary=""):
        # Project mode: the run is checked from outside anyway (lokal.sh). Check it
        # here first, so a claim like "all tests pass" (run 4, 2026-12-12, a race
        # that failed from outside) goes back to the model while it can still fix it.
        if self.projekt and self.finish_rejected < FINISH_REJECT_LIMIT:
            ok, report = self.own_tests()
            if not ok:
                self.finish_rejected += 1
                return ("ABGELEHNT: finish wird erst angenommen, wenn die Tests von außen grün sind "
                        f"(Versuch {self.finish_rejected}/{FINISH_REJECT_LIMIT}). Ausgabe der Prüfung:\n" + report)
        self.summary = summary.strip() or "Auftrag beendet (ohne Zusammenfassung)"
        return "ok"


# --- Agent loop --------------------------------------------------------------
LONG_PARAM_RE = re.compile(r"(<parameter=(?:content|new|old)>\n?)(.{600,}?)(\n?</parameter>)", re.S)


def _shrink(messages: list, limit: int) -> None:
    """Keep the history inside the context window.

    messages[0:2] (system prompt and brief) are never touched, nor the last six.
    First old tool results are shortened, then the file contents the model itself
    wrote in old turns (write_file/replace): a web project of a few files filled
    the window with them alone, and Ollama then silently drops the oldest
    tokens -- the brief first."""
    def total():
        return sum(len(x["content"]) for x in messages)
    for m in messages[2:-6]:
        if total() <= limit:
            return
        if m["role"] == "user" and m["content"].startswith("<tool_result") and len(m["content"]) > 400:
            m["content"] = m["content"][:300] + "\n[... gekürzt]</tool_result>"
    for m in messages[2:-6]:
        if total() <= limit:
            return
        if m["role"] == "assistant":
            m["content"] = LONG_PARAM_RE.sub(
                lambda g: g.group(1) + g.group(2)[:200] + f"\n[... {len(g.group(2)) - 200} Zeichen gekürzt; "
                "die Datei enthält den vollen Text, bei Bedarf mit read_file lesen]" + g.group(3), m["content"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--socket", required=True)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--num-ctx", type=int, default=NUM_CTX, help="context window in tokens")
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS)
    ap.add_argument("--projekt", default="", help="own project folder instead of a repository copy")
    ap.add_argument("--abnahme", default="", help="the client's acceptance test (lokal.sh, project mode)")
    ap.add_argument("--keep-alive", default="", help="Ollama keep_alive per request, e.g. 1m (lokal.sh MNEMO_AGENT_HALTEN)")
    ap.add_argument("--abnahme-muster", default="", help="partial brief: node --test-name-pattern for finish")
    a = ap.parse_args()

    tools = Tools(Path(a.workspace), projekt=bool(a.projekt), abnahme=a.abnahme, muster=a.abnahme_muster)
    intro = INTRO_PROJEKT.format(name=a.projekt) if a.projekt else INTRO_REPO
    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(intro=intro)},
                {"role": "user", "content": Path(a.brief).read_text()}]
    last_signature, repeats = "", 0
    # Second loop guard: CSR editor test 2026-12-12 rewrote its test file six
    # times while the error sat in csr.js -- different calls, so the guard above
    # never fired. Here: the same failing run output again and again.
    failures: dict[str, int] = {}
    writes: dict[str, int] = {}
    num_ctx = max(4096, a.num_ctx)
    limit = int(MAX_HISTORY_CHARS * num_ctx / NUM_CTX)
    for step in range(1, a.max_steps + 1):
        _shrink(messages, limit)
        t = time.time()
        answer = None
        for versuch in range(CHAT_RETRIES + 1):
            try:
                answer = chat(a.socket, a.model, messages, num_ctx, a.keep_alive)
                break
            except (OSError, RuntimeError, ValueError) as exc:  # timeout, gate gone, bad JSON
                print(f"--- Schritt {step}: Modell antwortet nicht ({exc.__class__.__name__}: {exc}), "
                      f"Versuch {versuch + 1}/{CHAT_RETRIES + 1}", flush=True)
        if answer is None:
            # End cleanly: the work done so far is still committed below.
            tools.summary = f"Abgebrochen in Schritt {step}: das Modell antwortete nicht. Ergebnis bitte prüfen."
            break
        if answer.get("done_reason") == "length":
            print(f"  Antwort am Limit von {NUM_PREDICT} Token abgeschnitten", flush=True)
        reply = answer.get("message", {}).get("content") or ""
        messages.append({"role": "assistant", "content": reply})
        calls = CALL_RE.findall(reply)
        # Token counts for the run report; close to the window, the history is
        # shortened harder from now on (characters are only a rough measure).
        prompt_tokens = answer.get("prompt_eval_count") or 0
        print(f"--- Schritt {step} ({time.time() - t:.1f}s, {len(calls)} Werkzeug(e), "
              f"Kontext {prompt_tokens}/{num_ctx}, Antwort {answer.get('eval_count') or 0} Token)", flush=True)
        if prompt_tokens > 0.8 * num_ctx:
            limit = max(int(20000 * num_ctx / NUM_CTX), int(limit * 0.75))
            print(f"  Kontext fast voll: Verlauf wird ab jetzt auf {limit} Zeichen gekürzt", flush=True)
        if not calls and answer.get("done_reason") == "length":
            # A cut-off answer holds no complete tool call -- it is not "done". Keep
            # only its start in the history: the full 8192 tokens would take a
            # quarter of the window and push out the brief after two such turns.
            messages[-1]["content"] = reply[:600] + f"\n[... abgeschnittene Antwort, {len(reply) - 600} Zeichen entfernt]"
            messages.append({"role": "user", "content": "<hinweis>Deine Antwort wurde nach "
                             f"{NUM_PREDICT} Token abgeschnitten, der Werkzeugaufruf ist unvollständig und wurde "
                             "nicht ausgeführt. Teile die Datei in kleinere Dateien auf oder schreibe sie in "
                             "mehreren Schritten (write_file, dann replace).</hinweis>"})
            continue
        if not calls:  # plain answer without a tool = done
            tools.summary = tools.summary or reply.strip()[:2000]
            break
        # The local model sometimes loops (2026-12-02: the same curl six times,
        # then a wrong summary). Same call repeated -> tell it, then stop.
        signature = repr(calls)
        repeats = repeats + 1 if signature == last_signature else 1
        last_signature = signature
        if repeats > REPEAT_LIMIT + 1:
            tools.summary = "Abgebrochen: derselbe Werkzeugaufruf wiederholte sich. Ergebnis bitte im Protokoll prüfen."
            break
        results = []
        if repeats > REPEAT_LIMIT:
            results.append("<hinweis>Du wiederholst denselben Aufruf. Das Ergebnis ändert sich nicht. "
                           "Werte die bisherigen Ergebnisse aus und beende mit finish.</hinweis>")
        for name, raw in calls:
            params = dict(PARAM_RE.findall(raw))
            print(f"  {name}({', '.join(f'{k}={v[:60]!r}' for k, v in params.items())})", flush=True)
            fn = getattr(tools, name, None) if not name.startswith("_") else None
            try:
                out = fn(**params) if fn else f"FEHLER: unbekanntes Werkzeug {name}"
            except Exception as exc:  # noqa: BLE001 -- the model gets the error and can react
                out = f"FEHLER: {exc}"
            out = str(out)
            if name in ("write_file", "replace") and params.get("path"):
                writes[params["path"]] = writes.get(params["path"], 0) + 1
            if name == "run" and not out.startswith("exit 0\n"):
                key = re.sub(r"\d+(\.\d+)?\s*m?s\b", "", out)[:2000]   # ignore timings
                failures[key] = failures.get(key, 0) + 1
                if failures[key] >= SAME_FAILURE_LIMIT:
                    most = max(writes, key=writes.get) if writes else ""
                    out += (f"\n<hinweis>Dieser Befehl ist jetzt {failures[key]}x mit genau demselben Fehler "
                            "gescheitert. Deine Änderungen dazwischen haben die Ursache nicht getroffen"
                            + (f" (zuletzt meist an {most}, {writes[most]}x geschrieben)" if most else "")
                            + ". Lies die Fehlermeldung: welche Datei, welche Zeile? Ändere dort den Code, "
                            "nicht den Test.</hinweis>")
                    print(f"  gleicher Fehler {failures[key]}x -- Hinweis ans Modell", flush=True)
            if len(out) > MAX_RESULT_CHARS:
                # Lauf 8d (2026-12-13): the model viewed `git show` output cut off here and
                # then retyped two files from memory (7x write_file), losing details.
                out = out[:MAX_RESULT_CHARS] + (f"\n[... {len(out) - MAX_RESULT_CHARS} Zeichen abgeschnitten. "
                                                f"{COPY_HINT}]")
            results.append(f'<tool_result name="{name}">\n{out}\n</tool_result>')
        messages.append({"role": "user", "content": "\n".join(results)})
        if tools.summary:
            break
    else:
        tools.summary = f"Abgebrochen: Schrittlimit {a.max_steps} erreicht."

    # Commit whatever changed; lokal.sh turns it into a patch for review.
    subprocess.run(["git", "add", "-A"], cwd=tools.ws, check=False)
    subprocess.run(["git", "commit", "-q", "-m", "Lokaler Agent: " + tools.summary.splitlines()[0][:72],
                    "-m", tools.summary], cwd=tools.ws, check=False)
    print("=== Zusammenfassung ===\n" + tools.summary, flush=True)
    # An aborted run (no answer, loop, step limit) is not a success: lokal.sh then
    # does not publish it (lesson of 2026-12-12: an empty aborted run was published).
    return 1 if tools.summary.startswith("Abgebrochen") else 0


if __name__ == "__main__":
    sys.exit(main())
