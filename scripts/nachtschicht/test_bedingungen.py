"""Offline tests for night shift pauses (ADR-0107), standard library only.

Run with python3 -B scripts/nachtschicht/test_bedingungen.py.
The tests replace Ollama, systemd, Open WebUI and load readings.
"""
import io
import json
import unittest
from unittest.mock import patch

import bedingungen as idle


class IdleTests(unittest.TestCase):
    def setUp(self):
        # Isolate all external observations, including the no-pause case.
        self.models = []
        self.stub(idle.urllib.request, "urlopen").side_effect = self.response
        self.units = self.stub(idle, "_aktive_units", [])
        self.chat = self.stub(idle, "webui_aktiv_vor_minuten", 90)
        self.ask = self.stub(idle, "ask_aktiv_vor_minuten", 90)
        self.load = self.stub(idle, "last_pro_kern", 0.1)

    def stub(self, obj, name, value=None):
        mocked = patch.object(obj, name, return_value=value)
        self.addCleanup(mocked.stop)
        return mocked.start()

    def response(self, *args, **kwargs):
        return io.BytesIO(json.dumps({"models": self.models}).encode())

    def test_recent_voice_question_pauses(self):
        self.ask.return_value = 2
        self.assertIn("Anfrage aktiv", idle.blockiert({}, {}, beim_start=False))

    def test_idle_cpu_search_does_not_interrupt_work(self):
        for field in ("name", "model"):
            for name in ("bge-m3", "bge-m3:latest"):
                with self.subTest(field=field, name=name):
                    self.models = [{field: name, "size_vram": 0}]
                    self.assertIsNone(idle.blockiert({}, {}, beim_start=True))
                    self.assertIsNone(idle.blockiert({}, {}, beim_start=False))

    def test_unconfirmed_cpu_use_still_pauses(self):
        for details in ({}, {"size_vram": 1}, {"size_vram": None},
                        {"size_vram": False}, {"size_vram": "0"}):
            with self.subTest(details=details):
                self.models = [{"name": "bge-m3", **details}]
                self.assertEqual(idle.fremde_modelle({}), ["bge-m3"])

    def test_other_models_still_pause(self):
        for name in ("bge-m3:custom", "chat:latest"):
            with self.subTest(name=name):
                self.models = [{"name": "bge-m3", "size_vram": 0},
                               {"name": name, "size_vram": 0}]
                self.assertEqual(idle.fremde_modelle({}), [name])

    def test_own_model_expiry_rule(self):
        self.models = [{"name": "chat", "expires_at": "2026-01-01T00:01:00Z"}]
        own = {"chat": idle._zeit("2026-01-01T00:00:00Z")}
        self.assertEqual(idle.fremde_modelle(own), [])
        self.models[0]["expires_at"] = "2026-01-01T00:05:00Z"
        self.assertEqual(idle.fremde_modelle(own), ["chat"])

    def test_permanent_model_is_left_alone(self):               # OLLAMA_KEEP_ALIVE=-1
        self.models = [{"name": "chat", "expires_at": "2319-04-09T08:32:24.123456789Z"}]
        self.assertEqual(idle.fremde_modelle({}), [])
        self.assertTrue(idle.dauerhaft_geladen("chat"))
        self.assertFalse(idle.dauerhaft_geladen("other"))
        self.models = [{"name": "chat", "expires_at": "2026-01-01T00:01:00Z"}]
        self.assertFalse(idle.dauerhaft_geladen("chat"))

    def test_active_chat_and_jobs_still_pause(self):
        self.models = [{"name": "bge-m3:latest", "size_vram": 0}]
        self.chat.return_value = 1
        self.assertIsNotNone(idle.blockiert({}, {}, beim_start=False))
        self.chat.return_value = 90
        self.units.return_value = ["mnemo-job-test.service"]
        self.assertIsNotNone(idle.blockiert({}, {}, beim_start=False))
        self.units.side_effect = [[], ["mnemo-wissen-test.service"]]
        self.assertIsNotNone(idle.blockiert({}, {}, beim_start=True))

    def test_load_only_prevents_starting(self):
        self.models = [{"name": "bge-m3:latest", "size_vram": 0}]
        self.load.return_value = 0.9
        self.assertIsNotNone(idle.blockiert({}, {}, beim_start=True))
        self.assertIsNone(idle.blockiert({}, {}, beim_start=False))


if __name__ == "__main__":
    unittest.main()
