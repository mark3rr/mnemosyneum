"""Offline tests: speak a text exactly, read documents aloud (ADR-0215).

Run with python3 -B scripts/rag/test_vorlesen.py. No model, search or Home Assistant is used.
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag import vorlesen  # noqa: E402

bitte = vorlesen.vorlesebitte


class BitteTest(unittest.TestCase):
    def test_text_kommt_woertlich(self):
        for satz, text in {
            "Sprich: Das Essen ist fertig.": "Das Essen ist fertig.",
            "sprich das Licht im Wohnzimmer ist aus": "das Licht im Wohnzimmer ist aus",
            "Mnemo, sprich bitte folgenden Text: Morgen regnet es": "Morgen regnet es",
            "Wiederhole: Eins, zwei, drei": "Eins, zwei, drei",
            "Sag Guten Morgen ihr Lieben": "Guten Morgen ihr Lieben",
            "Sag bitte: Die Pizza ist da!": "Die Pizza ist da!",
            "Lies vor: Es war einmal": "Es war einmal",
            "Lies mir folgenden Text vor: Es war einmal": "Es war einmal",
        }.items():
            self.assertEqual(bitte(satz), ("text", text), satz)

    def test_dokumente(self):
        for satz, was in {
            "Lies mir das Rezept Tiramisu vor": "das Rezept Tiramisu",
            "Lies bitte die Einkaufsliste vor.": "die Einkaufsliste",
            "Kannst du mir den Artikel über die Nachtschicht vorlesen?": "den Artikel über die Nachtschicht",
        }.items():
            self.assertEqual(bitte(satz), ("dokument", was), satz)

    def test_letzte_antwort_noch_einmal(self):
        for satz in ("Lies das vor", "Lies mir das bitte noch mal vor.", "Wiederhole das bitte", "Wiederhole die letzte Antwort", "Lies es noch einmal vor"):
            self.assertEqual(bitte(satz), ("letzte", ""), satz)

    def test_gewoehnliche_fragen_bleiben_fragen(self):
        for satz in ("Sag mir, wie das Wetter wird", "Sag die Uhrzeit", "Sag mal, wie geht es dir?", "Sprich lauter", "Sprich bitte langsamer.",
                     "Welche Rezepte habe ich?", "Schalte das Licht aus", "Was ist eine Vorlesung?",
                     "Sprich mit Home Assistant", "Kannst du mir helfen?", "Wie spät ist es"):
            self.assertIsNone(bitte(satz), satz)

    def test_sonnensystem_ist_kein_wetter(self):
        w = vorlesen._weiche().ist_wetterfrage
        self.assertFalse(w("Zähle alle Planeten unseres Sonnensystems auf"))
        for satz in ("Scheint morgen die Sonne?", "Wie lange gibt es Sonnenschein?", "Wird es sonnig?"):
            self.assertTrue(w(satz), satz)


class VorlesenTest(unittest.TestCase):
    def test_sprechtext_ohne_bildschirmzeichen(self):
        t = vorlesen.sprechtext("# Titel\n\n🇬🇧 [English](x.md)\n\nEin **fetter** [Link](a.md)\nweiter.\n\n| a | b |\n|---|---|\n\n1. Erst `das`.\n\n```\ncode\n```\n")
        self.assertEqual(t, "Titel.\nEin fetter Link weiter.\nErst das.")

    def test_langer_text_endet_am_satz_und_sagt_es(self):
        t = vorlesen._kuerzen("Das ist ein Satz. " * 300)
        self.assertTrue(t.endswith("Satz. Das war der Anfang. Der ganze Text ist länger."))
        self.assertLess(len(t), vorlesen.MAX_ZEICHEN + 80)

    def _artikel(self, was, treffer):
        kern = types.SimpleNamespace(search=lambda q, top_k, include_private: self.rechte.append(include_private) or treffer,
                                     resolve_uri=lambda u: Path(self.ordner.name) / "a.md")
        import rag
        with patch.dict(sys.modules, {"rag.core": kern}), patch.object(rag, "core", kern, create=True):
            return vorlesen._artikel(was, False)

    def setUp(self):
        self.ordner, self.rechte = tempfile.TemporaryDirectory(), []
        self.addCleanup(self.ordner.cleanup)
        (Path(self.ordner.name) / "a.md").write_text("# Nachtschicht\n\nDer ganze Text.")

    def test_artikel_nur_wenn_er_passt(self):
        hit = lambda titel, punkte: types.SimpleNamespace(title=titel, score=punkte, source_uri="docs/x.md")  # noqa: E731
        self.assertEqual(self._artikel("den Artikel über die Nachtschicht", [hit("Nachtschicht einrichten", .8)]), "Nachtschicht.\nDer ganze Text.")
        self.assertIn("keinen Artikel", self._artikel("den Artikel über Pinguine", [hit("Nachtschicht einrichten", .8)]))
        self.assertIn("keinen Artikel", self._artikel("den Artikel über die Nachtschicht", [hit("Nachtschicht einrichten", .4)]))
        self.assertEqual(self.rechte, [False] * 3)

    def test_einkaufsliste_und_rezept(self):
        titel = [("Brot", False), ("-----", False), ("Alt", True), ("Milch", False)]
        listen = {"Einkaufen": {"eintraege": [{"titel": t, "erledigt": e} for t, e in titel]}}
        kuchen = {"titel": "Kuchen", "text": "# Kuchen\n\nBacken 20 . Fertig 21 !\n\n" + "Rühren. " * 300 + "\n\n[Quelle](https://example.org)"}
        rezepte = types.SimpleNamespace(suche=lambda f: ("treffer", kuchen) if "uchen" in f else ("keins", f), _norm=str.lower)
        with patch.dict(sys.modules, {"erinnerungen": types.SimpleNamespace(listen=lambda: listen), "rezept_manager": rezepte}):
            self.assertEqual(vorlesen._aus_eigenen_daten("die Einkaufsliste"), "Auf der Einkaufsliste stehen: Brot, Milch.")
            text = vorlesen._aus_eigenen_daten("das Rezept Kuchen")
            self.assertTrue(text.startswith("Kuchen.\nBacken. Fertig!") and text.endswith("Rühren."), text[:40] + text[-40:])
            self.assertGreater(len(text), vorlesen.MAX_ZEICHEN)
            self.assertIn("nicht gefunden", vorlesen._aus_eigenen_daten("das Rezept Pizza"))
            self.assertIsNone(vorlesen._aus_eigenen_daten("den Artikel über Pizza"))

    def test_keine_notizen_und_nachrichten(self):
        for was in ("meine Notiz von gestern", "die letzte Nachricht"):
            self.assertIn("kann ich nicht vorlesen", vorlesen._aus_eigenen_daten(was))


if __name__ == "__main__":
    unittest.main()
