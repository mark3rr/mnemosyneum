"""Offline tests: "Sag: …" in Open WebUI is answered word for word and spoken (ADR-0231).

Run with python3 -B scripts/rag/test_openwebui_sagen.py. No model, no network, no Open WebUI.
"""
import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.modules.setdefault("rag_core", MagicMock())
try:
    import pydantic  # noqa: F401
except ImportError:                       # the host has no pydantic; the container does
    p = types.ModuleType("pydantic")
    p.Field = lambda default=None, **k: default
    p.BaseModel = object
    sys.modules["pydantic"] = p
import openwebui_filter as f  # noqa: E402

f._WEICHE = Path(__file__).resolve().parents[2] / "services/smarthome/homeassistant/config/custom_components/mnemosyneum_conversation/weiche.py"


class SagenTest(unittest.TestCase):
    def setUp(self):
        self.filter, self.ereignisse = f.Filter(), []

    def fragen(self, text, vorher=(), **body):
        async def emitter(e):
            self.ereignisse.append(e)
        b = {"stream": True, "features": {"web_search": True}, "tools": [1], "messages": [*vorher, {"role": "user", "content": text}], **body}
        return asyncio.run(self.filter.inlet(b, {"email": "a@b.c", "settings": self.einstellung}, emitter, "m1"))

    einstellung = {}

    def strom(self, *stuecke):
        """What the page shows when the model sends these pieces."""
        aus = ""
        for s in stuecke:
            aus += self.filter.stream({"choices": [{"delta": {"content": s}}]}, "m1")["choices"][0]["delta"]["content"]
        ende = self.filter.stream({"choices": [{"delta": {}, "finish_reason": "length"}]}, "m1")["choices"][0]
        return aus + ende["delta"].get("content", ""), ende["finish_reason"]

    def test_woertlich_und_gesprochen(self):
        for satz, text in (("Sag bitte: Dobro jutro, kako si?", "Dobro jutro, kako si?"), ("Sag Guten Morgen", "Guten Morgen"),
                           ("Sprich: Wie wird das Wetter?", "Wie wird das Wetter?")):
            with self.subTest(satz):
                self.ereignisse.clear()
                b = self.fragen(satz)
                self.assertEqual((b["max_tokens"], b["features"], "tools" in b), (1, {}, False))
                self.assertEqual(self.strom("Ich"), (text, "stop"))
                self.assertIn("speak-button-", self.ereignisse[0]["data"]["code"])
                self.assertEqual(self.filter._woertlich, {})

    def test_ohne_ein_wort_des_modells(self):
        self.fragen("Sag: Hallo")
        self.assertEqual(self.strom(), ("Hallo", "stop"))

    def test_spricht_nicht_doppelt(self):
        """The call view and the setting "read answers aloud" already speak; pressing the button again would stop it."""
        self.fragen("Sag: Hallo", features={"voice": True})
        self.einstellung = {"ui": {"responseAutoPlayback": True}}
        self.fragen("Sag: Hallo")
        self.assertEqual(self.ereignisse, [])

    def test_letzte_antwort(self):
        self.fragen("Lies das noch mal vor", vorher=[{"role": "user", "content": "?"}, {"role": "assistant", "content": "Es regnet.\n\n---\n**Quellen:**\n- x"}])
        self.assertEqual(self.strom("a", "b")[0], "Es regnet.")

    def test_anderes_bleibt_frage(self):
        for satz in ("Sag mir, wie das Wetter wird", "Was sagt man zum Geburtstag?", "Sprich lauter"):
            with self.subTest(satz):
                self.assertIsNone(self.filter._vorzulesen(satz, [], None))
        self.assertEqual(self.filter.stream({"choices": [{"delta": {"content": "x"}}]}, "fremd")["choices"][0]["delta"]["content"], "x")
        # Somebody else's account: lists and recipes are not read out.
        self.filter.valves.ask_api_key = "k"
        self.assertIsNone(self.filter._vorzulesen("Lies mir die Einkaufsliste vor", [], {"email": "gast@b.c"}))


if __name__ == "__main__":
    unittest.main()
