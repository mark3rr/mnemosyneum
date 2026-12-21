"""Offline checks for ha_tts (ADR-0192). Run: python3 -IB scripts/jobs/test_ha_tts.py

HTTP and the token are mocked, so Home Assistant is not contacted. Verifies the
two-step tts_get_url -> fetch flow, the engine/voice from the pipeline config, and
that any failure returns None so the Job API can fall back to Piper."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock


spec = importlib.util.spec_from_file_location("ha_tts", Path(__file__).with_name("ha_tts.py"))
ht = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ht)


class HaTtsTests(unittest.TestCase):
    def test_no_token_returns_none(self):
        with mock.patch.object(ht, "_token", return_value=None):
            self.assertIsNone(ht.synthesize("hallo"))

    def test_two_step_flow_returns_audio(self):
        calls = []

        def fake_http(method, url, token, body=None, timeout=30):
            calls.append((method, url, body))
            if url.endswith("/api/tts_get_url"):
                return json.dumps({"path": "/api/tts_proxy/abc.mp3"}).encode(), "application/json"
            return b"ID3AUDIO", "audio/mpeg"

        with mock.patch.object(ht, "_token", return_value="tok"), \
             mock.patch.object(ht, "_assist_stimme", return_value={"engine": "tts.omnivoice", "voice": "lena", "language": "de-DE"}), \
             mock.patch.object(ht, "_http", side_effect=fake_http):
            erg = ht.synthesize("Hallo", voice=None)
        self.assertEqual(erg, (b"ID3AUDIO", "audio/mpeg"))
        # First call posts the request with engine+voice; second fetches the path.
        self.assertTrue(calls[0][1].endswith("/api/tts_get_url"))
        self.assertEqual(calls[0][2]["engine_id"], "tts.omnivoice")
        self.assertEqual(calls[0][2]["options"]["voice"], "lena")
        self.assertIn("/api/tts_proxy/abc.mp3", calls[1][1])

    def test_caller_voice_overrides(self):
        def fake_http(method, url, token, body=None, timeout=30):
            if url.endswith("/api/tts_get_url"):
                self.assertEqual(body["options"]["voice"], "mara")
                return json.dumps({"path": "/p.mp3"}).encode(), "application/json"
            return b"A", "audio/mpeg"
        with mock.patch.object(ht, "_token", return_value="tok"), \
             mock.patch.object(ht, "_assist_stimme", return_value={"engine": "tts.omnivoice", "voice": "lena", "language": "de-DE"}), \
             mock.patch.object(ht, "_http", side_effect=fake_http):
            self.assertIsNotNone(ht.synthesize("x", voice="mara"))

    def test_no_path_returns_none(self):
        with mock.patch.object(ht, "_token", return_value="tok"), \
             mock.patch.object(ht, "_assist_stimme", return_value=ht.STANDARD), \
             mock.patch.object(ht, "_http", return_value=(b"{}", "application/json")):
            self.assertIsNone(ht.synthesize("x"))

    def test_http_error_returns_none(self):
        with mock.patch.object(ht, "_token", return_value="tok"), \
             mock.patch.object(ht, "_assist_stimme", return_value=ht.STANDARD), \
             mock.patch.object(ht, "_http", side_effect=OSError("down")):
            self.assertIsNone(ht.synthesize("x"))


if __name__ == "__main__":
    unittest.main()
