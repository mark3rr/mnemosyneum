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
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

# --- Configuration -----------------------------------------------------------
MODEL = "qwen3-coder:30b"
NUM_CTX = 32768            # the chat model's window on the 24-GB L4 (ADR-0138)
MAX_STEPS = 40             # hard limit of model turns per brief
RUN_TIMEOUT = 180          # seconds per shell command
MAX_RESULT_CHARS = 6000    # tool output fed back to the model per call
MAX_HISTORY_CHARS = 80000  # above this, old tool results are shortened
REPEAT_LIMIT = 3           # identical tool call this often in a row -> nudge, then stop

SYSTEM_PROMPT = """Du bist ein lokaler Coding-Agent für das Projekt Mnemosyneum.
Du arbeitest in einer Kopie des Repositorys (aktuelles Verzeichnis). Du hast
kein Netzwerk. Halte dich an AGENTS.md des Projekts (Kommentare im Code auf
Englisch, Kopfkommentar, saubere kleine Änderungen).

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
- write_file(path, content): Datei komplett schreiben (neu oder ersetzen).
- replace(path, old, new): genau eine Textstelle ersetzen; old muss exakt einmal vorkommen.
- run(command): Shell-Befehl im Repository ausführen (z. B. Tests, python3 -c ...).
- scan_netz(ports): (nur Stufe „netz“) Heimnetz nach offenen TCP-Ports
  durchsuchen, ports kommagetrennt, z. B. "6053,80".
- flash_anfordern(datei, ziel, hinweis): ESP32/ESP8266 mit ESPHome flashen
  lassen. datei = ESPHome-YAML im Repository, ziel = IP-Adresse (OTA, Gerät hat
  schon ESPHome) oder "usb:<name>" (erstes Flashen per Kabel). Du flashst NICHT
  selbst: die Anfrage wartet auf die Freigabe des Besitzers. WLAN-Daten nur als
  !secret wifi_ssid / !secret wifi_password, nie im Klartext.
- finish(summary): Auftrag beenden. summary = kurze deutsche Zusammenfassung
  für den Commit und den Bericht (was geändert, was getestet).

Netzwerk (nur in der Stufe „netz“, sonst gibt es keins): Geräte im Heimnetz
findest du mit dem Werkzeug scan_netz(ports), z. B. ports="6053,80" für
ESPHome. Kein root, kein sudo, kein ping. Der Server selbst, localhost und das
Internet sind gesperrt.

Arbeitsweise: erst lesen und verstehen, dann gezielt ändern, dann prüfen
(Syntax, Tests). Erfinde keine Dateien oder Funktionen, die du nicht gesehen
hast. Wenn etwas nicht geht, sag es in finish ehrlich."""

CALL_RE = re.compile(r"<function=([\w-]+)>(.*?)</function>", re.S)
PARAM_RE = re.compile(r"<parameter=([\w-]+)>\n?(.*?)\n?</parameter>", re.S)


# --- Talking to Ollama through the Unix socket -------------------------------
class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost", timeout=600)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def chat(sock_path: str, model: str, messages: list) -> str:
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "options": {"num_ctx": NUM_CTX, "temperature": 0.2}})
    conn = UnixHTTPConnection(sock_path)
    conn.request("POST", "/api/chat", body, {"Content-Type": "application/json", "Connection": "close"})
    resp = conn.getresponse()
    data = resp.read()
    if resp.status != 200:
        raise RuntimeError(f"Ollama {resp.status}: {data[:200]!r}")
    return json.loads(data)["message"].get("content") or ""


# --- Tools (all paths stay inside the workspace) -----------------------------
class Tools:
    def __init__(self, workspace: Path):
        self.ws = workspace.resolve()
        self.summary = None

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
            f"\n[... {len(text) - b} weitere Zeilen]" if len(text) > b else "")

    def search(self, pattern, path="."):
        r = subprocess.run(["grep", "-rnI", "--exclude-dir=.git", "-E", pattern, str(self._path(path))],
                           capture_output=True, text=True, timeout=60)
        return (r.stdout.replace(str(self.ws) + "/", "") or "(keine Treffer)")

    def write_file(self, path, content):
        f = self._path(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content if content.endswith("\n") else content + "\n")
        return f"geschrieben: {path} ({len(content)} Zeichen)"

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

    def flash_anfordern(self, datei, ziel, hinweis=""):
        """Leave a flash request for the owner (ADR-0144) -- never flashes itself.

        The request goes to MNEMO_AGENT_FLASH_DIR, outside the workspace so it
        is not part of the patch; lokal.sh hands it to scripts/esphome/flash.py,
        which checks the target, queues it and asks the owner."""
        out = os.environ.get("MNEMO_AGENT_FLASH_DIR")
        if not out:
            return "FEHLER: Flash-Anfragen sind in diesem Lauf nicht vorgesehen"
        text = self._path(datei).read_text()
        if "esphome:" not in text:
            return "FEHLER: keine ESPHome-Konfiguration (Abschnitt esphome: fehlt)"
        if re.search(r"^\s*(password|ssid):\s*['\"]?(?!!secret)\S", text, re.M):
            return "FEHLER: WLAN-Daten im Klartext -- bitte !secret wifi_ssid / !secret wifi_password verwenden"
        n = len(list(Path(out).glob("*.json"))) + 1
        (Path(out) / f"{n}.yaml").write_text(text)
        (Path(out) / f"{n}.json").write_text(json.dumps({"datei": f"{n}.yaml", "ziel": str(ziel).strip(),
                                                          "hinweis": str(hinweis)[:500]}))
        return f"Flash-Anfrage {n} für {ziel} gestellt. Sie wartet auf die Freigabe des Besitzers; flashen kannst du nicht selbst."

    def finish(self, summary=""):
        self.summary = summary.strip() or "Auftrag beendet (ohne Zusammenfassung)"
        return "ok"


# --- Agent loop --------------------------------------------------------------
def _shrink(messages: list) -> None:
    """Keep the history inside the context window: shorten old tool results first."""
    for m in messages[2:-6]:
        if sum(len(x["content"]) for x in messages) <= MAX_HISTORY_CHARS:
            return
        if m["role"] == "user" and m["content"].startswith("<tool_result") and len(m["content"]) > 400:
            m["content"] = m["content"][:300] + "\n[... gekürzt]</tool_result>"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", required=True)
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--socket", required=True)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS)
    a = ap.parse_args()

    tools = Tools(Path(a.workspace))
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": Path(a.brief).read_text()}]
    last_signature, repeats = "", 0
    for step in range(1, a.max_steps + 1):
        _shrink(messages)
        t = time.time()
        reply = chat(a.socket, a.model, messages)
        messages.append({"role": "assistant", "content": reply})
        calls = CALL_RE.findall(reply)
        print(f"--- Schritt {step} ({time.time() - t:.1f}s, {len(calls)} Werkzeug(e))", flush=True)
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
            if len(out) > MAX_RESULT_CHARS:
                out = out[:MAX_RESULT_CHARS] + f"\n[... {len(out) - MAX_RESULT_CHARS} Zeichen abgeschnitten]"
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
