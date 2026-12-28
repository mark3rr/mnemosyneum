# =============================================================================
# test_datenschutz.py -- every privacy setting in one place (ADR-0221)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_datenschutz.py
# Temporary files only. Checks that a switch really takes effect where it counts.
# =============================================================================
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import datenschutz as d  # noqa: E402
import gedaechtnis as g  # noqa: E402
from rag import core  # noqa: E402


class DatenschutzTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.o = o = Path(ordner.name)
        (o / "c.json").write_text(json.dumps({"terminal": {"key": "GEHEIM", "enabled": True}, "home-assistant": {"key": "b", "note": "bleibt"},
                                              "telegram-bridge": {"key": "c", "include_private": True}, "alt": {"key": "e", "enabled": False}}))
        (o / "c.json").chmod(0o640)
        (o / "x.json").write_text(json.dumps({"base_url": "https://x", "api_key": "SEHRGEHEIM", "modell": "m", "aktiv": False}))
        for ziel, name, wert in ((d, "ASK_CLIENTS", o / "c.json"), (d, "EIGENE", o / "d.json"), (d, "EXTERN", o / "x.json"), (d, "TABU", o / "t.txt"), (d, "PRIVACY", o / "p.json"),
                                 (d.verlauf, "DATEI", o / "v.json"), (d.hoerkorrektur, "DATEI", o / "k.json"), (g, "ORDNER", o), (g, "DB", o / "g.db"), (g, "EINSTELLUNG", o / "e.json"),
                                 (g, "_vektor", mock.Mock(side_effect=OSError)), (core, "_DATENSCHUTZ_DATEI", o / "d.json"), (core, "_WEB_TABU_DATEI", o / "t.txt"), (core, "_web_tabu_cache", None)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_uebersicht_ohne_geheimnisse(self):
        u = d.uebersicht()
        self.assertNotIn("GEHEIM", json.dumps(u))
        z = {e["id"]: (e["privat"], e["moeglich"]) for e in u["zugaenge"]}
        # Telegram never counts as allowed, even if a file says so; a disabled key is not listed.
        self.assertEqual(z, {"terminal": (False, True), "home-assistant": (False, True), "telegram-bridge": (False, False)})

    def test_privates_freigeben_und_entziehen(self):
        d.setzen("privat", True, "terminal")
        c = json.loads((self.o / "c.json").read_text())
        self.assertEqual((c["terminal"], c["home-assistant"]["note"]), ({"key": "GEHEIM", "enabled": True, "include_private": True}, "bleibt"))
        self.assertEqual((self.o / "c.json").stat().st_mode & 0o777, 0o640)
        d.setzen("privat", False, "terminal")
        self.assertFalse(json.loads((self.o / "c.json").read_text())["terminal"]["include_private"])
        for kennung in ("telegram-bridge", "gibtsnicht"):
            with self.assertRaises(d.DatenschutzFehler):
                d.setzen("privat", True, kennung)
        d.setzen("privat", False, "telegram-bridge")                # taking away always works

    def test_websuche_wirkt_in_der_suche(self):
        self.assertTrue(core.websuche_erlaubt())
        d.setzen("websuche", False)
        with mock.patch.object(core, "_web_suche", side_effect=AssertionError("asked the web")), mock.patch.object(core, "_frage_ist_privat_llm", return_value=False):
            self.assertIsNone(core._web_fallback("Wer gewann 1954?"))

    def test_eigene_woerter_gelten_sofort(self):
        self.assertFalse(core._frage_web_tabu("Wo wohnt Tante Hilde?"))
        d.setzen("tabu", ["  Tante   Hilde ", "tante hilde", ""])
        self.assertEqual(d.uebersicht()["tabu"], ["tante hilde"])
        self.assertTrue(core._frage_web_tabu("Wo wohnt Tante Hilde?"))
        self.assertTrue(core._frage_web_tabu("Welche Diagnose passt?"))      # the built-in ones stay
        self.assertEqual((self.o / "t.txt").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(d.DatenschutzFehler):
            d.setzen("tabu", ["a"])

    def test_speicherdauer(self):
        for tage in (10, 60, 200):
            with mock.patch.object(g.time, "time", return_value=g.time.time() - tage * 86400):
                g.merken(f"vor {tage}", "x", warten=True)
        d.setzen("tage", 90)
        self.assertEqual((g.uebersicht()["anzahl"], g.uebersicht()["tage"], g.aktiv()), (2, 90, True))
        d.setzen("gedaechtnis", False)
        self.assertEqual((g.aktiv(), g.tage()), (False, 90))
        d.setzen("gedaechtnis_leeren", True)
        self.assertEqual(g.uebersicht()["anzahl"], 0)

    def test_unsinn_wird_abgelehnt(self):
        for feld, wert in (("tage", 1), ("websuche", "ja"), ("extern", None), ("gedaechtnis_leeren", False), ("tabu", "x"), ("gibtsnicht", True), ("verlauf", "viel")):
            with self.subTest(feld), self.assertRaises(ValueError):
                d.setzen(feld, wert)
        (self.o / "x.json").write_text("{}")
        with self.assertRaises(d.DatenschutzFehler):
            d.setzen("extern", True)                                     # nothing set up


if __name__ == "__main__":
    unittest.main()
