# =============================================================================
# coder_router.py -- picks the coding model by rules (ADR-0173)
# -----------------------------------------------------------------------------
# A small Ollama-compatible proxy on 127.0.0.1:11438. Clients ask for the model
# "coder-auto"; the router scores the request and forwards it to the coding
# instance (127.0.0.1:11437, card 1) with either
#   - qwen3-coder:30b         fast (mixture of experts, ~60 tok/s), everyday tasks
#   - qwen2.5-coder:32b       dense, slower (~12 tok/s), harder tasks
# Every other model name is passed through unchanged.
# Override in the prompt: "[schnell]" forces the fast model, "[gruendlich]" the
# large one. The chosen model comes back in the header X-Mnemo-Modell.
#
# Rules are deliberately simple and visible (score below), not a learned model:
# a classifier would cost GPU time on every request.
# Run by: systemd unit mnemo-coder-router.service (services/ki/coder-router/).
# Standard library only.
# =============================================================================
from __future__ import annotations

import http.client
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AUTO = "coder-auto"
SCHNELL = "qwen3-coder:30b"
GRUENDLICH = "qwen2.5-coder:32b"
# Coding instance: card 1 with two GPUs (11437), else the main instance (11434).
# Set by the installer in /etc/mnemosyneum/coder-router.env (CODER_ZIEL=host:port).
import os
ZIEL_HOST, _ziel_port = os.environ.get("CODER_ZIEL", "127.0.0.1:11437").rsplit(":", 1)
ZIEL_PORT = int(_ziel_port)
PORT = 11438
SCHWELLE = 4                                  # score at or above this -> the large model

# Rule weights. Keywords are matched case-insensitively as word stems.
SCHWER_WORTE = ["architektur", "refaktor", "optimier", "nebenl", "thread", "race", "deadlock",
                "algorithm", "migration", "design", "sicherheit", "performance", "speicher", "debug",
                "mehrere dateien", "gesamte", "ganzes projekt"]
EINFACH_WORTE = ["kurz", "einfach", "eine zeile", "was ist", "wie heißt", "beispiel für", "syntax"]


def bewerte(text: str) -> tuple[int, list[str]]:
    """Score of one request and the reasons that contributed (for the log and the header)."""
    gruende: list[str] = []
    score = 0
    laenge = len(text)
    if laenge > 1500:
        score += 2
        gruende.append("lang")
    if text.count("```") >= 2:
        score += 2
        gruende.append("codeblöcke")
    treffer = [w for w in SCHWER_WORTE if w in text.lower()]
    if treffer:
        score += min(4, 2 * len(treffer))
        gruende.append("schwer: " + ", ".join(treffer[:3]))
    dateien = len(re.findall(r"\.(py|swift|js|ts|html|css|yml|yaml|sh|json|md)\b", text))
    if dateien >= 3:
        score += 2
        gruende.append(f"{dateien} dateien")
    einfach = [w for w in EINFACH_WORTE if w in text.lower()]
    if einfach and laenge < 600:
        score -= 2
        gruende.append("einfach: " + ", ".join(einfach[:2]))
    return score, gruende


def waehle(text: str) -> tuple[str, str]:
    """(model, reason). An explicit override in the prompt wins over the rules."""
    if "[schnell]" in text:
        return SCHNELL, "override [schnell]"
    if "[gruendlich]" in text or "[gründlich]" in text:
        return GRUENDLICH, "override [gründlich]"
    score, gruende = bewerte(text)
    modell = GRUENDLICH if score >= SCHWELLE else SCHNELL
    return modell, f"score {score}" + (" (" + "; ".join(gruende) + ")" if gruende else "")


def anfrage_text(body: dict) -> str:
    """The text the rules look at: the prompt, or all message contents of a chat request."""
    if "messages" in body:
        return "\n".join(str(m.get("content", "")) for m in body.get("messages", []) if isinstance(m, dict))
    return str(body.get("prompt", ""))


class Router(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):      # Ollama logs the requests already
        pass

    def _weiter(self, body: bytes | None, modell_header: str = "") -> None:
        """Forwards the request to the coding instance and streams the answer back."""
        verbindung = http.client.HTTPConnection(ZIEL_HOST, ZIEL_PORT, timeout=600)
        kopf = {"Content-Type": self.headers.get("Content-Type", "application/json")}
        verbindung.request(self.command, self.path, body=body, headers=kopf)
        antwort = verbindung.getresponse()
        self.send_response(antwort.status)
        self.send_header("Content-Type", antwort.getheader("Content-Type", "application/json"))
        if modell_header:
            self.send_header("X-Mnemo-Modell", modell_header)
        self.send_header("Connection", "close")
        self.end_headers()
        while True:
            stueck = antwort.read(4096)
            if not stueck:
                break
            self.wfile.write(stueck)
            self.wfile.flush()
        verbindung.close()

    def do_GET(self):
        if self.path.split("?")[0] == "/api/tags":
            # Only the auto model is listed here; the real models stay on the instance.
            data = json.dumps({"models": [{"name": AUTO, "model": AUTO, "details": {"family": "router"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self._weiter(None)

    def do_POST(self):
        laenge = int(self.headers.get("Content-Length", "0") or 0)
        roh = self.rfile.read(laenge) if laenge else b""
        try:
            body = json.loads(roh or b"{}")
        except ValueError:
            body = {}
        if body.get("model") == AUTO and self.path.split("?")[0] in ("/api/generate", "/api/chat"):
            modell, grund = waehle(anfrage_text(body))
            body["model"] = modell
            print(f"coder-router: {modell} ({grund})", file=sys.stderr, flush=True)
            self._weiter(json.dumps(body).encode(), modell)
            return
        self._weiter(roh)


# Listen addresses: the host (127.0.0.1) for host tools, and the gateway of the ai-network
# (172.18.0.1) so Open WebUI in its container reaches the router. Never 0.0.0.0: the LAN must not see it.
ADRESSEN = ["127.0.0.1", "172.18.0.1"]


def main() -> None:
    import threading
    for adresse in ADRESSEN:
        server = ThreadingHTTPServer((adresse, PORT), Router)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"coder-router: {adresse}:{PORT} -> {ZIEL_HOST}:{ZIEL_PORT} ({AUTO})", flush=True)
    threading.Event().wait()


if __name__ == "__main__":
    main()
