"""Offline tests: one chosen voice speaks everywhere (ADR-0212).

Run with python3 -B scripts/rag/test_stimmenwahl.py. Nothing is spoken and Home
Assistant is replaced by a fake websocket.
"""
import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag import tts_server  # noqa: E402

FRANZ = "fr_FR-siwis-medium"


class ChatTest(unittest.TestCase):
    def _wahl(self, text, gewuenscht, gewaehlt="omnivoice-alex"):
        with patch.object(tts_server.voice, "gewaehlte_stimme", lambda: gewaehlt), \
             patch.object(tts_server.sprachpakete, "zustand", lambda: {"fr": FRANZ}), \
             patch.object(tts_server.sprachpakete, "sprache_erraten", lambda t: "fr" if "bonjour" in t else "de"):
            return tts_server.pick_voice(text, gewuenscht)

    def test_deutsch_immer_mit_der_gewaehlten_stimme(self):
        for alt in (None, "omnivoice-lena", "de_DE-thorsten-medium"):
            self.assertEqual(self._wahl("Guten Tag", alt), "omnivoice-alex")

    def test_andere_sprache_behaelt_ihre_stimme(self):
        self.assertEqual(self._wahl("bonjour", "omnivoice-lena"), FRANZ)
        self.assertEqual(self._wahl("Probe", FRANZ), FRANZ)

    def test_ohne_wahl_wie_bisher(self):
        self.assertEqual(self._wahl("Guten Tag", "omnivoice-lena", None), "omnivoice-lena")


class FakeHA:
    """Answers like Home Assistant's websocket and records the updates."""
    def __init__(self, pipelines):
        self.pipelines, self.updates, self.antworten = pipelines, [], [{"type": "auth_required"}]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def recv(self):
        await asyncio.sleep(0)
        return json.dumps(self.antworten.pop(0))

    async def send(self, roh):
        d = json.loads(roh)
        if d["type"] == "auth":
            return self.antworten.append({"type": "auth_ok"})
        if d["type"].endswith("/update"):
            self.updates.append(d)
        self.antworten += [{"id": 999, "type": "event"},
                           {"id": d["id"], "success": True, "result": {"pipelines": self.pipelines}}]


class HomeAssistantTest(unittest.TestCase):
    def test_nur_deutsche_pipelines_mit_stimme(self):
        def p(kennung, engine, sprache, stimme):
            return {"id": kennung, "name": kennung, "conversation_engine": "x", "tts_engine": engine, "tts_language": sprache, "tts_voice": stimme}
        ha = FakeHA([p("a", "tts.omnivoice", "de-DE", "lena"), p("b", "tts.piper", "de_DE", "de_DE-thorsten-medium"),
                     p("c", "tts.piper", "fr_FR", FRANZ), p("d", None, None, None), p("e", "tts.omnivoice", "de-DE", "alex")])
        with patch.object(tts_server.ha_tts, "_token", lambda: "t"), \
             patch.dict(sys.modules, {"websockets": types.SimpleNamespace(connect=lambda *a, **k: ha)}):
            self.assertEqual(tts_server.ha_tts.ha_stimme_setzen("alex"), 2)
        self.assertEqual([(u["pipeline_id"], u["tts_engine"], u["tts_voice"], u["conversation_engine"]) for u in ha.updates],
                         [("a", "tts.omnivoice", "alex", "x"), ("b", "tts.omnivoice", "alex", "x")])


if __name__ == "__main__":
    unittest.main()
