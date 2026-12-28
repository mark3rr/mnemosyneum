# =============================================================================
# test_hoerkorrektur.py -- repairing misheard sentences (ADR-0220)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_hoerkorrektur.py
# The language model is replaced by fixed proposals: what counts here is that the rules
# let a good repair pass and stop a bad one.
# =============================================================================
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hoerkorrektur as h  # noqa: E402


class HoerkorrekturTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.modell = mock.Mock(side_effect=lambda satz, vorige: satz)
        for name, wert in (("DATEI", Path(ordner.name) / "k.json"), ("_raeume", lambda: ["Küche", "Badezimmer", "Wohnzimmer", "Kinderzimmer"]), ("_vorschlag", self.modell)):
            p = mock.patch.object(h, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_gute_verbesserung_geht_durch(self):
        for a, b in (("Weg mich morgen um sieben.", "Weck mich morgen um sieben."), ("Stopp alle Teile.", "Stopp alle Timer."), ("Stoppten, Timer.", "Stopp den Timer."),
                     ("Setz Milch auf die Einkaufsleiste.", "Setz Milch auf die Einkaufsliste."), ("Schalte das Lied im Wohnzimmer aus.", "Schalte das Licht im Wohnzimmer aus.")):
            self.assertTrue(h.erlaubt(a, b), (a, b))

    def test_schlechte_wird_verworfen(self):
        for a, b in (("Mach die Lampe in der Kirche an.", "Mach die Lampe im Wohnzimmer an."),       # sounds different
                     ("Schalte das Licht aus.", "Schalte das Licht an."),                             # the opposite
                     ("Schalte die Heizung nicht aus.", "Schalte die Heizung aus."),
                     ("Timer acht Minuten.", "Timer achtzig Minuten."), ("Timer 8 Minuten.", "Timer 18 Minuten."),   # numbers
                     ("Wie hoch ist der Eiffelturm?", "Der Eiffelturm ist 330 Meter hoch."),           # an answer
                     ("Welche Lieder hat Mozart geschrieben?", "Welche Lieder hat Mozart komponiert?"),
                     ("Dämme das Licht.", "Dämme das Licht bitte im Wohnzimmer."), ("Ofen an", "")):
            self.assertFalse(h.erlaubt(a, b), (a, b))
            self.modell.side_effect = lambda satz, vorige, b=b: b
            self.assertNotEqual(h.korrigieren(a), b)

    def test_ohne_modell(self):
        self.modell.side_effect = TimeoutError
        self.assertEqual(h.korrigieren("Teil mal acht Minuten für die Nudeln."), "Timer acht Minuten für die Nudeln.")
        self.assertEqual(h.korrigieren("Mach die Lampe in der Kirche an."), "Mach die Lampe in der Küche an.")
        self.assertEqual(h.korrigieren("Erinnere nicht um neun an den Zahnarzt."), "Erinnere mich um neun an den Zahnarzt.")
        for satz in ("Was ist die älteste Kirche in Köln?", "Mach die Lampe im Garten an.", "Schalte das Licht im Zimmer aus.", "Der Teig muss 8 Minuten ruhen.", "Ja"):
            self.assertEqual(h.korrigieren(satz), satz)

    def test_eigener_inhalt_bleibt_woertlich(self):
        self.modell.side_effect = lambda satz, vorige: self.fail("asked")
        self.assertEqual(h.korrigieren("Merkt ihr, dass der Schlüssel in der Kirche liegt."), "Merk dir, dass der Schlüssel in der Kirche liegt.")
        self.assertEqual(h.korrigieren("Sprich: Das Lied ist aus."), "Sprich: Das Lied ist aus.")

    def test_ich_meinte_lernt(self):
        self.assertEqual(h.gemeint("Nein, ich meinte Timer für Eier", "Teimer für Eimer"), "Timer für Eier")
        self.assertEqual(h.korrigieren("Teimer für Eimer."), "Timer für Eier")
        self.assertEqual(h.DATEI.stat().st_mode & 0o777, 0o600)
        self.assertEqual(h.gemeint("Ich meinte die Stadt Rom", "Wie wird das Wetter?"), "Die Stadt Rom")
        self.assertEqual(len(h._gelernt()), 1)                      # something else was meant, nothing misheard
        self.assertEqual(h.gemeint("Nein, ich meinte Zebrastreifen.", "Welche Farbe hat ein Zebrastreichen?"), "Welche Farbe hat ein Zebrastreifen?")
        self.assertEqual(h.korrigieren("Welche Farbe hat ein Zebrastreichen?"), "Welche Farbe hat ein Zebrastreifen?")
        for satz in ("Nein", "Was meinst du damit?", "Habe ich dir das gesagt?", "Was habe ich gestern gesagt?"):
            self.assertIsNone(h.gemeint(satz, "x"), satz)


if __name__ == "__main__":
    unittest.main()
