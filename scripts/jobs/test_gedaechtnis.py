# =============================================================================
# test_gedaechtnis.py -- the terminal's memory of earlier conversations (ADR-0219)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_gedaechtnis.py
# Own temporary database; embedding and language model are replaced, so this checks
# what is kept, found and deleted -- not how well the model phrases it.
# =============================================================================
import re
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gedaechtnis as g  # noqa: E402

JETZT = datetime(2026, 12, 28, 10, 0).astimezone()              # a Monday


def bedeutung(text):
    """Stand-in for the embedding: texts are similar if they share words."""
    v = np.zeros(4096, dtype=np.float32)
    for w in re.findall(r"\w{4,}", text.lower()):
        v[hash(w[:5]) % 4096] = 1
    return v / (np.linalg.norm(v) or 1)


class GedaechtnisTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        o = Path(ordner.name)
        self.gesehen = []
        for name, wert in (("ORDNER", o), ("DB", o / "g.db"), ("EINSTELLUNG", o / "e.json"), ("_vektor", bedeutung), ("MIN_AEHNLICH", 0.2), ("MIN_MERKSATZ", 0.2),
                           ("_modell", lambda regeln, notizen, frage: self.gesehen.append(notizen) or "ok")):
            p = mock.patch.object(g, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def rein(self, tage, frage, antwort="Antwort", art="frage"):
        with mock.patch.object(g.time, "time", return_value=JETZT.timestamp() - tage * 86400):
            g.merken(frage, antwort, art, warten=True)

    def test_nur_passende_saetze(self):
        for satz in ("Was habe ich dich gestern gefragt?", "Weißt du noch, wie das Buch hieß?", "Erinnerst du dich an unser Gespräch?",
                     "Worüber haben wir letzte Woche gesprochen?", "Was hast du mir über Rom erzählt?", "Welches Buch hast du mir empfohlen?"):
            self.assertTrue(g._VERGANGEN.search(satz), satz)
        for satz in ("Wie wird das Wetter?", "Hast du ein Rezept für Pfannkuchen?", "Habe ich dir gefehlt?", "Was hast du mir für Rezepte?",
                     "Wann war das letzte Mal Vollmond?", "Vergiss nicht die Milch", "Wer hat Rom gegründet?"):
            self.assertIsNone(g.antwort(satz, JETZT), satz)

    def test_zeitraum_begrenzt(self):
        self.rein(1, "Buch über Rom")
        self.rein(10, "Hefeteig")
        g.antwort("Was habe ich dich gestern gefragt?", JETZT)
        self.assertIn("Rom", self.gesehen[-1])
        self.assertNotIn("Hefeteig", self.gesehen[-1])
        self.assertIn("kein Gespräch", g.antwort("Worüber haben wir vorgestern gesprochen?", JETZT))
        self.assertEqual(len(self.gesehen), 1)                    # nothing found: the model is not even asked
        tag = lambda s: [datetime.fromtimestamp(x).strftime("%d.%m.") for x in g.zeitraum(s, JETZT)]  # noqa: E731
        self.assertEqual(tag("letzte Woche"), ["21.12.", "28.12."])
        self.assertEqual(tag("letzten Monat"), ["01.11.", "01.12."])
        self.assertEqual(tag("am Freitag"), ["25.12.", "26.12."])

    def test_nach_bedeutung(self):
        self.rein(40, "Welches Buch über Rom ist gut?")
        self.rein(41, "Wie lange geht Hefeteig?")
        g.antwort("Weißt du noch, welches Buch über Rom?", JETZT)
        self.assertNotIn("Hefeteig", self.gesehen[-1])
        self.assertEqual(g.antwort("Erinnerst du dich an Hunde?", JETZT), g.NICHTS)

    def test_merksatz(self):
        self.assertEqual(g.antwort("Merk dir, dass mein Auto auf Platz 14 steht."), "Das habe ich mir gemerkt.")
        self.assertEqual(g.uebersicht()["gemerkt"][0]["text"], "mein Auto auf Platz 14 steht")
        self.assertEqual(g.aus_merksaetzen("Wo steht mein Auto auf Platz?"), "ok")
        self.assertIsNone(g.aus_merksaetzen("Wer war Goethe?"))
        with mock.patch.object(g, "_modell", return_value="UNBEKANNT."):
            self.assertIsNone(g.aus_merksaetzen("Wo steht mein Auto auf Platz?"))

    def test_vergessen(self):
        for n, f in enumerate(("Tabletten gegen Kopfweh", "Buch über Rom", "Hefeteig")):
            self.rein(3 - n, f)
        self.assertIn("1 Eintrag", g.antwort("Vergiss alles über Tabletten"))
        self.assertNotIn(b"Tabletten", g.DB.read_bytes())          # overwritten, not only unlinked
        self.assertEqual(g.antwort("Vergiss das"), "Vergessen.")
        self.assertEqual(g.uebersicht()["anzahl"], 1)
        self.assertEqual((g.loeschen(), g.uebersicht()["anzahl"]), (1, 0))

    def test_ausgeschaltet_und_alt(self):
        self.rein(400, "alt")
        self.rein(400, "wichtig", "", "gemerkt")
        self.rein(0, "neu")
        self.assertEqual(g.uebersicht()["anzahl"], 2)              # a year is over; what was to be kept stays
        g.aktiv_setzen(False)
        self.rein(0, "geheim")
        self.assertEqual(g.uebersicht()["anzahl"], 2)
        self.assertIn("ausgeschaltet", g.antwort("Merk dir, dass Post kommt"))
        self.assertEqual(g.DB.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
