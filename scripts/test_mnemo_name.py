"""Offline tests: the freely chosen name (ADR-0226). Run with python3 -B scripts/test_mnemo_name.py."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mnemo_name as m


class NameTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        p = patch.object(m, "DATEI", Path(ordner.name) / "name.json")
        p.start()
        self.addCleanup(p.stop)

    def test_ohne_wahl_bleibt_alles(self):
        self.assertEqual(m.ersetzen("Mnemosyneums Seite"), "Mnemosyneums Seite")
        self.assertFalse(m.angaben()["eigener"])

    def test_text(self):
        m.setzen("Hugin")
        for vorher, nachher in {"Willkommen bei Mnemosyneum.": "Willkommen bei Hugin.", "die Backups des Mnemosyneums": "die Backups des Hugins", "Mnemosyneum-Wissensbasis": "Hugin-Wissensbasis",
                                "/Mnemosyneum/scripts": "/Mnemosyneum/scripts", "https://mnemosyneum.fritz.box": "https://mnemosyneum.fritz.box",
                                "github.com/x/Mnemosyneum": "github.com/x/Mnemosyneum"}.items():
            self.assertEqual(m.ersetzen(vorher), nachher)
        m.setzen("Alles  Wissen von Max")
        self.assertEqual(m.ersetzen("Mnemosyneums"), "Alles Wissen von Max’")

    def test_ungueltig(self):
        for name in ("", " ", "<b>x</b>", "a" * 31, "../x", '"', "-x", None, "x\ny<"):
            with self.assertRaises(ValueError):
                m.setzen(name)
        m.DATEI.write_text(json.dumps({"name": "<script>"}))
        self.assertEqual(m.anzeige(), m.ORIGINAL)                 # a damaged file does no harm
        for name in ("X", "R2-D2", "Omas Hirn", "Ödön", "Tom & Jo"):
            self.assertEqual(m.setzen(name)["name"], name)


if __name__ == "__main__":
    unittest.main()
