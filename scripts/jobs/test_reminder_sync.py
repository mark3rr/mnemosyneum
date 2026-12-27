"""ADR-0178. Run python3 -IB scripts/jobs/test_reminder_sync.py.

Exercise the real snapshot store in a temporary directory and the real rate
limiter and request handler offline. No devices or deployment files are read.
"""
import ast
from collections import defaultdict, deque
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import erinnerungen as reminders
import nachrichten
from test_studio_api import offline_api


def rows(count, done):
    return [{"titel": str(n), "erledigt": done} for n in range(count)]


class Snapshot(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for key, path in (("ORDNER", root), ("DATEI", root / "data.json")):
            change = patch.object(reminders, key, path)
            change.start()
            self.addCleanup(change.stop)

    def test_recent_open_items_after_history(self):
        data = rows(900, True) + rows(3, False)
        result = reminders.snapshot("A", data)
        self.assertEqual(result["anzahl"], 300)
        self.assertEqual(reminders.listen()["A"]["eintraege"], rows(3, False) + rows(297, True))
        self.assertEqual(reminders.DATEI.stat().st_mode & 0o777, 0o600)

    def test_limit_with_only_open_or_only_completed(self):
        for done in (True, False):
            self.assertEqual(reminders._snapshot_rows(rows(500, done)), rows(300, done))

    def test_empty_snapshot_and_duplicate_titles(self):
        data = rows(1, True) + rows(1, False) * 2
        reminders.snapshot("A", data)
        reminders.snapshot("B", [])
        self.assertEqual(reminders.listen()["A"]["eintraege"], data[1:] + data[:1])
        self.assertEqual(reminders.listen()["B"]["eintraege"], [])
        self.assertEqual(reminders._snapshot_rows([{"titel": "x"*400}])[0]["titel"], "x"*300)


class Traffic(unittest.TestCase):
    def setUp(self):
        api = offline_api(Mock())
        # Compile the actual limiter into the same isolated namespace as Handler.
        tree = ast.parse((HERE / "job_api.py").read_text())
        tree.body = [node for node in tree.body if getattr(node, "name", "") in ("_check_rate_limit", "_rate_bucket")]
        api.update(_rate_windows=defaultdict(deque), _rate_lock=threading.Lock(),
                   DEFAULT_RATE_LIMIT_PER_MINUTE=2, _BUCKET_MINDESTENS={}, erinnerungen=Mock(), nachrichten=Mock(), mitteilungen=Mock())
        api["erinnerungen"].offene_aenderungen.return_value = []
        api["erinnerungen"].snapshot.return_value = {"anzahl": 0}
        api["nachrichten"].sitzung_pruefen.return_value = False
        exec(compile(tree, "job_api.py", "exec"), api)
        self.api = api

    def request(self, method="GET", route="hinweis", key="test", session=""):
        h = self.api["Handler"].__new__(self.api["Handler"])
        h.connection = Mock()
        h.client_address = ("test", 0)
        body = json.dumps({"name": "A", "eintraege": []}).encode() if method == "POST" else b""
        path = route if route.startswith("/") else f"/erinnerungen/{route}"
        raw = (f"{method} /v1{path} HTTP/1.0\r\nX-Mnemo-Api-Key: {key}\r\n"
               f"X-Nachrichten-Sitzung: {session}\r\n"
               f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        h.rfile = io.BytesIO(raw.encode() + body)
        h.wfile = io.BytesIO()
        h.handle_one_request()
        return int(h.wfile.getvalue().split()[1])

    def test_app_switched_off_hears_nothing(self):          # ADR-0216
        self.api["mitteilungen"].weg_offen.return_value = False
        self.request()
        self.api["erinnerungen"].offene_aenderungen.assert_not_called()

    def test_polls_cannot_starve_uploads(self):
        self.assertEqual([self.request() for _ in range(3)], [200, 200, 429])
        self.assertEqual([self.request("POST", "listen") for _ in range(3)], [201, 201, 429])
        self.assertEqual(self.api["erinnerungen"].snapshot.call_count, 2)
        self.assertEqual(self.request("GET", "listen"), 401)

    def test_polls_cannot_block_the_owners_answer(self):
        """2026-12-26: a "Ja" got 429 because polling had spent the shared allowance.
        Without an open session the answer ends in 401 -- the point is: not in 429."""
        for path in ("/vorschlaege/hinweis", "/nachrichten/hinweis/iphone", "/terminal/hinweise"):
            self.assertEqual(self.api["_rate_bucket"]("GET", path), "notification")
        self.assertEqual([self.request() for _ in range(3)], [200, 200, 429])
        answer = "/vorschlaege/ergebnis/0123456789ab"
        self.assertEqual([self.request("POST", answer) for _ in range(3)], [401, 401, 429])

    def test_voice_recordings_have_their_own_allowance(self):
        for method, path in (("POST", "/stimme"), ("GET", "/stimmen"), ("POST", "/stimme/alex/probe")):
            self.assertEqual(self.api["_rate_bucket"](method, path), "voice")

    def test_reading_aloud_has_its_own_allowance(self):
        self.assertEqual(self.api["_rate_bucket"]("POST", "/tts"), "speech")

    def test_locking_is_never_refused(self):
        while self.api["_check_rate_limit"]("test", bucket="owner_action"):
            pass
        self.assertEqual(self.request("DELETE", "/nachrichten/sitzung"), 200)

    def test_locking_ends_the_session(self):
        """Real session store: after locking, the same token must not read proposals."""
        self.api.update(nachrichten=nachrichten, vorschlaege=Mock(offen=Mock(return_value=[])))
        token = nachrichten.sitzung_oeffnen("iphone")["token"]
        self.assertEqual(self.request("GET", "/vorschlaege/offen", session=token), 200)
        self.assertEqual(self.request("DELETE", "/nachrichten/sitzung", session=token), 200)
        self.assertEqual(self.request("GET", "/vorschlaege/offen", session=token), 401)

    def test_delete_opens_no_other_route(self):
        for path in ("/vorschlaege/offen", "/erinnerungen/listen", "/jobs"):
            self.assertEqual(self.request("DELETE", path), 405)

    def test_cheap_buckets_get_their_minimum(self):
        self.api["_BUCKET_MINDESTENS"]["notification"] = 5
        allowed = [self.api["_check_rate_limit"]("test", bucket="notification") for _ in range(6)]
        self.assertEqual(allowed, [True] * 5 + [False])
        self.assertEqual([self.api["_check_rate_limit"]("test") for _ in range(3)], [True, True, False])

    def test_log_keeps_no_spoken_sentence(self):
        tree = ast.parse((HERE / "job_api.py").read_text())
        tree.body = [node for node in tree.body if getattr(node, "name", "") == "_mask_path"]
        scope = {"re": re, "API_VERSION": "v1"}
        exec(compile(tree, "job_api.py", "exec"), scope)
        self.assertEqual(scope["_mask_path"]("/v1/stimme?name=alex&text=Guten%20Tag"), "/v1/stimme")
        self.assertEqual(scope["_mask_path"]("/v1/stimme/alex/aufnahme"), "/v1/stimme")
        self.assertEqual(scope["_mask_path"]("/v1/x?key=abc&n=1"), "/v1/x?key=***&n=1")

    def test_key_and_session_still_required(self):
        self.assertEqual(self.request("POST", "listen", ""), 401)
        self.assertEqual(self.request("POST", "listen", "limited"), 403)
        self.assertEqual(self.request("GET", "offen"), 401)
        self.api["erinnerungen"].snapshot.assert_not_called()


if __name__ == "__main__":
    unittest.main()
