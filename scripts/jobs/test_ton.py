"""Offline tests: sound library and collecting words (ADR-0225).

Run with python3 -B scripts/jobs/test_ton.py. Uses ffmpeg for a short tone; no network, no
sandbox, no model and no real library. The sandbox itself is checked by scripts/ton-check.py.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import ton_manager as tm  # noqa: E402
import ton_sammeln as ts  # noqa: E402
import ton_text  # noqa: E402

QUELLE = {"titel": "Vögel", "von": "Jemand", "adresse": "https://example.com/a", "lizenz": "", "datum": "", "geladen": "2026-12-28", "stelle": [1.0, 3.0]}


class BibliothekTest(unittest.TestCase):
    def setUp(self):
        self._ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self._ordner.cleanup)
        self.w = Path(self._ordner.name)
        for p in (patch.object(tm, "_bibliothek", lambda: self.w), patch.object(tm, "_vektor", lambda t: None)):
            p.start()
            self.addCleanup(p.stop)
        self.mp3 = self.w / "roh.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-y", str(self.mp3)], check=True)

    def dazu(self, titel, merkmale=(), art="tier", sprecher="", beschreibung=""):
        return tm.ablegen(self.mp3, tm._felder({"titel": titel, "merkmale": list(merkmale), "art": art, "beschreibung": beschreibung}),
                          {**QUELLE, "sprecher": sprecher}, "", 1.0)["id"]

    def test_datei_traegt_name_und_quelle(self):
        k = self.dazu("Rabe: ruft/laut?", ["Rabe", "Rabe", " Vogel "])
        datei = tm.datei(k)
        self.assertRegex(datei.name, r"^Rabe_ ruft_laut_ \[[0-9a-f]{6}\]\.mp3$|^Rabe_ ruft_laut \[[0-9a-f]{6}\]\.mp3$")
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(datei)], capture_output=True, text=True)
        angaben = json.loads(r.stdout)["format"]["tags"]
        self.assertEqual(angaben["title"], "Rabe: ruft/laut?")
        self.assertIn("https://example.com/a", angaben["comment"])
        self.assertEqual(tm._index()["toene"][k]["merkmale"], ["Rabe", "Vogel"])

    def test_aendern_und_loeschen(self):
        k = self.dazu("Rabe")
        alt = tm.datei(k)
        tm.aendern(k, {"titel": "Krähe", "quelle": {"sprecher": "Vogel"}})
        self.assertFalse(alt.exists())
        self.assertTrue(tm.datei(k).name.startswith("Krähe"))
        self.assertEqual(tm._index()["toene"][k]["quelle"]["sprecher"], "Vogel")
        self.assertEqual(tm._index()["toene"][k]["quelle"]["adresse"], QUELLE["adresse"])
        tm.loeschen(k)
        self.assertEqual([p.name for p in self.w.glob("*[[]*")], [])
        with self.assertRaises(tm.TonFehler):
            tm.datei(k)

    def test_finden_nach_sprache(self):
        rabe = self.dazu("Kolkrabe ruft", ["Vogel", "Krächzen"])
        tuer = self.dazu("Alte Kellertür", ["Tür", "quietschen"], "geraeusch")
        olli = self.dazu("Kellnerin – Olli Muster", ["Kellnerin", "Wort"], "sprache", "Olli Muster")
        jan = self.dazu("Weihnachten – Jan Beispiel", ["Weihnachten", "Wort"], "sprache", "Jan Beispiel")
        for anfrage, erwartet in {"den Ruf eines Raben": rabe, "das Geräusch einer quietschenden Tür": tuer, "Kolkrabe": rabe, "Rabe": rabe,
                                  "Kellnerin von Olli Muster": olli, "das Wort Weihnachten": jan, "Weihnachten": jan}.items():
            self.assertEqual((tm.finden(anfrage) or {}).get("id"), erwartet, anfrage)
        # Music stays music, and an unknown sound is not replaced by any other one.
        for anfrage in ("Queen", "Last Christmas", "Vogel der Nacht", "ABBA", "den Ruf eines Löwen", "", "der die das"):
            self.assertIsNone(tm.finden(anfrage), anfrage)

    def test_ticket(self):
        self.assertTrue(tm.ticket_gueltig(tm.ticket()))
        ende, siegel = tm.ticket().split(".")
        for falsch in ("", "x", f"{int(ende) + 9}.{siegel}", f"1.{siegel}", ende):
            self.assertFalse(tm.ticket_gueltig(falsch), falsch)


def satz(von, text):
    """One sentence, half a second per word."""
    return ton_text.saetze([[von + i * 0.5, von + i * 0.5 + 0.4, w, 0.95] for i, w in enumerate(text.split())])[0]


class SammelnTest(unittest.TestCase):
    def test_wort_mit_endung_aber_nicht_im_anderen_wort(self):
        zeilen = [satz(0, "Der Spion kam."), satz(5, "Zwei Spione reden über Spionage."), satz(10, "Des Spions Hut.")]
        self.assertEqual([a["gesagt"] for a in ts.wort_finden(zeilen, "Spion")], ["Spion", "Spione", "Spions"])
        self.assertEqual([a["gesagt"] for a in ts.wort_finden(zeilen, "Spion", beugung=False)], ["Spion"])
        self.assertEqual([a["gesagt"] for a in ts.wort_finden(zeilen, "zwei spione")], ["Zwei Spione"])

    def test_schnitt_bleibt_beim_wort(self):
        a = ts.wort_finden([satz(0, "Der Spion kam.")], "Spion")[0]
        von, bis = ts._raender(a, None)
        self.assertTrue(0.4 <= von <= 0.5 and 0.9 <= bis <= 1.0, (von, bis))

    def test_name_nur_mit_vorstellung(self):
        # The narrator (A) talks about a politician whose voice (B) is heard; both are not mixed up.
        texte = [("A", "Für Max Muster eigentlich nichts Besonderes."), ("A", "Er sagt, was er denkt."), ("B", "Ich sage nur die Wahrheit."),
                 ("A", "So Max Muster vor Gericht."), ("C", "Ich bin Andre Mustar, hallo."), ("A", "Das beobachtet Julia Beispiel in Tokio."), ("D", "Hier sind viele Menschen.")]
        zeilen, stimmen = [satz(i * 10, x) for i, (_, x) in enumerate(texte)], [s for s, _ in texte]

        def wer(name):
            return [s for s in "ABCD" if ts._belegt(name, s, zeilen, stimmen)]
        self.assertNotIn("A", wer("Max Muster"))
        self.assertIn("B", wer("Max Muster"))
        self.assertEqual(wer("Andre Mustar"), ["C"])
        self.assertIn("D", wer("Julia Beispiel"))
        self.assertEqual(ts._schreibweise("Andre Mustar", {"titel": "Japan", "beschreibung": "Mit Andre Mustert und Julia Beispiel"}), "Andre Mustert")

    def test_wer_angesprochen_wird(self):
        texte = [("B", "Olli, sag mal was."), ("A", "Ja gerne doch."), ("B", "Olli, wie war das?"), ("A", "Das war schön."), ("B", "Und dann, Olli?"), ("A", "Dann war Schluss.")] * 3
        zeilen, stimmen = [satz(i * 5, x) for i, (_, x) in enumerate(texte)], [s for s, _ in texte]
        self.assertEqual(ts._stimme_von("Olli Muster", zeilen, stimmen), "A")
        self.assertIsNone(ts._stimme_von("Jemand Anderes", zeilen, stimmen))

    def test_bescheid_ist_ehrlich(self):
        gesagt = []
        with patch.dict(sys.modules, {"mitteilungen": type("M", (), {"senden": staticmethod(lambda *a, **k: gesagt.append(a[2]))})}):
            grund = {"wort": "Kaffee", "sprecher": "Olli Muster", "treffer": [], "folgen": [{"stand": "nichts"}]}
            ts._bescheid(grund, 0)
            ts._bescheid({**grund, "treffer": [{"sprecher": "Jan"}], "stimme_da": True}, 0)
            ts._bescheid({**grund, "treffer": [{"sprecher": ""}]}, 0)
            ts._bescheid({**grund, "folgen": [{"stand": "fehler"}]}, 0)
            ts._bescheid({**grund, "treffer": [{}]}, 1)
        for text, teil in zip(gesagt, ("nicht gehört", "nicht Olli Muster, sondern Jan", "nicht sicher", "nicht laden", "in der Tonbibliothek.")):
            self.assertIn(teil, text)


if __name__ == "__main__":
    unittest.main()
