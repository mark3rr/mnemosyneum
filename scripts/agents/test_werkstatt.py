"""Offline tests: working on an existing workshop project (ADR-0230).

Run with python3 -B scripts/agents/test_werkstatt.py. Claude, the coder and the acceptance run are
replaced; files are written to a temporary folder only.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import werkstatt as w  # noqa: E402

PLAN = {"titel": "Rechner", "teile": [{"name": "rechnen", "muster": "^Rechnen:", "auftrag": "teil-1.md", "nach": []},
                                      {"name": "seite", "muster": "^Seite:", "auftrag": "teil-2.md", "nach": ["rechnen"]}]}
FAELLE = 'test("Rechnen: plus", x);\ntest("Seite: zeigt es", x);\n'


class WeiterarbeitenTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        b = Path(t.name)
        echt = w.subprocess.run
        # chown needs root and the user of the sandbox; everything else works on the temporary folder.
        ohne_chown = lambda cmd, **k: None if cmd[0] == "chown" else echt(cmd, **k)
        for name, wert in (("ABNAHME_WURZEL", b / "abnahme"), ("ZUSTAND_WURZEL", b / "zustand"), ("AGENT_BASIS", b / "ki"), ("CLAUDE_ORDNER", b / "claude")):
            self.patch(mock.patch.object(w, name, wert))
        self.patch(mock.patch.object(w.subprocess, "run", ohne_chown))
        self.gemeldet = []
        self.patch(mock.patch.object(w, "melden", lambda z, titel, text, dringend=False: self.gemeldet.append(titel)))
        self.patch(mock.patch.object(w, "abnahme_pruefen", lambda p, z: True))
        self.patch(mock.patch.object(w, "cpu_instanz", lambda an, z: False))
        self.rot = []                                       # what the acceptance finds red at the present code
        self.patch(mock.patch.object(w, "abnahme_lauf", lambda ordner, muster="": (0, "", ["Rechnen: plus"], list(self.rot))))
        self.gebaut = []
        self.patch(mock.patch.object(w, "teile_abarbeiten", self.bauen))
        self.quelle, self.code, self.zustand = b / "abnahme" / "rechner", b / "ki" / "ausgabe" / "rechner", b / "zustand" / "rechner"
        for d in (self.quelle, self.code, self.zustand):
            d.mkdir(parents=True)
        (self.quelle / "werkstatt.json").write_text(json.dumps(PLAN))
        (self.quelle / "abnahme.test.mjs").write_text(FAELLE)
        (self.code / "rechnen.js").write_text("alt")
        (self.zustand / "wunsch.md").write_text("Ein Rechner\n")
        self.z = {"projekt": "rechner", "phase": "fertig", "budget": dict(w.BUDGET), "claude_planer_aufrufe": 1, "claude_review_aufrufe": 3,
                  "teile": {"rechnen": {"stand": "grün", "laeufe": 2}, "seite": {"stand": "grün", "laeufe": 1}}, "ergebnis": {"gruen": 2, "rot": 0}}

    def patch(self, p):
        p.start()
        self.addCleanup(p.stop)

    def bauen(self, projekt, z):
        """Stands in for the coder: every open part turns green and changes the code."""
        self.gebaut = [n for n, t in z["teile"].items() if t["stand"] == "offen"]
        (self.code / "rechnen.js").write_text("neu")
        self.rot = []
        for t in z["teile"].values():
            t["stand"] = "grün"
        return w.abschliessen(projekt, z)

    def aendern(self, planer, text="Bitte auch minus rechnen"):
        (self.zustand / "aenderung.md").write_text(text)
        with mock.patch.object(w, "claude", planer):
            return w.aendern("rechner", self.z)

    def planer(self, ordner, auftrag, z, rolle):
        self.assertTrue((ordner / "projekt" / "rechnen.js").exists())
        self.assertIn("minus", (ordner / "AENDERUNG.md").read_text())
        (ordner / "abnahme" / "abnahme.test.mjs").write_text(FAELLE + 'test("Rechnen: minus", x);\n')
        self.rot = [("Rechnen: minus", "fehlt")]
        return True

    def test_nur_der_betroffene_teil_wird_gebaut(self):
        (self.zustand / "hinweis-seite.md").write_text("alter Hinweis")
        self.assertEqual(self.aendern(self.planer), 0)
        self.assertEqual((self.gebaut, self.z["phase"], self.z["claude_frueher"]), (["rechnen"], "fertig", 4))
        self.assertFalse((self.zustand / "hinweis-seite.md").exists())      # it belonged to the last round
        self.assertFalse((self.zustand / "abnahme-vorher").exists())
        self.assertIn("minus", (self.zustand / "wunsch.md").read_text())
        self.assertEqual([(v["nr"], v["text"]) for v in self.z["versionen"]], [(1, "Erste Fassung"), (2, "Bitte auch minus rechnen")])

    def test_zurueck_und_wieder_vor(self):
        self.aendern(self.planer)
        self.assertEqual(w.version_nehmen("rechner", self.z, 1), 0)
        self.assertEqual(((self.code / "rechnen.js").read_text(), (self.quelle / "abnahme.test.mjs").read_text(), self.z["version"]), ("alt", FAELLE, 1))
        self.assertEqual(w.version_nehmen("rechner", self.z, 2), 0)
        self.assertEqual(((self.code / "rechnen.js").read_text(), len(self.z["versionen"])), ("neu", 2))
        self.assertEqual(w.version_nehmen("rechner", self.z, 9), 2)
        self.assertEqual((self.code / "rechnen.js").read_text(), "neu")

    def unveraendert(self):
        self.assertEqual((self.quelle / "abnahme.test.mjs").read_text(), FAELLE)
        self.assertEqual(((self.code / "rechnen.js").read_text(), self.gebaut, self.z["ergebnis"], self.z["entwurf"]), ("alt", [], {"gruen": 2, "rot": 0}, "Bitte auch minus rechnen"))
        self.assertFalse((self.zustand / "abnahme-vorher").exists())

    def test_unmoegliches_aendert_nichts(self):
        def planer(ordner, auftrag, z, rolle):
            (ordner / "abnahme" / "abnahme.test.mjs").write_text("kaputt")
            (ordner / "NICHT-MOEGLICH.md").write_text("# Geht nicht\n\nDas braucht das Internet.")
            return True
        self.assertEqual(self.aendern(planer), 4)
        self.assertEqual((self.z["phase"], self.z["grund"]), ("so nicht möglich", "Das braucht das Internet."))
        self.unveraendert()

    def test_ungepruefte_aenderung_wird_nachgebessert(self):
        """No case is red at the present code: nothing would be built, so the planner hears about it."""
        gehoert = []

        def planer(ordner, auftrag, z, rolle):
            gehoert.append("Am jetzigen Code ist kein Fall rot" in auftrag)
            return len(gehoert) < 3                        # the budget ends the loop
        self.assertEqual(self.aendern(planer), 4)
        self.assertEqual((gehoert, self.z["phase"]), ([False, True, True], "Änderung nicht geplant"))
        self.unveraendert()

    def test_anhalten_beim_planen(self):
        (self.zustand / "aenderung.md").write_text("Bitte auch minus rechnen")

        def planer(ordner, auftrag, z, rolle):
            (self.quelle / "abnahme.test.mjs").write_text("halb fertig")
            w.speichern("rechner", z)
            raise KeyboardInterrupt                        # the process ends here
        with mock.patch.object(w, "claude", planer), self.assertRaises(KeyboardInterrupt):
            w.aendern("rechner", self.z)
        w.anhalten("rechner")
        self.z = w.laden("rechner")
        self.assertEqual(self.z["phase"], "Änderung angehalten")
        self.unveraendert()

    def test_nie_geplant_heisst_neu_planen(self):
        self.z = {"projekt": "rechner", "phase": "so nicht möglich", "grund": "zu ungenau"}
        geplant = []
        with mock.patch.object(w, "planen", lambda p, z: geplant.append((self.zustand / "wunsch.md").read_text()) or False):
            self.assertEqual(self.aendern(None, "Er soll minus können"), 4)
        self.assertEqual((geplant, self.z["phase"]), (["Ein Rechner\n\nEr soll minus können\n"], "Planung gescheitert"))


if __name__ == "__main__":
    unittest.main()
