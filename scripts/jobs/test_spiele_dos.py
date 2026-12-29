"""Tests of the DOS classics (ADR-0227, addendum). Run: python3 -B scripts/jobs/test_spiele_dos.py

No network, no model: pages, packages and answers are stand-ins.
"""
import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spiele_dos as d  # noqa: E402

LISTE = """<tr class="Shareware"><td><a href="/game/Otto's_Trip.html">Otto&#39;s Trip</a> <a href="/online/1otto.html"><img></a></td><td><a href="company/x.html">Firma X</a></td>
<td><a href="/genre/platform.html">Platform</a></td><td><a href="/year/1992.html">1992</a></td></tr>
<tr class="Freeware"><td><a href="/game/Kugel.html">Kugel</a></td></tr><tr class="Werbung"><td><a href="/game/A.html">A</a><a href="/online/a.html"></a></td></tr>"""
SPIELSEITE = 'fs.extract("zip/1otto.zip").then(function () { main(["-conf", "dosbox.conf", "-c", "otto1.exe -v"]).then(x)'


def paket(**dateien):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, t in dateien.items():
            z.writestr(n.replace("_", "."), t)
    return b.getvalue()


class DosTest(unittest.TestCase):
    def test_liste(self):
        self.assertEqual(d.lesen(LISTE), [{"slug": "1otto", "titel": "Otto's Trip", "seite": "Otto's_Trip", "von": "Firma X", "art": "Platform", "jahr": 1992, "lizenz": "Shareware"}])

    def test_startbefehl(self):
        self.assertEqual(d.befehle(SPIELSEITE), ("1otto.zip", ["otto1.exe -v"]))
        for schlecht in ("", SPIELSEITE.replace("1otto.zip", "../../x.zip"), SPIELSEITE.replace("otto1.exe -v", "a\\nformat c:")):
            with self.subTest(schlecht[:40]), self.assertRaises(d.DosFehler):
                d.befehle(schlecht)

    def test_packen(self):
        with zipfile.ZipFile(io.BytesIO(d.packen(paket(OTTO1_EXE="x", MNEMO_BAT="alt"), ["otto1.exe"], 1992))) as z:
            self.assertEqual(sorted(z.namelist()), ["DOS.YML", "MNEMO.BAT", "OTTO1.EXE"])
            self.assertIn(b"otto1.exe", z.read("MNEMO.BAT"))
            self.assertEqual(z.read("DOS.YML"), b"run_path: C:\\MNEMO.BAT\ncpu_cycles: 1500\n")
        self.assertNotIn(b"cycles", zipfile.ZipFile(io.BytesIO(d.packen(paket(A_EXE="x"), ["a"], 1996))).read("DOS.YML"))

    def test_naehe(self):
        titel = ["Cosmo's Cosmic Adventure", "Hugo's Horrific Adventure", "Lemmings", "Oh No! More Lemmings"]
        for wunsch, erster in (("cosmos cosmic adventure", 0), ("cosmo cosmik adventure", 0), ("lemmings", 2), ("Lemings", 2)):
            with self.subTest(wunsch):
                self.assertEqual(max(range(4), key=lambda i: d.naehe(wunsch, titel[i])), erster)
                self.assertGreaterEqual(d.naehe(wunsch, titel[erster]), .75)
        self.assertLess(d.naehe("cosmos cosmic adventure", titel[1]), .75)

    def test_tasten(self):
        echt = "Controls: arrow keys move left and right. CTRL to jump, ALT to fire. ESC to quit. Space selects a weapon."
        self.assertEqual(d.anleitung(paket(LIZENZ_DOC="KEY POINTS. You may copy this. The key point is that everyone can.")), "")
        self.assertIn("CTRL to jump", d.anleitung(paket(README_TXT=echt)))
        self.assertEqual(d.tasten("X", "Platform", "", None), d.STANDARD)                        # no instructions, no guessing
        b = d.tasten("X", "Platform", echt, lambda *a: {"a": "LeftCtrl", "b": "format", "z": "a", "x": "space"})
        self.assertEqual((b["a"], b["b"], b["x"], "z" in b), ("leftctrl", "leftalt", "space", False))
        self.assertEqual(d.tasten("X", "Puzzle", echt, lambda *a: {"up": "mouse.move.up"})["a"], "mouse.button.left")
        self.assertEqual(d.tasten("Holiday Lemmings 1994", "Puzzle", "", None)["left"], "mouse.move.left")
        self.assertEqual(d.tasten("X", "Platform", echt, lambda *a: 1 / 0), d.STANDARD)          # model down
        self.assertIn("0:a = leftctrl\n", d.tastendatei("X", b))

    def test_wunsch(self):
        spiele = [{"titel": n, "art": art, "jahr": 1990, "slug": n} for n, art in (("Kugelbahn", "Puzzle"), ("Raumschlacht", "Action"), ("Zauberwald", "Puzzle"), ("Turmbau", "Sport"))]
        gefragt = []

        def modell(regeln, wunsch):
            gefragt.append(regeln)
            return {"arten": ["Puzzle"], "titel": ["Raumschlacht"]} if len(gefragt) == 1 else {"nummern": [2, 2, 0, 99, "1", -1]}
        self.assertEqual([s["slug"] for s in d.aehnliche("etwas zum Knobeln", spiele, modell)], ["Zauberwald", "Raumschlacht"])      # known one first, then the kind
        self.assertNotIn("Turmbau", gefragt[1])
        self.assertEqual(d.aehnliche("etwas", spiele, lambda *a: 1 / 0), [])


if __name__ == "__main__":
    unittest.main()
