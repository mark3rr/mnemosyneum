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

Usage: lokal_proxy.py SOCKET_PATH OWNER_UID
"""
import os
import socket
import socketserver
import sys
import threading

OLLAMA = ("127.0.0.1", 11434)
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
