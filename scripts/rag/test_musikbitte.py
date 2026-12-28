"""Offline tests: which sentences are music requests and which hit is chosen (ADR-0223).

Run with python3 -B scripts/rag/test_musikbitte.py. Neither Home Assistant nor Music Assistant is used.
"""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag import vorlesen  # noqa: E402

ORTE = ("Wohnzimmer", "Küche", "Bad", "Fernseher", "Mnemo Voice")


def _musik():
    """musik.py without Home Assistant: its imports are replaced, only the choice is tested."""
    for name in ("aiohttp", "homeassistant", "homeassistant.core", "homeassistant.exceptions", "homeassistant.helpers", "homeassistant.helpers.aiohttp_client"):
        sys.modules.setdefault(name, MagicMock())
    paket = types.ModuleType("mnemo_komponente")
    paket.__path__ = [str(vorlesen._KOMPONENTE)]
    sys.modules["mnemo_komponente"] = paket
    from mnemo_komponente import musik
    return musik


def lied(name, *kuenstler):
    return {"name": name, "uri": f"{name}/{'+'.join(kuenstler)}", "artists": [{"name": k} for k in kuenstler]}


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

    def test_liedtitel_ist_kein_weckauftrag(self):
        satz = "Spiele bitte das Lied Weck mich auf von Samy Deluxe"
        b = bitte(satz)
        self.assertEqual((b["typ"], b["name"], b["von"]), ("track", "Weck mich auf", "Samy Deluxe"))
        erinnerung = vorlesen._weiche().erinnerungsbitte
        self.assertFalse(erinnerung(satz))
        self.assertFalse(erinnerung("Nemo, spiel Weck mich auf"))
        for weckruf in ("Weck mich um sieben", "Kannst du mich morgen um 7 wecken?", "Erinnere mich in zehn Minuten an das Spiel"):
            self.assertTrue(erinnerung(weckruf), weckruf)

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

    def test_ton_oder_lied(self):                                                # ADR-0225
        self.assertEqual(bitte("Spiel den Ruf eines Raben")["ton"], "den Ruf eines Raben")
        self.assertEqual(bitte("Spiel Kaffee von Olli Muster")["ton"], "Kaffee von Olli Muster")
        for satz in ("Spiel das Lied Rabe", "Spiel Musik von Queen", "Spiel Musik", "Spiel die Playlist Vögel"):
            self.assertEqual(bitte(satz)["ton"], "", satz)

    def test_schneiden(self):                                                    # ADR-0225
        for satz in ("Schneide Kaffee von Olli Muster gesprochen aus der aktuellen Folge Gemischtes Hack", "Nemo, sammle das Wort Spion aus mehreren Podcasts",
                     "Clippe moin moin aus Gemischtes Hack", "Bitte schneid mir den Satz mit Weihnachten aus dem Podcast Lage der Nation"):
            self.assertTrue(vorlesen.schnittbitte(satz), satz)
        for satz in ("Wie schneide ich Zwiebeln?", "Schneide die Zwiebeln", "Sammle Ideen für Weihnachten", "Schalte das Licht aus", "Spiel Queen"):
            self.assertFalse(vorlesen.schnittbitte(satz), satz)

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


class WahlTest(unittest.TestCase):
    def wahl(self, antwort, typ, name, von=""):
        treffer = _musik()._bester(antwort, {"typ": typ, "name": name, "von": von})
        return treffer and (treffer[0], treffer[1]["name"], [k["name"] for k in treffer[1].get("artists") or []])

    def test_name_eines_liedes_ist_kein_kuenstler(self):
        antwort = {"artists": [{"name": "99 Luftballons"}],
                   "tracks": [lied("99 Luftballons", "Nena"), lied("99 Luftballons (Piano Version)", "99 Luftballons"), lied("99 LUFTBALLONS", "Concepts")]}
        self.assertEqual(self.wahl(antwort, "frei", "99 Luftballons"), ("track", "99 Luftballons", ["Nena"]))

    def test_kuenstler_bleibt_kuenstler(self):
        antwort = {"artists": [{"name": "Queen"}], "tracks": [lied("Bohemian Rhapsody", "Queen"), lied("Queen", "Jemand"), lied("Under Pressure", "Queen", "David Bowie")]}
        self.assertEqual(self.wahl(antwort, "frei", "Queen")[:2], ("artist", "Queen"))
        antwort = {"artists": [{"name": "Bibi Blocksberg"}], "tracks": [lied(f"Bibi Blocksberg Folge {n}", "Bibi Blocksberg") for n in range(4)]}
        self.assertEqual(self.wahl(antwort, "frei", "Bibi Blocksberg")[:2], ("artist", "Bibi Blocksberg"))
        self.assertEqual(self.wahl({"artists": [{"name": "Die Ärzte"}]}, "artist", "den Ärzten")[1], "Die Ärzte")

    def test_bekannte_fassung_gewinnt(self):
        antwort = {"tracks": [lied("Thriller", "Richard Grey"), lied("Thriller", "Michael Jackson"), lied("Beat It", "Michael Jackson"), lied("Bad", "Michael Jackson")]}
        self.assertEqual(self.wahl(antwort, "frei", "Thriller")[2], ["Michael Jackson"])
        antwort = {"tracks": [lied("Atemlos", "Jemand"), lied("Atemlos durch die Nacht", "Helene Fischer"), lied("Herzbeben", "Helene Fischer"), lied("Achterbahn", "Helene Fischer")]}
        self.assertEqual(self.wahl(antwort, "frei", "Atemlos")[2], ["Helene Fischer"])

    def test_lied_mit_kuenstler(self):
        antwort = {"tracks": [lied("Hello", "Lionel Richie"), lied("Hello", "Adele")]}
        self.assertEqual(self.wahl(antwort, "track", "Hello", "Adele")[2], ["Adele"])
        self.assertIsNone(self.wahl(antwort, "track", "Xylophonkonzert", "Quarkbande"))


if __name__ == "__main__":
    unittest.main()
