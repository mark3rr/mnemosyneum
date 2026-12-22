"""Exercise the actual HTTP parser without access to any deployment files."""
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_studio_api import offline_api


class SliceError(Exception):
    code = 422


class SlicerRoutes(unittest.TestCase):
    def setUp(self):
        self.manager = Mock(SliceError=SliceError)
        self.api = offline_api(None)
        self.api["slicer_manager"] = self.manager
        self.api["_CLIENTS"]["reader"]["scopes"] = ["slicer"]

    def request(self, status, suffix="", *, key="test", body=None, length=None, extra="", settings="{}", mime="application/octet-stream"):
        # Exercise the HTTP parser and dispatcher without binding a socket.
        handler = self.api["Handler"].__new__(self.api["Handler"])
        handler.connection = Mock()
        handler.client_address = ("test", 0)
        method = "POST" if body is not None else "GET"
        headers = f"X-Mnemo-Api-Key: {key}\r\n" if key else ""
        if body is not None:
            size = len(body) if length is None else length
            if settings is not None:
                headers += f"X-Mnemo-Slice: {settings}\r\n"
            headers += f"Content-Type: {mime}\r\nContent-Length: {size}\r\n"
        raw = f"{method} /v1/slicer{suffix} HTTP/1.0\r\n{headers}{extra}\r\n"
        handler.rfile = io.BytesIO(raw.encode() + (body or b""))
        handler.wfile = io.BytesIO()
        handler.handle_one_request()
        head, data = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
        self.assertEqual(int(head.split()[1]), status)
        self.assertIn(b"Cache-Control: no-store", head)
        return head, data

    def test_requires_active_admin(self):
        for key, code in (("", 401), ("old", 403), ("limited", 403), ("stale", 403)):
            self.request(code, key=key)
            self.request(code, key=key, body=b"stl")
        self.request(400, "?name=private", body=b"stl")
        self.request(400, "/")
        self.api["_check_rate_limit"].return_value = False
        self.request(429, body=b"stl")
        self.assertFalse(self.manager.mock_calls)
        for call in self.api["_log_request"].call_args_list:
            self.assertEqual(call.kwargs["path"], "/v1/slicer")

    def test_framing(self):
        for size in (0, -1, 999, "abc"):
            self.request(400, body=b"x", length=size)
        self.request(413, body=b"x", length=16 * 1024**2 + 1)
        self.request(415, body=b"x", mime="text/plain")
        for extra in ("Content-Length: 1", "Transfer-Encoding: chunked", "Content-Encoding: gzip",
                      "X-Mnemo-Slice: {}"):
            self.request(400, body=b"x", extra=extra + "\r\n")
        for settings in (None, "[]", "bad", '{"a":1,"a":2}', '{"scale":NaN}', '{"scale":1e999}', "a"*1025):
            self.request(400, body=b"x", settings=settings)
        self.assertFalse(self.manager.mock_calls)

    def test_catalog_and_download(self):
        self.manager.catalog.return_value = {"available": True}
        self.assertEqual(json.loads(self.request(200)[1]), {"available": True})
        self.manager.slice_model.return_value = b"G1 X1 Y2\n"
        head, data = self.request(200, body=b"stl", settings='{"infill":15}')
        self.manager.slice_model.assert_called_once_with(b"stl", {"infill": 15})
        self.assertIn(b"Content-Disposition: attachment", head)
        self.assertIn(b"nosniff", head)
        self.assertEqual(data, b"G1 X1 Y2\n")
        self.manager.slice_model.side_effect = SliceError("Invalid STL")
        self.request(422, body=b"stl")
        self.manager.slice_model.side_effect = OSError("private")
        self.assertNotIn(b"private", self.request(500, body=b"stl")[1])


if __name__ == "__main__":
    unittest.main()
