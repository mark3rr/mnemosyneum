"""Offline checks for the Telegram bridge (ADR-0187).
Run: python3 -IB scripts/telegram/test_telegram_bridge.py.

No network and no Telegram account: `verarbeite` takes injected send/answer
callbacks, and the config gate is pointed at a temp file."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location("telegram_bridge", Path(__file__).with_name("telegram_bridge.py"))
tb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tb)


class TelegramBridgeTests(unittest.TestCase):
    def verarbeite(self, update, allowlist):
        sent, asked = [], []
        offset = tb.verarbeite(update, allowlist,
                               lambda chat, text: sent.append((chat, text)),
                               lambda frage: asked.append(frage) or f"ANTWORT:{frage}")
        return offset, sent, asked

    def test_allowlisted_question_is_answered(self):
        off, sent, asked = self.verarbeite(
            {"update_id": 5, "message": {"chat": {"id": 42}, "text": "Hallo"}}, {42})
        self.assertEqual(off, 6)
        self.assertEqual(asked, ["Hallo"])
        self.assertEqual(sent, [(42, "ANTWORT:Hallo")])

    def test_unknown_chat_is_refused_with_its_id_and_not_forwarded(self):
        off, sent, asked = self.verarbeite(
            {"update_id": 7, "message": {"chat": {"id": 99}, "text": "Hallo"}}, {42})
        self.assertEqual(off, 8)
        self.assertEqual(asked, [])                     # never reached the knowledge base
        self.assertEqual(len(sent), 1)
        self.assertIn("99", sent[0][1])
        self.assertNotIn("ANTWORT", sent[0][1])

    def test_start_command_greets_without_asking(self):
        _, sent, asked = self.verarbeite(
            {"update_id": 1, "message": {"chat": {"id": 42}, "text": "/start"}}, {42})
        self.assertEqual(asked, [])
        self.assertEqual(len(sent), 1)

    def test_non_text_update_does_nothing(self):
        off, sent, asked = self.verarbeite(
            {"update_id": 3, "message": {"chat": {"id": 42}, "photo": [{}]}}, {42})
        self.assertEqual((off, sent, asked), (4, [], []))

    def test_config_gate(self):
        with tempfile.TemporaryDirectory() as d:
            tb.KONFIG = Path(d) / "telegram.json"
            self.assertIsNone(tb.konfig())                        # missing
            tb.KONFIG.write_text(json.dumps({"enabled": False, "token": "x"}))
            self.assertIsNone(tb.konfig())                        # disabled
            tb.KONFIG.write_text(json.dumps({"enabled": True}))
            self.assertIsNone(tb.konfig())                        # no token
            tb.KONFIG.write_text(json.dumps({"enabled": True, "token": "t", "allowlist": ["42", 7]}))
            cfg = tb.konfig()
            self.assertEqual(cfg["token"], "t")
            self.assertEqual(cfg["allowlist"], {42, 7})           # ids normalised to ints


if __name__ == "__main__":
    unittest.main()
