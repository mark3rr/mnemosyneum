"""Offline tests: a spoken answer never ends in the middle of a sentence (ADR-0115).

Run with python3 -B scripts/rag/test_saetze.py. No model and no network are used.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402


def strom(text: str, abgeschnitten: bool, laenge: int = 3):
    """The text in small pieces, like a model streams it."""
    teile = [text[i:i + laenge] for i in range(0, len(text), laenge)]
    return [(t, abgeschnitten and n == len(teile) - 1) for n, t in enumerate(teile)]


class SaetzeTest(unittest.TestCase):
    def _alles(self, text, abgeschnitten=False):
        return "".join(core._ganze_saetze(strom(text, abgeschnitten)))

    def test_vollstaendige_antwort_bleibt_unveraendert(self):
        for text in ("Ja. Das geht z. B. am 26. Dezember um 14.30 Uhr!", "ohne Satzzeichen", "Eins? „Zwei.“ Drei",
                     "1. Tab drücken.\n2. Taste s drücken."):
            self.assertEqual(self._alles(text), text)

    def test_halber_satz_am_limit_wird_nicht_gesprochen(self):
        self.assertEqual(self._alles("Erst Tab drücken. Dann Enter drücken. Danach gibst du das neue Pass", True),
                         "Erst Tab drücken. Dann Enter drücken.")
        self.assertEqual(self._alles("Das geht so. Nimm z. B. den", True), "Das geht so.")

    def test_ohne_satzende_kommt_wenigstens_der_text(self):
        self.assertEqual(self._alles("ein sehr langer Satz ohne", True), "ein sehr langer Satz ohne")

    def test_saetze_kommen_einzeln_an(self):
        self.assertEqual(list(core._ganze_saetze(strom("Eins hier. Zwei hier. Drei", False))), ["Eins hier.", " Zwei hier.", " Drei"])

    def test_antwort_am_stueck(self):
        halb = {"message": {"content": "Fertig ist es. Und dann"}, "done_reason": "length"}
        self.assertEqual(core._antworttext(halb), "Fertig ist es.")
        self.assertEqual(core._antworttext({**halb, "done_reason": "stop"}), "Fertig ist es. Und dann")


if __name__ == "__main__":
    unittest.main()
