"""Offline checks for the Fokus-Briefing (ADR-0194).
Run: python3 -IB scripts/jobs/test_briefing.py

The reminder sources and the push channel are mocked, so nothing is read or sent.
Verifies the bundled message is short and scannable, an empty day is handled, a
broken source does not sink the briefing, and delivery is inert without config."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock


_HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(_HIER))        # so briefing's `import erinnerungen` resolves
spec = importlib.util.spec_from_file_location("briefing", _HIER / "briefing.py")
br = importlib.util.module_from_spec(spec)
spec.loader.exec_module(br)


class BriefingTests(unittest.TestCase):
    def test_nested_snapshot_excludes_history(self):
        # Match the actual server shape, not just the legacy list fixture.
        data = {"A": {"stand": 1, "eintraege": [{"erledigt": True}, {"erledigt": False}]},
                "B": {"stand": 1, "eintraege": [{"erledigt": False}]}}
        with mock.patch.object(br.erinnerungen, "offene_aenderungen", return_value=[]), \
                mock.patch.object(br.erinnerungen, "listen", return_value=data):
            self.assertEqual(br.zusammenstellen()["posten"]["aufgaben"], 2)

    def test_bundles_open_items_scannable(self):
        with mock.patch.object(br.erinnerungen, "offene_aenderungen",
                               return_value=[{"titel": "Zahnarzt anrufen", "liste": "KI-Aufgaben"},
                                             {"titel": "Rechnung zahlen", "liste": "KI-Aufgaben"}]), \
             mock.patch.object(br.erinnerungen, "listen",
                               return_value={"KI-Aufgaben": [{"titel": "A"}, {"titel": "B", "erledigt": True}]}):
            erg = br.zusammenstellen()
        self.assertEqual(erg["posten"], {"vorschlaege": 2, "aufgaben": 1})
        self.assertIn("2 offene Vorschläge", erg["text"])
        self.assertIn("Zahnarzt anrufen", erg["text"])
        self.assertIn("1 offene Aufgabe", erg["text"])
        self.assertLessEqual(len(erg["text"].splitlines()), 6)   # no wall of text

    def test_empty_day_is_friendly(self):
        with mock.patch.object(br.erinnerungen, "offene_aenderungen", return_value=[]), \
             mock.patch.object(br.erinnerungen, "listen", return_value={}):
            erg = br.zusammenstellen()
        self.assertEqual(erg["posten"], {"vorschlaege": 0, "aufgaben": 0})
        self.assertIn("Nichts Offenes", erg["text"])

    def test_broken_source_does_not_crash(self):
        with mock.patch.object(br.erinnerungen, "offene_aenderungen", side_effect=RuntimeError("boom")), \
             mock.patch.object(br.erinnerungen, "listen", return_value={}):
            erg = br.zusammenstellen()         # must not raise
        self.assertEqual(erg["posten"]["vorschlaege"], 0)

    def test_senden_inert_without_config(self):
        with mock.patch.object(br, "konfig", return_value=None), \
             mock.patch.object(br.push_notify, "send_all") as push:
            erg = br.senden()
        self.assertFalse(erg["gesendet"])
        push.assert_not_called()

    def test_senden_uses_push_channel(self):
        with mock.patch.object(br, "konfig", return_value={"enabled": True, "kanaele": ["push"]}), \
             mock.patch.object(br.erinnerungen, "offene_aenderungen", return_value=[]), \
             mock.patch.object(br.erinnerungen, "listen", return_value={}), \
             mock.patch.object(br.push_notify, "send_all", return_value={"sent": 1}) as push:
            erg = br.senden()
        self.assertTrue(erg["gesendet"])
        push.assert_called_once()
        self.assertEqual(push.call_args.args[0], "Fokus-Briefing")   # title first


if __name__ == "__main__":
    unittest.main()
