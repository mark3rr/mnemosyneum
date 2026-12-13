#!/usr/bin/env python3
"""Ollama gate for the local agent: Unix socket -> Ollama, chat only (ADR-0141).

Started by scripts/agents/lokal.sh as root OUTSIDE the sandbox for the
duration of one agent run. The sandbox has no network at all; this socket
is its only way to the model.

Why a gate instead of plain network access: from inside the sandbox,
"localhost" would also reach Qdrant (unauthenticated, holds private
knowledge), Home Assistant, the Job API and Ollama's own admin endpoints
(pull/delete models). The gate lets exactly one request type through:
POST /api/chat. Everything else gets 403.

Target: the coding instance on the second GPU when it exists (CODER_ZIEL in
/etc/mnemosyneum/coder-router.env, written by the installer, ADR-0173), else the
single Ollama on 11434. Coding work then does not compete with the chat model.

Usage: lokal_proxy.py SOCKET_PATH OWNER_UID
"""
import os
import socket
import socketserver
import sys
import threading

CODER_ENV = "/etc/mnemosyneum/coder-router.env"


def _ollama_ziel() -> tuple[str, int]:
    """host:port from CODER_ZIEL (e.g. 127.0.0.1:11437); 127.0.0.1:11434 without it.

    MNEMO_AGENT_OLLAMA=<port> (set by the caller of lokal.sh, inherited by this gate)
    points at another local instance for one run -- e.g. a temporary instance that
    spans both GPUs for a larger planning/review model (2026-12-13). Only a port on
    127.0.0.1 is accepted, so the gate can never be aimed at another machine."""
    port = os.environ.get("MNEMO_AGENT_OLLAMA", "")
    if port.isdigit() and 1024 <= int(port) <= 65535:
        return "127.0.0.1", int(port)
    try:
        for zeile in open(CODER_ENV, encoding="utf-8"):
            if zeile.startswith("CODER_ZIEL="):
                host, _, port = zeile.split("=", 1)[1].strip().rpartition(":")
                return host or "127.0.0.1", int(port)
    except (OSError, ValueError):
        pass
    return "127.0.0.1", 11434


OLLAMA = _ollama_ziel()
ALLOWED = b"POST /api/chat "


def _pipe(src: socket.socket, dst: socket.socket) -> None:
    try:
        while data := src.recv(65536):
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Gate(socketserver.BaseRequestHandler):
    def handle(self):
        first = b""
        while b"\n" not in first and len(first) < 4096:
            chunk = self.request.recv(4096)
            if not chunk:
                return
            first += chunk
        if not first.startswith(ALLOWED):
            self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        with socket.create_connection(OLLAMA) as up:
            up.sendall(first)
            t = threading.Thread(target=_pipe, args=(self.request, up), daemon=True)
            t.start()
            _pipe(up, self.request)
            t.join(timeout=5)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main() -> int:
    path, uid = sys.argv[1], int(sys.argv[2])
    if os.path.exists(path):
        os.unlink(path)
    srv = Server(path, Gate)
    os.chown(path, uid, -1)
    os.chmod(path, 0o600)  # only the agent user may connect
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
