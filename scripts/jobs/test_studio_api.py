"""Offline route checks. Run python3 -IB scripts/jobs/test_studio_api.py."""
from __future__ import annotations

import ast
from http.server import BaseHTTPRequestHandler
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import unittest
from unittest.mock import Mock
import urllib.parse
import uuid


KEY = "a" * 32
RENDER = f"/{KEY}/render"
OUTPUT = f"/{KEY}/{'b' * 16}/"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anmeldung  # noqa: E402


def offline_api(manager):
    # Importing job_api would read deployment and client files. Load only the
    # real handler and access checks, then supply in-memory clients and logging.
    path = Path(__file__).with_name("job_api.py")
    tree = ast.parse(path.read_text())
    names = {"Handler", "_mask_path", "_scope_allows", "_is_admin"}
    tree.body = [node for node in tree.body if getattr(node, "name", "") in names]
    api = dict(BaseHTTPRequestHandler=BaseHTTPRequestHandler, API_VERSION="v1",
               json=json, os=os, re=re, shutil=shutil, time=time, uuid=uuid, urllib=urllib,
               sprache=Mock(), t=lambda de, en: en, studio_manager=manager,
               _KEY_TO_CLIENT_ID={"test": "owner", "limited": "reader", "stale": "gone", "old": "disabled"},
               _CLIENTS={"owner": {}, "reader": {"scopes": ["studio"]}, "disabled": {"enabled": False}},
               _reload_clients_if_changed=Mock(), _check_rate_limit=Mock(return_value=True), _rate_bucket=Mock(return_value="general"),
               _log_request=Mock(), anmeldung=anmeldung)      # real: the word for a signed-in browser must not pass as a key
    exec(compile(tree, str(path), "exec"), api)
    return api


