# =============================================================================
# test_terminal.py -- typed and spoken requests of the Mnemo-Terminal (ADR-0207/0215)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_terminal.py
# Only the functions needed are taken from job_api.py: no server, voice or model runs.
# =============================================================================
import ast
import sys
import types
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import hoerkorrektur  # noqa: E402
from rag.vorlesen import ist_fuers_haus, musikbitte, vorlesebitte  # noqa: E402


def laden(*namen):
    """Compile single functions and constants of job_api.py on their own."""
    baum = ast.parse((HERE / "job_api.py").read_text())
    handler = next(n for n in baum.body if isinstance(n, ast.ClassDef) and n.name == "Handler")
    gesucht = [n for n in baum.body + handler.body
               if getattr(n, "name", "") in namen or any(getattr(z, "id", "") in namen for z in getattr(n, "targets", []))]
    raum = {"vorlesebitte": vorlesebitte, "t": lambda de, en: de, "_verlauf_recent": lambda c: [], "_verlauf_merken": lambda *a: None}
    exec(compile(ast.Module(gesucht, []), "job_api.py", "exec"), raum)
    return raum


class GetipptTest(unittest.TestCase):
    def setUp(self):
        self.raum = laden("_TEXT_MARKE", "_IMA_MARKE", "_getippte_frage")
        self.lesen = self.raum["_getippte_frage"]

    def test_text_mit_und_ohne_marker(self):
        ima = b"mnmo\x08\x00\x00\x00ton=ima\x00"
        text = "Sprich: Schöne Grüße".encode()
        self.assertEqual(self.lesen(b"mnmoTEXT" + text + ima), "Sprich: Schöne Grüße")
        self.assertEqual(self.lesen(b"mnmoTEXT" + text), "Sprich: Schöne Grüße")
        self.assertEqual(self.lesen(b"mnmoTEXT  " + ima), "")
        self.assertEqual(len(self.lesen(b"mnmoTEXT" + b"x" * 5000)), 1000)

    def test_aufnahme_bleibt_aufnahme(self):
        self.assertIsNone(self.lesen(b"RIFF\x00\x00"))


class AntwortTest(unittest.TestCase):
    def _frage(self, frage, verlauf=()):
        raum = laden("_ask_kurz", "_ist_musik")
        raum["musikbitte"] = musikbitte
        raum["_verlauf_recent"] = lambda c: list(verlauf)
        # Reminders and memory have tests of their own; here they only must not get in the way.
        raum["zeit_erinnerungen"] = types.SimpleNamespace(antwort=lambda f, c: "[Erinnerung]" if f.startswith("Erinnere") else None)
        self.gemerkt, self.verworfen = [], []
        raum["hoerkorrektur"] = hoerkorrektur
        raum.update(ist_fuers_haus=ist_fuers_haus, _ist_rezeptfrage=lambda f: False, _ist_folgefrage=lambda f: False, _ist_hausbefehl=lambda f: False,
                    _ha_antwort=lambda f: "[Haus]", _kuerzen=lambda t: t)
        raum["gedaechtnis"] = types.SimpleNamespace(antwort=lambda f: "[Rückblick]" if "gestern" in f else None, aus_merksaetzen=lambda f: None,
                                                    merken=lambda f, a: self.gemerkt.append(f), letzten_verwerfen=lambda: self.verworfen.append(1))
        self.geraet = geraet = types.SimpleNamespace(client_id="terminal", _ask_rag=lambda f, **k: f"[Wissen] {f}")
        return raum["_ask_kurz"](geraet, frage)

    def test_text_kommt_genau_so_zurueck(self):
        self.assertEqual(self._frage("Sprich: Das *Licht* im Rezept ist aus."), "Das *Licht* im Rezept ist aus.")

    def test_erinnerung_und_rueckblick_vor_haus_und_rezept(self):       # ADR-0218/0219
        self.assertEqual(self._frage("Erinnere mich um acht an die Lampe"), "[Erinnerung]")
        self.assertEqual(self._frage("Welches Rezept hast du mir gestern empfohlen?"), "[Rückblick]")
        self.assertEqual(self._frage("Sprich: Erinnere mich"), "Erinnere mich")
        self.assertEqual(self.gemerkt, [])

    def test_musik_vor_allem_was_im_titel_steht(self):                  # ADR-0223
        for frage in ("Spiel das Lied Gestern von den Beatles", "Spiele bitte das Lied Weck mich auf von Samy Deluxe", "Musik aus"):
            self.assertEqual(self._frage(frage, [("Wer war Goethe?", "?")]), "[Haus]", frage)
        self.assertEqual(self.gemerkt, [])
        self.assertTrue(self._frage("Weiter").startswith("[Wissen]"))

    def test_ich_meinte_fragt_noch_einmal_richtig(self):                # ADR-0220
        with unittest.mock.patch.object(hoerkorrektur, "DATEI", Path("/proc/gibtsnicht/x.json")):
            self.assertEqual(self._frage("Nein, ich meinte: Erinnere mich um acht an Tee", [("Erinnere Nicht um acht an Tee", "?")]), "[Erinnerung]")
        self.assertEqual(self.verworfen, [1])

    def test_wissen_geht_nicht_ueber_home_assistant(self):               # ADR-0106: that way hides private knowledge
        for frage, ziel in (("Wann habe ich meinen Mietvertrag unterschrieben?", "[Wissen]"), ("Wer war Goethe?", "[Wissen]"), ("Wie spät ist es?", "[Wissen]"),
                            ("Wie wird das Wetter morgen?", "[Haus]"), ("Wie warm ist es im Bad?", "[Haus]"), ("Schalte das Licht aus", "[Haus]")):
            self.assertTrue(self._frage(frage).startswith(ziel), frage)
        self._frage("Was habe ich gestern gefragt?")
        self.assertTrue(self.geraet._privat)                          # from the memory: not for the SD card

    def test_letzte_antwort(self):
        self.assertEqual(self._frage("Lies das noch mal vor", [("a", "erste"), ("b", "zweite")]), "zweite")
        self.assertIn("noch keine Antwort", self._frage("Lies das noch mal vor"))

    def test_dokument_kommt_von_der_wissensbasis(self):
        self.assertEqual(self._frage("Lies mir das Rezept Tiramisu vor"), "[Wissen] Lies mir das Rezept Tiramisu vor")


if __name__ == "__main__":
    unittest.main()
