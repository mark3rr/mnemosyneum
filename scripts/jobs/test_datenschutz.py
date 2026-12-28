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
        for name, inhalt in (("device", {"devices": [{"id": "sat", "name": "Voice PE", "area_id": "k"}, {"id": "tel", "name": "Handy"}, {"id": "x", "name": "Lampe"}]}),
                             ("entity", {"entities": [{"entity_id": "assist_satellite.a", "device_id": "sat"}, {"entity_id": "sensor.b", "device_id": "tel", "platform": "mobile_app"},
                                                      {"entity_id": "light.c", "device_id": "x"}]}), ("area", {"areas": [{"id": "k", "name": "Küche"}]})):
            (o / f"core.{name}_registry").write_text(json.dumps({"data": inhalt}))
        (o / "alexa.json").write_text(json.dumps({"privat": False}))
        for ziel, name, wert in ((d, "HA_SPEICHER", o), (d, "ALEXA", o / "alexa.json"), (d, "ASK_CLIENTS", o / "c.json"), (d, "EIGENE", o / "d.json"), (d, "EXTERN", o / "x.json"), (d, "TABU", o / "t.txt"), (d, "PRIVACY", o / "p.json"), (d, "RELAIS", o / "r.json"),
                                 (d.verlauf, "DATEI", o / "v.json"), (d.hoerkorrektur, "DATEI", o / "k.json"), (g, "ORDNER", o), (g, "DB", o / "g.db"), (g, "EINSTELLUNG", o / "e.json"),
                                 (g, "_vektor", mock.Mock(side_effect=OSError)), (core, "_DATENSCHUTZ_DATEI", o / "d.json"), (core, "_WEB_TABU_DATEI", o / "t.txt"), (core, "_web_tabu_cache", None)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_uebersicht_ohne_geheimnisse(self):
        u = d.uebersicht()
        self.assertNotIn("GEHEIM", json.dumps(u))
        # A disabled key is not listed; the single devices stand before "other devices".
        self.assertEqual([(e["id"], e["privat"], e["art"]) for e in u["zugaenge"]],
                         [("terminal", False, ""), ("ha:tel", False, ""), ("ha:sat", False, "raum"), ("home-assistant", False, "raum"), ("alexa", False, "fremd"), ("telegram-bridge", True, "fremd")])
        self.assertEqual([e["titel"] for e in u["zugaenge"]][1:3], ["Handy (Home-Assistant-App)", "Sprachgerät Küche"])

    def test_privates_freigeben_und_entziehen(self):
        d.setzen("privat", True, "terminal")
        c = json.loads((self.o / "c.json").read_text())
        self.assertEqual((c["terminal"], c["home-assistant"]["note"]), ({"key": "GEHEIM", "enabled": True, "include_private": True}, "bleibt"))
        self.assertEqual((self.o / "c.json").stat().st_mode & 0o777, 0o640)
        d.setzen("privat", False, "terminal")
        self.assertFalse(json.loads((self.o / "c.json").read_text())["terminal"]["include_private"])
        for kennung in ("gibtsnicht", "ha:gibtsnicht", ""):
            with self.assertRaises(d.DatenschutzFehler):
                d.setzen("privat", True, kennung)

    def test_jedes_geraet_einzeln(self):
        d.setzen("privat", True, "ha:tel")
        z = {e["id"]: e["privat"] for e in d.uebersicht()["zugaenge"]}
        self.assertEqual((z["ha:tel"], z["ha:sat"], z["home-assistant"]), (True, False, False))
        d.setzen("privat", True, "home-assistant")                   # the others -- a device set by hand keeps its own
        d.setzen("privat", False, "ha:sat")
        z = {e["id"]: e["privat"] for e in d.uebersicht()["zugaenge"]}
        self.assertEqual((z["ha:tel"], z["ha:sat"], z["home-assistant"]), (True, False, True))
        with mock.patch.object(d.subprocess, "run") as lauf:
            d.setzen("privat", True, "alexa")
        self.assertTrue(json.loads((self.o / "alexa.json").read_text())["privat"])
        self.assertIn("mnemo-alexa-bruecke.service", lauf.call_args.args[0])
        d.setzen("telegram_befehle", False)
        self.assertTrue(json.loads((self.o / "c.json").read_text())["telegram-bridge"]["nur_fragen"])

    def test_sprachgeraet_mit_dem_zugang_des_terminals(self):
        d.setzen("privat", True, "terminal")
        self.assertNotIn("mnemo-voice", [e["id"] for e in d.uebersicht()["zugaenge"]])      # no relay, no such way
        (self.o / "r.json").write_text(json.dumps({"terminal_enc_key": "GEHEIM"}))
        z = {e["id"]: e for e in d.uebersicht()["zugaenge"]}
        self.assertEqual((z["terminal"]["privat"], z["mnemo-voice"]["privat"], z["mnemo-voice"]["art"]), (True, False, "raum"))
        d.setzen("privat", True, "mnemo-voice")
        d.setzen("privat", False, "terminal")
        z = {e["id"]: e["privat"] for e in d.uebersicht()["zugaenge"]}
        self.assertEqual((z["terminal"], z["mnemo-voice"]), (False, True))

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
