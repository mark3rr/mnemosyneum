# =============================================================================
# web_render.py -- render a public web page on the host, for the Job API (ADR-0193)
# -----------------------------------------------------------------------------
# Runs the Node/Playwright helper scripts/web/seite_rendern.mjs in a short-lived,
# unprivileged subprocess and returns its JSON result. The Job API exposes this
# as POST /v1/web/rendern; the MCP tool web_seite_rendern (scripts/mcp/
# mnemo_mcp.py) calls that route, so rendering works from any MCP context
# (local stdio and the mcpo container alike) -- the browser lives only here on
# the host, like SearXNG for web_suchen.
#
# Safety: the actual SSRF defense is IN THE BROWSER (the helper intercepts every
# request and aborts non-public hosts, DNS-rebinding safe). Here we add process
# isolation: drop to the unprivileged user mnemo-ki when we run as root (the same
# user the workshop's browser checks use), a private HOME, and a hard timeout.
# Only one render at a time (a browser is heavy; the Job API is threaded).
#
# Dependencies: Node (>=18) and playwright-core under /opt/mnemosyneum-node, the
# system Chromium at /usr/bin/chromium -- all already present for the workshop
# look checks. If they are missing, a clean error is returned, nothing crashes.
# =============================================================================
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

# The helper and its runtime (overridable for tests/other hosts).
_HELPER = Path(__file__).resolve().parents[2] / "scripts" / "web" / "seite_rendern.mjs"
_NODE = os.environ.get("MNEMO_NODE", "node")
_UNPRIV_USER = os.environ.get("MNEMO_RENDER_USER", "mnemo-ki")
_TIMEOUT_S = 50                      # must exceed the helper's own 35 s cap

# One browser at a time: serialize renders so a burst cannot spawn many Chromium
# processes on the host.
_lock = threading.Lock()


def rendern(url: str, max_zeichen: int = 4000) -> dict:
    """Render `url` and return {title, text, url} or {error}. Never raises."""
    url = (url or "").strip()
    if not url:
        return {"error": "keine Adresse angegeben"}
    if not _HELPER.is_file():
        return {"error": "Render-Helfer fehlt (scripts/web/seite_rendern.mjs)"}
    try:
        maxz = max(200, min(8000, int(max_zeichen)))
    except (TypeError, ValueError):
        maxz = 4000

    cmd = [_NODE, str(_HELPER), url, str(maxz)]
    # Drop privileges to the unprivileged browser user when running as root.
    if os.geteuid() == 0 and shutil.which("runuser") and _UNPRIV_USER:
        cmd = ["runuser", "-u", _UNPRIV_USER, "--", *cmd]

    with _lock:
        with tempfile.TemporaryDirectory(prefix="mnemo-render-") as heim:
            try:
                os.chmod(heim, 0o777)            # the dropped-to user needs a writable HOME
            except OSError:
                pass
            env = dict(os.environ, HOME=heim)
            try:
                fertig = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                return {"error": "Zeitüberschreitung beim Rendern"}
            except OSError as exc:
                return {"error": f"Render-Helfer nicht startbar ({exc})"}

    # The helper prints one JSON line; take the last non-empty line.
    zeilen = [z for z in (fertig.stdout or "").splitlines() if z.strip()]
    if not zeilen:
        fehler = (fertig.stderr or "").strip().splitlines()
        return {"error": "Rendern lieferte keine Ausgabe" + (f": {fehler[-1]}" if fehler else "")}
    try:
        return json.loads(zeilen[-1])
    except ValueError:
        return {"error": "Render-Ausgabe nicht lesbar"}
