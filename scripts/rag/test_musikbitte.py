"""Offline tests: which sentences are music requests (ADR-0223).

Run with python3 -B scripts/rag/test_musikbitte.py. Neither Home Assistant nor Music Assistant is used.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag import vorlesen  # noqa: E402

ORTE = ("Wohnzimmer", "Küche", "Bad", "Fernseher", "Mnemo Voice")


def bitte(satz):
    return vorlesen.musikbitte(satz, ORTE)


class MusikTest(unittest.TestCase):
    def test_was_gespielt_werden_soll(self):
        for satz, erwartet in {                          # kind, name, artist, place
            "Spiel Queen": ("frei", "Queen", "", ""),
            "Spiel, Queen.": ("frei", "Queen", "", ""),
            "Nemo, spiele bitte Musik von ABBA.": ("artist", "ABBA", "", ""),
            "Spiel was von den Ärzten": ("artist", "den Ärzten", "", ""),
            "Spiel mir Bohemian Rhapsody von Queen auf Spotify": ("track", "Bohemian Rhapsody", "Queen", ""),
            "Spiel auf Spotify das Lied Atemlos": ("track", "Atemlos", "", ""),
            "Spiele das Album The Wall von Pink Floyd im Wohnzimmer ab": ("album", "The Wall", "Pink Floyd", "Wohnzimmer"),
            "Spiel in der Küche Musik von Nena": ("artist", "Nena", "", "Küche"),
            "Spiel Haus am See": ("frei", "Haus am See", "", ""),
            "Spiel meine Playlist Autofahrt": ("playlist", "Autofahrt", "", ""),
            "Ich möchte gerne Mozart hören": ("frei", "Mozart", "", ""),
            "Spiel das Hörspiel Die drei ???": ("album", "Die drei ???", "", ""),
            "Spiel AC/DC auf dem Fernseher": ("frei", "AC/DC", "", "Fernseher"),
            "Spiel Weihnachtsmusik": ("frei", "Weihnachtsmusik", "", ""),
            "Spiel Radio Paradise": ("radio", "Paradise", "", ""),
            "Spiel Musik": ("beliebig", "", "", ""),
            "Mach Musik an": ("beliebig", "", "", ""),
            "Musik an, bitte.": ("beliebig", "", "", ""),
            "Mach im Wohnzimmer Musik an": ("beliebig", "", "", "Wohnzimmer"),
            "Spiel etwas Musik im Wohnzimmer": ("beliebig", "", "", "Wohnzimmer"),
            "Spiel Spotify": ("beliebig", "", "", ""),
        }.items():
            b = bitte(satz)
            self.assertIsNotNone(b, satz)
            self.assertEqual((b["art"], b.get("typ"), b.get("name"), b.get("von"), b["ort"]), ("spielen", *erwartet), satz)

    def test_steuern(self):
        for satz, erwartet in {                          # what to do, music explicitly named
            "Stopp": ("stopp", False), "Stopp die Musik": ("stopp", True), "Mach die Musik aus.": ("stopp", True),
            "Musik aus": ("stopp", True), "Pause": ("pause", False), "Musik pausieren": ("pause", True),
            "Weiter": ("weiter", False), "Spiel weiter": ("weiter", False), "Nächstes Lied": ("naechstes", True),
            "Spiel bitte das nächste Lied": ("naechstes", True), "Überspringen": ("naechstes", False),
            "Spiel das letzte Lied noch mal": ("voriges", True), "Mach die Musik etwas leiser": ("leiser", True),
            "Lauter": ("lauter", False), "Mach mal lauter": ("lauter", False), "Was läuft gerade?": ("titel", False),
            "Wie heißt das Lied?": ("titel", True), "Welches Lied läuft gerade": ("titel", True),
            "Musik aus im Wohnzimmer": ("stopp", True),
        }.items():
            b = bitte(satz)
            self.assertIsNotNone(b, satz)
            self.assertEqual((b["art"], b["ausdruecklich"]), erwartet, satz)
        self.assertEqual(bitte("Stell die Lautstärke auf 30 Prozent")["wert"], 30)

    def test_anderes_bleibt_anderes(self):
        for satz in ("Spiel mit mir ein Quiz", "Spiele für Kinder ab vier Jahren", "Spiel ein Spiel", "Wer hat Bohemian Rhapsody geschrieben?",
                     "Ich möchte einen Witz hören", "Ich möchte etwas über Rom hören", "Mach das Licht aus", "Mach das Licht im Bad an",
                     "Schalte den Fernseher aus", "Wie wird das Wetter?", "Stell einen Timer auf 5 Minuten", "Was ist Musik?",
                     "Wer war Mozart?", "Sprich lauter", "Mach die Heizung an", "Stopp den Timer", "Welche Spiele gibt es?"):
            self.assertIsNone(bitte(satz), satz)

    def test_terminal_gibt_musik_ans_haus(self):
        self.assertTrue(vorlesen.ist_fuers_haus("Spiel Queen", []))
        self.assertTrue(vorlesen.ist_fuers_haus("Musik aus", []))
        self.assertFalse(vorlesen.ist_fuers_haus("Weiter", []))          # there it goes on with the conversation


if __name__ == "__main__":
    unittest.main()