class StudioRoutes(unittest.TestCase):
    def setUp(self):
        self.manager = Mock(UPLOAD_MAX=6 * 1024**3, OUTPUTS={"short.mp4": "video/mp4"})
        self.api = offline_api(self.manager)

    def request(self, status, suffix="", *, key="test", body=None, length=None, extra=""):
        # Exercise the HTTP parser and dispatcher without binding a socket.
        handler = self.api["Handler"].__new__(self.api["Handler"])
        handler.connection = Mock()
        handler.client_address = ("test", 0)
        method = "POST" if body is not None else "GET"
        headers = f"X-Mnemo-Api-Key: {key}\r\n" if key else ""
        if body is not None:
            size = len(body) if length is None else length
            headers += f"Content-Type: application/json\r\nContent-Length: {size}\r\n"
        raw = f"{method} /v1/studio{suffix} HTTP/1.0\r\n{headers}{extra}\r\n"
        handler.rfile = io.BytesIO(raw.encode() + (body or b""))
        handler.wfile = io.BytesIO()
        handler.handle_one_request()
        head, data = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
        self.assertEqual(int(head.split()[1]), status)
        self.assertIn(b"Cache-Control: no-store", head)
        return head, data

    def test_owner_only_and_canonical_path(self):
        self.request(401, key="")
        self.request(403, key="limited")
        self.request(403, key="stale")
        self.request(403, key="old")
        self.request(400, "?title=private")
        self.request(400, RENDER + "?", body=b'{"title":""}')
        self.request(404, OUTPUT + "../secret")
        self.request(404, OUTPUT + "source.mp4")
        self.assertFalse(self.manager.mock_calls)
        for call in self.api["_log_request"].call_args_list:
            self.assertEqual(call.kwargs["path"], "/v1/studio")

    def test_only_status_bypasses_rate_limit(self):
        self.api["_check_rate_limit"].return_value = False
        self.manager.listing.return_value = {"items": []}
        self.assertEqual(json.loads(self.request(200)[1]), {"items": []})
        self.request(429, RENDER, body=b'{"title":""}')
        self.request(429, OUTPUT + "short.mp4")
        self.manager.start.assert_not_called()
        self.manager.download.assert_not_called()

    def test_exact_json_and_bounded_body(self):
        for body in (b"", b"{}", b'{"title":0}', b'{"title":"x","path":""}', b'{"title":"","title":"x"}',
                     b'[["title","x"]]', b'{"title":"\xff"}', b" " * 1025):
            self.request(400, RENDER, body=body)
        for length in ("-1", "x", "1024"):
            self.request(400, RENDER, body=b'{"title":""}', length=length)
        for header in ("Content-Length: 12", "Transfer-Encoding: chunked"):
            self.request(400, RENDER, body=b'{"title":""}', extra=header + "\r\n")
        self.manager.start.assert_not_called()

    def test_render(self):
        self.manager.start.return_value = True
        self.request(202, RENDER, body=b'{"title":"Example"}'.ljust(1024))
        self.manager.start.assert_called_once_with(KEY, "Example")
        self.manager.start.return_value = False
        self.request(409, RENDER, body=b'{"title":""}')
        self.manager.start.side_effect = ValueError("private")
        self.assertNotIn(b"private", self.request(400, RENDER, body=b'{"title":"x"}')[1])

    def test_backend_errors_stay_private(self):
        self.manager.listing.side_effect = PermissionError("private")
        self.assertNotIn(b"private", self.request(503)[1])

    def test_download(self):
        self.manager.download.return_value = io.BytesIO(b"draft")
        head, data = self.request(200, OUTPUT + "short.mp4")
        self.assertTrue(self.manager.download.return_value.closed)
        self.assertEqual(data, b"draft")
        self.assertIn(b"Content-Type: video/mp4", head)
        self.assertIn(b"Content-Length: 5", head)
        self.manager.download.assert_called_once_with(KEY, "b" * 16, "short.mp4")
        self.manager.download.side_effect = FileNotFoundError("private")
        self.assertNotIn(b"private", self.request(404, OUTPUT + "short.mp4")[1])

    def test_upload_gate(self):
        headers = "X-Studio-Dateiname: private.mp4\r\n"
        for key, code in (("", 401), ("old", 403), ("limited", 403)):
            self.request(code, "/eingang", key=key, body=b"video", extra=headers)
        for extra in ("", headers * 2, headers + "Content-Length: 5\r\n",
                      headers + "Content-Encoding: gzip\r\n", "X-Studio-Dateiname: %FF.mp4\r\n"):
            self.request(400, "/eingang", body=b"video", extra=extra)
        self.request(413, "/eingang", body=b"x", length=6 * 1024**3+1, extra=headers)
        self.api["_check_rate_limit"].return_value = False
        self.request(429, "/eingang", body=b"video", extra=headers)
        self.manager.receive.assert_not_called()
        self.assertNotIn("private", str(self.api["_log_request"].mock_calls))

    def test_upload(self):
        self.manager.receive.return_value = {"name": "clip.mp4"}
        head, data = self.request(201, "/eingang", body=b"VIDEO", extra="X-Studio-Dateiname: Clip%202.mp4\r\n")
        self.assertEqual(json.loads(data), {"name": "clip.mp4"})
        call = self.manager.receive.call_args
        self.assertEqual(call.args[0], "Clip 2.mp4")      # the header is percent-decoded
        self.assertEqual(call.args[2], 5)                 # the declared length
        # A chunked body or a non-numeric length is refused before the manager runs.
        self.manager.receive.reset_mock()
        self.request(400, "/eingang", body=b"X", extra="Transfer-Encoding: chunked\r\n")
        self.request(400, "/eingang", body=b"X", length="x")
        self.manager.receive.assert_not_called()
        # Each rejection reason maps to its own status code.
        for reason, status in (("name", 400), ("size", 400), ("busy", 409), ("format", 415),
                               ("offline", 503), ("space", 507)):
            self.manager.receive.side_effect = ValueError(reason)
            self.request(status, "/eingang", body=b"X", extra="X-Studio-Dateiname: a.mp4\r\n")
        # A backend error never leaks its (possibly private) message.
        self.manager.receive.side_effect = OSError("/private/path")
        self.assertNotIn(b"/private/path", self.request(503, "/eingang", body=b"X",
                                                        extra="X-Studio-Dateiname: a.mp4\r\n")[1])

    def test_orphans_list_preview_and_forget(self):
        self.manager.orphans.return_value = {"ready": True, "items": [{"id": KEY}]}
        self.assertEqual(json.loads(self.request(200, "/verwaist")[1]),
                         {"ready": True, "items": [{"id": KEY}]})
        # Preview streams a draft file like a download, only for orphans.
        self.manager.orphan_preview.return_value = io.BytesIO(b"peek")
        head, data = self.request(200, "/verwaist" + OUTPUT + "short.mp4")
        self.assertEqual(data, b"peek")
        self.assertIn(b"Content-Type: video/mp4", head)
        self.manager.orphan_preview.assert_called_once_with(KEY, "b" * 16, "short.mp4")
        self.manager.download.assert_not_called()
        # Deleting one orphan is an explicit POST; the reason never leaks.
        self.manager.forget.return_value = {"removed": 1}
        self.assertEqual(json.loads(self.request(200, f"/verwaist/{KEY}/entfernen", body=b"")[1]), {"removed": 1})
        self.manager.forget.assert_called_once_with(KEY)
        for reason, status in (("present", 409), ("busy", 409), ("offline", 503), ("key", 400)):
            self.manager.forget.side_effect = ValueError(reason)
            self.assertNotIn(reason.encode(), self.request(status, f"/verwaist/{KEY}/entfernen", body=b"")[1])


if __name__ == "__main__":
    unittest.main()
